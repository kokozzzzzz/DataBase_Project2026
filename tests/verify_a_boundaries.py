"""A ⑥⑧ 8.4 环境边界复验。

覆盖任务书要求重点检查的四类边界：
1. 预约宽限：提前核验窗口、迟到保留期、批量过期边界；
2. 到站核验：核验即占位、重复核验、身份/车位/设备/订单拦截；
3. 车位释放：充电中禁止正常驶离、结束后释放、人工释放、核验后超时释放；
4. 共享停运计划：定向通知的预约/排队筛选、范围边界、停运期间预约与核验拦截、
   停运恢复后的核验与恢复通知快照。

在仓库根目录运行：
    python tests/verify_a_boundaries.py
    python tests/verify_a_boundaries.py --output modules/a/第四天材料/8.4复验_2026-12-02

所有用例在事务内执行并回滚，不保留测试数据；日期动态取当前日期后 45 天，
避免与仓库固定种子（2026-11/12）冲突。
"""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymysql
from pymysql.connections import Connection

from app.database.connection import database_connection
from app.database.procedure import (
    DatabaseProcedureError,
    translate_database_error,
)
from app.services.notice_service import (
    create_notice,
    publish_notice,
    publish_recovery_notice,
)
from app.services.reservation_service import (
    cancel_reservation,
    check_in_reservation,
    create_reservation,
    join_queue,
    release_parking_space,
    release_stale_checkins,
    expire_overdue_admissions,
)


BASE_DATE: date


def at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime.combine(BASE_DATE, time(hour, minute, second))


def _count(
    connection: Connection,
    sql: str,
    parameters: tuple[Any, ...] = (),
) -> int:
    with connection.cursor() as cursor:
        cursor.execute(sql, parameters)
        return int(cursor.fetchone()["c"])


def _one(connection: Connection, sql: str, parameters: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with connection.cursor() as cursor:
        cursor.execute(sql, parameters)
        return cursor.fetchone()


@contextmanager
def transaction(connection: Connection):
    connection.begin()
    try:
        yield
    finally:
        connection.rollback()


def _procedure_detail(call: Callable[[], Any]) -> tuple[bool, str]:
    """执行调用；成功返回 (True, '')，数据库业务错误返回 (False, detail)。"""

    try:
        call()
    except DatabaseProcedureError as exc:
        return False, str(exc.detail or exc)
    except pymysql.MySQLError as exc:
        translated = translate_database_error(exc)
        return False, str(translated.detail or translated)
    return True, ""


def _expect_error(
    check: Callable[..., None],
    name: str,
    call: Callable[[], Any],
    expected: str,
) -> None:
    ok, detail = _procedure_detail(call)
    check(name, not ok and expected in detail, detail or "未抛出预期错误")


def _reservation(
    connection: Connection,
    *,
    user_id: int,
    vehicle_id: int,
    gun_id: int,
    starts_at: datetime,
    ends_at: datetime,
    grace: int = 15,
) -> int:
    result = create_reservation(
        connection,
        user_id=user_id,
        vehicle_id=vehicle_id,
        gun_id=gun_id,
        starts_at=starts_at,
        ends_at=ends_at,
        source="APP",
        late_grace_minutes=grace,
    )
    return int(result["reservation_id"])


def _check_grace_boundary(
    connection: Connection, check: Callable[..., None]
) -> None:
    """预约提前 30 分钟、迟到 15 分钟、批量过期边界。"""

    start, end = at(10), at(11)
    cases = (
        ("提前核验窗口边界：开始前 30 分钟整允许", at(9, 30), True, ""),
        ("提前核验窗口边界：开始前 30 分 1 秒拒绝", at(9, 29, 59), False, "RESERVATION_TOO_EARLY"),
        ("迟到宽限边界：截止前 1 秒允许", at(11, 14, 59), True, ""),
        ("迟到宽限边界：截止时刻整拒绝", at(11, 15), False, "RESERVATION_EXPIRED"),
        ("迟到宽限边界：截止后 1 秒拒绝", at(11, 15, 1), False, "RESERVATION_EXPIRED"),
    )

    for name, checkin_at, expected_success, error_code in cases:
        with transaction(connection):
            reservation_id = _reservation(
                connection,
                user_id=10019,
                vehicle_id=20019,
                gun_id=9419,
                starts_at=start,
                ends_at=end,
            )
            ok, detail = _procedure_detail(
                lambda: check_in_reservation(
                    connection,
                    reservation_id=reservation_id,
                    method="QR_CODE",
                    at_time=checkin_at,
                )
            )
            if expected_success:
                row = _one(
                    connection,
                    """
                    SELECT r.status, ac.checkin_id, po.occupancy_id, po.occupied_at
                      FROM charging_reservation AS r
                      LEFT JOIN arrival_checkin AS ac
                        ON ac.reservation_id = r.reservation_id
                      LEFT JOIN parking_occupancy AS po
                        ON po.checkin_id = ac.checkin_id
                     WHERE r.reservation_id = %s
                    """,
                    (reservation_id,),
                )
                check(
                    name,
                    ok
                    and row is not None
                    and row["status"] == "CHECKED_IN"
                    and row["checkin_id"] is not None
                    and row["occupancy_id"] is not None
                    and row["occupied_at"] == checkin_at,
                    detail,
                )
            else:
                row = _one(
                    connection,
                    "SELECT status FROM charging_reservation WHERE reservation_id=%s",
                    (reservation_id,),
                )
                check(
                    name,
                    not ok
                    and error_code in detail
                    and row is not None
                    and row["status"] == "BOOKED",
                    detail,
                )

    # 自定义迟到保留期必须按快照生效，而不是固定 15 分钟。
    for name, checkin_at, expected_success in (
        ("自定义迟到宽限 5 分钟：第 4 分 59 秒允许", at(11, 4, 59), True),
        ("自定义迟到宽限 5 分钟：第 5 分钟整拒绝", at(11, 5), False),
    ):
        with transaction(connection):
            reservation_id = _reservation(
                connection,
                user_id=10019,
                vehicle_id=20019,
                gun_id=9419,
                starts_at=start,
                ends_at=end,
                grace=5,
            )
            ok, detail = _procedure_detail(
                lambda: check_in_reservation(
                    connection,
                    reservation_id=reservation_id,
                    at_time=checkin_at,
                )
            )
            if expected_success:
                row = _one(
                    connection,
                    "SELECT status FROM charging_reservation WHERE reservation_id=%s",
                    (reservation_id,),
                )
                check(
                    name,
                    ok and row is not None and row["status"] == "CHECKED_IN",
                    detail,
                )
            else:
                check(
                    name,
                    not ok and "RESERVATION_EXPIRED" in detail,
                    detail,
                )

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10019,
            vehicle_id=20019,
            gun_id=9419,
            starts_at=start,
            ends_at=end,
        )
        board = _one(
            connection,
            """
            SELECT latest_checkin_at
              FROM v_a_reservation_board
             WHERE reservation_id = %s
            """,
            (reservation_id,),
        )
        expire_overdue_admissions(connection, at_time=at(11, 14, 59))
        before = _one(
            connection,
            "SELECT status FROM charging_reservation WHERE reservation_id=%s",
            (reservation_id,),
        )
        expire_overdue_admissions(connection, at_time=at(11, 15))
        after = _one(
            connection,
            "SELECT status FROM charging_reservation WHERE reservation_id=%s",
            (reservation_id,),
        )
        check(
            "预约看板迟到截止时间等于 ends_at + late_grace_minutes",
            board is not None and board["latest_checkin_at"] == at(11, 15),
            str(board),
        )
        check(
            "批量过期边界：截止前 1 秒保留 BOOKED，截止时刻转 NO_SHOW",
            before is not None
            and before["status"] == "BOOKED"
            and after is not None
            and after["status"] == "NO_SHOW",
            f"before={before}, after={after}",
        )


def _check_arrival_verification(
    connection: Connection, check: Callable[..., None]
) -> None:
    """到站核验：核验即占位、重复核验、身份/车位/设备/订单拦截。"""

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10006,
            vehicle_id=20006,
            gun_id=9406,
            starts_at=at(10),
            ends_at=at(11),
        )
        checked = check_in_reservation(
            connection,
            reservation_id=reservation_id,
            method="QR_CODE",
            at_time=at(9, 30),
        )
        row = _one(
            connection,
            """
            SELECT r.status, ac.checkin_id, ac.checked_in_at,
                   po.occupancy_id, po.occupied_at, po.released_at,
                   po.parking_space_id, po.gun_id
              FROM charging_reservation AS r
              JOIN arrival_checkin AS ac
                ON ac.reservation_id = r.reservation_id
              JOIN parking_occupancy AS po
                ON po.checkin_id = ac.checkin_id
             WHERE r.reservation_id = %s
            """,
            (reservation_id,),
        )
        checkin_count = _count(
            connection,
            "SELECT COUNT(*) AS c FROM arrival_checkin WHERE reservation_id=%s",
            (reservation_id,),
        )
        occupancy_count = _count(
            connection,
            "SELECT COUNT(*) AS c FROM parking_occupancy WHERE checkin_id=%s",
            (checked["checkin_id"],),
        )
        check(
            "到站核验成功且核验即占位（1 核验 / 1 占用 / 时间一致）",
            row is not None
            and row["status"] == "CHECKED_IN"
            and row["checkin_id"] == checked["checkin_id"]
            and row["occupancy_id"] == checked["occupancy_id"]
            and row["checked_in_at"] == at(9, 30)
            and row["occupied_at"] == at(9, 30)
            and row["released_at"] is None
            and row["parking_space_id"] == 9306
            and row["gun_id"] == 9406
            and checkin_count == 1
            and occupancy_count == 1,
            str(row),
        )

        _expect_error(
            check,
            "重复到站核验被拒绝",
            lambda: check_in_reservation(
                connection,
                reservation_id=reservation_id,
                method="QR_CODE",
                at_time=at(9, 31),
            ),
            "RESERVATION_NOT_BOOKED",
        )

        _expect_error(
            check,
            "直接写入核验时用户不一致被拒绝",
            lambda: _insert_checkin(
                connection,
                reservation_id=reservation_id,
                user_id=10007,
                vehicle_id=20006,
                station_id=9102,
                gun_id=9406,
                parking_space_id=9306,
                checked_in_at=at(9, 32),
            ),
            "CHECKIN_RESERVATION_MISMATCH",
        )
        _expect_error(
            check,
            "直接写入核验时车位非该枪绑定车位被拒绝",
            lambda: _insert_checkin(
                connection,
                reservation_id=reservation_id,
                user_id=10006,
                vehicle_id=20006,
                station_id=9102,
                gun_id=9406,
                parking_space_id=9307,
                checked_in_at=at(9, 33),
            ),
            "CHECKIN_SPACE_GUN_MISMATCH",
        )

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10019,
            vehicle_id=20019,
            gun_id=9411,
            starts_at=at(16),
            ends_at=at(17),
        )
        _expect_error(
            check,
            "到站核验时目标车位已被占用被拒绝",
            lambda: check_in_reservation(
                connection,
                reservation_id=reservation_id,
                at_time=at(16, 5),
            ),
            "CHECKIN_SPACE_OCCUPIED",
        )

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10020,
            vehicle_id=20020,
            gun_id=9419,
            starts_at=at(18),
            ends_at=at(19),
        )
        _expect_error(
            check,
            "到站核验时车辆已有未释放占用被拒绝",
            lambda: check_in_reservation(
                connection,
                reservation_id=reservation_id,
                at_time=at(18, 5),
            ),
            "CHECKIN_VEHICLE_OCCUPIED",
        )

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10019,
            vehicle_id=20019,
            gun_id=9419,
            starts_at=at(20),
            ends_at=at(21),
        )
        with connection.cursor() as cursor:
            cursor.execute("UPDATE charging_gun SET status='FAULT' WHERE gun_id=9419")
        _expect_error(
            check,
            "到站核验时充电枪非 READY 被拒绝",
            lambda: check_in_reservation(
                connection,
                reservation_id=reservation_id,
                at_time=at(20, 5),
            ),
            "CHECKIN_GUN_NOT_READY",
        )

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10019,
            vehicle_id=20019,
            gun_id=9419,
            starts_at=at(22),
            ends_at=at(23),
        )
        _insert_active_order(
            connection,
            order_id=8903,
            gun_id=9419,
            user_id=10019,
            vehicle_id=20019,
            admission_id=reservation_id,
            starts_at=at(22, 1),
        )
        _expect_error(
            check,
            "到站核验时充电枪已有进行中订单被拒绝",
            lambda: check_in_reservation(
                connection,
                reservation_id=reservation_id,
                at_time=at(22, 5),
            ),
            "CHECKIN_GUN_HAS_ACTIVE_ORDER",
        )


def _insert_checkin(
    connection: Connection,
    *,
    reservation_id: int,
    user_id: int,
    vehicle_id: int,
    station_id: int,
    gun_id: int,
    parking_space_id: int,
    checked_in_at: datetime,
) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO arrival_checkin (
                reservation_id, queue_id, user_id, vehicle_id,
                station_id, gun_id, parking_space_id, checked_in_at
            ) VALUES (%s, NULL, %s, %s, %s, %s, %s, %s)
            """,
            (
                reservation_id,
                user_id,
                vehicle_id,
                station_id,
                gun_id,
                parking_space_id,
                checked_in_at,
            ),
        )


def _insert_active_order(
    connection: Connection,
    *,
    order_id: int,
    gun_id: int,
    user_id: int,
    vehicle_id: int,
    admission_id: int,
    starts_at: datetime,
) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO charging_order (
                order_id, gun_id, user_id, vehicle_id,
                channel, admission_id, starts_at, state
            ) VALUES (%s, %s, %s, %s, 'RESERVATION', %s, %s, 'ACTIVE')
            """,
            (order_id, gun_id, user_id, vehicle_id, admission_id, starts_at),
        )


def _check_parking_release(
    connection: Connection, check: Callable[..., None]
) -> None:
    """车位释放：充电中拦截、结束后释放、人工释放、超时释放边界。"""

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10019,
            vehicle_id=20019,
            gun_id=9419,
            starts_at=at(10),
            ends_at=at(11),
        )
        checked = check_in_reservation(
            connection,
            reservation_id=reservation_id,
            at_time=at(10, 5),
        )
        _insert_active_order(
            connection,
            order_id=8901,
            gun_id=9419,
            user_id=10019,
            vehicle_id=20019,
            admission_id=reservation_id,
            starts_at=at(10, 6),
        )
        _expect_error(
            check,
            "充电进行中按正常驶离释放车位被拒绝",
            lambda: release_parking_space(
                connection,
                occupancy_id=checked["occupancy_id"],
                reason="VEHICLE_LEFT",
                at_time=at(10, 30),
            ),
            "OCCUPANCY_VEHICLE_STILL_CHARGING",
        )
        active = _one(
            connection,
            """
            SELECT po.released_at, r.status
              FROM parking_occupancy AS po
              JOIN arrival_checkin AS ac ON ac.checkin_id = po.checkin_id
              JOIN charging_reservation AS r ON r.reservation_id = ac.reservation_id
             WHERE po.occupancy_id = %s
            """,
            (checked["occupancy_id"],),
        )
        check(
            "充电中释放失败后占用与资格保持有效",
            active is not None
            and active["released_at"] is None
            and active["status"] == "CHECKED_IN",
            str(active),
        )

        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE charging_order
                   SET state='BILLED', ends_at=%s,
                       total_kwh=10.000, gross_amount=10.00
                 WHERE order_id=8901
                """,
                (at(10, 40),),
            )
        live = _one(
            connection,
            """
            SELECT occupancy_state, latest_order_state
              FROM v_a_parking_occupancy_live
             WHERE occupancy_id = %s
            """,
            (checked["occupancy_id"],),
        )
        check(
            "充电结束但车辆未驶离时车位仍占用并标记 CHARGING_ENDED_VEHICLE_PRESENT",
            live is not None
            and live["occupancy_state"] == "CHARGING_ENDED_VEHICLE_PRESENT"
            and live["latest_order_state"] == "BILLED",
            str(live),
        )
        released = release_parking_space(
            connection,
            occupancy_id=checked["occupancy_id"],
            reason="VEHICLE_LEFT",
            at_time=at(10, 45),
        )
        finished = _one(
            connection,
            """
            SELECT po.released_at, po.release_reason, r.status, r.cancel_reason
              FROM parking_occupancy AS po
              JOIN arrival_checkin AS ac ON ac.checkin_id = po.checkin_id
              JOIN charging_reservation AS r ON r.reservation_id = ac.reservation_id
             WHERE po.occupancy_id = %s
            """,
            (checked["occupancy_id"],),
        )
        check(
            "充电结束后按正常驶离释放车位并取消未消费资格",
            released["released"] is True
            and finished is not None
            and finished["released_at"] == at(10, 45)
            and finished["release_reason"] == "VEHICLE_LEFT"
            and finished["status"] == "CANCELLED"
            and finished["cancel_reason"] == "LEFT_WITHOUT_CHARGING",
            str(finished),
        )
        _expect_error(
            check,
            "重复释放已释放车位被拒绝",
            lambda: release_parking_space(
                connection,
                occupancy_id=checked["occupancy_id"],
                reason="VEHICLE_LEFT",
                at_time=at(10, 46),
            ),
            "OCCUPANCY_ALREADY_RELEASED",
        )

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10019,
            vehicle_id=20019,
            gun_id=9419,
            starts_at=at(12),
            ends_at=at(13),
        )
        checked = check_in_reservation(
            connection,
            reservation_id=reservation_id,
            at_time=at(12, 5),
        )
        _insert_active_order(
            connection,
            order_id=8902,
            gun_id=9419,
            user_id=10019,
            vehicle_id=20019,
            admission_id=reservation_id,
            starts_at=at(12, 6),
        )
        staff = release_parking_space(
            connection,
            occupancy_id=checked["occupancy_id"],
            reason="STAFF",
            at_time=at(12, 10),
        )
        row = _one(
            connection,
            """
            SELECT po.release_reason, r.status
              FROM parking_occupancy AS po
              JOIN arrival_checkin AS ac ON ac.checkin_id = po.checkin_id
              JOIN charging_reservation AS r ON r.reservation_id = ac.reservation_id
             WHERE po.occupancy_id = %s
            """,
            (checked["occupancy_id"],),
        )
        check(
            "异常场景允许 STAFF 人工释放并保留原因",
            staff["released"] is True
            and row is not None
            and row["release_reason"] == "STAFF"
            and row["status"] == "CANCELLED",
            str(row),
        )

    with transaction(connection):
        reservation_id = _reservation(
            connection,
            user_id=10019,
            vehicle_id=20019,
            gun_id=9419,
            starts_at=at(14),
            ends_at=at(15),
        )
        checked = check_in_reservation(
            connection,
            reservation_id=reservation_id,
            at_time=at(14, 0),
        )
        release_stale_checkins(connection, hold_minutes=30, at_time=at(14, 29, 59))
        before = _one(
            connection,
            """
            SELECT po.released_at, r.status
              FROM parking_occupancy AS po
              JOIN arrival_checkin AS ac ON ac.checkin_id = po.checkin_id
              JOIN charging_reservation AS r ON r.reservation_id = ac.reservation_id
             WHERE po.occupancy_id = %s
            """,
            (checked["occupancy_id"],),
        )
        released = release_stale_checkins(
            connection, hold_minutes=30, at_time=at(14, 30)
        )
        after = _one(
            connection,
            """
            SELECT po.released_at, po.release_reason, r.status, r.cancel_reason
              FROM parking_occupancy AS po
              JOIN arrival_checkin AS ac ON ac.checkin_id = po.checkin_id
              JOIN charging_reservation AS r ON r.reservation_id = ac.reservation_id
             WHERE po.occupancy_id = %s
            """,
            (checked["occupancy_id"],),
        )
        check(
            "核验后超时释放边界：29 分 59 秒保留，30 分钟整释放",
            before is not None
            and before["released_at"] is None
            and before["status"] == "CHECKED_IN"
            and released["released"] >= 1
            and after is not None
            and after["released_at"] == at(14, 30)
            and after["release_reason"] == "OTHER"
            and after["status"] == "CANCELLED"
            and after["cancel_reason"] == "CHECKIN_TIMEOUT",
            f"before={before}, after={after}",
        )


def _check_outage_notice(
    connection: Connection, check: Callable[..., None]
) -> None:
    """共享停运计划：定向通知范围边界、停运拦截、恢复通知快照。"""

    with transaction(connection):
        # 先有预约/排队，后登记停运计划，复现“先预约、后停运”的真实流程。
        affected_start = _reservation(
            connection,
            user_id=10012,
            vehicle_id=20012,
            gun_id=9411,
            starts_at=at(8),
            ends_at=at(9),
        )
        affected_second = _reservation(
            connection,
            user_id=10012,
            vehicle_id=20012,
            gun_id=9412,
            starts_at=at(10),
            ends_at=at(11),
        )
        affected_end = _reservation(
            connection,
            user_id=10013,
            vehicle_id=20013,
            gun_id=9412,
            starts_at=at(11),
            ends_at=at(12),
        )
        affected_same_user_queue = _reservation(
            connection,
            user_id=10006,
            vehicle_id=20006,
            gun_id=9415,
            starts_at=at(9, 30),
            ends_at=at(10, 30),
        )
        before_plan = _reservation(
            connection,
            user_id=10015,
            vehicle_id=20015,
            gun_id=9411,
            starts_at=at(7),
            ends_at=at(8),
        )
        after_plan = _reservation(
            connection,
            user_id=10016,
            vehicle_id=20016,
            gun_id=9411,
            starts_at=at(12),
            ends_at=at(13),
        )
        cancelled = _reservation(
            connection,
            user_id=10017,
            vehicle_id=20017,
            gun_id=9412,
            starts_at=at(9),
            ends_at=at(10),
        )
        other_station = _reservation(
            connection,
            user_id=10019,
            vehicle_id=20019,
            gun_id=9416,
            starts_at=at(9),
            ends_at=at(10),
        )
        cancel_reservation(
            connection, reservation_id=cancelled, reason="复验取消", at_time=at(7)
        )

        queue_one = join_queue(
            connection,
            station_id=9103,
            user_id=10018,
            vehicle_id=20018,
            gun_id=9411,
            at_time=at(7, 30),
        )
        queue_two = join_queue(
            connection,
            station_id=9103,
            user_id=10006,
            vehicle_id=20006,
            gun_id=9415,
            at_time=at(7, 35),
        )

        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO equipment_outage_plan (
                    outage_plan_id, station_id, gun_id,
                    starts_at, ends_at, reason, status
                ) VALUES (9599, 9103, NULL, %s, %s, '复验共享停运', 'SCHEDULED')
                """,
                (at(8), at(12)),
            )

        _expect_error(
            check,
            "停运计划生效期间创建重叠预约被拒绝",
            lambda: _reservation(
                connection,
                user_id=10020,
                vehicle_id=20020,
                gun_id=9411,
                starts_at=at(9, 30),
                ends_at=at(10, 30),
            ),
            "RESERVATION_GUN_OUTAGE",
        )
        _expect_error(
            check,
            "停运计划生效期间新增排队被拒绝",
            lambda: join_queue(
                connection,
                station_id=9103,
                user_id=10020,
                vehicle_id=20020,
                gun_id=9411,
                at_time=at(9, 30),
            ),
            "QUEUE_GUN_OUTAGE",
        )

        notice = create_notice(
            connection,
            station_id=9103,
            notice_type="OUTAGE_TARGETED",
            severity="WARNING",
            title="复验：共享停运定向通知",
            content="停运计划 08:00-12:00，请受影响车主改约。",
            effective_from=at(0),
            effective_to=at(0) + timedelta(days=1),
            created_by="verify",
            related_outage_plan_id=9599,
        )
        published = publish_notice(
            connection, notice_id=notice["notice_id"], operator="verify", at_time=at(9)
        )
        recipients = _fetch_all(
            connection,
            """
            SELECT user_id, recipient_reason, reservation_id, queue_id
              FROM notice_recipient
             WHERE notice_id = %s
             ORDER BY user_id
            """,
            (notice["notice_id"],),
        )
        recipient_users = {int(row["user_id"]) for row in recipients}
        expected_users = {10006, 10012, 10013, 10018}
        notifications = _count(
            connection,
            """
            SELECT COUNT(*) AS c
              FROM notification_record AS nf
              JOIN notice_recipient AS nr ON nr.recipient_id = nf.recipient_id
             WHERE nr.notice_id = %s AND nf.status = 'PENDING'
            """,
            (notice["notice_id"],),
        )
        check(
            "定向通知按停运范围筛选预约与排队，且同用户只保留一条接收记录",
            published["recipient_count"] == 4
            and published["notification_count"] == 4
            and recipient_users == expected_users
            and sum(1 for row in recipients if int(row["user_id"]) == 10012) == 1
            and notifications == 4,
            f"published={published}, recipients={recipients}",
        )
        by_user = {int(row["user_id"]): row for row in recipients}
        check(
            "定向通知接收原因与资格快照正确",
            by_user.get(10006, {}).get("recipient_reason") == "AFFECTED_RESERVATION"
            and int(by_user.get(10006, {}).get("reservation_id") or 0) == affected_same_user_queue
            and by_user.get(10013, {}).get("recipient_reason") == "AFFECTED_RESERVATION"
            and int(by_user.get(10013, {}).get("reservation_id") or 0) == affected_end
            and by_user.get(10018, {}).get("recipient_reason") == "AFFECTED_QUEUE"
            and int(by_user.get(10018, {}).get("queue_id") or 0) == queue_one["queue_id"],
            str(by_user),
        )
        check(
            "停运区间边界：开始前结束、结束后开始的预约不接收通知",
            not ({10015, 10016, 10017, 10019} & recipient_users),
            str(recipient_users),
        )
        affected_view = _fetch_all(
            connection,
            """
            SELECT user_id, recipient_reason, reservation_id, queue_id
              FROM v_a_outage_affected_users
             WHERE notice_id = %s
             ORDER BY user_id
            """,
            (notice["notice_id"],),
        )
        check(
            "受影响用户视图与接收人快照一致",
            len(affected_view) == 4
            and {int(row["user_id"]) for row in affected_view} == expected_users,
            str(affected_view),
        )

        _expect_error(
            check,
            "停运计划生效期间受影响预约到站核验被拒绝",
            lambda: check_in_reservation(
                connection,
                reservation_id=affected_start,
                at_time=at(9),
            ),
            "CHECKIN_GUN_OUTAGE",
        )

        cancel_reservation(
            connection, reservation_id=affected_start, reason="停运改约", at_time=at(9, 5)
        )
        cancel_reservation(
            connection, reservation_id=affected_second, reason="停运改约", at_time=at(9, 5)
        )
        handled = _one(
            connection,
            """
            SELECT reservation_status
              FROM v_a_outage_affected_users
             WHERE notice_id = %s AND user_id = 10012
            """,
            (notice["notice_id"],),
        )
        check(
            "受影响预约可取消并在处理视图呈现 CANCELLED",
            handled is not None and handled["reservation_status"] == "CANCELLED",
            str(handled),
        )

        # 停运恢复：结束计划、释放 9411 绑定车位 9311，再核验 12:00 的预约。
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE equipment_outage_plan SET status='COMPLETED' WHERE outage_plan_id=9599"
            )
        occupancy = _one(
            connection,
            """
            SELECT po.occupancy_id
              FROM parking_occupancy AS po
              JOIN arrival_checkin AS ac ON ac.checkin_id = po.checkin_id
             WHERE ac.reservation_id = 1011 AND po.released_at IS NULL
             LIMIT 1
            """,
        )
        if occupancy is None:
            check("停运恢复用例准备：可释放 9311 占用", False, "未找到预约 1011 的占用")
        else:
            release_parking_space(
                connection,
                occupancy_id=int(occupancy["occupancy_id"]),
                reason="STAFF",
                at_time=at(11, 30),
            )
            recovered_checkin = check_in_reservation(
                connection,
                reservation_id=after_plan,
                at_time=at(11, 30),
            )
            check(
                "停运计划完成后允许预约到站核验（提前 30 分钟边界）",
                recovered_checkin["occupancy_id"] > 0,
                str(recovered_checkin),
            )

        recovery = publish_recovery_notice(
            connection,
            original_notice_id=notice["notice_id"],
            title="复验：停运恢复通知",
            content="设备已恢复，可正常充电。",
            effective_from=at(12),
            effective_to=at(0) + timedelta(days=2),
            operator="verify",
            at_time=at(12),
        )
        recovery_recipients = _count(
            connection,
            "SELECT COUNT(*) AS c FROM notice_recipient WHERE notice_id=%s",
            (recovery["notice_id"],),
        )
        recovery_notifications = _count(
            connection,
            """
            SELECT COUNT(*) AS c
              FROM notification_record AS nf
              JOIN notice_recipient AS nr ON nr.recipient_id = nf.recipient_id
             WHERE nr.notice_id = %s AND nf.status = 'PENDING'
            """,
            (recovery["notice_id"],),
        )
        check(
            "停运恢复通知复制原接收人快照并生成待发送通知",
            recovery["recipient_count"] == 4
            and recovery["notification_count"] == 4
            and recovery_recipients == 4
            and recovery_notifications == 4,
            f"recovery={recovery}, recipients={recovery_recipients}, notifications={recovery_notifications}",
        )

    # 枪级停运计划：只影响该枪预约，不影响同场站其他枪。
    with transaction(connection):
        gun_scope = _reservation(
            connection,
            user_id=10012,
            vehicle_id=20012,
            gun_id=9411,
            starts_at=at(14),
            ends_at=at(15),
        )
        other_gun = _reservation(
            connection,
            user_id=10013,
            vehicle_id=20013,
            gun_id=9412,
            starts_at=at(14),
            ends_at=at(15),
        )
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO equipment_outage_plan (
                    outage_plan_id, station_id, gun_id,
                    starts_at, ends_at, reason, status
                ) VALUES (9598, 9103, 9411, %s, %s, '复验枪级停运', 'SCHEDULED')
                """,
                (at(14), at(16)),
            )
        notice = create_notice(
            connection,
            station_id=9103,
            notice_type="OUTAGE_TARGETED",
            severity="WARNING",
            title="复验：枪级停运通知",
            content="9411 枪停运。",
            effective_from=at(0),
            effective_to=at(0) + timedelta(days=1),
            created_by="verify",
            related_outage_plan_id=9598,
        )
        published = publish_notice(
            connection, notice_id=notice["notice_id"], operator="verify", at_time=at(14, 30)
        )
        recipients = _fetch_all(
            connection,
            "SELECT user_id, reservation_id FROM notice_recipient WHERE notice_id=%s",
            (notice["notice_id"],),
        )
        check(
            "枪级停运计划只通知该枪预约，不影响同场站其他枪",
            published["recipient_count"] == 1
            and len(recipients) == 1
            and int(recipients[0]["user_id"]) == 10012
            and int(recipients[0]["reservation_id"]) == gun_scope
            and other_gun > 0,
            f"published={published}, recipients={recipients}",
        )


def _fetch_all(
    connection: Connection, sql: str, parameters: tuple[Any, ...] = ()
) -> list[dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, parameters)
        return list(cursor.fetchall())


def run(*, output: Path | None = None) -> int:
    global BASE_DATE
    BASE_DATE = (datetime.now() + timedelta(days=45)).date()

    checks: list[dict[str, Any]] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        checks.append(
            {
                "检查": name,
                "结果": "PASS" if condition else "FAIL",
                "说明": detail,
            }
        )
        print(("PASS " if condition else "FAIL ") + name)

    with database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION time_zone = '+08:00'")
            cursor.execute("SELECT VERSION() AS version, DATABASE() AS db")
            environment = cursor.fetchone()
        print(f"environment={environment}, base_date={BASE_DATE}")

        _check_grace_boundary(connection, check)
        _check_arrival_verification(connection, check)
        _check_parking_release(connection, check)
        _check_outage_notice(connection, check)

    passed = sum(1 for item in checks if item["结果"] == "PASS")
    failed = len(checks) - passed
    print(f"\n汇总：{passed} PASS / {failed} FAIL / {len(checks)} total")

    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        payload = {
            "environment": environment,
            "base_date": str(BASE_DATE),
            "checks": checks,
            "summary": {
                "passed": passed,
                "failed": failed,
                "total": len(checks),
            },
        }
        target = output / "verify_a_boundaries.json"
        target.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"结果已写入 {target}")

    return 0 if failed == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="A ⑥⑧ 8.4 边界复验")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="可选：将 JSON 结果写入指定目录",
    )
    args = parser.parse_args()
    try:
        return run(output=args.output)
    except pymysql.MySQLError as exc:
        print(f"数据库错误：{exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

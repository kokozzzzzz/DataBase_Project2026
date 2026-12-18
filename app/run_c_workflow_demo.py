"""可重复的 C 故障→工单→备件→修复→健康恢复证明。

脚本在单个事务中创建隔离测试夹具，使用历史会话时钟验证：
1) 故障后 B 开单被拒绝；
2) 工单复核通过后、健康样本窗口未达标时仍拒绝开单；
3) 3 条健康样本且跨度不少于 10 分钟后告警恢复、设备 READY、允许开单；
4) 回滚后无任何测试夹具残留。

用法：python -m app.run_c_workflow_demo [--output report.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from app.database.connection import database_connection, transaction
from app.services import c_service, facility_service
from app.services import charging_service as b
from app.services.reservation_service import check_in_reservation, create_reservation


def _one(conn, sql, args=()):
    with conn.cursor() as cursor:
        cursor.execute(sql, args)
        return cursor.fetchone()


def _station_with_tariff(conn):
    row = _one(
        conn,
        """SELECT s.station_id, s.name
           FROM station AS s
           JOIN tariff_rule AS tr ON tr.station_id = s.station_id
           WHERE s.status = 'OPEN'
             AND s.opens_minute = 0 AND s.closes_minute = 1440
             AND tr.valid_from <= CURRENT_DATE AND tr.valid_until > CURRENT_DATE
           ORDER BY s.station_id LIMIT 1""",
    )
    if row is None:
        raise RuntimeError("缺少开放且当前日期有有效费率的场站，无法完成 B 开单验证。")
    return row


def _attempt_open(conn, **kwargs):
    try:
        order_id = b.open_order(conn, **kwargs)
    except ValueError as exc:
        return None, str(exc)
    return order_id, None


def _create_fixture(conn, token: str):
    station = _station_with_tariff(conn)
    station_id = int(station["station_id"])
    space_code = f"CP-SP-{token[:18]}"
    serial_no = f"C-PROOF-{token}"
    part_code = f"CP-PART-{token[:20]}"
    warehouse_code = f"CP-WH-{token[:20]}"
    with conn.cursor() as cursor:
        cursor.execute("INSERT INTO parking_space (station_id, code) VALUES (%s, %s)", (station_id, space_code))
        space_id = int(cursor.lastrowid)
        cursor.execute(
            """INSERT INTO charging_pile (
                   station_id, serial_no, model, protocol, rated_kw,
                   accepted_at, acceptance_status, commissioned_on,
                   warranty_until, status
               ) VALUES (
                   %s, %s, 'C-PROOF-MODEL', 'C-PROOF', 120.00,
                   CURRENT_TIMESTAMP(6), 'PASSED', CURRENT_DATE,
                   DATE_ADD(CURRENT_DATE, INTERVAL 1 YEAR), 'OFFLINE'
               )""",
            (station_id, serial_no),
        )
        pile_id = int(cursor.lastrowid)
        cursor.execute(
            """INSERT INTO charging_gun (
                   pile_id, station_id, parking_space_id, gun_no,
                   gun_type, interface_type, max_kw, status
               ) VALUES (%s, %s, %s, 1, 'DC', 'C-PROOF', 60.00, 'DISABLED')""",
            (pile_id, station_id, space_id),
        )
        gun_id = int(cursor.lastrowid)
        cursor.execute(
            "INSERT INTO spare_part (part_code, part_name, model, spec, unit) VALUES (%s, %s, 'C-PROOF', 'proof', '件')",
            (part_code, "C证明备件"),
        )
        part_id = int(cursor.lastrowid)
        cursor.execute(
            "INSERT INTO warehouse (warehouse_code, warehouse_name, location) VALUES (%s, %s, %s)",
            (warehouse_code, "C证明仓库", "回滚事务隔离夹具"),
        )
        warehouse_id = int(cursor.lastrowid)
    c_service.receive_stock(
        conn,
        warehouse_id=warehouse_id,
        spare_part_id=part_id,
        quantity=2,
        operator_id=1,
        transaction_no=f"CP-IN-{token[:24]}",
    )
    return {
        "station_id": station_id,
        "station_name": station["name"],
        "parking_space_id": space_id,
        "pile_id": pile_id,
        "gun_id": gun_id,
        "spare_part_id": part_id,
        "warehouse_id": warehouse_id,
    }


def _create_qualification(conn, fixture, token: str, test_clock):
    phone_hash = hashlib.sha256(f"c-proof-phone-{token}".encode()).hexdigest()
    plate_hash = hashlib.sha256(f"c-proof-plate-{token}".encode()).hexdigest()
    with conn.cursor() as cursor:
        cursor.execute(
            """INSERT INTO `user` (
                   phone_ciphertext, phone_hash, real_name, real_name_status,
                   registration_channel, balance, user_status
               ) VALUES (%s, %s, 'C证明用户', 'VERIFIED', 'WEB', 100.00, 'ACTIVE')""",
            (f"proof-phone-{token}".encode(), phone_hash),
        )
        user_id = int(cursor.lastrowid)
        cursor.execute(
            """INSERT INTO vehicle (
                   user_id, plate_ciphertext, plate_hash, model,
                   battery_capacity_kwh, max_charging_power_kw,
                   fast_charge_supported, vehicle_status
               ) VALUES (%s, %s, %s, 'C证明车辆', 60.00, 60.00, 1, 'ACTIVE')""",
            (user_id, f"proof-plate-{token}".encode(), plate_hash),
        )
        vehicle_id = int(cursor.lastrowid)
    starts_at = test_clock
    ends_at = starts_at + timedelta(minutes=60)
    reservation = create_reservation(
        conn,
        user_id=user_id,
        vehicle_id=vehicle_id,
        gun_id=fixture["gun_id"],
        starts_at=starts_at,
        ends_at=ends_at,
    )["reservation_id"]
    check_in_reservation(conn, reservation_id=reservation, at_time=starts_at)
    return user_id, vehicle_id, reservation, starts_at, ends_at


def run(output: Path | None = None):
    checks = []

    def passed(name: str, detail: str = ""):
        checks.append({"check": name, "result": "PASS", "detail": detail})
        print("PASS", name, detail)

    token = uuid4().hex
    fixture = None
    proof_fault = f"C_PROOF_{token[:20]}"
    proof_work_order = f"C-PROOF-WO-{token[:16]}"

    with database_connection() as conn:
        conn.rollback()
        latest = _one(conn, "SELECT CURRENT_TIMESTAMP(6) - INTERVAL 60 MINUTE AS t")["t"].replace(microsecond=0)
        conn.rollback()
        conn.begin()
        try:
            fixture = _create_fixture(conn, token)
            with conn.cursor() as cursor:
                cursor.execute("SET timestamp = UNIX_TIMESTAMP(%s)", (latest,))
            healthy_start = latest - timedelta(minutes=2)
            c_service.ingest_sample(
                conn, pile_id=fixture["pile_id"], gun_id=fixture["gun_id"],
                collect_time=healthy_start, voltage=Decimal("400.00"),
                current=Decimal("0.00"), power=Decimal("0.00"),
                module_temp=Decimal("35.00"), offline_duration_sec=0,
                fault_code=None, quality_flag="NORMAL", offline_threshold_sec=180,
            )
            if _one(conn, "SELECT status FROM charging_pile WHERE pile_id=%s", (fixture["pile_id"],))["status"] != "READY":
                raise AssertionError("基础健康样本未将测试桩置为 READY")
            facility_service.execute(conn, {"action": "gun.enable", "gun_id": fixture["gun_id"]}, 1)
            user_id, vehicle_id, reservation, starts_at, _ = _create_qualification(conn, fixture, token, latest)
            fault = c_service.ingest_sample(
                conn, pile_id=fixture["pile_id"], gun_id=fixture["gun_id"],
                collect_time=latest, voltage=Decimal("0.00"),
                current=Decimal("0.00"), power=Decimal("0.00"),
                module_temp=Decimal("85.00"), offline_duration_sec=0,
                fault_code=proof_fault, quality_flag="ABNORMAL", offline_threshold_sec=180,
            )
            assert fault["alarm_id"] is not None
            alarm_id = int(fault["alarm_id"])
            if _one(conn, "SELECT status FROM charging_gun WHERE gun_id=%s", (fixture["gun_id"],))["status"] != "FAULT":
                raise AssertionError("故障样本未将充电枪置为 FAULT")
            attempt_time = starts_at
            order_id, error = _attempt_open(
                conn, user_id=user_id, vehicle_id=vehicle_id, gun_id=fixture["gun_id"],
                channel="RESERVATION", admission_id=reservation, at_time=attempt_time,
            )
            if order_id is not None or not error or "不可用" not in error:
                raise AssertionError(f"故障时仍允许开单或错误信息未指向设备不可用：{order_id!r} {error!r}")
            passed("故障上报后充电枪 FAULT，B 开单被拒绝", f"alarm_id={alarm_id}; error={error}")

            work_order_id = c_service.dispatch_alarm(
                conn, alarm_id=alarm_id, work_order_no=proof_work_order,
                maintainer_id=1, work_order_type="REPAIR",
            )
            c_service.advance_work_order(conn, work_order_id=work_order_id, action="ACCEPT")
            c_service.advance_work_order(conn, work_order_id=work_order_id, action="ARRIVE")
            part_line = c_service.plan_work_order_part(
                conn, work_order_id=work_order_id, spare_part_id=fixture["spare_part_id"],
                warehouse_id=fixture["warehouse_id"], planned_qty=2, remark="完整证明",
            )
            c_service.issue_stock_to_work_order(
                conn, work_order_id=work_order_id, spare_part_id=fixture["spare_part_id"],
                warehouse_id=fixture["warehouse_id"], quantity=2, operator_id=1,
                transaction_no=f"CP-OUT-{token[:24]}",
            )
            c_service.record_part_installation(
                conn, work_order_id=work_order_id, spare_part_id=fixture["spare_part_id"],
                warehouse_id=fixture["warehouse_id"], quantity=1,
            )
            c_service.return_stock_from_work_order(
                conn, work_order_id=work_order_id, spare_part_id=fixture["spare_part_id"],
                warehouse_id=fixture["warehouse_id"], quantity=1, operator_id=1,
                transaction_no=f"CP-RET-{token[:24]}",
            )
            c_service.advance_work_order(conn, work_order_id=work_order_id, action="REPAIR", repair_result="更换模块，领2装1退1")
            c_service.verify_work_order(conn, work_order_id=work_order_id, passed=True, remark="数量闭合")
            work_order = _one(
                conn,
                "SELECT work_order_status, verify_time FROM maintenance_work_order WHERE work_order_id=%s",
                (work_order_id,),
            )
            verify_time = work_order["verify_time"]
            if work_order["work_order_status"] != "CLOSED":
                raise AssertionError("复核通过后工单应关闭")
            if _one(conn, "SELECT alarm_status FROM alarm WHERE alarm_id=%s", (alarm_id,))["alarm_status"] != "ACKNOWLEDGED":
                raise AssertionError("复核通过后告警不应立即解除")
            if _one(conn, "SELECT status FROM charging_gun WHERE gun_id=%s", (fixture["gun_id"],))["status"] != "FAULT":
                raise AssertionError("健康窗口达标前枪不应恢复 READY")
            failed_order, error = _attempt_open(
                conn, user_id=user_id, vehicle_id=vehicle_id, gun_id=fixture["gun_id"],
                channel="RESERVATION", admission_id=reservation, at_time=starts_at,
            )
            if failed_order is not None or not error or "不可用" not in error:
                raise AssertionError(f"维修复核后健康达标前仍允许开单：{failed_order!r} {error!r}")
            passed("领用2→安装1→退库1数量闭合并复核关单；健康未达标时仍拒绝开单", f"work_order_id={work_order_id}; part_line={part_line}")

            for minute in (1, 5):
                c_service.ingest_sample(
                    conn, pile_id=fixture["pile_id"], gun_id=fixture["gun_id"],
                    collect_time=verify_time + timedelta(minutes=minute),
                    voltage=Decimal("400.00"), current=Decimal("0.00"), power=Decimal("0.00"),
                    module_temp=Decimal("35.00"), offline_duration_sec=0,
                    fault_code=None, quality_flag="NORMAL", offline_threshold_sec=180,
                )
            failed_order, error = _attempt_open(
                conn, user_id=user_id, vehicle_id=vehicle_id, gun_id=fixture["gun_id"],
                channel="RESERVATION", admission_id=reservation,
                at_time=(verify_time + timedelta(minutes=5)).replace(microsecond=0),
            )
            if failed_order is not None or not error or "不可用" not in error:
                raise AssertionError(f"健康样本跨度不足 10 分钟时仍允许开单：{failed_order!r} {error!r}")
            if _one(conn, "SELECT alarm_status FROM alarm WHERE alarm_id=%s", (alarm_id,))["alarm_status"] != "ACKNOWLEDGED":
                raise AssertionError("健康样本不足时告警不应恢复")

            c_service.ingest_sample(
                conn, pile_id=fixture["pile_id"], gun_id=fixture["gun_id"],
                collect_time=verify_time + timedelta(minutes=11),
                voltage=Decimal("400.00"), current=Decimal("0.00"), power=Decimal("0.00"),
                module_temp=Decimal("35.00"), offline_duration_sec=0,
                fault_code=None, quality_flag="NORMAL", offline_threshold_sec=180,
            )
            alarm_status = _one(conn, "SELECT alarm_status FROM alarm WHERE alarm_id=%s", (alarm_id,))["alarm_status"]
            gun_status = _one(conn, "SELECT status FROM charging_gun WHERE gun_id=%s", (fixture["gun_id"],))["status"]
            if alarm_status != "RESOLVED" or gun_status != "READY":
                raise AssertionError(f"3条健康样本且跨度≥10分钟后未恢复：alarm={alarm_status}, gun={gun_status}")
            order_id, error = _attempt_open(
                conn, user_id=user_id, vehicle_id=vehicle_id, gun_id=fixture["gun_id"],
                channel="RESERVATION", admission_id=reservation,
                at_time=(verify_time + timedelta(minutes=11)).replace(microsecond=0),
            )
            if error or order_id is None:
                raise AssertionError(f"健康恢复后开单仍失败：{error!r}")
            admission_status = _one(conn, "SELECT status FROM charging_reservation WHERE reservation_id=%s", (reservation,))["status"]
            order_state = _one(conn, "SELECT state FROM charging_order WHERE order_id=%s", (order_id,))["state"]
            if admission_status != "CONSUMED" or order_state != "ACTIVE":
                raise AssertionError(f"恢复后开单状态异常：reservation={admission_status}, order={order_state}")
            passed(
                "3条健康样本且跨度≥10分钟后告警 RESOLVED、枪 READY、B 允许开单",
                f"alarm={alarm_status}; gun={gun_status}; order_id={order_id}",
            )
            order_id_proof = int(order_id)
        finally:
            conn.rollback()

    with database_connection() as check_conn:
        check_conn.rollback()
        leftovers = {
            "alarm": _one(check_conn, "SELECT COUNT(*) AS n FROM alarm WHERE alarm_code=%s", (proof_fault,))["n"],
            "work_order": _one(check_conn, "SELECT COUNT(*) AS n FROM maintenance_work_order WHERE work_order_no=%s", (proof_work_order,))["n"],
            "pile": _one(check_conn, "SELECT COUNT(*) AS n FROM charging_pile WHERE serial_no=%s", (f"C-PROOF-{token}",))["n"],
            "order": _one(check_conn, "SELECT COUNT(*) AS n FROM charging_order WHERE order_id=%s", (order_id_proof,))["n"],
        }
        if any(leftovers.values()):
            raise AssertionError(f"回滚后仍有证明夹具残留：{leftovers}")
        passed("事务回滚后证明夹具、工单、告警和订单无残留", str(leftovers))

    report = {
        "checks": checks,
        "fixture": fixture,
        "proof_fault_code": proof_fault,
        "proof_work_order_no": proof_work_order,
        "note": "证明事务全部回滚；会话历史时钟仅在本连接内使用，未写入未来遥测或改变数据库全局时钟。",
    }
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    run(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

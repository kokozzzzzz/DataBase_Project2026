"""自动准备当前有效的 A 模块联调开单资格（预约核验或现场排队核验）。

用法（仓库根目录，连接 .env 指定数据库）：
    python -m scripts.prepare_a_demo
    python -m scripts.prepare_a_demo --mode queue
    python -m scripts.prepare_a_demo --output A当前有效资格.json
    python -m scripts.prepare_a_demo --user-id 10019 --vehicle-id 20019 --gun-id 9419

脚本只调用 A 模块正式服务层与存储过程（sp_create_reservation、sp_check_in_reservation、
sp_join_queue、sp_call_next_queue、sp_check_in_queue），以数据库当前时间生成一条
CHECKED_IN 资格并输出对象编号、有效期与使用条件；不会修改表结构或伪造核验记录。

课内对应：属于“数据库实施阶段”的数据装入（数据库加载）与数据校验——在满足实体完整性
（用户/车辆/充电枪主码存在且有效）、参照完整性（车辆归属、枪—桩—车位同站、停运计划
与场站关联）、用户定义完整性（READY/OPEN/营业时间/无停运/无有效预约冲突/无异状态订单）
的前提下装入可供 B 模块开单联调的测试数据；脚本不绕过程序直接 INSERT 核验记录，而是
在事务中调用正式存储过程，失败则整体 ROLLBACK，遵守事务的原子性和一致性。
数据过期/被 B 开单消费后，重新运行本脚本即可生成新的当前有效资格。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.connection import database_connection, transaction
from app.services.reservation_service import (
    call_next_queue,
    check_in_queue,
    check_in_reservation,
    create_reservation,
    join_queue,
)


def _one(cursor, sql, args=()):
    cursor.execute(sql, args)
    return cursor.fetchone()


def _pick_candidates(cursor, now: datetime, duration: int, mode: str):
    minute_of_day = now.hour * 60 + now.minute
    end = now + timedelta(minutes=duration)
    end_minute = end.hour * 60 + end.minute
    if end.date() != now.date():
        # 非 24 小时场站不支持跨日预约，只保留 24 小时场站。
        same_day_clause = "AND s.opens_minute = 0 AND s.closes_minute = 1440"
    else:
        same_day_clause = (
            "AND s.opens_minute <= %s AND s.closes_minute > %s"
            " AND (s.closes_minute = 1440 OR s.closes_minute >= %s)"
        )
    params = []
    if end.date() == now.date():
        params = [minute_of_day, minute_of_day, end_minute]
    queue_filter = ""
    if mode == "queue":
        queue_filter = """
          AND NOT EXISTS (
              SELECT 1 FROM queue_record q
              WHERE q.station_id = g.station_id AND q.status IN ('WAITING', 'CALLED')
          )
        """
    gun_sql = f"""
        SELECT g.gun_id, g.station_id, s.name AS station_name, g.parking_space_id,
               ps.code AS space_code, s.opens_minute, s.closes_minute,
               g.status AS gun_status, p.status AS pile_status, p.commissioned_on
        FROM charging_gun g
        JOIN station s ON s.station_id = g.station_id
        JOIN charging_pile p ON p.pile_id = g.pile_id
        JOIN parking_space ps ON ps.parking_space_id = g.parking_space_id
        WHERE g.status = 'READY'
          AND p.status = 'READY'
          AND s.status = 'OPEN'
          AND (p.commissioned_on IS NULL OR p.commissioned_on <= %s)
          {same_day_clause}
          AND NOT EXISTS (
              SELECT 1 FROM parking_occupancy po
              WHERE po.parking_space_id = g.parking_space_id AND po.released_at IS NULL
          )
          AND NOT EXISTS (
              SELECT 1 FROM charging_order o
              WHERE o.gun_id = g.gun_id AND o.state = 'ACTIVE'
          )
          AND NOT EXISTS (
              SELECT 1 FROM equipment_outage_plan op
              WHERE op.station_id = g.station_id AND op.status = 'SCHEDULED'
                AND (op.gun_id IS NULL OR op.gun_id = g.gun_id)
                AND op.starts_at < %s AND op.ends_at > %s
          )
          AND NOT EXISTS (
              SELECT 1 FROM charging_reservation r
              WHERE r.gun_id = g.gun_id AND r.status IN ('BOOKED', 'CHECKED_IN')
                AND r.starts_at < %s AND r.ends_at > %s
          )
          {queue_filter}
        ORDER BY g.gun_id DESC
        LIMIT 200
    """
    args = [now.date(), *params, end, now, end, now]
    cursor.execute(gun_sql, args)
    guns = list(cursor.fetchall())
    cursor.execute("""
        SELECT u.user_id, u.real_name, v.vehicle_id, v.model
        FROM `user` u JOIN vehicle v ON v.user_id = u.user_id
        WHERE u.user_status = 'ACTIVE' AND v.vehicle_status = 'ACTIVE'
          AND NOT EXISTS (SELECT 1 FROM parking_occupancy po
                          WHERE po.vehicle_id = v.vehicle_id AND po.released_at IS NULL)
          AND NOT EXISTS (SELECT 1 FROM charging_order o
                          WHERE (o.vehicle_id = v.vehicle_id OR o.user_id = u.user_id)
                            AND o.state = 'ACTIVE')
          AND NOT EXISTS (SELECT 1 FROM charging_reservation r
                          WHERE r.user_id = u.user_id AND r.status IN ('BOOKED', 'CHECKED_IN')
                            AND r.starts_at < %s AND r.ends_at > %s)
        ORDER BY u.user_id, v.vehicle_id
        LIMIT 500
    """, (end, now))
    parties = list(cursor.fetchall())
    return guns, parties


def prepare(mode: str = "reservation", *, user_id: int | None = None, vehicle_id: int | None = None,
            gun_id: int | None = None, station_id: int | None = None,
            duration_minutes: int = 60, grace_minutes: int = 15, hold_minutes: int = 10) -> dict:
    if mode not in ("reservation", "queue"):
        raise ValueError("mode 必须是 reservation 或 queue")
    if not 5 <= duration_minutes <= 1440:
        raise ValueError("duration_minutes 必须在 5 到 1440 之间")
    if not 1 <= grace_minutes <= 120:
        raise ValueError("grace_minutes 必须在 1 到 120 之间")
    if not 1 <= hold_minutes <= 60:
        raise ValueError("hold_minutes 必须在 1 到 60 之间")
    with database_connection() as conn:
        with transaction(conn):
            with conn.cursor() as cursor:
                now = _one(cursor, "SELECT CURRENT_TIMESTAMP AS now_time")["now_time"]
                if now.microsecond:
                    now = now.replace(microsecond=0)
                if any(v is not None for v in (user_id, vehicle_id, gun_id, station_id)):
                    # 显式指定对象时按指定值执行；缺失的对象用候选池补齐。
                    guns, parties = _pick_candidates(cursor, now, duration_minutes, mode)
                    if gun_id is not None:
                        cursor.execute("""
                            SELECT g.gun_id, g.station_id, g.parking_space_id, s.name AS station_name
                            FROM charging_gun g JOIN station s ON s.station_id = g.station_id
                            WHERE g.gun_id = %s
                        """, (gun_id,))
                        chosen_gun = cursor.fetchone()
                        if not chosen_gun:
                            raise ValueError(f"充电枪 {gun_id} 不存在")
                    else:
                        chosen_gun = next((g for g in guns if station_id is None or g["station_id"] == station_id), None)
                        if not chosen_gun:
                            raise ValueError("没有找到当前可用的充电枪，请检查停运、占用、订单或营业时间")
                    if user_id is not None:
                        if vehicle_id is None:
                            cursor.execute("""
                                SELECT user_id, vehicle_id FROM vehicle
                                WHERE user_id = %s AND vehicle_status = 'ACTIVE' ORDER BY vehicle_id LIMIT 1
                            """, (user_id,))
                            party = cursor.fetchone()
                            if not party:
                                raise ValueError(f"用户 {user_id} 没有有效车辆")
                            vehicle_id = int(party["vehicle_id"])
                        chosen = {"user_id": user_id, "vehicle_id": vehicle_id}
                    else:
                        chosen = next((p for p in parties if p["vehicle_id"] == vehicle_id), None) if vehicle_id else (parties[0] if parties else None)
                        if not chosen:
                            raise ValueError("没有找到当前可用的用户与车辆")
                else:
                    guns, parties = _pick_candidates(cursor, now, duration_minutes, mode)
                    if not guns:
                        raise ValueError("没有找到当前可用的充电枪（需 READY、已投运、无停运冲突、车位空闲且无 ACTIVE 订单）")
                    if not parties:
                        raise ValueError("没有找到可用的 ACTIVE 用户与车辆（需车辆归属有效且无未释放占用/进行中订单）")
                    chosen = parties[0]
                    chosen_gun = guns[0]
                chosen_gun_id = int(chosen_gun["gun_id"])
                chosen_station_id = int(chosen_gun["station_id"])
                uid = int(chosen["user_id"])
                vid = int(chosen["vehicle_id"])
                end_at = now + timedelta(minutes=duration_minutes)
                if mode == "reservation":
                    created = create_reservation(
                        conn, user_id=uid, vehicle_id=vid, gun_id=chosen_gun_id,
                        starts_at=now, ends_at=end_at, source="STAFF",
                        late_grace_minutes=grace_minutes,
                    )
                    checked = check_in_reservation(
                        conn, reservation_id=created["reservation_id"], method="STAFF", at_time=now,
                    )
                    valid_until = end_at + timedelta(minutes=grace_minutes)
                    admission = {
                        "channel": "RESERVATION",
                        "admission_id": int(created["reservation_id"]),
                        "user_id": uid, "vehicle_id": vid, "gun_id": chosen_gun_id,
                        "station_id": chosen_station_id,
                        "valid_from": now.isoformat(sep=" "),
                        "valid_until": valid_until.isoformat(sep=" "),
                    }
                    objects = {
                        "reservation_id": created["reservation_id"],
                        "checkin_id": checked["checkin_id"],
                        "occupancy_id": checked["occupancy_id"],
                    }
                else:
                    joined = join_queue(
                        conn, station_id=chosen_station_id, user_id=uid, vehicle_id=vid,
                        gun_id=chosen_gun_id, priority_class="WALK_IN",
                        hold_minutes=hold_minutes, at_time=now,
                    )
                    called = None
                    for _ in range(30):
                        called = call_next_queue(conn, station_id=chosen_station_id, at_time=now)
                        if called["queue_id"] == joined["queue_id"]:
                            break
                    if not called or called["queue_id"] != joined["queue_id"]:
                        raise RuntimeError("未能叫到本次新入队的排队号；请稍后重试或改用 --mode reservation")
                    checked = check_in_queue(conn, queue_id=joined["queue_id"], method="STAFF", at_time=now)
                    cursor.execute("""
                        SELECT called_at, call_expires_at FROM queue_record WHERE queue_id = %s
                    """, (joined["queue_id"],))
                    timing = cursor.fetchone()
                    admission = {
                        "channel": "QUEUE",
                        "admission_id": int(joined["queue_id"]),
                        "user_id": uid, "vehicle_id": vid, "gun_id": chosen_gun_id,
                        "station_id": chosen_station_id,
                        "valid_from": timing["called_at"].isoformat(sep=" "),
                        "valid_until": timing["call_expires_at"].isoformat(sep=" "),
                    }
                    objects = {
                        "queue_id": joined["queue_id"],
                        "ticket_no": joined["ticket_no"],
                        "checkin_id": checked["checkin_id"],
                        "occupancy_id": checked["occupancy_id"],
                    }
    return {
        "generated_at": now.isoformat(sep=" "),
        "mode": mode,
        "station": {"station_id": chosen_station_id, "station_name": chosen_gun.get("station_name")},
        "objects": objects,
        "admission": admission,
        "conditions": [
            "用户 ACTIVE、车辆 ACTIVE 且归属该用户，车辆当前无未释放车位占用",
            "充电枪 READY、桩 READY 且已投运；场站 OPEN 且在营业时段",
            "充电枪当前无 SCHEDULED 停运计划、无 ACTIVE 订单；目标车位未被占用",
            "预约资格有效窗口：[starts_at, ends_at + late_grace_minutes)；排队资格有效窗口：[called_at, call_expires_at)",
            "核验后 30 分钟内未由 B 开单消费，将被超时释放占用并取消资格；B 开单会调用 sp_consume_admission 一次性消费资格",
        ],
        "refresh": "资格过期、被取消或被 B 开单消费后，重新运行本脚本（或换用 --mode queue）即可生成新的当前有效资格。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["reservation", "queue"], default="reservation")
    parser.add_argument("--user-id", type=int)
    parser.add_argument("--vehicle-id", type=int)
    parser.add_argument("--gun-id", type=int)
    parser.add_argument("--station-id", type=int)
    parser.add_argument("--duration-minutes", type=int, default=60)
    parser.add_argument("--grace-minutes", type=int, default=15)
    parser.add_argument("--hold-minutes", type=int, default=10)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = prepare(
        args.mode, user_id=args.user_id, vehicle_id=args.vehicle_id, gun_id=args.gun_id,
        station_id=args.station_id, duration_minutes=args.duration_minutes,
        grace_minutes=args.grace_minutes, hold_minutes=args.hold_minutes,
    )
    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    ad = result["admission"]
    print(f"\n当前有效资格：{ad['channel']} #{ad['admission_id']}，用户 {ad['user_id']}，车辆 {ad['vehicle_id']}，枪 {ad['gun_id']}，"
          f"场站 {ad['station_id']}，有效期 {ad['valid_from']} ~ {ad['valid_until']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

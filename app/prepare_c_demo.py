"""准备和维护 C 演示设备、备件库存及健康/故障样本。

用法（仓库根目录，.env 指向测试库）：
  python -m app.prepare_c_demo setup
  python -m app.prepare_c_demo status
  python -m app.prepare_c_demo fault
  python -m app.prepare_c_demo health
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from app.database.connection import database_connection, transaction
from app.services import c_service, facility_service

DEMO_SERIAL = "C-DEMO-PILE-01"
DEMO_MODEL = "C-DEMO-MODEL"
DEMO_PROTOCOL = "C-DEMO"
DEMO_SPACE_CODE = "C-DEMO-SPACE-01"
DEMO_PART_CODE = "C-DEMO-PART-01"
DEMO_WAREHOUSE_CODE = "C-DEMO-WH-01"
DEMO_FAULT_CODE = "C_DEMO_OVERHEAT"
DEMO_MIN_STOCK = 20
DEMO_OPERATOR_ID = 1


def _one(conn, sql, args=()):
    with conn.cursor() as cursor:
        cursor.execute(sql, args)
        return cursor.fetchone()


def _find_station(conn):
    found = _one(
        conn,
        """
        SELECT s.station_id, s.name, tr.rule_id
        FROM station AS s
        JOIN tariff_rule AS tr ON tr.station_id = s.station_id
        WHERE s.status = 'OPEN'
          AND s.opens_minute = 0 AND s.closes_minute = 1440
          AND tr.valid_from <= CURRENT_DATE AND tr.valid_until > CURRENT_DATE
        ORDER BY s.station_id
        LIMIT 1
        """,
    )
    if not found:
        raise RuntimeError(
            "没有同时满足营业时段 00:00-24:00 且当前日期有有效费率的开放场站；"
            "请先由 B 模块发布当日有效费率，或换用包含完整费率的测试库。"
        )
    return found


def _ensure_fixture(conn):
    pile = _one(
        conn,
        "SELECT pile_id, station_id, serial_no, status, commissioned_on FROM charging_pile WHERE serial_no = %s FOR UPDATE",
        (DEMO_SERIAL,),
    )
    station = _one(conn, "SELECT station_id, name FROM station WHERE station_id = %s", (pile["station_id"],)) if pile else _find_station(conn)
    station_id = int(station["station_id"])

    if not _one(
        conn,
        """SELECT tr.rule_id FROM tariff_rule AS tr
           WHERE tr.station_id = %s AND tr.valid_from <= CURRENT_DATE AND tr.valid_until > CURRENT_DATE
           LIMIT 1""",
        (station_id,),
    ):
        raise RuntimeError(
            f"演示桩所在场站 #{station_id} 当前日期没有有效费率；请由 B 发布有效费率或使用隔离测试库。"
        )
    if _one(conn, "SELECT station_id FROM station WHERE station_id = %s AND status = 'OPEN' AND opens_minute = 0 AND closes_minute = 1440", (station_id,)) is None:
        raise RuntimeError(f"演示场站 #{station_id} 不是 00:00-24:00 开放状态，无法完成到站核验。")

    space = _one(
        conn,
        "SELECT parking_space_id FROM parking_space WHERE station_id = %s AND code = %s",
        (station_id, DEMO_SPACE_CODE),
    )
    if space:
        space_id = int(space["parking_space_id"])
    else:
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO parking_space (station_id, code) VALUES (%s, %s)",
                (station_id, DEMO_SPACE_CODE),
            )
            space_id = int(cursor.lastrowid)

    if pile is None:
        with conn.cursor() as cursor:
            cursor.execute(
                """INSERT INTO charging_pile (
                       station_id, serial_no, model, protocol, rated_kw,
                       accepted_at, acceptance_status, commissioned_on,
                       warranty_until, status
                   ) VALUES (
                       %s, %s, %s, %s, 120.00,
                       CURRENT_TIMESTAMP(6), 'PASSED', CURRENT_DATE,
                       DATE_ADD(CURRENT_DATE, INTERVAL 1 YEAR), 'OFFLINE'
                   )""",
                (station_id, DEMO_SERIAL, DEMO_MODEL, DEMO_PROTOCOL),
            )
            pile_id = int(cursor.lastrowid)
    else:
        pile_id = int(pile["pile_id"])
        if pile["commissioned_on"] is None:
            with conn.cursor() as cursor:
                cursor.execute(
                    """UPDATE charging_pile
                       SET accepted_at = COALESCE(accepted_at, CURRENT_TIMESTAMP(6)),
                           acceptance_status = 'PASSED', commissioned_on = CURRENT_DATE,
                           warranty_until = DATE_ADD(CURRENT_DATE, INTERVAL 1 YEAR)
                       WHERE pile_id = %s""",
                    (pile_id,),
                )

    gun = _one(
        conn,
        "SELECT gun_id, status, parking_space_id FROM charging_gun WHERE pile_id = %s AND gun_no = 1",
        (pile_id,),
    )
    if gun and int(gun["parking_space_id"]) != space_id:
        raise RuntimeError(
            f"演示桩 #{pile_id} 的 1 号枪已绑定其他车位；请先核对演示夹具，避免覆盖原有设备。"
        )
    if gun is None:
        with conn.cursor() as cursor:
            cursor.execute(
                """INSERT INTO charging_gun (
                       pile_id, station_id, parking_space_id, gun_no,
                       gun_type, interface_type, max_kw, status
                   ) VALUES (%s, %s, %s, 1, 'DC', 'C-DEMO', 60.00, 'DISABLED')""",
                (pile_id, station_id, space_id),
            )
            gun_id = int(cursor.lastrowid)
    else:
        gun_id = int(gun["gun_id"])

    part = _one(conn, "SELECT spare_part_id, part_status FROM spare_part WHERE part_code = %s FOR UPDATE", (DEMO_PART_CODE,))
    if part is None:
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO spare_part (part_code, part_name, model, spec, unit) VALUES (%s, %s, %s, %s, %s)",
                (DEMO_PART_CODE, "C演示备件-功率模块", "C-DEMO-MODULE", "演示专用", "件"),
            )
            part_id = int(cursor.lastrowid)
    else:
        if part["part_status"] != "ACTIVE":
            raise RuntimeError(f"演示备件 #{part['spare_part_id']} 已停用，不能继续用作演示。")
        part_id = int(part["spare_part_id"])

    warehouse = _one(conn, "SELECT warehouse_id, warehouse_status FROM warehouse WHERE warehouse_code = %s FOR UPDATE", (DEMO_WAREHOUSE_CODE,))
    if warehouse is None:
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO warehouse (warehouse_code, warehouse_name, location) VALUES (%s, %s, %s)",
                (DEMO_WAREHOUSE_CODE, "C演示仓库", "课程演示虚构仓库"),
            )
            warehouse_id = int(cursor.lastrowid)
    else:
        if warehouse["warehouse_status"] != "ACTIVE":
            raise RuntimeError(f"演示仓库 #{warehouse['warehouse_id']} 已停用，不能继续用作演示。")
        warehouse_id = int(warehouse["warehouse_id"])

    inventory = _one(
        conn,
        "SELECT inventory_id, quantity FROM inventory WHERE warehouse_id = %s AND spare_part_id = %s FOR UPDATE",
        (warehouse_id, part_id),
    )
    current_quantity = int(inventory["quantity"]) if inventory else 0
    if current_quantity < DEMO_MIN_STOCK:
        delta = DEMO_MIN_STOCK - current_quantity
        c_service.receive_stock(
            conn,
            warehouse_id=warehouse_id,
            spare_part_id=part_id,
            quantity=delta,
            operator_id=DEMO_OPERATOR_ID,
            transaction_no=f"C-DEMO-STOCK-{uuid4().hex[:12]}",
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


def _fixture(conn):
    row = _one(
        conn,
        """SELECT p.pile_id, p.station_id, p.serial_no, p.status AS pile_status,
                  p.last_heartbeat_at, g.gun_id, g.status AS gun_status,
                  g.parking_space_id, sp.spare_part_id, sp.part_code, sp.part_status,
                  w.warehouse_id, w.warehouse_code, w.warehouse_status,
                  COALESCE(i.quantity, 0) AS inventory_quantity, i.inventory_id
           FROM charging_pile AS p
           JOIN charging_gun AS g ON g.pile_id = p.pile_id AND g.gun_no = 1
           JOIN parking_space AS ps ON ps.parking_space_id = g.parking_space_id AND ps.code = %s
           LEFT JOIN spare_part AS sp ON sp.part_code = %s
           LEFT JOIN warehouse AS w ON w.warehouse_code = %s
           LEFT JOIN inventory AS i ON i.warehouse_id = w.warehouse_id AND i.spare_part_id = sp.spare_part_id
           WHERE p.serial_no = %s""",
        (DEMO_SPACE_CODE, DEMO_PART_CODE, DEMO_WAREHOUSE_CODE, DEMO_SERIAL),
    )
    if row is None:
        raise RuntimeError("尚未准备演示夹具，请先运行：python -m app.prepare_c_demo setup")
    return row


def _health_state(conn, pile_id: int, gun_id: int):
    return _one(
        conn,
        """SELECT p.pile_id, p.status AS pile_status, p.last_heartbeat_at,
                  g.gun_id, g.status AS gun_status,
                  (SELECT COUNT(*) FROM alarm AS a
                   WHERE a.pile_id = p.pile_id
                     AND (a.gun_id IS NULL OR a.gun_id = g.gun_id)
                     AND a.alarm_status IN ('OPEN', 'ACKNOWLEDGED')) AS active_alarm_count,
                  (SELECT COUNT(*) FROM maintenance_work_order AS wo
                   JOIN alarm AS a ON a.alarm_id = wo.alarm_id
                   WHERE a.pile_id = p.pile_id
                     AND (a.gun_id IS NULL OR a.gun_id = g.gun_id)
                     AND wo.work_order_status NOT IN ('CLOSED', 'CANCELLED')) AS open_work_order_count
           FROM charging_pile AS p JOIN charging_gun AS g ON g.pile_id = p.pile_id
           WHERE p.pile_id = %s AND g.gun_id = %s""",
        (pile_id, gun_id),
    )


def _sample(conn, *, pile_id: int, gun_id: int, fault_code: str | None, quality: str):
    now = _one(conn, "SELECT CURRENT_TIMESTAMP(6) AS now_time")["now_time"]
    return c_service.ingest_sample(
        conn,
        pile_id=pile_id,
        gun_id=gun_id,
        collect_time=now,
        voltage=Decimal("0.00") if fault_code else Decimal("400.00"),
        current=Decimal("0.00"),
        power=Decimal("0.00"),
        module_temp=Decimal("85.00") if fault_code else Decimal("35.00"),
        offline_duration_sec=0,
        fault_code=fault_code,
        quality_flag=quality,
        offline_threshold_sec=180,
    )


def setup():
    with database_connection() as conn:
        with transaction(conn):
            fixture = _ensure_fixture(conn)
            state = _health_state(conn, fixture["pile_id"], fixture["gun_id"])
            if state["active_alarm_count"] == 0 and state["open_work_order_count"] == 0 and state["gun_status"] != "READY":
                _sample(conn, pile_id=fixture["pile_id"], gun_id=fixture["gun_id"], fault_code=None, quality="NORMAL")
                state = _health_state(conn, fixture["pile_id"], fixture["gun_id"])
                if state["gun_status"] == "DISABLED":
                    facility_service.execute(conn, {"action": "gun.enable", "gun_id": fixture["gun_id"]}, DEMO_OPERATOR_ID)
                    state = _health_state(conn, fixture["pile_id"], fixture["gun_id"])
            elif state["active_alarm_count"] == 0 and state["open_work_order_count"] == 0:
                _sample(conn, pile_id=fixture["pile_id"], gun_id=fixture["gun_id"], fault_code=None, quality="NORMAL")
                state = _health_state(conn, fixture["pile_id"], fixture["gun_id"])
        result = {**fixture, "state": state, "ready": state["pile_status"] == "READY" and state["gun_status"] == "READY" and state["active_alarm_count"] == 0 and state["open_work_order_count"] == 0}
    return result


def status():
    with database_connection() as conn:
        fixture = dict(_fixture(conn))
        state = _health_state(conn, int(fixture["pile_id"]), int(fixture["gun_id"]))
        latest = _one(
            conn,
            """SELECT alarm_id, alarm_code, alarm_level, alarm_status, occur_time, recover_time
               FROM alarm
               WHERE pile_id = %s AND (gun_id IS NULL OR gun_id = %s)
               ORDER BY alarm_id DESC LIMIT 1""",
            (fixture["pile_id"], fixture["gun_id"]),
        )
        work_orders = _one(
            conn,
            """SELECT COUNT(*) AS n FROM maintenance_work_order AS wo
               JOIN alarm AS a ON a.alarm_id = wo.alarm_id
               WHERE a.pile_id = %s AND (a.gun_id IS NULL OR a.gun_id = %s)
                 AND wo.work_order_status NOT IN ('CLOSED', 'CANCELLED')""",
            (fixture["pile_id"], fixture["gun_id"]),
        )["n"]
        return {"fixture": fixture, "state": state, "latest_alarm": latest, "open_work_order_count": work_orders}


def fault():
    with database_connection() as conn:
        with transaction(conn):
            fixture = _fixture(conn)
            state = _health_state(conn, int(fixture["pile_id"]), int(fixture["gun_id"]))
            if state["open_work_order_count"] > 0:
                raise RuntimeError("演示工单仍未关闭；请先在运维页面完成或取消旧工单，再制造新的故障样本。")
            result = _sample(conn, pile_id=int(fixture["pile_id"]), gun_id=int(fixture["gun_id"]), fault_code=DEMO_FAULT_CODE, quality="ABNORMAL")
            state = _health_state(conn, int(fixture["pile_id"]), int(fixture["gun_id"]))
        return {**result, "state": state, "fault_code": DEMO_FAULT_CODE}


def health():
    with database_connection() as conn:
        with transaction(conn):
            fixture = _fixture(conn)
            result = _sample(conn, pile_id=int(fixture["pile_id"]), gun_id=int(fixture["gun_id"]), fault_code=None, quality="NORMAL")
            state = _health_state(conn, int(fixture["pile_id"]), int(fixture["gun_id"]))
        return {**result, "state": state}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", default="setup", choices=("setup", "status", "fault", "health"))
    args = parser.parse_args()
    action = {"setup": setup, "status": status, "fault": fault, "health": health}[args.action]
    print(json.dumps(action(), ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

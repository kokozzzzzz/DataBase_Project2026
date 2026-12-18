"""真实库HTTP验收：C工单流转、领退料、角色越权、幂等、回滚及健康恢复门槛。

仅业务写连接使用历史测试时钟；不改全局/认证时钟。测试夹具、闭环工单和审计保留。
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
import argparse
import hashlib
import json
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.database.connection import database_connection, transaction
from app.services import c_service
from app.services import charging_service as b
from app.services.reservation_service import check_in_reservation, release_parking_space
from app.web.auth import password_hash
from app.web.main import app
from app.web.operations import write_connection


def run(output: str):
    token = uuid4().hex[:12]
    password = secrets.token_urlsafe(24)
    checks = []
    objects = {}
    clients = []
    names = [
        ("c_maint_" + token, "MAINTENANCE"),
        ("c_wh_" + token, "WAREHOUSE"),
        ("c_viewer_" + token, "VIEWER"),
    ]

    def sql(query, args=()):
        with database_connection() as conn:
            with transaction(conn):
                with conn.cursor() as cursor:
                    cursor.execute(query, args)
                    return list(cursor.fetchall())

    def row(query, args=()):
        return sql(query, args)[0]

    def check(name, ok):
        assert ok, name
        checks.append({"check": name, "result": "PASS"})
        print("PASS", name)

    real_now = row("SELECT CURRENT_TIMESTAMP AS t")["t"]
    begin = datetime.combine(real_now.date() - timedelta(days=1), time(8, 0))
    clock = {"now": begin}

    def controlled_connection():
        with database_connection() as conn:
            with transaction(conn):
                with conn.cursor() as cursor:
                    cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (clock["now"],))
                yield conn

    app.dependency_overrides[write_connection] = controlled_connection

    def controlled_sql(conn):
        with conn.cursor() as cursor:
            cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (clock["now"],))

    # 隔离夹具：设备、用户/车辆、费率、到站核验资格均属于本次测试 token。
    with database_connection() as conn:
        with transaction(conn):
            with conn.cursor() as cursor:
                controlled_sql(conn)
                cursor.execute("INSERT INTO `operator`(name) VALUES(%s)", ("COPS-" + token,))
                operator_id = cursor.lastrowid
                cursor.execute(
                    """INSERT INTO station(operator_id,name,address,longitude,latitude,opens_minute,closes_minute)
                       VALUES(%s,%s,'C接口验收虚构场站',116.4,39.9,0,1440)""",
                    (operator_id, "C接口验收场站-" + token),
                )
                station_id = cursor.lastrowid
                cursor.execute("INSERT INTO parking_space(station_id,code) VALUES(%s,%s)", (station_id, "COPS-SP-" + token))
                space_id = cursor.lastrowid
                cursor.execute(
                    """INSERT INTO charging_pile(
                           station_id,serial_no,model,protocol,rated_kw,accepted_at,acceptance_status,
                           commissioned_on,warranty_until,last_heartbeat_at,status
                       ) VALUES(%s,%s,'COPS-MODEL','TEST',120,%s,'PASSED',%s,%s,%s,'READY')""",
                    (station_id, "COPS-PILE-" + token, begin, begin.date(), begin.date() + timedelta(days=365), begin),
                )
                pile_id = cursor.lastrowid
                cursor.execute(
                    """INSERT INTO charging_gun(
                           pile_id,station_id,parking_space_id,gun_no,gun_type,interface_type,max_kw,status
                       ) VALUES(%s,%s,%s,1,'DC','TEST',60,'READY')""",
                    (pile_id, station_id, space_id),
                )
                gun_id = cursor.lastrowid
                cursor.execute("INSERT INTO tariff_rule(station_id,valid_from,valid_until) VALUES(%s,%s,%s)", (station_id, begin.date(), begin.date() + timedelta(days=30)))
                rule_id = cursor.lastrowid
                cursor.execute("INSERT INTO tariff_band(rule_id,starts_minute,ends_minute,label,energy_price,service_price) VALUES(%s,0,1440,'FLAT',1.0000,0.2000)", (rule_id,))
                cursor.execute(
                    """INSERT INTO `user`(phone_ciphertext,phone_hash,real_name,real_name_status,balance,user_status)
                       VALUES(%s,%s,'C验收用户','VERIFIED',100,'ACTIVE')""",
                    (b"cop-phone-" + token.encode(), hashlib.sha256(("cop-phone-" + token).encode()).hexdigest()),
                )
                user_id = cursor.lastrowid
                cursor.execute(
                    """INSERT INTO vehicle(user_id,plate_ciphertext,plate_hash,model,battery_capacity_kwh,max_charging_power_kw,fast_charge_supported,vehicle_status)
                       VALUES(%s,%s,%s,'C验收车辆',60,60,1,'ACTIVE')""",
                    (user_id, b"cop-plate-" + token.encode(), hashlib.sha256(("cop-plate-" + token).encode()).hexdigest()),
                )
                vehicle_id = cursor.lastrowid
                cursor.execute(
                    """INSERT INTO charging_reservation(user_id,vehicle_id,gun_id,station_id,starts_at,ends_at,status)
                       VALUES(%s,%s,%s,%s,%s,%s,'BOOKED')""",
                    (user_id, vehicle_id, gun_id, station_id, begin, begin + timedelta(hours=1)),
                )
                reservation_id = cursor.lastrowid
            checked = check_in_reservation(conn, reservation_id=reservation_id, at_time=begin)
            occupancy_id = checked["occupancy_id"]
    objects.update(
        station_id=int(station_id), pile_id=int(pile_id), gun_id=int(gun_id), user_id=int(user_id),
        vehicle_id=int(vehicle_id), reservation_id=int(reservation_id), occupancy_id=int(occupancy_id),
    )

    def post(client, body, status=200, key=None):
        response = client.post("/api/c/commands", json=body, headers={"idempotency-key": key or str(uuid4())})
        assert response.status_code == status, (body, response.status_code, response.text)
        return response.json()

    def attempt_open(at_time):
        with database_connection() as conn:
            conn.begin()
            try:
                with conn.cursor() as cursor:
                    cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (at_time,))
                order_id = b.open_order(
                    conn, user_id=user_id, vehicle_id=vehicle_id, gun_id=gun_id,
                    channel="RESERVATION", admission_id=reservation_id, at_time=at_time,
                )
                return order_id, None
            except ValueError as exc:
                return None, str(exc)
            finally:
                conn.rollback()

    encoded = password_hash(password)
    for name, role in names:
        sql("INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)", (name, encoded, role))
    try:
        for name, _ in names:
            client = TestClient(app)
            clients.append(client)
            response = client.post("/api/auth/login", json={"username": name, "password": password}, headers={"x-console-request": "1"})
            assert response.status_code == 200, response.text
            client.headers.update({"x-console-request": "1", "x-csrf-token": response.json()["csrf_token"]})
        maintain, warehouse, viewer = clients

        # 仓库主数据、入库、盘点和冲正
        part_body = {"action": "part.create", "part_code": "COPS-PART-" + token, "part_name": "C接口验收备件", "unit": "件"}
        part_key = str(uuid4())
        part = post(warehouse, part_body, key=part_key)
        objects["spare_part_id"] = part["object_id"]
        check("仓库角色可登记备件且同键重放不重复", post(warehouse, part_body, key=part_key)["replayed"]
              and len(sql("SELECT spare_part_id FROM spare_part WHERE part_code=%s", (part_body["part_code"],))) == 1)
        post(maintain, part_body, 403)
        post(viewer, part_body, 403)

        warehouse_body = {"action": "warehouse.create", "warehouse_code": "COPS-WH-" + token, "warehouse_name": "C接口验收仓", "location": "虚构仓库"}
        warehouse_id = post(warehouse, warehouse_body)["object_id"]
        objects["warehouse_id"] = warehouse_id
        receipt_key = str(uuid4())
        receipt = post(warehouse, {
            "action": "inventory.receive", "warehouse_id": warehouse_id, "spare_part_id": part["object_id"], "quantity": 5,
        }, key=receipt_key)
        objects["receipt_transaction_id"] = receipt["object_id"]
        check("入库同时更新库存余额和流水且重放不重复", post(warehouse, {
            "action": "inventory.receive", "warehouse_id": warehouse_id, "spare_part_id": part["object_id"], "quantity": 5,
        }, key=receipt_key)["replayed"] and row(
            "SELECT quantity FROM inventory WHERE warehouse_id=%s AND spare_part_id=%s",
            (warehouse_id, part["object_id"]),
        )["quantity"] == 5 and len(sql(
            "SELECT transaction_id FROM inventory_transaction WHERE warehouse_id=%s AND spare_part_id=%s",
            (warehouse_id, part["object_id"]),
        )) == 1)
        duplicate_tx = "COPS-DUP-" + token
        post(warehouse, {
            "action": "inventory.receive", "warehouse_id": warehouse_id, "spare_part_id": part["object_id"], "quantity": 1,
            "transaction_no": duplicate_tx,
        })
        post(warehouse, {
            "action": "inventory.receive", "warehouse_id": warehouse_id, "spare_part_id": part["object_id"], "quantity": 1,
            "transaction_no": duplicate_tx,
        }, 409)
        check("流水编号重复被拒绝且库存不变", row(
            "SELECT quantity FROM inventory WHERE warehouse_id=%s AND spare_part_id=%s",
            (warehouse_id, part["object_id"]),
        )["quantity"] == 6)
        adjusted = post(warehouse, {
            "action": "inventory.adjust", "warehouse_id": warehouse_id, "spare_part_id": part["object_id"], "delta": -2, "reason": "盘点差异",
        })
        objects["adjust_transaction_id"] = adjusted["object_id"]
        reversed_tx = post(warehouse, {
            "action": "inventory.reverse", "transaction_id": adjusted["object_id"], "reason": "冲正盘点差异",
        })
        objects["reversal_transaction_id"] = reversed_tx["object_id"]
        check("盘点调整与冲正追加流水并恢复库存", row(
            "SELECT quantity FROM inventory WHERE warehouse_id=%s AND spare_part_id=%s",
            (warehouse_id, part["object_id"]),
        )["quantity"] == 6 and len(sql(
            "SELECT transaction_id FROM inventory_transaction WHERE warehouse_id=%s AND spare_part_id=%s",
            (warehouse_id, part["object_id"]),
        )) == 4)

        # 故障遥测，触发告警和枪 FAULT
        fault_code = "C_OPS_" + token
        with database_connection() as conn:
            with transaction(conn):
                with conn.cursor() as cursor:
                    cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (begin,))
                fault = c_service.ingest_sample(
                    conn, pile_id=pile_id, gun_id=gun_id, collect_time=begin,
                    voltage=Decimal("0.00"), current=Decimal("0.00"), power=Decimal("0.00"),
                    module_temp=Decimal("85.00"),
                    offline_duration_sec=0, fault_code=fault_code, quality_flag="ABNORMAL", offline_threshold_sec=180,
                )
        alarm_id = fault["alarm_id"]
        assert alarm_id is not None
        objects["alarm_id"] = int(alarm_id)
        blocked_order, blocked_error = attempt_open(begin)
        check("故障后 B 开单被拒绝且错误指向设备不可用", blocked_order is None and blocked_error and "不可用" in blocked_error)

        # 角色越权、派单、工单流转
        post(viewer, {"action": "work-order.dispatch", "alarm_id": alarm_id}, 403)
        post(warehouse, {"action": "work-order.dispatch", "alarm_id": alarm_id}, 403)
        dispatch_body = {"action": "work-order.dispatch", "alarm_id": alarm_id, "work_order_type": "REPAIR", "work_order_no": "COPS-WO-" + token}
        dispatch_key = str(uuid4())
        dispatched = post(maintain, dispatch_body, key=dispatch_key)
        work_order_id = dispatched["object_id"]
        objects["work_order_id"] = work_order_id
        replay = post(maintain, dispatch_body, key=dispatch_key)
        check("维修角色派单成功、同键重放返回原工单且告警转为已受理", replay["object_id"] == work_order_id and replay["replayed"]
              and row("SELECT alarm_status FROM alarm WHERE alarm_id=%s", (alarm_id,))["alarm_status"] == "ACKNOWLEDGED")
        post(maintain, dict(dispatch_body, work_order_type="INSPECTION"), key=dispatch_key, status=409)
        post(maintain, {"action": "work-order.advance", "work_order_id": work_order_id, "step": "ARRIVE"}, 409)
        post(maintain, {"action": "work-order.advance", "work_order_id": work_order_id, "step": "ACCEPT"})
        post(maintain, {"action": "work-order.advance", "work_order_id": work_order_id, "step": "ARRIVE"})
        post(maintain, {"action": "work-order.plan-part", "work_order_id": work_order_id, "spare_part_id": part["object_id"], "warehouse_id": warehouse_id, "planned_qty": 2})
        post(warehouse, {"action": "work-order.install-part", "work_order_id": work_order_id, "spare_part_id": part["object_id"], "warehouse_id": warehouse_id, "quantity": 1}, 403)
        shortage = post(warehouse, {
            "action": "inventory.adjust", "warehouse_id": warehouse_id, "spare_part_id": part["object_id"],
            "delta": -5, "reason": "隔离测试仅剩一件",
        })
        denied = post(warehouse, {"action": "inventory.issue", "work_order_id": work_order_id,
                                "spare_part_id": part["object_id"], "warehouse_id": warehouse_id, "quantity": 2}, 409)
        check("仅余一件时拒绝领两件，库存、流水和工单领用量不变",
              denied["detail"]["code"] == "INSUFFICIENT_STOCK" and
              row("SELECT quantity FROM inventory WHERE warehouse_id=%s AND spare_part_id=%s",
                  (warehouse_id, part["object_id"]))["quantity"] == 1 and
              row("SELECT COUNT(*) AS n FROM inventory_transaction WHERE warehouse_id=%s AND spare_part_id=%s",
                  (warehouse_id, part["object_id"]))["n"] == 5 and
              row("SELECT issued_qty FROM work_order_part WHERE work_order_id=%s", (work_order_id,))["issued_qty"] == 0)
        post(warehouse, {"action":"inventory.reverse", "transaction_id":shortage["object_id"], "reason":"恢复验收库存"})
        issued = post(warehouse, {"action": "inventory.issue", "work_order_id": work_order_id, "spare_part_id": part["object_id"], "warehouse_id": warehouse_id, "quantity": 2})
        objects["issue_transaction_id"] = issued["object_id"]
        post(maintain, {"action": "work-order.install-part", "work_order_id": work_order_id, "spare_part_id": part["object_id"], "warehouse_id": warehouse_id, "quantity": 1})
        returned_tx = post(warehouse, {"action": "inventory.return", "work_order_id": work_order_id, "spare_part_id": part["object_id"], "warehouse_id": warehouse_id, "quantity": 1})
        objects["return_transaction_id"] = returned_tx["object_id"]
        check("领用2→安装1→退库1数量闭合且库存扣减正确", row(
            "SELECT quantity FROM inventory WHERE warehouse_id=%s AND spare_part_id=%s",
            (warehouse_id, part["object_id"]),
        )["quantity"] == 5 and row(
            "SELECT part_usage_status, issued_qty, installed_qty, returned_qty FROM work_order_part WHERE work_order_id=%s",
            (work_order_id,),
        ) == {"part_usage_status": "COMPLETED", "issued_qty": 2, "installed_qty": 1, "returned_qty": 1})
        post(maintain, {"action": "work-order.verify", "work_order_id": work_order_id, "passed": True}, 409)
        post(maintain, {"action": "work-order.advance", "work_order_id": work_order_id, "step": "REPAIR", "repair_result": "更换功率模块，数量闭合"})
        post(maintain, {"action": "work-order.verify", "work_order_id": work_order_id, "passed": True, "remark": "现场复核通过"})
        verify_time = row("SELECT verify_time FROM maintenance_work_order WHERE work_order_id=%s", (work_order_id,))["verify_time"]
        check("复核通过后工单关闭、告警不立即解除、枪保持 FAULT", row(
            "SELECT work_order_status FROM maintenance_work_order WHERE work_order_id=%s", (work_order_id,)
        )["work_order_status"] == "CLOSED" and row(
            "SELECT alarm_status FROM alarm WHERE alarm_id=%s", (alarm_id,)
        )["alarm_status"] == "ACKNOWLEDGED" and row(
            "SELECT status FROM charging_gun WHERE gun_id=%s", (gun_id,)
        )["status"] == "FAULT")

        # 取消未接单工单
        second = post(maintain, {"action": "work-order.dispatch", "alarm_id": alarm_id, "work_order_type": "INSPECTION"})
        post(maintain, {"action": "work-order.cancel", "work_order_id": second["object_id"], "reason": "改为已完成工单复核"})
        check("未接单工单可取消并保留历史", row(
            "SELECT work_order_status FROM maintenance_work_order WHERE work_order_id=%s", (second["object_id"],)
        )["work_order_status"] == "CANCELLED")

        # 查询接口与详情
        options = maintain.get("/api/c/options")
        assert options.status_code == 200, options.text
        options_body = options.json()
        check("C选项接口返回告警、工单、备件、仓库、库存和流水", all(
            key in options_body for key in ("alarms", "work_orders", "work_order_parts", "parts", "warehouses", "inventory", "transactions")
        ) and any(str(item["work_order_id"]) == str(work_order_id) for item in options_body["work_orders"]))
        detail = maintain.get("/api/c/work-orders/" + str(work_order_id))
        assert detail.status_code == 200, detail.text
        detail_body = detail.json()
        check("工单详情返回步骤时间、备件对账和关联流水", detail_body["work_order"]["work_order_status"] == "CLOSED"
              and len(detail_body["parts"]) == 1 and detail_body["parts"][0]["unresolved_quantity"] == 0
              and len(detail_body["transactions"]) == 2)
        inventory_row = row(
            "SELECT inventory_id FROM inventory WHERE warehouse_id=%s AND spare_part_id=%s",
            (warehouse_id, part["object_id"]),
        )
        inventory_id = inventory_row["inventory_id"]
        objects["inventory_id"] = int(inventory_id)
        inventory_detail = warehouse.get("/api/c/inventory/" + str(inventory_id))
        assert inventory_detail.status_code == 200, inventory_detail.text
        check("库存详情返回余额与完整流水", inventory_detail.json()["inventory"]["quantity"] == 5
              and len(inventory_detail.json()["transactions"]) == 8)
        anonymous = TestClient(app)
        try:
            unauthenticated = anonymous.post(
                "/api/c/commands",
                json={"action": "work-order.advance", "work_order_id": work_order_id, "step": "ACCEPT"},
                headers={"x-console-request": "1", "x-csrf-token": "x", "idempotency-key": str(uuid4())},
            )
        finally:
            anonymous.close()
        check("只读角色可查询但不能写入，未登录请求返回 401", viewer.get("/api/c/options").status_code == 200
              and unauthenticated.status_code == 401)

        # 健康门槛
        failed_order, failed_error = attempt_open(begin)
        check("维修复核通过但健康窗口不足时仍拒绝开单", failed_order is None and failed_error and "不可用" in failed_error)
        for minute in (1, 5):
            with database_connection() as conn:
                with transaction(conn):
                    with conn.cursor() as cursor:
                        cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (verify_time + timedelta(minutes=minute),))
                    c_service.ingest_sample(
                        conn, pile_id=pile_id, gun_id=gun_id, collect_time=verify_time + timedelta(minutes=minute),
                        voltage=Decimal("400.00"), current=Decimal("0.00"), power=Decimal("0.00"),
                        module_temp=Decimal("35.00"),
                        offline_duration_sec=0, fault_code=None, quality_flag="NORMAL", offline_threshold_sec=180,
                    )
        failed_order, failed_error = attempt_open(verify_time + timedelta(minutes=5))
        check("2条健康样本且跨度不足10分钟仍不恢复且拒绝开单", failed_order is None and failed_error and "不可用" in failed_error
              and row("SELECT alarm_status FROM alarm WHERE alarm_id=%s", (alarm_id,))["alarm_status"] == "ACKNOWLEDGED")
        for minute in (6, 7, 12):
            moment = verify_time + timedelta(minutes=minute)
            with database_connection() as conn, transaction(conn):
                with conn.cursor() as cursor:
                    cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (moment,))
                c_service.ingest_sample(
                    conn, pile_id=pile_id, gun_id=gun_id, collect_time=moment,
                    voltage=Decimal("400.00"), current=Decimal("0.00"), power=Decimal("0.00"),
                    module_temp=Decimal("35.00"), offline_duration_sec=0, fault_code=None,
                    quality_flag="ABNORMAL" if minute == 6 else "NORMAL", offline_threshold_sec=180,
                )
        check("中途异常后重新计时，后续仅两条健康样本仍不可开单",
              attempt_open(verify_time + timedelta(minutes=12))[0] is None and
              row("SELECT status FROM charging_gun WHERE gun_id=%s", (gun_id,))["status"] == "FAULT")
        with database_connection() as conn:
            with transaction(conn):
                with conn.cursor() as cursor:
                    cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (verify_time + timedelta(minutes=17),))
                c_service.ingest_sample(
                    conn, pile_id=pile_id, gun_id=gun_id, collect_time=verify_time + timedelta(minutes=17),
                    voltage=Decimal("400.00"), current=Decimal("0.00"), power=Decimal("0.00"),
                    module_temp=Decimal("35.00"),
                    offline_duration_sec=0, fault_code=None, quality_flag="NORMAL", offline_threshold_sec=180,
                )
        opened, open_error = attempt_open(verify_time + timedelta(minutes=17))
        check("3条健康样本且跨度≥10分钟后告警恢复、枪READY且允许开单", open_error is None and opened is not None
              and row("SELECT alarm_status FROM alarm WHERE alarm_id=%s", (alarm_id,))["alarm_status"] == "RESOLVED"
              and row("SELECT status FROM charging_gun WHERE gun_id=%s", (gun_id,))["status"] == "READY")
        with database_connection() as conn:
            with transaction(conn):
                with conn.cursor() as cursor:
                    cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (verify_time + timedelta(minutes=17),))
                release_parking_space(conn, occupancy_id=occupancy_id, reason="CHECKIN_CANCELLED", at_time=verify_time + timedelta(minutes=17))
        objects["first_open_attempt_order_id"] = str(opened)
    finally:
        app.dependency_overrides.pop(write_connection, None)
        for client in clients:
            client.close()
        for name, _ in names:
            sql("DELETE FROM console_session WHERE account_id IN (SELECT account_id FROM console_account WHERE username=%s)", (name,))
            sql("UPDATE console_account SET enabled=FALSE,auth_version=auth_version+1 WHERE username=%s", (name,))
    report = {
        "checks": checks,
        "objects": objects,
        "test_prefix": token,
        "business_test_clock": str(begin),
        "note": "测试写入连接使用历史时钟；虚构设备、用户/车辆、库存流水、闭环工单、告警和审计保留；临时运营账号禁用、会话删除。恢复后开单在事务中验证后回滚，未保留活动订单。",
    }
    Path(output).write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    run(parser.parse_args().output)

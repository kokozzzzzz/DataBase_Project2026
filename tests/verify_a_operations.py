"""真实库 HTTP 验收：A 预约排队、核验占位、释放/过期、公告通知、恢复去重、权限审计及与 B 开单连接。

仅业务写连接使用历史测试时钟；不改全局/认证时钟。测试夹具、公告与审计保留。
运行：python tests/verify_a_operations.py <输出JSON路径>
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.database.connection import database_connection, transaction
from app.web.auth import password_hash
from app.web.main import app
from app.web.operations import write_connection


def run(output: str):
    token = uuid4().hex[:12]
    password = secrets.token_urlsafe(24)
    checks: list[dict] = []
    objects: dict = {}
    clients: list[TestClient] = []
    names = [
        ("a_station_" + token, "STATION"),
        ("a_notice_" + token, "NOTICE"),
        ("a_viewer_" + token, "VIEWER"),
    ]

    def sql(query, args=()):
        with database_connection() as conn:
            with transaction(conn):
                with conn.cursor() as cursor:
                    cursor.execute(query, args)
                    return list(cursor.fetchall())

    def row(query, args=()):
        rows = sql(query, args)
        return rows[0] if rows else None

    def check(name: str, ok: bool):
        assert ok, name
        checks.append({"check": name, "result": "PASS"})
        print("PASS", name)

    def ts(value: datetime) -> str:
        return value.strftime("%Y-%m-%dT%H:%M:%S")

    real_now = row("SELECT CURRENT_TIMESTAMP AS t")["t"]
    begin = datetime.combine(real_now.date(), time(8, 0))
    clock = {"now": begin}
    app.dependency_overrides[write_connection] = None  # populated below

    def controlled_connection():
        with database_connection() as conn:
            with transaction(conn):
                with conn.cursor() as cursor:
                    cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (clock["now"],))
                yield conn

    app.dependency_overrides[write_connection] = controlled_connection

    # 隔离夹具：运营商、场站、3 个车位/枪、费率、4 组用户/车辆。
    with database_connection() as conn:
        with transaction(conn):
            with conn.cursor() as cursor:
                cursor.execute("INSERT INTO `operator`(name) VALUES(%s)", ("AOPS-" + token,))
                operator_id = cursor.lastrowid
                cursor.execute("""
                    INSERT INTO station(operator_id,name,address,longitude,latitude,opens_minute,closes_minute)
                    VALUES(%s,%s,'A接口验收虚构场站',116.4,39.9,0,1440)
                """, (operator_id, "A接口验收场站-" + token))
                station_id = cursor.lastrowid
                space_ids = []
                for i in range(1, 4):
                    cursor.execute("INSERT INTO parking_space(station_id,code) VALUES(%s,%s)", (station_id, f"AOPS-SP-{i}-{token}"))
                    space_ids.append(cursor.lastrowid)
                cursor.execute("""
                    INSERT INTO charging_pile(station_id,serial_no,model,protocol,rated_kw,accepted_at,
                        acceptance_status,commissioned_on,warranty_until,last_heartbeat_at,status)
                    VALUES(%s,%s,'AOPS-MODEL','TEST',120,%s,'PASSED',%s,%s,%s,'READY')
                """, (station_id, "AOPS-PILE-" + token, begin, begin.date(), begin.date() + timedelta(days=365), begin))
                pile_id = cursor.lastrowid
                gun_ids = []
                for i in range(1, 4):
                    cursor.execute("""
                        INSERT INTO charging_gun(pile_id,station_id,parking_space_id,gun_no,gun_type,
                            interface_type,max_kw,status)
                        VALUES(%s,%s,%s,%s,'DC','TEST',60,'READY')
                    """, (pile_id, station_id, space_ids[i - 1], i))
                    gun_ids.append(cursor.lastrowid)
                cursor.execute("INSERT INTO tariff_rule(station_id,valid_from,valid_until) VALUES(%s,%s,%s)",
                               (station_id, begin.date(), begin.date() + timedelta(days=30)))
                rule_id = cursor.lastrowid
                cursor.execute("""
                    INSERT INTO tariff_band(rule_id,starts_minute,ends_minute,label,energy_price,service_price)
                    VALUES(%s,0,1440,'FLAT',1.0000,0.2000)
                """, (rule_id,))
                users, vehicles = [], []
                for i in range(1, 5):
                    cursor.execute("""
                        INSERT INTO `user`(phone_ciphertext,phone_hash,real_name,real_name_status,balance,user_status)
                        VALUES(%s,%s,%s,'VERIFIED',100,'ACTIVE')
                    """, (b"aops-phone-" + f"{i}-{token}".encode(),
                          hashlib.sha256(f"aops-phone-{i}-{token}".encode()).hexdigest(),
                          f"A验收用户{i}"))
                    uid = cursor.lastrowid
                    cursor.execute("""
                        INSERT INTO vehicle(user_id,plate_ciphertext,plate_hash,model,battery_capacity_kwh,
                            max_charging_power_kw,fast_charge_supported,vehicle_status)
                        VALUES(%s,%s,%s,%s,60,60,1,'ACTIVE')
                    """, (uid, b"aops-plate-" + f"{i}-{token}".encode(),
                          hashlib.sha256(f"aops-plate-{i}-{token}".encode()).hexdigest(),
                          f"A验收车辆{i}"))
                    vid = cursor.lastrowid
                    users.append(uid)
                    vehicles.append(vid)
    objects.update(station_id=int(station_id), pile_id=int(pile_id), gun_ids=[int(g) for g in gun_ids],
                   user_ids=[int(u) for u in users], vehicle_ids=[int(v) for v in vehicles])

    def post(client, body, status=200, key=None, path="/api/a/commands"):
        response = client.post(path, json=body, headers={"idempotency-key": key or str(uuid4())})
        assert response.status_code == status, (body, response.status_code, response.text)
        return response.json()

    encoded = password_hash(password)
    for name, role in names:
        sql("INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)", (name, encoded, role))
    try:
        for name, _ in names:
            client = TestClient(app)
            clients.append(client)
            response = client.post("/api/auth/login", json={"username": name, "password": password},
                                   headers={"x-console-request": "1"})
            assert response.status_code == 200, response.text
            client.headers.update({"x-console-request": "1", "x-csrf-token": response.json()["csrf_token"]})
        station, notice, viewer = clients

        # ------------------------------------------------------------------
        # 1) 预约创建/改约/换枪/取消
        # ------------------------------------------------------------------
        clock["now"] = begin + timedelta(minutes=5)
        start1, end1 = begin + timedelta(minutes=10), begin + timedelta(minutes=70)
        create_body = dict(action="reservation.create", user_id=users[0], vehicle_id=vehicles[0], gun_id=gun_ids[0],
                           starts_at=ts(start1), ends_at=ts(end1), source="STAFF", late_grace_minutes=15)
        create_key = str(uuid4())
        created = post(station, create_body, key=create_key)
        reservation1 = int(created["object_id"])
        objects["reservation_id"] = reservation1
        check("预约角色创建预约成功且同键重放不重复",
              post(station, create_body, key=create_key)["replayed"]
              and row("SELECT status FROM charging_reservation WHERE reservation_id=%s", (reservation1,))["status"] == "BOOKED"
              and len(sql("SELECT reservation_id FROM charging_reservation WHERE gun_id=%s AND starts_at=%s AND ends_at=%s",
                          (gun_ids[0], start1, end1))) == 1)
        post(viewer, create_body, 403)
        post(notice, create_body, 403)

        # 同一枪同时段重叠预约应拒绝
        post(station, dict(create_body, user_id=users[1], vehicle_id=vehicles[1]), 409)

        # 改约 / 换枪 / 取消
        clock["now"] = begin + timedelta(minutes=5)
        r2_start, r2_end = begin + timedelta(minutes=120), begin + timedelta(minutes=180)
        reservation2 = int(post(station, dict(create_body, gun_id=gun_ids[1], starts_at=ts(r2_start), ends_at=ts(r2_end)))["object_id"])
        new_start, new_end = begin + timedelta(minutes=180), begin + timedelta(minutes=240)
        rescheduled = post(station, dict(action="reservation.reschedule", reservation_id=reservation2,
                                         starts_at=ts(new_start), ends_at=ts(new_end)))
        reservation3 = int(rescheduled["new_reservation_id"])
        check("预约改约取消旧预约并生成新预约", int(rescheduled["old_reservation_id"]) == reservation2
              and row("SELECT status FROM charging_reservation WHERE reservation_id=%s", (reservation2,))["status"] == "CANCELLED"
              and row("SELECT status, rescheduled_from_id FROM charging_reservation WHERE reservation_id=%s", (reservation3,))
              == {"status": "BOOKED", "rescheduled_from_id": reservation2})
        changed = post(station, dict(action="reservation.change-gun", reservation_id=reservation3, new_gun_id=gun_ids[2],
                                     starts_at=ts(new_start), ends_at=ts(new_end)))
        reservation4 = int(changed["new_reservation_id"])
        check("预约换枪保留改约链并切换充电枪", row("SELECT status, gun_id, rescheduled_from_id FROM charging_reservation WHERE reservation_id=%s", (reservation4,))
              == {"status": "BOOKED", "gun_id": gun_ids[2], "rescheduled_from_id": reservation3}
              and row("SELECT status FROM charging_reservation WHERE reservation_id=%s", (reservation3,))["status"] == "CANCELLED")
        post(station, dict(action="reservation.cancel", reservation_id=reservation4, reason=""), 422)
        cancelled = post(station, dict(action="reservation.cancel", reservation_id=reservation4, reason="用户临时取消"))
        check("取消预约保留原因与取消时间",
              row("SELECT status, cancel_reason, cancelled_at IS NOT NULL AS has_time FROM charging_reservation WHERE reservation_id=%s", (reservation4,))
              == {"status": "CANCELLED", "cancel_reason": "用户临时取消", "has_time": 1})

        # ------------------------------------------------------------------
        # 2) 到站核验、占位、与 B 开单连接、充电中禁止违规释放
        # ------------------------------------------------------------------
        clock["now"] = begin + timedelta(minutes=15)
        checkin_body = dict(action="reservation.check-in", reservation_id=reservation1, method="STAFF")
        checkin_key = str(uuid4())
        checked = post(station, checkin_body, key=checkin_key)
        occupancy1 = int(checked["occupancy_id"])
        objects["checkin_id"] = int(checked["checkin_id"])
        objects["occupancy_id"] = occupancy1
        check("到站核验成功自动生成车位占用且重放幂等",
              post(station, checkin_body, key=checkin_key)["replayed"]
              and row("SELECT status FROM charging_reservation WHERE reservation_id=%s", (reservation1,))["status"] == "CHECKED_IN"
              and row("SELECT released_at FROM parking_occupancy WHERE occupancy_id=%s", (occupancy1,))["released_at"] is None)
        post(station, dict(action="reservation.check-in", reservation_id=reservation1, method="STAFF"), 409)

        order_body = dict(action="order.open", channel="RESERVATION", admission_id=str(reservation1),
                          user_id=str(users[0]), vehicle_id=str(vehicles[0]), gun_id=str(gun_ids[0]), initial_kwh="0.000")
        order_key = str(uuid4())
        opened = post(station, order_body, key=order_key, path="/api/transactions/commands")
        order_id = int(opened["object_id"])
        objects["order_id"] = order_id
        check("A预约核验资格可被B开单消费且同键重放返回原订单",
              post(station, order_body, key=order_key, path="/api/transactions/commands")["replayed"]
              and row("SELECT status, consumed_order_id FROM charging_reservation WHERE reservation_id=%s", (reservation1,))
              == {"status": "CONSUMED", "consumed_order_id": order_id})
        post(station, dict(action="occupancy.release", occupancy_id=occupancy1, reason="VEHICLE_LEFT"), 409)
        check("充电进行中按正常驶离释放车位被拒绝且占用仍有效",
              row("SELECT released_at FROM parking_occupancy WHERE occupancy_id=%s", (occupancy1,))["released_at"] is None)

        # ------------------------------------------------------------------
        # 3) 现场排队、叫号、核验、释放与取消
        # ------------------------------------------------------------------
        clock["now"] = begin + timedelta(minutes=20)
        join_body = dict(action="queue.join", station_id=station_id, user_id=users[1], vehicle_id=vehicles[1],
                         gun_id=gun_ids[1], priority_class="WALK_IN", hold_minutes=10)
        queue = post(station, join_body)
        queue_id = int(queue["object_id"])
        objects["queue_id"] = queue_id
        check("现场排队入队分配排队号", queue["ticket_no"] >= 1
              and row("SELECT status FROM queue_record WHERE queue_id=%s", (queue_id,))["status"] == "WAITING")
        called = post(station, dict(action="queue.call-next", station_id=station_id))
        check("叫下一号将排队记录置为CALLED并设置叫号截止时间", int(called["object_id"]) == queue_id
              and row("SELECT status, call_expires_at IS NOT NULL AS has_expire FROM queue_record WHERE queue_id=%s", (queue_id,))
              == {"status": "CALLED", "has_expire": 1})
        q_checked = post(station, dict(action="queue.check-in", queue_id=queue_id, method="STAFF"))
        q_occ = int(q_checked["occupancy_id"])
        objects["queue_occupancy_id"] = q_occ
        check("排队到站核验成功自动占用车位", row("SELECT status FROM queue_record WHERE queue_id=%s", (queue_id,))["status"] == "CHECKED_IN"
              and row("SELECT released_at FROM parking_occupancy WHERE occupancy_id=%s", (q_occ,))["released_at"] is None)
        released = post(station, dict(action="occupancy.release", occupancy_id=q_occ, reason="VEHICLE_LEFT"))
        check("未开单占用可按正常驶离释放并取消对应资格", released["released"] is True
              and row("SELECT released_at IS NOT NULL AS released FROM parking_occupancy WHERE occupancy_id=%s", (q_occ,))["released"] == 1
              and row("SELECT status FROM queue_record WHERE queue_id=%s", (queue_id,))["status"] == "CANCELLED")
        # 再次入队后取消
        clock["now"] = begin + timedelta(minutes=25)
        queue2 = int(post(station, join_body)["object_id"])
        cancelled_q = post(station, dict(action="queue.cancel", queue_id=queue2, reason="用户离站"))
        check("取消排队保留取消原因", row("SELECT status, cancel_reason FROM queue_record WHERE queue_id=%s", (queue2,))
              == {"status": "CANCELLED", "cancel_reason": "用户离站"})

        # ------------------------------------------------------------------
        # 4) 核验后超时释放与过期批处理
        # ------------------------------------------------------------------
        clock["now"] = begin + timedelta(minutes=300)
        start3, end3 = begin + timedelta(minutes=300), begin + timedelta(minutes=310)
        r5 = int(post(station, dict(action="reservation.create", user_id=users[2], vehicle_id=vehicles[2], gun_id=gun_ids[2],
                                    starts_at=ts(start3), ends_at=ts(end3), late_grace_minutes=15))["object_id"])
        occ_stale = int(post(station, dict(action="reservation.check-in", reservation_id=r5, method="STAFF"))["occupancy_id"])
        clock["now"] = begin + timedelta(minutes=331)
        stale = post(station, dict(action="occupancy.release-stale", hold_minutes=30))
        check("核验后超过30分钟未开单自动释放占用并取消资格", stale["released"] >= 1
              and row("SELECT released_at IS NOT NULL AS released FROM parking_occupancy WHERE occupancy_id=%s", (occ_stale,))["released"] == 1
              and row("SELECT status FROM charging_reservation WHERE reservation_id=%s", (r5,))["status"] == "CANCELLED")
        clock["now"] = begin + timedelta(minutes=400)
        start4, end4 = begin + timedelta(minutes=400), begin + timedelta(minutes=410)
        r6 = int(post(station, dict(action="reservation.create", user_id=users[2], vehicle_id=vehicles[2], gun_id=gun_ids[2],
                                    starts_at=ts(start4), ends_at=ts(end4), late_grace_minutes=15))["object_id"])
        clock["now"] = begin + timedelta(minutes=426)
        expired = post(station, dict(action="admission.expire-overdue"))
        check("超过迟到保留期的预约批处理转为未到", expired["expired_reservations"] >= 1
              and row("SELECT status FROM charging_reservation WHERE reservation_id=%s", (r6,))["status"] == "NO_SHOW")

        # ------------------------------------------------------------------
        # 5) 公告创建/修改/发布/撤回/过期与定向通知、去重、恢复通知保护
        # ------------------------------------------------------------------
        clock["now"] = begin + timedelta(minutes=500)
        pub_from, pub_to = begin + timedelta(minutes=500), begin + timedelta(minutes=610)
        public_body = dict(action="notice.create", station_id=station_id, notice_type="PUBLIC", severity="INFO",
                           title="测试公开公告-" + token, content="公开公告内容", effective_from=ts(pub_from), effective_to=ts(pub_to))
        pub_notice = int(post(notice, public_body)["object_id"])
        objects["public_notice_id"] = pub_notice
        post(station, public_body, 403)
        updated = post(notice, dict(action="notice.update", notice_id=pub_notice, title="更新后的公开公告-" + token))
        check("公告创建与修改并保留版本快照", updated["updated"] is True
              and len(sql("SELECT revision_id FROM notice_revision WHERE notice_id=%s", (pub_notice,))) >= 2)
        published = post(notice, dict(action="notice.publish", notice_id=pub_notice))
        check("公开公告发布成功", published["status"] == "PUBLISHED" and published["recipient_count"] == 0
              and row("SELECT status FROM station_notice WHERE notice_id=%s", (pub_notice,))["status"] == "PUBLISHED")
        post(notice, dict(action="notice.withdraw", notice_id=pub_notice, reason="内容有误"))
        check("公告撤回成功且重复撤回被拒绝", row("SELECT status FROM station_notice WHERE notice_id=%s", (pub_notice,))["status"] == "WITHDRAWN")
        post(notice, dict(action="notice.withdraw", notice_id=pub_notice, reason="重复撤回"), 409)

        # 为定向通知准备受影响预约：先预约，再登记停运计划
        clock["now"] = begin + timedelta(minutes=500)
        plan_start, plan_end = begin + timedelta(minutes=520), begin + timedelta(minutes=580)
        r7 = int(post(station, dict(action="reservation.create", user_id=users[2], vehicle_id=vehicles[2], gun_id=gun_ids[2],
                                    starts_at=ts(plan_start), ends_at=ts(begin + timedelta(minutes=530))))["object_id"])
        r8 = int(post(station, dict(action="reservation.create", user_id=users[2], vehicle_id=vehicles[2], gun_id=gun_ids[2],
                                    starts_at=ts(begin + timedelta(minutes=540)), ends_at=ts(begin + timedelta(minutes=550))))["object_id"])
        sql("""INSERT INTO equipment_outage_plan(station_id,gun_id,starts_at,ends_at,reason,status)
               VALUES(%s,%s,%s,%s,%s,'SCHEDULED')""",
            (station_id, gun_ids[2], plan_start, plan_end, "A接口验收停运"))
        plan_id = row("SELECT MAX(outage_plan_id) AS id FROM equipment_outage_plan WHERE station_id=%s AND gun_id=%s", (station_id, gun_ids[2]))["id"]
        objects["outage_plan_id"] = int(plan_id)
        target_body = dict(action="notice.create", station_id=station_id, notice_type="OUTAGE_TARGETED", severity="WARNING",
                           title="停运定向通知-" + token, content="停运期间无法预约和开单",
                           effective_from=ts(begin + timedelta(minutes=500)), effective_to=ts(begin + timedelta(minutes=600)),
                           related_outage_plan_id=plan_id)
        targeted = int(post(notice, target_body)["object_id"])
        objects["targeted_notice_id"] = targeted
        published_target = post(notice, dict(action="notice.publish", notice_id=targeted))
        recipient_rows = sql("SELECT recipient_id, user_id, reservation_id FROM notice_recipient WHERE notice_id=%s", (targeted,))
        notif_rows = sql("""SELECT nf.notification_id, nf.status FROM notification_record nf
                            JOIN notice_recipient nr ON nr.recipient_id=nf.recipient_id WHERE nr.notice_id=%s""", (targeted,))
        check("停运定向通知按受影响预约生成接收人快照且同用户去重为1条", published_target["recipient_count"] == 1
              and len(recipient_rows) == 1 and len(notif_rows) == 1 and notif_rows[0]["status"] == "PENDING")
        notification1 = int(notif_rows[0]["notification_id"])

        # 通知状态机：PENDING→SENT→READ；非法 PENDING→READ 拒绝
        post(notice, dict(action="notice.update-notification", notification_id=notification1, status="READ"), 409)
        post(notice, dict(action="notice.update-notification", notification_id=notification1, status="SENT",
                          provider_message_id="MSG-" + token))
        post(notice, dict(action="notice.update-notification", notification_id=notification1, status="READ"))
        check("通知状态 PENDING→SENT→READ 且时间字段记录", row(
            "SELECT status, sent_at IS NOT NULL AS sent, read_at IS NOT NULL AS is_read FROM notification_record WHERE notification_id=%s",
            (notification1,)) == {"status": "READ", "sent": 1, "is_read": 1})
        detail = notice.get(f"/api/a/notices/{targeted}")
        assert detail.status_code == 200, detail.text
        detail_body = detail.json()
        check("公告详情返回版本、接收人、通知与送达统计", len(detail_body["revisions"]) >= 2
              and len(detail_body["recipients"]) == 1 and detail_body["stats"]["recipient_count"] == 1)

        # 第二条定向通知：失败记录与撤回后禁止重试
        target2 = int(post(notice, target_body)["object_id"])
        post(notice, dict(action="notice.publish", notice_id=target2))
        notif2 = int(row("""SELECT nf.notification_id FROM notification_record nf
                            JOIN notice_recipient nr ON nr.recipient_id=nf.recipient_id WHERE nr.notice_id=%s LIMIT 1""", (target2,))["notification_id"])
        post(notice, dict(action="notice.update-notification", notification_id=notif2, status="FAILED"), 422)
        post(notice, dict(action="notice.update-notification", notification_id=notif2, status="FAILED", failure_reason="模拟渠道超时"))
        check("通知失败记录失败原因并累加重试次数", row(
            "SELECT status, failure_reason, retry_count FROM notification_record WHERE notification_id=%s", (notif2,))
            == {"status": "FAILED", "failure_reason": "模拟渠道超时", "retry_count": 1})
        post(notice, dict(action="notice.update-notification", notification_id=notif2, status="PENDING"))
        post(notice, dict(action="notice.withdraw", notice_id=target2, reason="撤回测试"))
        check("撤回公告将未发送通知置为取消并阻止重试", row(
            "SELECT status, failure_reason FROM notification_record WHERE notification_id=%s", (notif2,))
            == {"status": "FAILED", "failure_reason": "NOTICE_WITHDRAWN"}
            and post(notice, dict(action="notice.update-notification", notification_id=notif2, status="PENDING"), 409) is not None)

        # 恢复通知：未恢复前拒绝；恢复后成功；重复恢复拒绝；同键重放返回原结果
        recovery_body = dict(action="notice.publish-recovery", original_notice_id=targeted,
                             title="恢复运营通知-" + token, content="场站已恢复运营，可重新预约",
                             severity="WARNING", effective_from=ts(begin + timedelta(minutes=600)),
                             effective_to=ts(begin + timedelta(minutes=700)))
        post(notice, recovery_body, 409)  # 停运尚未结束/恢复
        clock["now"] = begin + timedelta(minutes=600)
        recovery_key = str(uuid4())
        recovered = post(notice, recovery_body, key=recovery_key)
        recovery_id = int(recovered["notice_id"])
        objects["recovery_notice_id"] = recovery_id
        check("停运结束后发布恢复通知复制原接收人快照并标记来源", recovered["recipient_count"] == 1
              and recovered["notification_count"] == 1
              and row("SELECT status, recovery_of_notice_id FROM station_notice WHERE notice_id=%s", (recovery_id,))
              == {"status": "PUBLISHED", "recovery_of_notice_id": targeted})
        replay_recovery = post(notice, recovery_body, key=recovery_key)
        check("恢复通知同键重放返回原结果不重复生成", replay_recovery["replayed"] is True
              and len(sql("SELECT notice_id FROM station_notice WHERE recovery_of_notice_id=%s", (targeted,))) == 1)
        post(notice, recovery_body, 409)  # 不同请求键重复发送被唯一保护拒绝
        check("不同请求键重复发布恢复通知被拒绝且仅一条恢复公告",
              len(sql("SELECT notice_id FROM station_notice WHERE recovery_of_notice_id=%s", (targeted,))) == 1)
        post(notice, dict(recovery_body, original_notice_id=recovery_id), 409)

        # 公告过期批处理
        exp_from, exp_to = begin + timedelta(minutes=600), begin + timedelta(minutes=610)
        exp_notice = int(post(notice, dict(action="notice.create", station_id=station_id, notice_type="PUBLIC",
                                           severity="INFO", title="过期测试公告-" + token, content="到期自动过期",
                                           effective_from=ts(exp_from), effective_to=ts(exp_to)))["object_id"])
        post(notice, dict(action="notice.publish", notice_id=exp_notice))
        clock["now"] = begin + timedelta(minutes=615)
        expired_notices = post(notice, dict(action="notice.expire"))
        check("超过失效时间的已发布公告批处理为过期", expired_notices["expired_notices"] >= 1
              and row("SELECT status FROM station_notice WHERE notice_id=%s", (exp_notice,))["status"] == "EXPIRED")

        # ------------------------------------------------------------------
        # 6) 选项/详情/权限/未登录
        # ------------------------------------------------------------------
        options = station.get("/api/a/options")
        assert options.status_code == 200, options.text
        options_body = options.json()
        check("A选项接口返回场站、枪、用户、车辆、预约、排队、占用、公告、通知与有效资格",
              all(key in options_body for key in ("stations", "guns", "users", "vehicles", "outage_plans",
                                                  "reservations", "queues", "occupancies", "notices", "notifications", "admissions"))
              and any(str(item["reservation_id"]) == str(reservation1) for item in options_body["reservations"]))
        res_detail = station.get(f"/api/a/reservations/{reservation1}")
        assert res_detail.status_code == 200, res_detail.text
        check("预约详情返回状态历史、核验与占用", len(res_detail.json()["status_history"]) >= 2
              and len(res_detail.json()["checkins"]) == 1 and len(res_detail.json()["occupancies"]) == 1)
        queue_detail = station.get(f"/api/a/queues/{queue_id}")
        assert queue_detail.status_code == 200, queue_detail.text
        check("排队详情返回状态历史与核验", len(queue_detail.json()["status_history"]) >= 2)
        viewer_options = viewer.get("/api/a/options")
        check("只读角色可查看A选项但不能写入", viewer_options.status_code == 200
              and viewer.post("/api/a/commands", json=public_body, headers={"idempotency-key": str(uuid4())}).status_code == 403)
        anonymous = TestClient(app)
        try:
            unauth = anonymous.post("/api/a/commands", json=dict(action="notice.expire"),
                                    headers={"x-console-request": "1", "x-csrf-token": "x", "idempotency-key": str(uuid4())})
        finally:
            anonymous.close()
        check("未登录请求返回401", unauth.status_code == 401)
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
        "note": "仅业务写连接使用历史测试时钟；临时运营账号禁用、会话删除；虚构场站/用户/车辆、订单、公告、通知与审计保留。",
    }
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    run(parser.parse_args().output)

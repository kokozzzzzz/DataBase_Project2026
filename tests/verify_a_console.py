"""在专用、可丢弃的还原库中运行，保留测试业务记录。禁止指向工作库。"""
from datetime import timedelta
from dataclasses import replace
import os
import re
import secrets
import time
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.database.config import DatabaseConfig
from app.database.connection import database_connection
from app.web.main import app
from app.web.auth import password_hash, ROLE_READS


def verify():
    name = os.environ["A_TEST_SCHEMA"]
    if not re.fullmatch(r"charging_platform_a_check_[0-9_]+", name):
        raise ValueError("仅允许使用专用还原库")
    cfg = replace(DatabaseConfig.from_env(), database=name, user=os.environ["A_TEST_USER"],
                  password=os.environ["A_TEST_PASSWORD"])
    if cfg.host not in ("127.0.0.1", "localhost"):
        raise ValueError("仅允许本机实例")
    with patch.object(DatabaseConfig, "from_env", return_value=cfg), database_connection() as db:
        db.autocommit(True)
        with db.cursor() as cur:
            cur.execute("SELECT DATABASE() AS db")
            if cur.fetchone()["db"] != name:
                raise RuntimeError("测试库校验失败")
            tag = secrets.token_hex(5)
            clients = {}
            try:
                for role in ROLE_READS:
                    username = f"qa_{tag}_{role}"
                    password = secrets.token_urlsafe(22)
                    cur.execute("INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)",
                                (username, password_hash(password), role))
                    client = TestClient(app, headers={"X-Console-Request": "1"})
                    clients[role] = client
                    response = client.post("/api/auth/login", json=dict(username=username, password=password))
                    assert response.status_code == 200, role
                    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
                run(cur, clients)
            finally:
                for role, client in clients.items():
                    client.close()
                    username = f"qa_{tag}_{role}"
                    cur.execute("UPDATE console_account SET enabled=0,auth_version=auth_version+1 WHERE username=%s",
                                (username,))
                    cur.execute("""DELETE FROM console_session WHERE account_id IN
                        (SELECT account_id FROM console_account WHERE username=%s)""", (username,))


def run(cur, clients):
    def query(sql):
        cur.execute(sql)
        return cur.fetchall()

    def now():
        return query("SELECT CURRENT_TIMESTAMP AS t")[0]["t"]

    def send(action, expected=200, role="STATION", key=None, **args):
        module = "transactions" if action.startswith(("order.", "bill.", "payment.", "refund.")) else "a"
        response = clients[role].post(f"/api/{module}/commands", json=dict(action=action, **args),
                                      headers={"Idempotency-Key": key or secrets.token_hex(12)})
        assert response.status_code == expected, (action, response.status_code, response.text[:250])
        data = response.json()
        print(role, action, expected, data.get("object_id", "-"))
        return data

    users = query("""SELECT u.user_id,v.vehicle_id FROM vehicle v JOIN `user` u USING(user_id)
        WHERE user_status='ACTIVE' AND real_name_status='VERIFIED' AND balance>=5 AND vehicle_status='ACTIVE'
          AND NOT EXISTS (SELECT 1 FROM parking_occupancy o WHERE o.active_vehicle_id=v.vehicle_id)
          AND NOT EXISTS (SELECT 1 FROM charging_reservation r WHERE r.user_id=u.user_id AND r.ends_at>NOW())
          AND NOT EXISTS (SELECT 1 FROM queue_record q WHERE q.user_id=u.user_id AND q.status IN ('WAITING','CALLED','CHECKED_IN'))
        ORDER BY v.vehicle_id""")
    guns = query("""SELECT g.station_id,g.gun_id FROM charging_gun g JOIN charging_pile p USING(pile_id)
        JOIN station s ON g.station_id=s.station_id
        WHERE p.status='READY' AND g.status='READY' AND s.status='OPEN' AND p.commissioned_on<=CURDATE()
        AND s.opens_minute=0 AND s.closes_minute=1440
        AND NOT EXISTS (SELECT 1 FROM parking_occupancy o WHERE o.active_space_id=g.parking_space_id)
        AND NOT EXISTS (SELECT 1 FROM charging_order o WHERE o.active_gun_id=g.gun_id)
        AND NOT EXISTS (SELECT 1 FROM queue_record q WHERE q.station_id=g.station_id AND q.status IN ('WAITING','CALLED','CHECKED_IN'))
        AND NOT EXISTS (SELECT 1 FROM charging_reservation r WHERE r.gun_id=g.gun_id AND r.ends_at>NOW())
        AND NOT EXISTS (SELECT 1 FROM equipment_outage_plan e WHERE e.station_id=g.station_id AND e.status='SCHEDULED' AND e.ends_at>NOW())
        AND EXISTS (SELECT 1 FROM tariff_rule t WHERE t.station_id=s.station_id AND CURDATE()>=valid_from AND CURDATE()<valid_until)
        ORDER BY g.gun_id""")
    users = list({u["user_id"]: u for u in users}.values())
    assert len(users) >= 2 and len(guns) >= 2, "需要两组可开单的用户、车辆和枪"
    station = guns[0]["station_id"]
    for role, client in clients.items():
        response = client.get("/api/a/options", params={"station_id": station, "user_id": users[0]["user_id"]})
        assert response.status_code == (200 if role in ("ADMIN", "STATION", "NOTICE") else 403)
        if role == "NOTICE":
            assert "users" not in response.json()
        if role not in ("ADMIN", "STATION"):
            send("queue.call-next", 403, role, station_id=station)
        if role not in ("ADMIN", "NOTICE"):
            send("notice.publish", 403, role, notice_id=1)
    bad = clients["STATION"].post("/api/a/commands", headers={"X-CSRF-Token":"bad"},
        json={"action":"queue.call-next","station_id":station})
    assert bad.status_code == 403
    send("reservation.create", 422)
    send("queue.call-next", 422, station_id=station, actor_id=1)
    for i, channel in enumerate(("RESERVATION", "QUEUE")):
        args = {**users[i], **guns[i]}
        if i == 0:
            args.pop("station_id")
            start = now()
            args.update(starts_at=start.isoformat(), ends_at=(start+timedelta(hours=1)).isoformat())
            key = secrets.token_hex(12)
            first = send("reservation.create", key=key, **args)
            assert send("reservation.create", key=key, **args)["replayed"]
            send("reservation.create", 409, key=key, **args, source="WEB")
            send("reservation.create", 409, **args)
            ref = {"reservation_id": first["reservation_id"]}
        else:
            joined = send("queue.join", **args)
            called = send("queue.call-next", station_id=args["station_id"])
            assert called["queue_id"] == joined["queue_id"] and called["call_expires_at"]
            ref = {"queue_id": joined["queue_id"]}
        action = channel.lower()+".check-in"
        checked = send(action, **ref)
        send(action, 409, **ref)
        def eligible():
            response = clients["STATION"].get("/api/transactions/admissions")
            return [r for r in response.json()["items"] if r["channel"] == channel
                    and r["admission_id"] == checked["admission_id"]]
        row, = eligible()
        fields = {k: row[k] for k in ("channel", "admission_id", "user_id", "vehicle_id", "gun_id")}
        order = send("order.open", initial_kwh="100.000", **fields)["object_id"]
        assert not eligible()
        assert send("order.open", initial_kwh="100.000", **fields)["object_id"] == order
        for reason in ("STAFF", "OTHER", "CHECKIN_CANCELLED", "VEHICLE_LEFT"):
            send("parking.release", 409, occupancy_id=checked["occupancy_id"], reason=reason)
        # 直接执行过程，验证绕开网页也不能释放充电中的车位。
        cur.execute("START TRANSACTION")
        try:
            import pymysql
            try:
                cur.execute("CALL sp_release_parking_space(%s,'STAFF',NULL,@released)", (checked["occupancy_id"],))
            except pymysql.MySQLError as exc:
                assert exc.args == (1644, "OCCUPANCY_VEHICLE_STILL_CHARGING"), exc.args[0]
            else:
                raise AssertionError("进行中订单被释放")
        finally:
            cur.execute("ROLLBACK")
        time.sleep(2)
        end = now().isoformat()
        send("order.readings", order_id=order, readings=[dict(read_at=end, cumulative_kwh="100.020")])
        send("order.finish", order_id=order, ends_at=end)
        bill = send("bill.confirm", order_id=order)
        payment = send("payment.record", role="FINANCE", order_id=order, channel="WEB_TEST",
                       trade_ref="a-pay-"+order, amount=bill["payable"])
        refund = dict(order_id=order, payment_id=payment["object_id"], amount="0.01",
                      refund_ref="a-refund-"+order, reason="隔离库退费验证")
        key = secrets.token_hex(12)
        first = send("refund.record", role="FINANCE", key=key, **refund)
        retry = send("refund.record", role="FINANCE", key=key, **refund)
        assert retry["replayed"] and retry["object_id"] == first["object_id"]
        refund.update(amount=bill["payable"], refund_ref="excess-"+order)
        send("refund.record", 409, role="FINANCE", **refund)
        detail = clients["FINANCE"].get("/api/orders/"+order).json()
        assert len(detail["refunds"]) == 1 and len(detail["payments"]) == 1
        send("parking.release", occupancy_id=checked["occupancy_id"], reason="VEHICLE_LEFT")

    notice = send("notice.create", role="NOTICE", station_id=station, notice_type="PUBLIC",
                  title="联调", content="仅隔离库", severity="INFO", effective_from=now().isoformat())
    nid = notice["notice_id"]
    send("notice.update", role="NOTICE", notice_id=nid, title="联调修订")
    send("notice.publish", role="NOTICE", notice_id=nid)
    send("notice.withdraw", role="NOTICE", notice_id=nid, reason="结束测试")
    detail = clients["VIEWER"].get("/api/a/notices/"+nid).json()
    assert detail["notice"]["status"] == "WITHDRAWN" and len(detail["revisions"]) >= 2
    # 复用本次测试的用户，未来时段只测试改约与取消，不生成未来读数。
    start = now() + timedelta(days=1)
    future = dict(starts_at=start.isoformat(), ends_at=(start+timedelta(hours=1)).isoformat())
    booking = send("reservation.create", **users[0], gun_id=guns[0]["gun_id"], **future)
    changed = send("reservation.reschedule", reservation_id=booking["reservation_id"],
                   **{k: (start+timedelta(minutes=n)).isoformat() for k,n in [("starts_at",10),("ends_at",70)]})
    moved = send("reservation.change-gun", reservation_id=changed["new_reservation_id"],
                 new_gun_id=guns[1]["gun_id"], **future)
    send("reservation.cancel", reservation_id=moved["new_reservation_id"], reason="测试取消")
    joined = send("queue.join", **users[0], **guns[0])
    send("queue.cancel", queue_id=joined["queue_id"], reason="测试取消")
    empty = send("queue.call-next", station_id=station)
    assert not empty["has_waiting_queue"]
    for action in ("admission.expire", "checkin.release-stale", "notice.expire"):
        assert send(action, role="ADMIN")["affected_count"] >= 0

    original = query("""SELECT n.notice_id FROM station_notice n JOIN equipment_outage_plan p
        ON p.outage_plan_id=n.related_outage_plan_id WHERE p.ends_at<NOW() AND n.status<>'DRAFT'
        AND n.notice_type='OUTAGE_TARGETED' AND EXISTS
        (SELECT 1 FROM notice_recipient r WHERE r.notice_id=n.notice_id)
        AND NOT EXISTS (SELECT 1 FROM console_security_event e WHERE e.outcome='WRITE_OK'
        AND e.details->>'$.action'='notice.recovery'
        AND (e.details->>'$.result.original_notice_id'=CAST(n.notice_id AS CHAR) OR e.object_id=n.notice_id))
        ORDER BY n.notice_id LIMIT 1""")[0]
    recovery = dict(**original, title="恢复运营", content="仅隔离库", effective_from=now().isoformat())
    recovery["original_notice_id"] = recovery.pop("notice_id")
    result = send("notice.recovery", role="NOTICE", **recovery)
    send("notice.recovery", 409, role="ADMIN", **recovery)
    info = clients["NOTICE"].get("/api/a/notices/"+result["notice_id"]).json()
    assert info["delivery_counts"]["PENDING"] == result["recipient_count"]
    notification = info["notifications"][0]["notification_id"]
    for state in ["SENT", "READ"]:
        send("notification.status", role="NOTICE", notification_id=notification, status=state)
    assert query("SELECT COUNT(*) n FROM console_security_event WHERE outcome='WRITE_FAIL' AND details->>'$.action_path'='/api/a/commands'")[0]["n"] > 0
    print("PASS", len(clients), "roles, two admissions, billing, public notice")


if __name__ == "__main__":
    verify()

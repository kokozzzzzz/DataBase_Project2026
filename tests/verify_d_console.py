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
    name = os.environ["D_TEST_SCHEMA"]
    if not re.fullmatch(r"charging_platform_d_check_[0-9_]+", name):
        raise ValueError("仅允许使用专用还原库")
    cfg = replace(DatabaseConfig.from_env(), database=name, user=os.environ["D_TEST_USER"],
                  password=os.environ["D_TEST_PASSWORD"])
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

    def send(action, expected=200, role="MEMBERSHIP", key=None, **args):
        module = {"STATION": "a" if action.startswith(("parking.", "reservation.")) else "transactions",
                  "FINANCE": "transactions"}.get(role, "d-operations")
        response = clients[role].post(f"/api/{module}/commands", json=dict(action=action, **args),
                                      headers={"Idempotency-Key": key or secrets.token_hex(12)})
        assert response.status_code == expected, (action, response.status_code, response.text[:250])
        data = response.json()
        print(role, action, expected, data.get("object_id", "-"))
        return data

    import string
    from app.services.member_operations import protect

    def get(path):
        r = clients["MEMBERSHIP"].get("/api/d-operations/" + path)
        assert r.status_code == 200, (path, r.text[:140])
        return r.json()

    t = now()
    sid = query("SELECT station_id FROM station LIMIT 1")[0]["station_id"]
    draft = dict(promotion_name="会员验收", discount_type="FIXED", discount_value="0.01", minimum_spend="0",
                 station_ids=[sid], valid_from=str(t-timedelta(days=1)), valid_to=str(t+timedelta(days=7)),
                 total_quantity=1, per_user_limit=1)
    send("promotion.create", 422, **dict(draft, station_ids=[sid, sid]))
    pid = send("promotion.create", **draft)["promotion_id"]
    ref = dict(promotion_id=pid)
    send("promotion.status", 409, role="ADMIN", target_status="ACTIVE", **ref)
    send("promotion.submit", role="ADMIN", **ref)
    send("promotion.review", 409, role="ADMIN", approve=True, reason="自审", **ref)
    pid = send("promotion.create", **draft)["promotion_id"]
    ref = dict(promotion_id=pid)
    send("promotion.submit", **ref)
    send("promotion.review", 403, approve=True, reason="权限", **ref)
    send("promotion.review", role="ADMIN", approve=False, reason="退回", **ref)
    send("promotion.update", **ref, **dict(draft, station_ids=[]))
    send("promotion.submit", **ref)
    send("promotion.update", 409, **ref, **draft)
    send("promotion.review", role="ADMIN", approve=True, reason="同意", **ref)
    for state in ("ACTIVE", "PAUSED", "ACTIVE"):
        send("promotion.status", role="ADMIN", target_status=state, **ref)
    assert get("promotion-management")["items"][0]["station_ids"] == []
    assert get("promotion-management")["items"][1]["station_ids"] == [str(sid)]
    digits = "".join(secrets.choice(string.digits) for _ in range(9))
    car = dict(plate="京A"+digits[:6], model="课设测试", battery_capacity_kwh="55",
               max_charging_power_kw="60", fast_charge_supported=True)
    form = dict(phone="19"+digits, registration_channel="WEB", real_name="测试甲", vehicle=car,
                newcomer_promotion_id=pid)
    assert form["phone"] not in str(send("customer.register", 422, **dict(form, phone=form["phone"]+"0")))
    key = secrets.token_hex(12)
    reg = send("customer.register", key=key, **form)
    assert reg["coupon_id"] and reg["real_name_status"] == "PENDING"
    assert send("customer.register", key=key, **form)["replayed"]
    send("customer.register", 409, **form)
    uid, vid = reg["user_id"], reg["vehicle_id"]
    send("customer.register", 409, **dict(form, phone="18"+digits, vehicle=dict(car, plate="沪B"+digits[:6])))
    cur.execute("SELECT 1 FROM `user` WHERE phone_hash=%s", (protect("phone","18"+digits)["phone_hash"],))
    assert not cur.fetchone()
    assert get(f"promotions/{pid}/statistics")["issued_count"] == 1
    verify_name = dict(user_id=uid, real_name="测试甲", approve=True)
    send("customer.verify", 403, **verify_name)
    send("customer.verify", role="ADMIN", **verify_name)
    detail = get(f"members/{uid}")
    assert detail["member"]["phone_masked"].endswith(digits[-4:])
    assert detail["vehicles"][0]["plate_masked"].startswith("京A")
    assert form["phone"] not in str(detail) and car["plate"] not in str(detail)
    send("vehicle.bind", 409, user_id=uid, vehicle=car)
    extra = send("vehicle.bind", user_id=uid, vehicle=dict(car, plate="沪B"+digits[:6]))
    send("vehicle.unbind", user_id=uid, vehicle_id=extra["vehicle_id"])
    fid = get("member-options")["fleets"][0]["fleet_id"]
    join = dict(user_id=uid, vehicle_id=vid, fleet_id=fid)
    send("fleet.join", **join)
    send("vehicle.unbind", 409, user_id=uid, vehicle_id=vid)
    assert any(v["user_id"] == uid for v in get(f"fleets/{fid}/drivers")["items"])
    send("fleet.leave", **join)
    start = (t.date()+timedelta(days=32)).replace(day=1)
    for i in range(100):
        end = (start+timedelta(days=32)).replace(day=1)
        cur.execute("""SELECT 1 FROM fleet_quota_record WHERE quota_scope='FLEET' AND fleet_id=%s
                       AND quota_type='AMOUNT' AND period_start<%s AND period_end>%s""", (fid, end, start))
        if not cur.fetchone():
            break
        start = end
    limit = dict(fleet_id=fid, effective_from=str(start), limit_amount="100.00", reason="验收")
    send("fleet.limit", 409, **dict(limit, effective_from="2020-01-01"))
    send("fleet.limit", **limit)
    send("fleet.limit", 409, **limit)
    bill = get(f"fleets/{fid}/orders?period_start={start}&period_end={end}")
    assert bill["remaining_amount"] == "100.00" and bill["total"] == 0
    # 仅在还原库准备启动余额和本期额度，业务时间均取数据库当前时间。
    from decimal import Decimal
    from app.services.charging_service import check_fleet_balance, ChargingError
    cur.execute("UPDATE `user` SET balance=100 WHERE user_id=%s", (uid,))
    cur.execute("""SELECT f.fleet_id FROM fleet f JOIN enterprise_customer e USING(enterprise_id)
                   WHERE f.status='ACTIVE' AND e.status='ACTIVE' AND NOT EXISTS (
                   SELECT 1 FROM fleet_quota_record q WHERE q.fleet_id=f.fleet_id AND q.quota_type='AMOUNT'
                   AND q.quota_scope='FLEET' AND q.period_start<=NOW() AND q.period_end>NOW()) LIMIT 1""")
    fleet = cur.fetchone()["fleet_id"]
    send("fleet.join", **dict(join, fleet_id=fleet))
    first = now().date().replace(day=1)
    last = (first+timedelta(days=32)).replace(day=1)
    cur.execute("""INSERT INTO fleet_quota_record(quota_scope,fleet_id,quota_type,quota_limit,period_start,
                   period_end,change_reason) VALUES('FLEET',%s,'AMOUNT',0.01,%s,%s,'还原库联调')""",
                (fleet, first, last))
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

    gun = guns[0]["gun_id"]
    start = now()
    res = send("reservation.create", role="STATION", user_id=uid, vehicle_id=vid, gun_id=gun,
               starts_at=start.isoformat(), ends_at=(start+timedelta(hours=1)).isoformat())
    checked = send("reservation.check-in", role="STATION", reservation_id=res["reservation_id"])
    order = send("order.open", role="STATION", channel="RESERVATION", admission_id=checked["admission_id"],
                 gun_id=gun, user_id=uid, vehicle_id=vid, initial_kwh="100.000")["object_id"]
    time.sleep(3)
    end = now().isoformat()
    send("order.readings", role="STATION", order_id=order, readings=[dict(read_at=end, cumulative_kwh="100.030")])
    send("order.finish", role="STATION", order_id=order, ends_at=end)
    result = send("bill.confirm", role="STATION", order_id=order, coupon_id=reg["coupon_id"])
    if Decimal(result["payable"]) > 0:
        send("payment.record", role="FINANCE", order_id=order, amount=result["payable"],
             channel="WEB_TEST", trade_ref="d-test-"+order)
    send("parking.release", role="STATION", occupancy_id=checked["occupancy_id"], reason="VEHICLE_LEFT")
    assert get(f"promotions/{pid}/statistics")["redeemed_count"] == 1
    month = get(f"fleets/{fleet}/orders?period_start={first}&period_end={last}")
    assert month["remaining_amount"] == "0.00" and month["total"] >= 1
    assert any(i["order_id"] == order and "vehicle_owner" not in i for i in month["items"])
    assert Decimal(month["used_amount"]) == Decimal(month["quota"]["used_value"])
    with database_connection() as session:
        try:
            check_fleet_balance(session, int(vid), now())
        except ChargingError as exc:
            assert "额度" in str(exc)
        else:
            raise AssertionError("已用完额度仍允许开单")
    second_start = now()
    next_res = send("reservation.create", role="STATION", user_id=uid, vehicle_id=vid, gun_id=gun,
                    starts_at=second_start.isoformat(), ends_at=(second_start+timedelta(minutes=40)).isoformat())
    next_checked = send("reservation.check-in", role="STATION", reservation_id=next_res["reservation_id"])
    denied = send("order.open", 409, role="STATION", channel="RESERVATION", admission_id=next_checked["admission_id"],
                  gun_id=gun, user_id=uid, vehicle_id=vid, initial_kwh="100.030")
    assert "额度" in denied["detail"]["message"], denied
    cur.execute("SELECT status FROM charging_reservation WHERE reservation_id=%s", (next_res["reservation_id"],))
    assert cur.fetchone()["status"] == "CHECKED_IN"
    cur.execute("SELECT details FROM console_security_event WHERE request_key=%s", (key,))
    event = str(cur.fetchone())
    assert form["phone"] not in event and car["plate"] not in event and form["real_name"] not in event
    print("PASS reservation, billing, redemption and exhausted quota", order, month["used_amount"])
    print("PASS registration rollback, review, quota, masking, membership and fleet")


if __name__ == "__main__":
    verify()

"""会员管理。事务边界由运营命令统一控制。"""
from datetime import timedelta
import hashlib
import hmac
import os
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .customer_service import CustomerOperationError as Invalid, register_user_with_vehicle, register_vehicle


def _key(label):
    try:
        key = bytes.fromhex(os.environ.get("MEMBER_DATA_KEY", ""))
    except ValueError:
        key = b""
    if len(key) != 32:
        raise Invalid("请先配置会员数据密钥 MEMBER_DATA_KEY（64 位十六进制），再办理注册、绑车或企业开票")
    return hmac.digest(key, label, "sha256")


def protect(field, value):
    nonce = os.urandom(12)
    label = field.encode()
    encrypted = AESGCM(_key(b"encryption")).encrypt(nonce, value.encode(), label)
    digest = hmac.new(_key(b"lookup"), label + value.encode(), hashlib.sha256).hexdigest()
    return {field + "_ciphertext": b"CF1" + nonce + encrypted, field + "_hash": digest}


def masked(field, data):
    if not data or not data.startswith(b"CF1") or len(data) < 31:
        return None
    try:
        value = AESGCM(_key(b"encryption")).decrypt(data[3:15], data[15:], field.encode()).decode()
    except (Invalid, InvalidTag, UnicodeError):
        return None
    if field == "tax_number":
        return "*" * (len(value) - 4) + value[-4:]
    return value[:3] + "****" + value[-4:] if field == "phone" else value[:2] + "***" + value[-2:]


def customer(conn, action, args):
    if action == "customer.verify":
        with conn.cursor() as cur:
            cur.execute("SELECT user_status,real_name,real_name_status FROM `user` WHERE user_id=%s FOR UPDATE",
                        (args["user_id"],))
            row = cur.fetchone()
            if not row or row["user_status"] != "ACTIVE" or row["real_name_status"] == "VERIFIED":
                raise Invalid("请选取正常且尚未通过实名核验的用户")
            if row["real_name"] and row["real_name"] != args["real_name"]:
                raise Invalid("姓名与登记资料不一致，请核对后再审核")
            status = "VERIFIED" if args["approve"] else "REJECTED"
            cur.execute("UPDATE `user` SET real_name=%s,real_name_status=%s WHERE user_id=%s",
                        (args["real_name"], status, args["user_id"]))
            return {"user_id": args["user_id"], "real_name_status": status}
    car = args.pop("vehicle")
    car.update(protect("plate", car.pop("plate").upper()))
    if action == "vehicle.bind":
        return register_vehicle(conn, **args, **car)
    phone = protect("phone", args.pop("phone"))
    result = register_user_with_vehicle(conn, **phone, **args, **car, real_name_status="PENDING",
        newcomer_coupon_code="NEW-" + uuid4().hex if args["newcomer_promotion_id"] else None)
    coupon = result.pop("coupon")
    return dict(result, coupon_id=coupon["coupon_id"] if coupon else None)


def check_unbind(cur, vehicle_id):
    for table, condition, message in (
        ("fleet_vehicle", "status='ACTIVE'", "请先将该车移出车队"),
        ("charging_reservation", "status IN ('BOOKED','CHECKED_IN')", "请先处理该车的有效预约"),
        ("queue_record", "active_user_id IS NOT NULL", "请先处理该车的排队记录"),
        ("parking_occupancy", "released_at IS NULL", "请先释放该车占用的车位"),
        ("charging_order", "active_gun_id IS NOT NULL", "请先结束该车的充电订单"),
    ):
        cur.execute(f"SELECT 1 FROM {table} WHERE vehicle_id=%s AND {condition} LIMIT 1 FOR UPDATE", (vehicle_id,))
        if cur.fetchone():
            raise Invalid(message)


def promotion(cur, action, args, actor):
    pid = args.pop("promotion_id", None)
    if pid:
        cur.execute("SELECT *,NOW() AS current_time_db FROM promotion WHERE promotion_id=%s FOR UPDATE", (pid,))
        row = cur.fetchone()
        if not row:
            raise Invalid("活动不存在，请刷新活动列表")
        approval, status = row["approval_status"], row["status"]
        if action in ("promotion.update", "promotion.submit") and (
                status != "DRAFT" or approval not in ("DRAFT", "REJECTED")):
            raise Invalid("只允许修改或提交草稿和被驳回的活动")
    if action in ("promotion.create", "promotion.update"):
        ids = sorted(args.pop("station_ids"))
        cur.execute("SELECT NOW() AS t")
        if args["valid_to"] <= cur.fetchone()["t"]:
            raise Invalid("活动结束时间必须晚于当前时间")
        if ids:
            cur.execute("SELECT station_id FROM station WHERE station_id IN %s FOR SHARE", (ids,))
            if len(cur.fetchall()) != len(ids):
                raise Invalid("适用场站中有不存在的编号，请重新选择")
        args["applicability_scope"] = "SELECTED" if ids else "ALL"
        fields = ("promotion_name", "discount_type", "discount_value", "minimum_spend", "applicability_scope",
                  "total_quantity", "per_user_limit", "valid_from", "valid_to")
        assignments = ",".join(f"{key}=%s" for key in fields)
        values = tuple(args[key] for key in fields)
        if not pid:
            cur.execute("INSERT INTO promotion SET " + assignments, values)
            pid = cur.lastrowid
        else:
            cur.execute("UPDATE promotion SET " + assignments + """,approval_status='DRAFT',submitted_by=NULL,
                        reviewed_by=NULL,review_reason=NULL WHERE promotion_id=%s""", (*values, pid))
            cur.execute("DELETE FROM promotion_station WHERE promotion_id=%s", (pid,))
        if ids:
            cur.executemany("INSERT INTO promotion_station(promotion_id,station_id) VALUES(%s,%s)",
                            [(pid, sid) for sid in ids])
        approval = status = "DRAFT"
    elif action == "promotion.submit":
        if row["valid_to"] <= row["current_time_db"]:
            raise Invalid("活动已过期，请先调整有效期")
        cur.execute("""UPDATE promotion SET approval_status='PENDING',submitted_by=%s,
                       reviewed_by=NULL,review_reason=NULL WHERE promotion_id=%s""", (actor, pid))
        approval = "PENDING"
    elif action == "promotion.review":
        if approval != "PENDING":
            raise Invalid("请选择待审核的活动")
        if row["submitted_by"] == actor:
            raise Invalid("提交人不能审核自己的活动，请换另一位管理员审核")
        approval = "APPROVED" if args["approve"] else "REJECTED"
        cur.execute("UPDATE promotion SET approval_status=%s,reviewed_by=%s,review_reason=%s WHERE promotion_id=%s",
                    (approval, actor, args["reason"], pid))
    else:
        target = args["target_status"]
        if approval not in ("APPROVED", "LEGACY"):
            raise Invalid("请先提交活动并由另一位管理员审核通过")
        if target == "ACTIVE" and row["valid_to"] <= row["current_time_db"]:
            raise Invalid("已过期的活动不能启用")
        if target not in {"DRAFT": ["ACTIVE"], "ACTIVE": ["PAUSED", "ENDED"],
                          "PAUSED": ["ACTIVE", "ENDED"], "ENDED": []}[status]:
            raise Invalid("只能启用已审核或暂停的活动，暂停运行中的活动，或结束已启用的活动")
        status = target
        cur.execute("UPDATE promotion SET status=%s WHERE promotion_id=%s", (status, pid))
    return {"promotion_id": pid, "status": status, "approval_status": approval}


def fleet_limit(cur, fleet_id, effective_from, limit_amount, reason):
    end = (effective_from + timedelta(days=32)).replace(day=1)
    cur.execute("""SELECT f.status,CURRENT_DATE AS today FROM fleet f JOIN enterprise_customer e
                   USING(enterprise_id) WHERE fleet_id=%s AND e.status='ACTIVE' FOR UPDATE""", (fleet_id,))
    row = cur.fetchone()
    if not row or row["status"] != "ACTIVE":
        raise Invalid("请选择正常企业下的有效车队")
    if effective_from < row["today"]:
        raise Invalid("不能追溯设置额度，请选择今天或以后的月初")
    cur.execute("""SELECT 1 FROM fleet_quota_record WHERE fleet_id=%s AND quota_scope='FLEET'
                   AND quota_type='AMOUNT' AND period_start<%s AND period_end>%s LIMIT 1 FOR UPDATE""",
                (fleet_id, end, effective_from))
    if cur.fetchone():
        raise Invalid("该车队当月已有金额额度，请选择其他月份")
    cur.execute("""INSERT INTO fleet_quota_record(quota_scope,fleet_id,quota_type,quota_limit,period_start,
                   period_end,change_reason) VALUES('FLEET',%s,'AMOUNT',%s,%s,%s,%s)""",
                (fleet_id, limit_amount, effective_from, end, reason))
    return {"quota_record_id": cur.lastrowid, "fleet_id": fleet_id, "period_start": str(effective_from),
            "period_end": str(end), "limit_amount": str(limit_amount)}

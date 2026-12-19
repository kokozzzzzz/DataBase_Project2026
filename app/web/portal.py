"""客户工作台。所有查询和写入都由当前会话确定数据范围。"""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_DOWN
import hmac
import os
from uuid import uuid4

import pymysql
from fastapi import APIRouter, Depends, HTTPException, Request, Query

from app.database import membership_repository as repo
from app.database.procedure import DatabaseProcedureError
from app.services import charging_service as billing, member_operations as members
from . import a_models, a_operations
from .auth import current_principal, mutation_origin, csrf_token, COOKIE, password_hash
from .d_models import Id
from .d_operations import update_vehicle_operation
from .facilities import encode
from .operations import write_connection, run_operation, verify_actor, failure_audit, fingerprint
from app.services.reservation_service import release_parking_space
from .portal_models import Command
from .station_search import station_filter

router = APIRouter(prefix="/api/portal", tags=["车主与企业服务"])
ROLES = {
    "OWNER": {"apply","withdraw","vehicle.bind", "vehicle.unbind", "reserve", "queue", "arrive", "cancel", "start",
              "finish", "confirm", "pay", "rating", "invoice", "report"},
    "ENTERPRISE": {"reconcile","accept","reject","remove","issue", "disable", "price", "limit"},
    "ADMIN": {"account", "reply"},
}


def one(c, sql, args=()):
    c.execute(sql, args)
    row = c.fetchone()
    if not row:
        raise HTTPException(404, "记录不存在或不在当前账号的管理范围内")
    return row


def rows(c, sql, args=()):
    c.execute(sql, args)
    return list(c.fetchall())


def demo():
    return os.getenv("CHARGEFLOW_DEMO") == "1"


def subject(c, actor):
    role = actor["role"]
    if role == "ADMIN":
        return {}
    if role == "OWNER":
        return one(c, """SELECT u.user_id,u.balance,u.real_name_status,l.level_name FROM console_account a
            JOIN `user` u ON a.owner_id=u.user_id LEFT JOIN membership_level l ON l.level_id=u.level_id
            WHERE a.account_id=%s AND u.user_status='ACTIVE' FOR SHARE""", (actor["account_id"],))
    if role == "ENTERPRISE":
        return one(c, """SELECT e.enterprise_id,e.enterprise_name FROM console_account a
            JOIN enterprise_customer e USING(enterprise_id)
            WHERE a.account_id=%s AND e.status='ACTIVE' FOR SHARE""", (actor["account_id"],))
    raise HTTPException(403, "请使用车主、企业或管理员账号")


def fleet(c, org, fid):
    return one(c, """SELECT fleet_name FROM fleet WHERE enterprise_id=%s AND fleet_id=%s
               AND status='ACTIVE' FOR SHARE""", (org, fid))


def order(c, uid, oid):
    return one(c, """SELECT o.order_id,o.state,o.starts_at,o.confirmed_at,o.vehicle_id,o.gun_id,
               o.gross_amount-o.discount_amount AS payable,g.max_kw FROM charging_order o
               JOIN charging_gun g USING(gun_id) WHERE o.order_id=%s AND o.user_id=%s FOR UPDATE OF o""",
               (oid, uid))


def owner_panel(c, uid, q, page, gun_page=1, gun_page_size=100):
    vehicles = rows(c, """SELECT vehicle_id,model,plate_ciphertext,vehicle_status FROM vehicle
                     WHERE user_id=%s ORDER BY vehicle_id DESC""", (uid,))
    for v in vehicles:
        v["plate"] = members.masked("plate", v.pop("plate_ciphertext"))
    keyword = q.strip()
    match, params = station_filter(keyword, include_gun=True)
    source = """ FROM charging_gun g JOIN v_b_gun_availability a USING(gun_id)
                 JOIN charging_pile p ON p.pile_id=g.pile_id
                 JOIN station s ON s.station_id=g.station_id
                 JOIN `operator` op ON op.operator_id=s.operator_id WHERE """ + match
    gun_total = one(c, "SELECT COUNT(*) AS n" + source, params)["n"]
    gun_page = min(gun_page, max(1, (gun_total + gun_page_size - 1) // gun_page_size))
    guns = rows(c, """SELECT g.gun_id,g.gun_no,g.gun_type,g.max_kw,g.pile_id,p.serial_no,s.name,s.address,
              s.station_id,op.operator_id,op.name AS operator_name,s.parking_fee_hour,s.opens_minute,
              s.closes_minute,a.device_availability AS status""" + source + """
              ORDER BY (CAST(g.gun_id AS CHAR)=%s) DESC,(a.device_availability='READY') DESC,
                       g.gun_id DESC LIMIT %s OFFSET %s""",
              [*params, keyword, gun_page_size, (gun_page-1)*gun_page_size])
    admissions = rows(c, """SELECT 'RESERVATION' channel,reservation_id admission_id,vehicle_id,gun_id,status,
              starts_at,ends_at FROM charging_reservation WHERE user_id=%s
              UNION ALL SELECT 'QUEUE',queue_id,vehicle_id,gun_id,status,joined_at,call_expires_at
              FROM queue_record WHERE user_id=%s ORDER BY starts_at DESC LIMIT 100""", (uid,uid))
    orders = rows(c, """SELECT f.order_id,s.name,f.starts_at,f.ends_at,f.confirmed_at,f.total_kwh,
              f.state,f.payable,f.paid,f.refunded,o.gun_id,f.review_reason,
              TIMESTAMPDIFF(SECOND,f.starts_at,NOW()) elapsed,
              (SELECT LEAST(g.max_kw,30) FROM charging_gun g WHERE g.gun_id=o.gun_id) demo_kw,
              (SELECT cumulative_kwh FROM meter_reading m WHERE m.order_id=o.order_id ORDER BY read_at DESC LIMIT 1) last_meter,
              EXISTS(SELECT 1 FROM console_security_event ev JOIN console_account ca USING(account_id)
                     WHERE ca.owner_id=f.user_id AND ev.object_type='portal_charge'
                     AND ev.object_id=CAST(f.order_id AS CHAR) AND ev.outcome='WRITE_OK') AS simulated FROM v_b_order_funds f
              JOIN station s USING(station_id) JOIN charging_order o USING(order_id)
              WHERE f.user_id=%s ORDER BY f.order_id DESC LIMIT 21 OFFSET %s""", (uid, (page-1)*20))
    coupons = rows(c, """SELECT c.coupon_id,p.promotion_name,c.status,c.valid_to,p.minimum_spend,
              p.discount_type,p.discount_value FROM coupon c JOIN promotion p USING(promotion_id)
              WHERE c.user_id=%s AND c.status='AVAILABLE' AND NOW()>=c.valid_from AND NOW()<c.valid_to""", (uid,))
    applications = rows(c,"""SELECT a.application_id,a.fleet_id,a.vehicle_id,a.status,f.fleet_name,e.enterprise_name
              FROM fleet_application a JOIN fleet f USING(fleet_id) JOIN enterprise_customer e USING(enterprise_id)
              WHERE a.user_id=%s ORDER BY application_id DESC LIMIT 100""",(uid,))
    alerts=rows(c,"""SELECT order_id,state,review_reason FROM charging_order WHERE user_id=%s
                AND (state='REVIEW' OR (state='BILLED' AND confirmed_at IS NULL))
                ORDER BY order_id DESC LIMIT 20""",(uid,))
    notices=rows(c,"""SELECT n.notice_id,n.notice_type,n.title,n.content,n.effective_from,s.name
             FROM station_notice n JOIN station s USING(station_id)
             WHERE n.status='PUBLISHED' AND n.effective_from<=NOW()
               AND (n.effective_to IS NULL OR n.effective_to>NOW())
               AND (n.notice_type='PUBLIC' OR EXISTS(
                   SELECT 1 FROM notice_recipient r WHERE r.notice_id=n.notice_id AND r.user_id=%s))
             ORDER BY n.published_at DESC,n.notice_id DESC LIMIT 50""",(uid,))
    return dict(notices=notices,alerts=alerts,applications=applications,vehicles=vehicles,guns=guns,
                gun_total=gun_total,gun_page=gun_page,gun_page_size=gun_page_size,admissions=admissions,orders=orders[:20],more=len(orders)>20,coupons=coupons)


@router.get("/home")
def home(q: str = Query("",max_length=80), page: int = Query(1,ge=1,le=100000),
         gun_page: int = Query(1,ge=1,le=100000), gun_page_size: int = Query(100,ge=1,le=100),
         actor=Depends(current_principal), conn=Depends(write_connection)):
    verify_actor(conn,actor)
    with conn.cursor() as c:
        profile = subject(c,actor)
        admin = actor["role"] == "ADMIN"
        data = dict(profile=profile, demo=demo())
        fields = """SELECT request_id,kind,order_id,fleet_id,rating,content,status,created_at,
                    handled_at,reply,invoice_no,invoice_amount FROM customer_request """
        if admin:
            data["requests"] = rows(c, fields+"ORDER BY (status='PENDING') DESC,request_id DESC LIMIT 100")
            data["owners"] = rows(c, """SELECT user_id,real_name_status FROM `user` u LEFT JOIN console_account a
                ON a.owner_id=u.user_id WHERE a.account_id IS NULL AND u.user_status='ACTIVE' ORDER BY user_id DESC""")
            data["enterprises"] = rows(c, """SELECT enterprise_id,enterprise_name FROM enterprise_customer
                                      WHERE status='ACTIVE' ORDER BY enterprise_id DESC""")
        else:
            data["requests"] = rows(c, fields+"WHERE account_id=%s ORDER BY request_id DESC LIMIT 100",
                                    (actor["account_id"],))
            if actor["role"] == "OWNER":
                data.update(owner_panel(c,profile["user_id"],q,page,gun_page,gun_page_size))
            else:
                data["fleets"] = rows(c, """SELECT fleet_id,fleet_name FROM fleet
                    WHERE enterprise_id=%s AND status='ACTIVE' ORDER BY fleet_id""", (profile["enterprise_id"],))
        return encode(data)


@router.get("/fleet/{fleet_id}")
def fleet_panel(fleet_id: Id, month: str = Query(pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$"),
                page: int = Query(1,ge=1,le=100000),actor=Depends(current_principal),conn=Depends(write_connection)):
    if actor["role"] != "ENTERPRISE":
        raise HTTPException(403,"请使用企业账号")
    verify_actor(conn,actor)
    start = datetime.strptime(month,"%Y-%m")
    end = (start+timedelta(days=32)).replace(day=1)
    with conn.cursor() as c:
        fleet(c,subject(c,actor)["enterprise_id"],fleet_id)
        drivers = rows(c, """SELECT fv.fleet_vehicle_id,v.vehicle_id,v.model,v.user_id,fv.card_no,
            fv.card_disabled_at,v.plate_ciphertext,u.real_name_status FROM fleet_vehicle fv
            JOIN vehicle v USING(vehicle_id) JOIN `user` u USING(user_id)
            WHERE fv.fleet_id=%s AND fv.status='ACTIVE' AND v.vehicle_status='ACTIVE'
            AND u.user_status='ACTIVE' ORDER BY fv.fleet_vehicle_id""", (fleet_id,))
        for v in drivers:
            v["plate"] = members.masked("plate",v.pop("plate_ciphertext"))
        period = dict(fleet_id=fleet_id,period_start=start,period_end=end)
        summary = repo.fetch_fleet_monthly_bill_summary(conn,**period)
        items = repo.list_fleet_monthly_charging_details(conn,**period,limit=20,offset=(page-1)*20)
        for item in items:
            item.pop("vehicle_owner",None)
        quotas = rows(c, """SELECT quota_record_id FROM fleet_quota_record WHERE fleet_id=%s AND quota_scope='FLEET'
            AND quota_type='AMOUNT' AND period_start=%s AND period_end=%s""",(fleet_id,start,end))
        quota = repo.fetch_quota_usage(conn,**quotas[0]) if quotas else None
        pending = rows(c,"""SELECT application_id,vehicle_id,user_id,applied_at FROM fleet_application
                    WHERE fleet_id=%s AND status='PENDING' ORDER BY applied_at""",(fleet_id,))
        history = rows(c,"""SELECT reconciliation_id,confirmed_at,summary_hash FROM fleet_reconciliation
                 WHERE fleet_id=%s AND month_start=%s ORDER BY reconciliation_id DESC""",(fleet_id,start))
        closed = one(c,"SELECT CURDATE()>=%s closed",(end,))["closed"]
        return encode(dict(history=history,closed=closed,summary_hash=fingerprint(summary),pending=pending,drivers=drivers,summary=summary,items=items,quota=quota))


@router.get("/orders/{order_id}")
def detail(order_id: Id, actor=Depends(current_principal),conn=Depends(write_connection)):
    if actor["role"] != "OWNER":
        raise HTTPException(403,"请使用车主账号")
    verify_actor(conn,actor)
    with conn.cursor() as c:
        uid = subject(c,actor)["user_id"]
        item = one(c,"""SELECT order_id,state,starts_at,ends_at,total_kwh,gross_amount,discount_amount,
                 payable,paid,refunded FROM v_b_order_funds WHERE order_id=%s AND user_id=%s""",(order_id,uid))
        item["readings"] = rows(c,"""SELECT read_at,cumulative_kwh FROM meter_reading
                                  WHERE order_id=%s ORDER BY read_at DESC LIMIT 20""",(order_id,))
        item["fees"] = rows(c,"""SELECT starts_at,ends_at,kwh,energy_amount,service_amount
                              FROM order_fee_detail WHERE order_id=%s ORDER BY starts_at""",(order_id,))
        return encode(item)


def result(kind, key):
    return {"object_type":kind, "object_id":str(key)}


def admission(conn, c, actor, uid, b):
    if b.action in ("reserve","queue"):
        one(c,"SELECT vehicle_id FROM vehicle WHERE vehicle_id=%s AND user_id=%s AND vehicle_status='ACTIVE' FOR SHARE",
            (b.vehicle_id,uid))
        args = dict(user_id=uid,vehicle_id=b.vehicle_id,gun_id=b.gun_id)
        if b.action == "reserve":
            if not 300 <= (b.ends_at-b.starts_at).total_seconds() <= 86400:
                raise HTTPException(422,"预约时长须在 5 分钟至 24 小时之间")
            cmd = a_models.Reserve(action="reservation.create",source="WEB",starts_at=b.starts_at,ends_at=b.ends_at,**args)
        else:
            station = one(c,"SELECT station_id FROM charging_gun WHERE gun_id=%s",(b.gun_id,))
            cmd = a_models.JoinQueue(action="queue.join",**station,**args)
    else:
        booking = b.channel == "RESERVATION"
        table, key = ("charging_reservation","reservation_id") if booking else ("queue_record","queue_id")
        row = one(c,f"SELECT vehicle_id,gun_id,status FROM {table} WHERE {key}=%s AND user_id=%s FOR UPDATE",
                  (b.admission_id,uid))
        if b.action == "start":
            if row.pop("status")!="CHECKED_IN":
                raise HTTPException(409,"请先完成到站核验，已开单的资格不能重复使用")
            now = one(c,"SELECT NOW() t")["t"]
            oid = billing.open_order(conn,user_id=uid,channel=b.channel,admission_id=b.admission_id,at_time=now,**row)
            billing.add_readings(conn,order_id=oid,readings=[(now,Decimal("0"))])
            # 以模拟设备接受首条读数作为启动回执，随开单结果在同一事务存档。
            return dict(result("portal_charge",oid),start_receipt=f"DEMO-START-{oid}",
                        acknowledged_at=now.isoformat(),gun_id=str(row["gun_id"]))
        args = {key:b.admission_id}
        if b.action == "cancel":
            cls = a_models.CancelReservation if booking else a_models.CancelQueue
            cmd = cls(action=b.channel.lower()+".cancel",reason="车主主动取消",**args)
        else:
            cls = a_models.CheckReservation if booking else a_models.CheckQueue
            cmd = cls(action=b.channel.lower()+".check-in",method="AUTO",**args)
    record = a_operations.execute(conn,cmd,actor["username"])
    return result(record["object_type"],record["object_id"])


def settle(conn,c,actor,uid,b):
    oid = b.order_id
    row = order(c,uid,oid)
    now = one(c,"SELECT NOW() t")["t"]
    if b.action == "confirm":
        if b.coupon_id:
            one(c,"SELECT coupon_id FROM coupon WHERE coupon_id=%s AND user_id=%s FOR UPDATE",(b.coupon_id,uid))
        billing.confirm_bill(conn,order_id=oid,coupon_id=b.coupon_id,at_time=now)
    else:
        one(c,"""SELECT event_id FROM console_security_event WHERE account_id=%s AND object_type='portal_charge'
                 AND object_id=%s AND outcome='WRITE_OK'""",(actor["account_id"],str(oid)))
        if b.action == "pay":
            funds = invoice_funds(c,uid,oid)
            due = funds["payable"]-funds["paid"]
            if due<=0:
                raise HTTPException(409,"没有待支付金额，请刷新订单")
            billing.record_payment(conn,order_id=oid,channel="PORTAL_DEMO",trade_ref="DEMO-"+uuid4().hex,
                                   amount=due,at_time=now)
        else:
            if row["state"]!="ACTIVE":
                raise HTTPException(409,"订单已经结束")
            seconds = int((now-row["starts_at"]).total_seconds())
            energy = (Decimal(seconds)*min(row["max_kw"],30)/3600).quantize(Decimal(".001"),rounding=ROUND_DOWN)
            if seconds<5 or energy<=0:
                raise HTTPException(409,"模拟充电至少需要 5 秒，请稍后再结束")
            billing.add_readings(conn,order_id=oid,readings=[(now,energy)])
            billing.finish_order(conn,order_id=oid,ends_at=now)
            c.execute("""SELECT occupancy_id FROM parking_occupancy WHERE active_vehicle_id=%s AND gun_id=%s
                         AND user_id=%s AND occupied_at<=%s FOR UPDATE""",
                      (row["vehicle_id"],row["gun_id"],uid,row["starts_at"]))
            occupied = c.fetchone()
            if occupied:
                release_parking_space(conn,occupancy_id=occupied["occupancy_id"],at_time=now)
    return result("charging_order",oid)


def invoice_funds(c,uid,oid):
    return one(c,"""SELECT payable,paid,refunded,confirmed_at FROM v_b_order_funds
                  WHERE user_id=%s AND order_id=%s""",(uid,oid))


def invoice_amount(c,uid,oid):
    funds = invoice_funds(c,uid,oid)
    net = funds["paid"]-funds["refunded"]
    if not funds["confirmed_at"] or funds["paid"]<funds["payable"] or net<=0:
        raise HTTPException(409,"仅已确认、足额支付且退款后实收大于零的订单可申请发票")
    return net


def admin(c,b):
    if b.action=="account":
        owner = b.kind=="OWNER"
        sql = ("SELECT user_id FROM `user` WHERE user_id=%s AND user_status='ACTIVE'" if owner else
               "SELECT enterprise_id FROM enterprise_customer WHERE enterprise_id=%s AND status='ACTIVE'")
        one(c,sql+" FOR SHARE",(b.subject_id,))
        c.execute("""INSERT INTO console_account(username,password_hash,role,owner_id,enterprise_id,enabled)
                     VALUES(%s,%s,%s,%s,%s,1)""",
                  (b.username,password_hash(b.password),b.kind,b.subject_id if owner else None,None if owner else b.subject_id))
        return result("console_account",c.lastrowid)


def reply(c,b,aid):
    req = one(c,"""SELECT r.kind,r.order_id,a.owner_id FROM customer_request r JOIN console_account a
                   USING(account_id) WHERE request_id=%s AND status='PENDING' FOR UPDATE OF r""",(b.request_id,))
    amount = number = None
    if b.approve and req["kind"]=="INVOICE":
        order(c,req["owner_id"],req["order_id"])
        amount = invoice_amount(c,req["owner_id"],req["order_id"])
        number = "SAMPLE-"+uuid4().hex[:16].upper()
    c.execute("""UPDATE customer_request SET handled_by=%s,handled_at=NOW(),status=%s,reply=%s,
                 invoice_no=%s,invoice_amount=%s WHERE request_id=%s""",
              (aid,"DONE" if b.approve else "REJECTED",b.reply,number,amount,b.request_id))
    return result("customer_request",b.request_id)


def cards(c,b):
    if len(set(b.assignments))!=len(b.assignments):
        raise HTTPException(422,"同一车辆只能勾选一次")
    for assignment in sorted(b.assignments):
        row = one(c,"""SELECT fv.card_no,fv.card_disabled_at FROM fleet_vehicle fv
               JOIN vehicle v USING(vehicle_id) JOIN `user` u USING(user_id)
               WHERE fv.fleet_vehicle_id=%s AND fv.fleet_id=%s AND fv.status='ACTIVE'
               AND v.vehicle_status='ACTIVE' AND u.user_status='ACTIVE' FOR UPDATE""",(assignment,b.fleet_id))
        enabled = row["card_no"] and not row["card_disabled_at"]
        if b.action=="issue":
            if enabled:
                raise HTTPException(409,"所选车辆中有已开卡车辆，请仅选择未开卡或已停卡车辆")
            c.execute("""UPDATE fleet_vehicle SET card_no=%s,card_issued_at=NOW(),card_disabled_at=NULL
                         WHERE fleet_vehicle_id=%s""",("CF-"+uuid4().hex,assignment))
        else:
            if not enabled:
                raise HTTPException(409,"请仅选择已开卡且尚未停卡的车辆")
            c.execute("UPDATE fleet_vehicle SET card_disabled_at=NOW() WHERE fleet_vehicle_id=%s",(assignment,))
    return result("fleet",b.fleet_id)


def membership(conn,c,b,aid,uid=None):
    from app.services.fleet_service import add_vehicle_to_fleet, remove_vehicle_from_fleet
    if b.action=="apply":
        one(c,"""SELECT vehicle_id FROM vehicle WHERE vehicle_id=%s AND user_id=%s
                 AND vehicle_status='ACTIVE' FOR UPDATE""",(b.vehicle_id,uid))
        one(c,"""SELECT fleet_id FROM fleet f JOIN enterprise_customer e USING(enterprise_id)
                 WHERE fleet_id=%s AND enterprise_name=%s AND f.status='ACTIVE' AND e.status='ACTIVE'
                 FOR SHARE""",(b.fleet_id,b.enterprise_name))
        c.execute("SELECT 1 FROM fleet_vehicle WHERE vehicle_id=%s AND status='ACTIVE' FOR UPDATE",(b.vehicle_id,))
        if c.fetchone():
            raise HTTPException(409,"该车辆已加入车队")
        c.execute("INSERT INTO fleet_application(fleet_id,vehicle_id,user_id) VALUES(%s,%s,%s)",(b.fleet_id,b.vehicle_id,uid))
        return result("fleet_application",c.lastrowid)
    if b.action=="remove":
        v = one(c,"""SELECT vehicle_id FROM fleet_vehicle WHERE fleet_vehicle_id=%s AND fleet_id=%s
                     AND status='ACTIVE' FOR UPDATE""",(b.fleet_vehicle_id,b.fleet_id))
        c.execute("SELECT 1 FROM charging_order WHERE vehicle_id=%s AND state='ACTIVE' FOR UPDATE",(v["vehicle_id"],))
        if c.fetchone():
            raise HTTPException(409,"请等车辆结束充电后再移出车队")
        remove_vehicle_from_fleet(conn,fleet_id=b.fleet_id,**v)
        c.execute("""UPDATE fleet_vehicle SET card_disabled_at=NOW() WHERE fleet_vehicle_id=%s
                     AND card_no IS NOT NULL AND card_disabled_at IS NULL""",(b.fleet_vehicle_id,))
        return result("fleet_vehicle",b.fleet_vehicle_id)
    if b.action=="withdraw":
        one(c,"""SELECT application_id FROM fleet_application WHERE application_id=%s AND user_id=%s
                 AND status='PENDING' FOR UPDATE""",(b.application_id,uid))
        state = "CANCELLED"
    else:
        row = one(c,"""SELECT vehicle_id,user_id FROM fleet_application WHERE application_id=%s AND fleet_id=%s
                       AND status='PENDING' FOR UPDATE""",(b.application_id,b.fleet_id))
        state = "REJECTED"
        if b.action=="accept":
            one(c,"""SELECT vehicle_id FROM vehicle JOIN `user` USING(user_id) WHERE vehicle_id=%s
                     AND user_id=%s AND user_status='ACTIVE' FOR UPDATE""",(row["vehicle_id"],row["user_id"]))
            c.execute("SELECT 1 FROM fleet_vehicle WHERE vehicle_id=%s AND status='ACTIVE' FOR UPDATE",(row["vehicle_id"],))
            if c.fetchone():
                raise HTTPException(409,"该车已入队，请车主先核对当前归属")
            add_vehicle_to_fleet(conn,vehicle_id=row["vehicle_id"],fleet_id=b.fleet_id)
            state = "APPROVED"
    c.execute("UPDATE fleet_application SET status=%s,handled_at=NOW(),handled_by=%s WHERE application_id=%s",
              (state,aid,b.application_id))
    return result("fleet_application",b.application_id)


def execute(conn,c,actor,profile,b):
    aid = actor["account_id"]
    action = b.action
    if action in {"arrive","start","finish","pay"} and not demo():
        raise HTTPException(403,"模拟到站、充电及支付仅在演示环境开放")
    if action=="account":
        return admin(c,b)
    if action=="reply":
        return reply(c,b,aid)
    if actor["role"]=="ENTERPRISE":
        fleet(c,profile["enterprise_id"],b.fleet_id)
        if action=="reconcile":
            start = datetime.strptime(b.month,"%Y-%m")
            end = (start+timedelta(days=32)).replace(day=1)
            if one(c,"SELECT CURDATE() today")["today"] < end.date():
                raise HTTPException(409,"请等账期结束后再确认月账")
            summary = repo.fetch_fleet_monthly_bill_summary(conn,fleet_id=b.fleet_id,period_start=start,period_end=end)
            if not summary["order_count"]:
                raise HTTPException(409,"本月没有已确认账单")
            if b.summary_hash!=fingerprint(summary):
                raise HTTPException(409,"月账已变化，请刷新并重新核对金额")
            c.execute("""INSERT INTO fleet_reconciliation(fleet_id,month_start,account_id,order_count,
                         payable_amount,paid_amount,refund_amount,summary_hash) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                      (b.fleet_id,start,aid,summary["order_count"],summary["payable_amount"],
                       summary["paid_amount"],summary["refund_amount"],b.summary_hash))
            return result("fleet_reconciliation",c.lastrowid)
        if action in {"accept","reject","remove"}:
            return membership(conn,c,b,aid)
        if action in {"issue","disable"}:
            return cards(c,b)
        if action=="limit":
            if b.effective_from.day!=1 or not 2000<=b.effective_from.year<=2099:
                raise HTTPException(422,"请选择 2000 至 2099 年的月初作为生效日")
            data = members.fleet_limit(c,b.fleet_id,b.effective_from,b.limit_amount,b.reason)
            return result("fleet_quota_record",data["quota_record_id"])
    else:
        uid = profile["user_id"]
        if action in {"apply","withdraw"}:
            return membership(conn,c,b,aid,uid)
        if action=="vehicle.bind":
            data = members.customer(conn,action,dict(user_id=uid,vehicle=b.vehicle.model_dump()))
            return result("vehicle",data["vehicle_id"])
        if action=="vehicle.unbind":
            one(c,"SELECT vehicle_id FROM vehicle WHERE user_id=%s AND vehicle_id=%s FOR UPDATE",(uid,b.vehicle_id))
            update_vehicle_operation(conn,"vehicle.status",dict(user_id=uid,vehicle_id=b.vehicle_id,target_status="DISABLED"))
            return result("vehicle",b.vehicle_id)
        if action in {"reserve","queue","arrive","cancel","start"}:
            return admission(conn,c,actor,uid,b)
        if action in {"finish","confirm","pay"}:
            return settle(conn,c,actor,uid,b)
        row = order(c,uid,b.order_id)
        if action=="invoice":
            invoice_amount(c,uid,b.order_id)
        if action=="rating" and not row["confirmed_at"]:
            raise HTTPException(409,"请在确认账单后评价")
    c.execute("""INSERT INTO customer_request(account_id,kind,order_id,fleet_id,rating,content)
                 VALUES(%s,%s,%s,%s,%s,%s)""",
              (aid,action.upper(),getattr(b,"order_id",None),getattr(b,"fleet_id",None),getattr(b,"rating",None),b.content))
    return result("customer_request",c.lastrowid)


@router.post("/commands")
def command(body: Command,request: Request,actor=Depends(current_principal),conn=Depends(write_connection)):
    mutation_origin(request)
    token = request.cookies.get(COOKIE,"")
    if not hmac.compare_digest(request.headers.get("x-csrf-token",""),csrf_token(token)):
        raise HTTPException(403,"页面验证已失效，请刷新后重试")
    if body.action not in ROLES.get(actor["role"],set()):
        raise HTTPException(403,"当前账号无权执行该操作")
    verify_actor(conn,actor)
    payload = body.model_dump(mode="json")
    payload["action"] = "portal."+body.action
    if "password" in payload:
        payload["password"] = hmac.digest(token.encode(),body.password.encode(),"sha256").hex()
    try:
        with conn.cursor() as c:
            profile = subject(c,actor)
            return encode(run_operation(conn,actor_id=int(actor["account_id"]),source_ip=request.client.host if request.client else "unknown",
                request_key=request.headers.get("idempotency-key",""),command=payload,
                callback=lambda: execute(conn,c,actor,profile,body)))
    except ValueError as exc:
        message = str(exc)
    except (DatabaseProcedureError,pymysql.MySQLError) as exc:
        code, detail = (exc.code,exc.detail) if isinstance(exc,DatabaseProcedureError) else (exc.args[0],None)
        if code not in (1062,1452,3819,1644,1205,1213):
            raise
        message = a_operations.database_message(code,detail)[1]
        if code==1062:
            message = {"reconcile":"本期相同金额已确认，请刷新查看对账记录","apply":"车辆已有入队申请，请先查看申请进度","invoice":"该订单已申请发票，请查看处理进度","account":"账号名称或车主已绑定，请核对账号",
                       "rating":"该订单已评价","vehicle.bind":"该车牌已登记，请核对车牌号码"}.get(body.action,message)
    failure_audit(conn,actor,request,"PORTAL_INVALID")
    raise HTTPException(409,message)

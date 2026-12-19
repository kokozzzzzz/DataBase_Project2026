"""仅在本地独立还原库执行。使用随机测试身份，保留业务凭证，结束时禁用账号。"""
from datetime import timedelta
import secrets
import re
import time
import os
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.web.main import app
from app.web.auth import password_hash
from app.database.connection import database_connection


def run():
    with database_connection() as db, db.cursor() as cur:
        cur.execute("SELECT DATABASE() db")
        if db.host not in ("localhost","127.0.0.1") or not re.fullmatch(
                r"charging_platform_portal_verify_[0-9_]+",cur.fetchone()["db"]):
            raise RuntimeError("仅允许在本地客户工作台专用隔离库执行")
        if not __debug__:
            raise RuntimeError("请启用断言运行验收脚本")
        db.autocommit(True)
        tag = "qa"+secrets.token_hex(5)
        try:
            verify(cur,tag)
        finally:
            cur.execute("UPDATE console_account SET enabled=0,auth_version=auth_version+1 WHERE username LIKE %s",(tag+"%",))


def verify(cur,tag):
    def query(sql,args=None):
        cur.execute(sql,args)
        return cur.fetchall()

    def now():
        return query("SELECT NOW() t")[0]["t"]

    def send(client,action,expected=200,key=None,**args):
        r=client.post("/api/portal/commands",json=dict(action=action,**args),
                      headers={"Idempotency-Key":key or secrets.token_hex(12)})
        assert r.status_code==expected,(action,r.status_code,r.text[:200])
        print(action,expected)
        return r.json().get("object_id")

    def get(client,path,status=200):
        r=client.get("/api/"+path)
        assert r.status_code==status,(path,r.status_code,r.text[:150])
        return r.json()

    def login(role,n,subject=None):
        username=tag+str(n)
        password=secrets.token_urlsafe(18)
        if subject:
            send(admin,"account",username=username,password=password,kind=role,subject_id=subject)
        else:
            cur.execute("INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)",
                        (username,password_hash(password),role))
        client=TestClient(app,headers={"X-Console-Request":"1"})
        r=client.post("/api/auth/login",json=dict(username=username,password=password))
        assert r.status_code==200 and r.json()["user"]["role"]==role
        client.headers["X-CSRF-Token"]=r.json()["csrf_token"]
        return client

    admin=login("ADMIN",0)
    get(admin,"portal/home")
    get(login("VIEWER",1),"portal/home",403)
    users = query("""SELECT u.user_id,v.vehicle_id FROM vehicle v JOIN `user` u USING(user_id)
        WHERE user_status='ACTIVE' AND real_name_status='VERIFIED' AND balance>=5 AND vehicle_status='ACTIVE'
          AND NOT EXISTS (SELECT 1 FROM parking_occupancy o WHERE o.active_vehicle_id=v.vehicle_id)
          AND NOT EXISTS (SELECT 1 FROM charging_reservation r WHERE r.user_id=u.user_id AND r.ends_at>NOW())
          AND NOT EXISTS (SELECT 1 FROM queue_record q WHERE q.user_id=u.user_id AND q.status IN ('WAITING','CALLED','CHECKED_IN'))
        AND NOT EXISTS (SELECT 1 FROM console_account a WHERE a.owner_id=u.user_id) ORDER BY v.vehicle_id""")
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

    orgs=query("""SELECT e.enterprise_id,f.fleet_id,fv.fleet_vehicle_id FROM enterprise_customer e
       JOIN fleet f USING(enterprise_id) JOIN fleet_vehicle fv USING(fleet_id)
       JOIN vehicle v USING(vehicle_id) JOIN `user` u USING(user_id)
       WHERE e.status='ACTIVE' AND f.status='ACTIVE' AND fv.status='ACTIVE'
       AND v.vehicle_status='ACTIVE' AND u.user_status='ACTIVE' AND fv.card_no IS NULL ORDER BY fleet_vehicle_id""")
    x,y=orgs[0],next(r for r in orgs if r["enterprise_id"]!=orgs[0]["enterprise_id"])
    users=[u for u in users if not query("SELECT 1 FROM fleet_vehicle WHERE status='ACTIVE' AND card_disabled_at IS NOT NULL AND vehicle_id="+str(u["vehicle_id"]))]
    a,b=users[:2]
    owner=login("OWNER",2,a["user_id"])
    other=login("OWNER",3,b["user_id"])
    company=login("ENTERPRISE",4,x["enterprise_id"])
    rival=login("ENTERPRISE",5,y["enterprise_id"])
    for client in (owner,other,company,rival):
        get(client,"resources/orders",403)
        get(client,"overview",403)
        get(client,"a/options",403)
        get(client,"portal/home")
    assert owner.post("/api/portal/commands",json=dict(action="pay",order_id=1),
                      headers={"X-CSRF-Token":"invalid"}).status_code==403
    assert owner.post("/api/a/commands",json=dict(action="queue.call-next",station_id=1)).status_code==403
    send(owner,"issue",403,fleet_id=x["fleet_id"],assignments=[x["fleet_vehicle_id"]])
    send(company,"pay",403,order_id=1)
    send(owner,"pay",422,order_id=1,user_id=b["user_id"])
    send(other,"vehicle.unbind",404,vehicle_id=a["vehicle_id"])
    car=send(owner,"vehicle.bind",vehicle=dict(plate=tag,model="EV",battery_capacity_kwh=50,
             max_charging_power_kw=80,fast_charge_supported=True))
    company_name=get(company,"portal/home")["profile"]["enterprise_name"]
    apply_args=dict(vehicle_id=car,fleet_id=x["fleet_id"],enterprise_name=company_name)
    rid=send(owner,"apply",**apply_args)
    send(other,"withdraw",404,application_id=rid)
    send(owner,"withdraw",application_id=rid)
    rid=send(owner,"apply",**apply_args)
    send(rival,"accept",404,application_id=rid,fleet_id=x["fleet_id"])
    send(company,"accept",application_id=rid,fleet_id=x["fleet_id"])
    path="portal/fleet/"+str(x["fleet_id"])+"?month="+now().strftime("%Y-%m")
    assigned=next(v for v in get(company,path)["drivers"] if str(v["vehicle_id"])==car)
    time.sleep(1)
    send(company,"remove",fleet_vehicle_id=assigned["fleet_vehicle_id"],fleet_id=x["fleet_id"])
    send(owner,"vehicle.unbind",vehicle_id=car)
    target=x["fleet_id"]
    month=(now()+timedelta(days=65)).strftime("%Y-%m")
    path=f"portal/fleet/{target}?month={month}"
    get(rival,path,404)
    get(owner,path,403)
    data=get(company,path)
    print("summary",list(data["summary"]))
    assert "plate_ciphertext" not in str(data)
    good=[x["fleet_vehicle_id"]]
    send(rival,"issue",404,fleet_id=target,assignments=good)
    send(company,"issue",404,fleet_id=target,assignments=good+[y["fleet_vehicle_id"]])
    assert not get(company,path)["drivers"][0]["card_no"]
    key=secrets.token_hex(12)
    for _ in range(2):
        send(company,"issue",key=key,fleet_id=target,assignments=good)
    send(company,"disable",fleet_id=target,assignments=good)
    from app.services.charging_service import check_fleet_balance, ChargingError
    vehicle_id=query("SELECT vehicle_id FROM fleet_vehicle WHERE fleet_vehicle_id="+str(good[0]))[0]["vehicle_id"]
    try:
        check_fleet_balance(cur.connection,vehicle_id,now())
    except ChargingError as error:
        assert "停用" in str(error)
    else:
        raise AssertionError("已停用的企业卡不应允许开单")
    send(company,"issue",fleet_id=target,assignments=good)
    send(company,"price",fleet_id=target,content="申请车队折扣")
    if not data["quota"]:
        send(company,"limit",fleet_id=target,effective_from=month+"-01",limit_amount="500",reason="测试")
    assert get(company,path)["quota"]
    send(rival,"reconcile",404,fleet_id=target,month=month,summary_hash="0"*64)
    send(company,"reconcile",409,fleet_id=target,month=month,summary_hash="0"*64)
    vehicle=a["vehicle_id"]
    gun=guns[0]["gun_id"]
    ref=send(owner,"queue",vehicle_id=vehicle,gun_id=gun)
    send(other,"cancel",404,channel="QUEUE",admission_id=ref)
    send(owner,"cancel",channel="QUEUE",admission_id=ref)
    start=now()
    rid=send(owner,"reserve",vehicle_id=vehicle,gun_id=gun,starts_at=start.isoformat(),
             ends_at=(start+timedelta(minutes=30)).isoformat())
    args=dict(channel="RESERVATION",admission_id=rid)
    with patch.dict(os.environ,CHARGEFLOW_DEMO="0"):
        send(owner,"arrive",403,**args)
    send(owner,"arrive",**args)
    oid=send(owner,"start",**args)
    send(owner,"start",409,**args)
    get(other,"portal/orders/"+oid,404)
    send(other,"finish",404,order_id=oid)
    send(other,"report",404,order_id=oid,content="跨用户")
    time.sleep(6)
    # 在同一笔订单上测试断连及差额复核，回滚分支后继续验证正常结束。
    from app.services import charging_service
    with database_connection() as branch:
        try:
            end=now()
            last=end-timedelta(seconds=1)
            charging_service.add_readings(branch,order_id=int(oid),readings=[(last,"0.025")])
            temp=charging_service.finish_order(branch,order_id=int(oid),ends_at=end,disconnected=True)
            assert temp["state"]=="REVIEW" and float(temp["provisional_kwh"])==0.025
            with branch.cursor() as cursor:
                cursor.execute("SELECT * FROM v_charge_review WHERE order_id=%s",(oid,))
                assert cursor.fetchone()["last_read_at"]==last
            billed=charging_service.finish_order(branch,order_id=int(oid),ends_at=end,
                  reviewed_readings=[(end,"0.030")],review_note="核对设备恢复后补传的表读数")
            assert billed["state"]=="BILLED"
            print("disconnect and review PASS")
        finally:
            branch.rollback()
    send(owner,"finish",order_id=oid)
    assert any(r["order_id"]==oid for r in get(owner,"portal/home")["alerts"])
    send(owner,"confirm",order_id=oid)
    send(owner,"pay",order_id=oid)
    send(owner,"pay",409,order_id=oid)
    detail=get(owner,"portal/orders/"+oid)
    assert detail["paid"]==detail["payable"] and detail["fees"] and len(detail["readings"])==2
    send(owner,"report",order_id=oid,content="测试报障")
    send(owner,"rating",order_id=oid,content="服务评价",rating=5)
    inv=send(owner,"invoice",order_id=oid,content="个人")
    send(owner,"invoice",409,order_id=oid,content="重复")
    send(admin,"reply",request_id=inv,approve=True,reply="已处理")
    assert get(owner,"portal/home")["requests"][0]["invoice_no"]
    def service(client,action,status=200,**body):
        r=client.post("/api/service/commands",headers={"Idempotency-Key":secrets.token_hex(12)},
                      json=dict(action=action,**body))
        assert r.status_code==status,(action,r.status_code,r.text[:170])
        print("service",action,status)
        return r.json().get("object_id")

    tech=login("MAINTENANCE",6)
    finance=login("FINANCE",7)
    member=login("MEMBERSHIP",8)
    station=login("STATION",9)
    def notice(action,**args):
        r=admin.post("/api/a/commands",headers={"Idempotency-Key":secrets.token_hex(12)},json=dict(action=action,**args))
        assert r.status_code==200,r.text[:200]
        return r.json()

    sid=guns[0]["station_id"]
    begin=now()+timedelta(days=1)
    window=dict(starts_at=begin.isoformat(),ends_at=(begin+timedelta(minutes=45)).isoformat())
    ref=send(owner,"reserve",gun_id=gun,vehicle_id=vehicle,**window)
    payload=dict(station_id=sid,gun_id=gun,reason="测试计划",**window)
    service(owner,"outage",403,**payload)
    plan=service(station,"outage",**payload)
    service(station,"outage",409,**dict(payload,gun_id=None))
    def snapshot():
        plans=get(station,f"service/outages/{sid}")["plans"]
        return next(r["revision"] for r in plans if r["outage_plan_id"]==plan)
    original=dict(payload,outage_plan_id=plan,revision=snapshot(),reason="更新停运原因")
    service(station,"outage",**original)
    service(station,"outage",409,**original)
    nid=notice("notice.create",station_id=sid,notice_type="OUTAGE_TARGETED",severity="WARNING",
               title="隔离库停运测试",content="请改约",effective_from=now().isoformat(),
               related_outage_plan_id=plan)["notice_id"]
    notice("notice.publish",notice_id=nid)
    def received(client,n):
        return any(str(r["notice_id"])==str(n) for r in get(client,"portal/home")["notices"])
    assert received(owner,nid) and not received(other,nid)
    args=dict(station_id=sid,outage_plan_id=plan,revision=snapshot())
    service(station,"complete-outage",409,**args)
    service(station,"cancel-outage",**args)
    recovery=notice("notice.recovery",original_notice_id=nid,title="恢复运营",content="停运已取消",
                    effective_from=now().isoformat())
    assert received(owner,recovery["notice_id"]) and not received(other,recovery["notice_id"])
    send(owner,"cancel",channel="RESERVATION",admission_id=ref)
    begin=now()+timedelta(seconds=3)
    plan=service(station,"outage",**dict(payload,starts_at=begin.isoformat(),
                 ends_at=(begin+timedelta(minutes=10)).isoformat()))
    time.sleep(4)
    active_gun=get(owner,"portal/home?q="+str(gun))["guns"][0]
    pile = query("SELECT p.pile_id,p.serial_no FROM charging_gun g JOIN charging_pile p USING(pile_id) WHERE g.gun_id=%s",(gun,))[0]
    assert str(active_gun["pile_id"]) == str(pile["pile_id"]) and active_gun["serial_no"] == pile["serial_no"]
    assert active_gun["gun_id"]==str(gun) and active_gun["status"]=="OUTAGE"
    service(station,"complete-outage",station_id=sid,outage_plan_id=plan,revision=snapshot())
    print("targeted outage and recovery PASS")
    options=get(tech,"facilities/options")
    device=options["piles"][0]
    target_station=next(s["station_id"] for s in options["stations"] if s["station_id"]!=device["station_id"])
    for kind in ("RETROFIT","RETIRE","MOVE"):
        payload=dict(kind=kind,pile_id=device["pile_id"],reason="设备申请测试")
        if kind=="MOVE":
            service(tech,"equipment",409,**payload,station_id=device["station_id"])
            payload["station_id"]=target_station
        application=service(tech,"equipment",**payload)
        review=dict(application_id=application,approve=True,conclusion="审核记录，不变更资产")
        service(finance,"review",403,**review)
        service(admin,"review",**review)
        service(admin,"review",409,**review)
    own=service(admin,"equipment",kind="RETROFIT",pile_id=device["pile_id"],reason="双人审核")
    service(admin,"review",403,application_id=own,approve=True,conclusion="尝试自审")
    assert not get(owner,"service/applications")["items"]
    assert len(get(tech,"service/applications")["items"])==3
    assert get(admin,"service/applications")["items"]
    cur.execute("INSERT INTO `operator`(name) VALUES(%s)",(tag,))
    rename=dict(operator_id=cur.lastrowid,name=tag+"new",previous_name=tag)
    service(station,"rename",403,**rename)
    service(admin,"rename",**rename)
    service(admin,"rename",409,**rename)
    phone="139"+str(secrets.randbelow(100000000)).zfill(8)
    service(owner,"phone",403,user_id=a["user_id"],phone=phone)
    service(member,"phone",user_id=a["user_id"],phone=phone)
    cur.execute("SELECT phone_ciphertext FROM user WHERE user_id=%s",(a["user_id"],))
    from app.services.member_operations import masked
    cipher=cur.fetchone()["phone_ciphertext"]
    assert phone.encode() not in cipher and masked("phone",cipher)==phone[:3]+"****"+phone[-4:]
    for kind in ("INVOICE_APPEAL","CHARGE","REFUND"):
        args=dict(kind=kind,order_id=oid,reason="申诉验收")
        service(other,"complaint",404,**args)
        appeal=service(owner,"complaint",**args)
        service(finance,"review",application_id=appeal,approve=False,conclusion="测试驳回")
    assert len(get(owner,"service/applications")["items"])==3
    assert not get(other,"service/applications")["items"]
    assert len(get(finance,"service/applications")["items"])>=3
    assert get(admin,"orders/"+oid)["payments"][0]["refund_status"]=="NONE"
    assert get(station,"stations/"+str(guns[0]["station_id"]))["station"]["space_count"]>=1
    assert not get(other,"portal/home")["requests"]
    cur.execute("UPDATE console_account SET enabled=0 WHERE username=%s",(tag+"2",))
    get(owner,"portal/home",401)
    # 仅调整临时连接的会话时间，验证账期结束后的对账。
    import pymysql
    connect=pymysql.connect
    def next_month(**kwargs):
        session=connect(**kwargs)
        with session.cursor() as c:
            c.execute("SET SESSION timestamp=UNIX_TIMESTAMP('2027-01-02 12:00:00')")
        return session

    month_password=secrets.token_urlsafe(24)
    with patch.object(pymysql,"connect",side_effect=next_month):
        for record in orgs:
            fid=record["fleet_id"]
            if not query(f"""SELECT 1 FROM fleet_vehicle v JOIN charging_order o USING(vehicle_id)
                WHERE v.fleet_id={fid} AND o.starts_at>=v.joined_at AND (v.left_at IS NULL OR v.left_at>o.starts_at)
                AND o.confirmed_at>='2026-12-01' AND o.confirmed_at<'2027-01-01' AND o.state='BILLED'"""):
                continue
            cur.execute("INSERT INTO console_account(username,password_hash,role,enterprise_id) VALUES(%s,%s,'ENTERPRISE',%s)",
                        (tag+"month",password_hash(month_password),record["enterprise_id"]))
            client=TestClient(app,headers={"X-Console-Request":"1"})
            response=client.post("/api/auth/login",json=dict(username=tag+"month",password=month_password))
            client.headers["X-CSRF-Token"]=response.json()["csrf_token"]
            path=f"portal/fleet/{fid}?month=2026-12"
            panel=get(client,path)
            assert panel["items"] and "vehicle_owner" not in panel["items"][0]
            args=dict(fleet_id=fid,month="2026-12",summary_hash=panel["summary_hash"])
            send(client,"reconcile",409,**dict(args,summary_hash="0"*64))
            if not any(r["summary_hash"]==panel["summary_hash"] for r in panel["history"]):
                send(client,"reconcile",**args)
            send(client,"reconcile",409,**args)
            bill=get(client,path)["history"][0]["reconciliation_id"]
            request=dict(fleet_id=fid,reconciliation_id=bill,reason="核对企业月账")
            assert admin.get("/api/service/applications").status_code==401
            admin=login("ADMIN",12)
            clerk=login("FINANCE",10)
            another=login("ENTERPRISE",11,next(o["enterprise_id"] for o in orgs if o["enterprise_id"]!=record["enterprise_id"]))
            service(another,"corporate",404,**request)
            if not query(f"SELECT 1 FROM service_application WHERE corporate_bill={int(bill)}"):
                number=service(client,"corporate",**request)
                assert get(client,"service/applications")["items"][0]["application_id"]==number
                service(clerk,"review",application_id=number,approve=True,conclusion="确认申请")
            service(client,"corporate",409,**request)
            break
        else:
            raise AssertionError("需要一笔 2026 年 12 月已确认的车队订单")
    print("PASS")

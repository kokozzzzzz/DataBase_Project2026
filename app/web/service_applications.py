"""设备、客服、价格与企业结算申请。只保存处理结论，资金仍按原始凭证登记。"""
from datetime import datetime, timedelta
from typing import Annotated, Literal


import json
import pymysql
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, model_validator

from app.database import membership_repository as repo
from app.services import tariff_service
from app.services.facility_service import FacilityError
from app.services.member_operations import protect
from .auth import current_principal, check_mutation
from .d_models import Id
from .a_models import Time
from .facility_models import Input, TariffPublish, Name
from .facilities import encode
from .operations import write_connection, verify_actor, run_operation, fingerprint, failure_audit
from .portal import one, rows, subject, fleet, order, result

router = APIRouter(prefix="/api/service", tags=["业务申请"])
Text = Annotated[str, Field(min_length=1, max_length=500)]
EQUIPMENT = ("RETROFIT","MOVE","RETIRE")
COMPLAINT = ("REFUND","CHARGE","INVOICE_APPEAL")
REVIEW = {
    "ADMIN": (*EQUIPMENT,*COMPLAINT,"TARIFF","CORPORATE"),
    "FINANCE": (*COMPLAINT,"CORPORATE"),
}


class Equipment(Input):
    action: Literal["equipment"]
    kind: Literal["RETROFIT","MOVE","RETIRE"]
    pile_id: Id
    station_id: Id | None = None
    reason: Text

    @model_validator(mode="after")
    def target(self):
        if (self.kind=="MOVE") != (self.station_id is not None):
            raise ValueError("仅迁移申请需选择目标场站")
        return self


class Complaint(Input):
    action: Literal["complaint"]
    kind: Literal["REFUND","CHARGE","INVOICE_APPEAL"]
    order_id: Id
    reason: Text


class Corporate(Input):
    action: Literal["corporate"]
    fleet_id: Id
    reconciliation_id: Id
    reason: Text


class Review(Input):
    action: Literal["review"]
    application_id: Id
    approve: bool = Field(strict=True)
    conclusion: Text


class Phone(Input):
    action: Literal["phone"]
    user_id: Id
    phone: str = Field(pattern=r"^1[3-9][0-9]{9}$")


class Rename(Input):
    action: Literal["rename"]
    operator_id: Id
    name: Name
    previous_name: Name


class Outage(Input):
    action: Literal["outage"]
    station_id: Id
    gun_id: Id | None = None
    outage_plan_id: Id | None = None
    starts_at: Time
    ends_at: Time
    reason: str = Field(min_length=1,max_length=255)
    revision: str | None = Field(default=None,pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def complete(self):
        if self.ends_at<=self.starts_at:
            raise ValueError("停运结束时间须晚于开始时间")
        if (self.outage_plan_id is None)!=(self.revision is None):
            raise ValueError("修改停运计划须先读取原计划")
        return self


class CloseOutage(Input):
    action: Literal["cancel-outage","complete-outage"]
    station_id: Id
    outage_plan_id: Id
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")


Command = Annotated[Outage | CloseOutage | Equipment | Complaint | Corporate | Review | Phone | Rename, Field(discriminator="action")]


def actor(body: Command, request: Request, user=Depends(current_principal)):
    check_mutation(request)
    allowed = {"outage":("ADMIN","STATION"),"cancel-outage":("ADMIN","STATION"),
               "complete-outage":("ADMIN","STATION"),"equipment":("ADMIN","MAINTENANCE"),"review":tuple(REVIEW),
               "phone":("ADMIN","MEMBERSHIP"),"rename":("ADMIN",),
               "complaint":("OWNER",),"corporate":("ENTERPRISE",)}
    if user["role"] not in allowed[body.action]:
        raise HTTPException(403,"当前账号无权办理该项业务")
    return user


def account(c,user):
    if user["role"] in ("OWNER","ENTERPRISE"):
        return subject(c,user)
    return {}


@router.get("/applications")
def applications(user=Depends(current_principal),conn=Depends(write_connection)):
    role = user["role"]
    allowed = REVIEW.get(role,())
    if not allowed and role not in ("OWNER","ENTERPRISE","MAINTENANCE","STATION"):
        raise HTTPException(403,"无权查看业务申请")
    verify_actor(conn,user)
    with conn.cursor() as c:
        profile = account(c,user)
        where,args = "a.applicant_id=%s",[user["account_id"]]
        if allowed:
            where,args = "a.kind IN %s",[allowed]
        if role=="ENTERPRISE":
            where += " AND f.enterprise_id=%s"
            args.append(profile["enterprise_id"])
        items = rows(c,"""SELECT a.application_id,a.kind,a.created_at,a.reason,a.status,a.conclusion,
                  a.reviewed_at,a.rule_id,a.order_id,a.pile_id,p.serial_no,s.name station,a.station_id,
                  a.tariff_snapshot,r.fleet_id,r.month_start,r.payable_amount,r.net_paid,r.reconciliation_id,
                  f.fleet_name,e.enterprise_name,a.applicant_id=%s AS own
                  FROM service_application a LEFT JOIN charging_pile p ON p.pile_id=a.pile_id
                  LEFT JOIN station s ON s.station_id=a.station_id
                  LEFT JOIN (SELECT *,paid_amount-refund_amount net_paid FROM fleet_reconciliation) r
                  ON r.reconciliation_id=a.reconciliation_id LEFT JOIN fleet f ON f.fleet_id=r.fleet_id
                  LEFT JOIN enterprise_customer e ON e.enterprise_id=f.enterprise_id WHERE """+where+
                  " ORDER BY (a.status='PENDING') DESC,a.application_id DESC LIMIT 200",
                  [user["account_id"],*args])
        for item in items:
            if item["tariff_snapshot"]:
                item["tariff_snapshot"]=json.loads(item["tariff_snapshot"])
        return encode(dict(items=items))


@router.get("/outages/{station_id}")
def outages(station_id: Id,user=Depends(current_principal),conn=Depends(write_connection)):
    if user["role"] not in ("ADMIN","STATION"):
        raise HTTPException(403,"仅场站人员可维护停运计划")
    verify_actor(conn,user)
    with conn.cursor() as c:
        plans=rows(c,"""SELECT * FROM equipment_outage_plan WHERE station_id=%s
               ORDER BY (status='SCHEDULED') DESC,starts_at DESC LIMIT 100""",(station_id,))
        for plan in plans:
            plan["revision"]=fingerprint(plan)
        guns=rows(c,"""SELECT gun_id,gun_no,serial_no FROM charging_gun JOIN charging_pile USING(pile_id)
                      WHERE charging_gun.station_id=%s ORDER BY gun_id""",(station_id,))
        return encode(dict(plans=plans,guns=guns))


def save_outage(c,b):
    one(c,"SELECT station_id FROM station WHERE station_id=%s FOR UPDATE",(b.station_id,))
    now=one(c,"SELECT NOW() t")["t"]
    if b.outage_plan_id:
        old=one(c,"""SELECT * FROM equipment_outage_plan WHERE station_id=%s AND outage_plan_id=%s
                     FOR UPDATE""",(b.station_id,b.outage_plan_id))
        if old["status"]!="SCHEDULED" or fingerprint(old)!=b.revision:
            raise HTTPException(409,"计划已变化，请刷新并重新选择")
        if b.action=="complete-outage":
            if now<=old["starts_at"]:
                raise HTTPException(409,"计划尚未开始，请选择取消")
            c.execute("""UPDATE equipment_outage_plan SET status='COMPLETED',ends_at=LEAST(ends_at,%s)
                         WHERE outage_plan_id=%s""",(now,b.outage_plan_id))
            return result("equipment_outage_plan",b.outage_plan_id)
        if old["starts_at"]<=now:
            raise HTTPException(409,"停运已经开始，如已恢复请办理结束")
        if b.action=="cancel-outage":
            c.execute("UPDATE equipment_outage_plan SET status='CANCELLED' WHERE outage_plan_id=%s",
                      (b.outage_plan_id,))
            return result("equipment_outage_plan",b.outage_plan_id)
        c.execute("""SELECT 1 FROM station_notice WHERE related_outage_plan_id=%s
                     AND status IN ('DRAFT','PUBLISHED') FOR UPDATE""",(b.outage_plan_id,))
        if c.fetchone():
            raise HTTPException(409,"已有相关公告，请先处理原公告或取消计划后重新安排")
    if b.starts_at<=now:
        raise HTTPException(422,"请选择晚于当前北京时间的停运开始时间")
    if b.gun_id:
        one(c,"SELECT gun_id FROM charging_gun WHERE station_id=%s AND gun_id=%s FOR SHARE",
            (b.station_id,b.gun_id))
    c.execute("""SELECT outage_plan_id FROM equipment_outage_plan WHERE station_id=%s AND status='SCHEDULED'
        AND (gun_id IS NULL OR %s IS NULL OR gun_id=%s) AND starts_at<%s AND ends_at>%s
        AND outage_plan_id<>%s LIMIT 1 FOR UPDATE""",
        (b.station_id,b.gun_id,b.gun_id,b.ends_at,b.starts_at,b.outage_plan_id or 0))
    conflict=c.fetchone()
    if conflict:
        raise HTTPException(409,f"与停运计划 #{conflict['outage_plan_id']} 重叠，请调整时间或充电枪")
    values=(b.gun_id,b.starts_at,b.ends_at,b.reason)
    if b.outage_plan_id:
        c.execute("""UPDATE equipment_outage_plan SET gun_id=%s,starts_at=%s,ends_at=%s,reason=%s
                     WHERE outage_plan_id=%s""",(*values,b.outage_plan_id))
        return result("equipment_outage_plan",b.outage_plan_id)
    c.execute("""INSERT INTO equipment_outage_plan(gun_id,starts_at,ends_at,reason,station_id)
                 VALUES(%s,%s,%s,%s,%s)""",(*values,b.station_id))
    return result("equipment_outage_plan",c.lastrowid)


def check_bill(conn,c,rid):
    r=one(c,"SELECT * FROM fleet_reconciliation WHERE reconciliation_id=%s FOR UPDATE",(rid,))
    start=datetime.combine(r["month_start"],datetime.min.time())
    summary=repo.fetch_fleet_monthly_bill_summary(conn,fleet_id=r["fleet_id"],period_start=start,
                                                 period_end=(start+timedelta(days=32)).replace(day=1))
    if fingerprint(summary)!=r["summary_hash"]:
        raise HTTPException(409,"月账已经变化，请重新确认最新月账后申请")


def review(conn,c,b,user):
    row=one(c,"SELECT * FROM service_application WHERE application_id=%s FOR UPDATE",(b.application_id,))
    if row["kind"] not in REVIEW[user["role"]]:
        raise HTTPException(403,"该申请须由平台管理员审核")
    if row["applicant_id"]==int(user["account_id"]):
        raise HTTPException(403,"不能审核本人提交的申请，请另一名管理员审核")
    if row["status"]!="PENDING":
        raise HTTPException(409,"申请已处理，请刷新查看结论")
    rule=None
    if b.approve and row["kind"]=="TARIFF":
        body=TariffPublish.model_validate_json(row["tariff_snapshot"])
        if body.station_id!=row["station_id"]:
            raise HTTPException(409,"申请与场站不一致，请驳回并重新提交")
        data=body.model_dump(exclude={"action"})
        rule=tariff_service.publish(conn,data)["object_id"]
    if b.approve and row["kind"]=="CORPORATE":
        check_bill(conn,c,row["reconciliation_id"])
    c.execute("""UPDATE service_application SET reviewer_id=%s,reviewed_at=NOW(),conclusion=%s,
                 status=%s,rule_id=%s WHERE application_id=%s AND status='PENDING'""",
              (user["account_id"],b.conclusion,"APPROVED" if b.approve else "REJECTED",rule,b.application_id))
    return dict(result("service_application",b.application_id),rule_id=rule)


def execute(conn,c,user,b):
    profile=account(c,user)
    if isinstance(b,(Outage,CloseOutage)):
        return save_outage(c,b)
    if b.action=="review":
        return review(conn,c,b,user)
    if b.action=="phone":
        one(c,"SELECT user_id FROM `user` WHERE user_id=%s AND user_status='ACTIVE' FOR UPDATE",(b.user_id,))
        protected=protect("phone",b.phone)
        c.execute("UPDATE `user` SET phone_ciphertext=%s,phone_hash=%s WHERE user_id=%s",
                  (protected["phone_ciphertext"],protected["phone_hash"],b.user_id))
        return result("user",b.user_id)
    if b.action=="rename":
        row=one(c,"SELECT name FROM `operator` WHERE operator_id=%s FOR UPDATE",(b.operator_id,))
        if row["name"]!=b.previous_name:
            raise HTTPException(409,"运营商名称已有变化，请刷新后重新选择")
        c.execute("UPDATE `operator` SET name=%s WHERE operator_id=%s",(b.name,b.operator_id))
        return result("operator",b.operator_id)
    if b.action=="equipment":
        pile=one(c,"SELECT station_id FROM charging_pile WHERE pile_id=%s FOR SHARE",(b.pile_id,))
        if b.kind=="MOVE":
            one(c,"SELECT station_id FROM station WHERE station_id=%s FOR SHARE",(b.station_id,))
            if pile["station_id"]==b.station_id:
                raise HTTPException(409,"迁移目标不能是设备所在场站")
    elif b.action=="complaint":
        order(c,profile["user_id"],b.order_id)
        if b.kind=="INVOICE_APPEAL":
            one(c,"""SELECT request_id FROM customer_request WHERE account_id=%s AND order_id=%s
                     AND kind='INVOICE'""",(user["account_id"],b.order_id))
        if b.kind=="REFUND":
            funds=one(c,"SELECT net_received FROM v_b_order_funds WHERE order_id=%s",(b.order_id,))
            if funds["net_received"]<=0:
                raise HTTPException(409,"该订单无可退实收金额")
    else:
        fleet(c,profile["enterprise_id"],b.fleet_id)
        one(c,"SELECT reconciliation_id FROM fleet_reconciliation WHERE reconciliation_id=%s AND fleet_id=%s",
            (b.reconciliation_id,b.fleet_id))
        check_bill(conn,c,b.reconciliation_id)
    c.execute("""INSERT INTO service_application(kind,applicant_id,reason,station_id,pile_id,order_id,reconciliation_id)
                 VALUES(%s,%s,%s,%s,%s,%s,%s)""",(getattr(b,"kind","CORPORATE"),user["account_id"],b.reason,
                 getattr(b,"station_id",None),getattr(b,"pile_id",None),getattr(b,"order_id",None),
                 getattr(b,"reconciliation_id",None)))
    return result("service_application",c.lastrowid)


@router.post("/commands")
def command(body: Command,request: Request,user=Depends(actor),conn=Depends(write_connection)):
    verify_actor(conn,user)
    data=body.model_dump(mode="json")
    data["action"]="service."+body.action
    try:
        if body.action=="phone":
            data["phone"]=protect("phone",body.phone)["phone_hash"]
        with conn.cursor() as c:
            return encode(run_operation(conn,actor_id=int(user["account_id"]),command=data,
                source_ip=request.client.host if request.client else "unknown",
                request_key=request.headers.get("idempotency-key",""),
                callback=lambda:execute(conn,c,user,body)))
    except HTTPException as exc:
        failure_audit(conn,user,request,"SERVICE_"+str(exc.status_code))
        raise
    except ValueError as exc:
        failure_audit(conn,user,request,"SERVICE_INVALID")
        raise HTTPException(exc.status if isinstance(exc,FacilityError) else 409,str(exc)) from exc
    except pymysql.MySQLError as exc:
        failure_audit(conn,user,request,"SERVICE_DB")
        if exc.args[0]!=1062:
            raise
        raise HTTPException(409,{"phone":"手机号已被使用","rename":"运营商名称已存在",
            "corporate":"该月账已申请对公结算，请查看处理进度"}.get(body.action,"已有相同记录")) from exc

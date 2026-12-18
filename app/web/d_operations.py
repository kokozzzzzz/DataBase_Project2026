"""④⑤运营工作台读写入口，复用公共会话和操作事务。"""

from datetime import date, datetime, time, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
import pymysql

from app.database.connection import database_connection
from app.database.membership_repository import fetch_fleet_monthly_bill_summary, list_target_users, list_user_vehicles
from app.services.customer_service import CustomerOperationError, change_vehicle_status
from app.services.fleet_service import FleetVehicleError, add_vehicle_to_fleet, remove_vehicle_from_fleet
from app.services.membership_service import MembershipChangeError, change_membership_level
from app.services import settlement_invoice_service as invoices
from app.services import settlement_service as reconciliation
from app.services import settlement_workflow as settlements
from app.services.targeted_coupon_service import TargetedCouponError, issue_coupons_batch

from .auth import current_principal, require_action, require_permission
from .d_models import Command, Id
from .facilities import encode
from .operations import failure_audit, run_operation, verify_actor, write_connection


router = APIRouter(prefix="/api/d-operations", tags=["D会员与结算"])
HANDLERS = {
    "membership.change": (change_membership_level, "membership_record", "membership_record_id"),
    "settlement.generate": (settlements.generate_settlement, "settlement_statement", "settlement_id"),
    "settlement.confirm": (settlements.confirm_settlement, "settlement_statement", "settlement_id"),
    "difference.record": (settlements.record_difference, "reconciliation_difference", "difference_id"),
    "difference.adjust": (reconciliation.apply_reconciliation_adjustment, "settlement_detail", "adjustment_detail_id"),
    "invoice.issue": (invoices.issue_normal_invoice, "invoice_record", "invoice_id"),
    "invoice.red": (invoices.issue_red_letter_invoice, "invoice_record", "invoice_id"),
}


def update_vehicle_operation(conn, action, args):
    user_id = args.pop("user_id")
    with conn.cursor() as cursor:
        cursor.execute("SELECT user_status FROM `user` WHERE user_id=%s FOR UPDATE", (user_id,))
        user = cursor.fetchone()
        if not user or user["user_status"] != "ACTIVE":
            raise CustomerOperationError("仅允许操作正常账户的车辆。")
        cursor.execute("SELECT user_id FROM vehicle WHERE vehicle_id=%s FOR UPDATE", (args["vehicle_id"],))
        vehicle = cursor.fetchone()
        if not vehicle or vehicle["user_id"] != user_id:
            raise CustomerOperationError("车辆不属于该用户。")
    if action == "vehicle.status":
        result = change_vehicle_status(conn, **args)
        return {**result, "object_type": "vehicle", "object_id": str(result["vehicle_id"])}
    handler = add_vehicle_to_fleet if action == "fleet.join" else remove_vehicle_from_fleet
    result = handler(conn, **args)
    return {**result, "object_type": "fleet_vehicle", "object_id": str(result["fleet_vehicle_id"])}


def operation_actor(body: Command, request: Request, user=Depends(current_principal)):
    return require_action(f"d.{body.action}")(request, user)


def execute(conn, body: Command, user):
    args = body.model_dump(exclude={"action"})
    action = body.action
    if action in {"vehicle.status", "fleet.join", "fleet.leave"}:
        return update_vehicle_operation(conn, action, args)
    if action == "coupon.issue":
        recipients = [(user_id, f"WEB-{uuid4().hex}") for user_id in args.pop("user_ids")]
        issued = issue_coupons_batch(conn, recipients=recipients, **args)
        return {"object_type": "promotion", "object_id": str(issued["promotion_id"]),
                "issued_count": issued["issued_count"]}
    if action in {"difference.confirm", "difference.record-operator"}:
        if action == "difference.confirm":
            args.update(confirming_party="PLATFORM", confirmer_name=user["username"])
        else:
            signer = args.pop("operator_signer")
            reference = args.pop("evidence_reference")
            note = args.pop("confirmation_note")
            if args["confirmation_result"] == "REJECT" and not note:
                raise reconciliation.SettlementOperationError("请填写凭证中载明的拒绝原因。")
            # confirmer_name 记录外部凭证签署人；公共审计记录实际录入的运营账号。
            args.update(confirming_party="OPERATOR", confirmer_name=signer,
                        confirmation_note=f"外部确认凭证：{reference}" + (f"\n{note}" if note else ""))
        result = reconciliation.confirm_reconciliation_difference(conn, **args)
        return {**result, "object_type": "reconciliation_confirmation", "object_id": str(result["confirmation_id"])}
    handler, object_type, id_field = HANDLERS[action]
    result = handler(conn, **args)
    return {**result, "object_type": object_type, "object_id": str(result[id_field])}


@router.post("/commands")
def command(body: Command, request: Request, user=Depends(operation_actor), conn=Depends(write_connection)):
    try:
        verify_actor(conn, user)
        return encode(run_operation(
            conn, actor_id=int(user["account_id"]), source_ip=request.client.host if request.client else "unknown",
            request_key=request.headers.get("idempotency-key", ""), command=body.model_dump(mode="json"),
            callback=lambda: execute(conn, body, user),
        ))
    except (TargetedCouponError, CustomerOperationError, FleetVehicleError, MembershipChangeError,
            reconciliation.SettlementOperationError, invoices.SettlementInvoiceError) as exc:
        failure_audit(conn, user, request, "D_OPERATION_REJECTED")
        raise HTTPException(409, detail={"code": "D_OPERATION_REJECTED", "message": str(exc)}) from exc
    except pymysql.MySQLError as exc:
        failure_audit(conn, user, request, f"DATABASE_{exc.args[0]}")
        if exc.args[0] in (1062, 1264, 1452, 3819, 1644, 1205, 1213):
            raise HTTPException(409, detail={"code": "DATABASE_CONFLICT", "message": "数据或状态冲突，请刷新后核对重试"}) from exc
        raise


@router.get("/promotions", dependencies=[Depends(require_permission("members"))])
def active_promotions():
    with database_connection() as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION READ ONLY")
        cursor.execute("""SELECT p.promotion_id, p.promotion_name, p.valid_to, p.discount_type, p.discount_value,
                                 p.minimum_spend, p.applicability_scope, p.per_user_limit, p.total_quantity,
                                 (SELECT COUNT(*) FROM coupon c WHERE c.promotion_id=p.promotion_id) AS issued_count,
                                 (SELECT COUNT(*) FROM coupon c JOIN coupon_redemption r ON r.coupon_id=c.coupon_id
                                  WHERE c.promotion_id=p.promotion_id) AS redeemed_count
                          FROM promotion p WHERE p.status='ACTIVE' AND p.valid_from<=CURRENT_TIMESTAMP AND p.valid_to>CURRENT_TIMESTAMP
                          ORDER BY p.promotion_id DESC LIMIT 100""")
        return encode({"items": list(cursor.fetchall())})


@router.get("/target-users", dependencies=[Depends(require_permission("members"))])
def target_users(level_id: Id | None = None, registered_start: date | None = None,
                 registered_end: date | None = None):
    if registered_start and registered_end and registered_start >= registered_end:
        raise HTTPException(422, "注册截止日期必须晚于开始日期")
    with database_connection() as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION READ ONLY")
        rows = list_target_users(conn, level_id=level_id,
                                 registered_start=datetime.combine(registered_start,time.min) if registered_start else None,
                                 registered_end=datetime.combine(registered_end,time.min) if registered_end else None)
        return encode({"items": [{key: row[key] for key in ("user_id","level_name","registered_at")} for row in rows]})


@router.get("/members/{user_id}", dependencies=[Depends(require_permission("members"))])
def member_detail(user_id: Id):
    with database_connection() as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION READ ONLY")
        cursor.execute("""SELECT u.user_id,u.user_status,u.real_name_status,u.level_id,u.balance,m.level_name
                          FROM `user` u LEFT JOIN membership_level m ON m.level_id=u.level_id
                          WHERE u.user_id=%s""", (user_id,))
        member = cursor.fetchone()
        if member is None:
            raise HTTPException(404, "未找到用户")
        vehicles = list_user_vehicles(conn, user_id=user_id, vehicle_status=None, limit=100)
        if vehicles:
            ids = [v["vehicle_id"] for v in vehicles]
            cursor.execute("SELECT fv.vehicle_id,fv.fleet_id,f.fleet_name FROM fleet_vehicle fv "
                           "JOIN fleet f ON f.fleet_id=fv.fleet_id WHERE fv.status='ACTIVE' AND fv.vehicle_id IN ("
                           + ",".join(["%s"] * len(ids)) + ")", ids)
            by_vehicle = {row["vehicle_id"]: row for row in cursor.fetchall()}
            for vehicle in vehicles:
                vehicle.update(by_vehicle.get(vehicle["vehicle_id"], {}))
        cursor.execute("SELECT mr.membership_record_id,ml.level_name,mr.change_type,mr.effective_at,mr.change_reason "
                       "FROM membership_record mr JOIN membership_level ml ON ml.level_id=mr.level_id "
                       "WHERE mr.user_id=%s ORDER BY mr.effective_at DESC,mr.membership_record_id DESC LIMIT 20", (user_id,))
        history = list(cursor.fetchall())
        cursor.execute("SELECT c.coupon_id,p.promotion_name,c.status,c.valid_to FROM coupon c "
                       "JOIN promotion p ON p.promotion_id=c.promotion_id WHERE c.user_id=%s ORDER BY c.coupon_id DESC LIMIT 20", (user_id,))
        coupons = list(cursor.fetchall())
        cursor.execute("""SELECT f.order_id,s.name AS station_name,f.payable,f.net_received,ss.statement_no
                          FROM v_b_order_funds f JOIN station s ON s.station_id=f.station_id
                          LEFT JOIN settlement_detail d ON d.base_order_id=f.order_id
                          LEFT JOIN settlement_statement ss ON ss.settlement_id=d.settlement_id
                          WHERE f.user_id=%s ORDER BY f.starts_at DESC,f.order_id DESC LIMIT 20""", (user_id,))
        return encode({"member": member, "vehicles": vehicles, "history": history, "coupons": coupons, "orders": list(cursor.fetchall())})


@router.get("/member-options", dependencies=[Depends(require_permission("members"))])
def member_options():
    with database_connection() as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION READ ONLY")
        cursor.execute("SELECT level_id,level_name FROM membership_level WHERE status='ACTIVE' ORDER BY sort_order,level_id LIMIT 100")
        levels = list(cursor.fetchall())
        cursor.execute("SELECT f.fleet_id,f.fleet_name,e.enterprise_name FROM fleet f JOIN enterprise_customer e "
                       "ON e.enterprise_id=f.enterprise_id WHERE f.status='ACTIVE' AND e.status='ACTIVE' ORDER BY f.fleet_id DESC LIMIT 100")
        return encode({"levels": levels, "fleets": list(cursor.fetchall())})


@router.get("/fleets/{fleet_id}/summary", dependencies=[Depends(require_permission("members"))])
def fleet_summary(fleet_id: Id, period_start: date, period_end: date):
    if not timedelta(0) < period_end - period_start <= timedelta(days=366):
        raise HTTPException(422, "账期须为 1 至 366 天，截止日不计入")
    with database_connection() as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION READ ONLY")
        cursor.execute("SELECT 1 FROM fleet WHERE fleet_id=%s", (fleet_id,))
        if cursor.fetchone() is None:
            raise HTTPException(404, "未找到车队")
        return encode(fetch_fleet_monthly_bill_summary(conn, fleet_id=fleet_id,
                      period_start=datetime.combine(period_start, time.min), period_end=datetime.combine(period_end, time.min)))


@router.get("/settlement-options", dependencies=[Depends(require_permission("settlements"))])
def settlement_options():
    with database_connection() as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION READ ONLY")
        cursor.execute("SELECT s.station_id,s.name AS station_name,s.operator_id,o.name AS operator_name "
                       "FROM station s JOIN `operator` o ON o.operator_id=s.operator_id ORDER BY s.station_id DESC LIMIT 100")
        return encode({"stations": list(cursor.fetchall())})


@router.get("/settlements/{settlement_id}", dependencies=[Depends(require_permission("settlements"))])
def settlement_detail(settlement_id: Id):
    with database_connection() as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION READ ONLY")
        cursor.execute("SELECT * FROM v_settlement_statement_summary WHERE settlement_id=%s", (settlement_id,))
        statement = cursor.fetchone()
        if not statement:
            raise HTTPException(404, "未找到结算单")
        result = {"statement": statement, "truncated": []}
        queries = {
            "details": """SELECT settlement_detail_id, order_id, detail_type, event_at, order_payable_amount,
                                  success_paid_amount, total_refunded_amount, detail_discount_amount,
                                  adjustment_amount, detail_payable_amount
                           FROM v_settlement_order_detail WHERE settlement_id=%s
                           ORDER BY settlement_detail_id DESC LIMIT 101""",
            "differences": """SELECT rd.difference_id, rd.order_id, rd.difference_type, rd.difference_value,
                                      rd.difference_unit, rd.status, rd.description, rd.adjustment_detail_id,
                                      platform.confirmation_result AS platform_result,
                                      operator_confirm.confirmation_result AS operator_result
                               FROM reconciliation_difference rd
                               LEFT JOIN reconciliation_confirmation platform ON platform.confirmation_id=(
                                   SELECT c.confirmation_id FROM reconciliation_confirmation c
                                   WHERE c.difference_id=rd.difference_id AND c.confirming_party='PLATFORM'
                                   ORDER BY c.confirmation_id DESC LIMIT 1)
                               LEFT JOIN reconciliation_confirmation operator_confirm ON operator_confirm.confirmation_id=(
                                   SELECT c.confirmation_id FROM reconciliation_confirmation c
                                   WHERE c.difference_id=rd.difference_id AND c.confirming_party='OPERATOR'
                                   ORDER BY c.confirmation_id DESC LIMIT 1)
                               WHERE rd.settlement_id=%s ORDER BY rd.difference_id DESC LIMIT 101""",
            "invoices": """SELECT invoice_id, original_invoice_id, invoice_number, invoice_type,
                                  invoice_amount, status, issued_at
                           FROM invoice_record WHERE settlement_id=%s ORDER BY invoice_id DESC LIMIT 101""",
        }
        for name, sql in queries.items():
            cursor.execute(sql, (settlement_id,))
            rows = list(cursor.fetchall())
            result[name] = rows[:100]
            if len(rows) > 100:
                result["truncated"].append(name)
        return encode(result)

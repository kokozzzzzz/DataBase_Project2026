"""④⑤运营工作台读写入口，复用公共会话和操作事务。"""

from datetime import date, datetime, time, timedelta
from uuid import uuid4

from app.database import membership_repository as membership
from app.services import member_operations as members
from app.services.coupon_service import CouponOperationError
from fastapi import Query, APIRouter, Depends, HTTPException, Request
import pymysql

from app.database.connection import database_connection
from app.database.membership_repository import fetch_fleet_monthly_bill_summary, list_target_users, list_user_vehicles
from app.services.customer_service import CustomerOperationError, change_vehicle_status
from app.services.fleet_service import FleetVehicleError, add_vehicle_to_fleet, remove_vehicle_from_fleet
from app.services.membership_service import MembershipChangeError, change_membership_level
from app.services import settlement_invoice_service as invoices
from app.services import settlement_service as reconciliation
from app.services import settlement_review
from app.services import settlement_evidence as proofs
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
        if args.get("target_status") == "DISABLED":
            members.check_unbind(cursor, args["vehicle_id"])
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
    if action in ("customer.register", "customer.verify", "vehicle.bind"):
        result = members.customer(conn, action, args)
        kind = "vehicle" if action == "vehicle.bind" else "user"
        return dict(result, object_type=kind, object_id=str(result[kind + "_id"]))
    if action == "vehicle.unbind":
        return update_vehicle_operation(conn, "vehicle.status", dict(args, target_status="DISABLED"))
    if action.startswith("promotion."):
        with conn.cursor() as cur:
            result = members.promotion(cur, action, args, int(user["account_id"]))
        return dict(result, object_type="promotion", object_id=str(result["promotion_id"]))
    if action == "fleet.limit":
        with conn.cursor() as cur:
            result = members.fleet_limit(cur, **args)
        return dict(result, object_type="fleet_quota_record", object_id=str(result["quota_record_id"]))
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
    if action == "settlement.compare":
        result = settlement_review.compare(conn, int(user["account_id"]), **args)
        return dict(result, object_type="settlement_comparison", object_id=str(result["comparison_id"]))
    if action in ("difference.adjust", "difference.review"):
        handler = settlement_review.submit if action == "difference.adjust" else settlement_review.review
        result = handler(conn, int(user["account_id"]), **args)
        return dict(result, object_type="settlement_adjustment_request", object_id=str(result["request_id"]))
    if action == "settlement.evidence":
        result = proofs.record(conn, **args, recorded_by=int(user["account_id"]))
        return dict(result, object_type="settlement_evidence", object_id=str(result["evidence_id"]))
    if action == "invoice.issue":
        args.pop("buyer_type")
        tax = args.pop("tax_number")
        if tax:
            args["tax_number_ciphertext"] = members.protect("tax_number", tax.upper())["tax_number_ciphertext"]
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
    except (CouponOperationError, TargetedCouponError, CustomerOperationError, FleetVehicleError, MembershipChangeError,
            reconciliation.SettlementOperationError, invoices.SettlementInvoiceError) as exc:
        failure_audit(conn, user, request, "D_OPERATION_REJECTED")
        raise HTTPException(409, detail={"code": "D_OPERATION_REJECTED", "message": str(exc)}) from exc
    except pymysql.MySQLError as exc:
        failure_audit(conn, user, request, f"DATABASE_{exc.args[0]}")
        if exc.args[0] == 1062:
            for index, message in (("uk_pending_difference", "该差异已有待审核调整申请，请等待管理员处理"),
                                   ("uk_invoice_number", "该发票号码已登记，请核对原票或更换号码"),
                                   ("uk_evidence_reference", "该方凭证编号已登记，请勿重复录入"),
                                   ("uk_user_phone_hash", "该手机号已注册，请查找已有用户"),
                                   ("uk_vehicle_plate_hash", "该车牌已登记，请核对车辆归属或重新启用原车辆")):
                if index in str(exc):
                    raise HTTPException(409, detail={"code": "DUPLICATE", "message": message}) from exc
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
        cursor.execute("""SELECT u.phone_ciphertext,u.user_id,u.user_status,u.real_name_status,u.level_id,u.balance,m.level_name
                          FROM `user` u LEFT JOIN membership_level m ON m.level_id=u.level_id
                          WHERE u.user_id=%s""", (user_id,))
        member = cursor.fetchone()
        if member is None:
            raise HTTPException(404, "未找到用户")
        member["phone_masked"] = members.masked("phone", member.pop("phone_ciphertext"))
        vehicles = list_user_vehicles(conn, user_id=user_id, vehicle_status=None, limit=100)
        if vehicles:
            ids = [v["vehicle_id"] for v in vehicles]
            cursor.execute("SELECT fv.vehicle_id,fv.fleet_id,f.fleet_name FROM fleet_vehicle fv "
                           "JOIN fleet f ON f.fleet_id=fv.fleet_id WHERE fv.status='ACTIVE' AND fv.vehicle_id IN ("
                           + ",".join(["%s"] * len(ids)) + ")", ids)
            by_vehicle = {row["vehicle_id"]: row for row in cursor.fetchall()}
            cursor.execute("SELECT vehicle_id,plate_ciphertext FROM vehicle WHERE vehicle_id IN %s", (ids,))
            for v in cursor.fetchall():
                by_vehicle.setdefault(v["vehicle_id"], {})["plate_masked"] = members.masked("plate", v["plate_ciphertext"])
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
            "comparisons": """SELECT c.* FROM settlement_comparison c JOIN settlement_detail d USING(settlement_detail_id)
                              WHERE d.settlement_id=%s ORDER BY comparison_id DESC LIMIT 101""",
            "adjustments": """SELECT r.* FROM settlement_adjustment_request r JOIN reconciliation_difference d USING(difference_id)
                              WHERE d.settlement_id=%s ORDER BY request_id DESC LIMIT 101""",
            "incoming_requests": """SELECT request_id,difference_id,adjustment_amount FROM settlement_adjustment_request
                                    WHERE target_settlement_id=%s AND status='PENDING' LIMIT 101""",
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
            "invoices": """SELECT invoice_id, original_invoice_id, invoice_number, invoice_type, invoice_title,
                                  tax_number_ciphertext, invoice_amount, status, issued_at
                           FROM invoice_record WHERE settlement_id=%s ORDER BY invoice_id DESC LIMIT 101""",
        }
        for name, sql in queries.items():
            cursor.execute(sql, (settlement_id,))
            rows = list(cursor.fetchall())
            result[name] = rows[:100]
            if len(rows) > 100:
                result["truncated"].append(name)
        cursor.execute("""SELECT evidence_version,COALESCE(evidence_from,generated_at) AS earliest
                          FROM settlement_statement WHERE settlement_id=%s""", (settlement_id,))
        version = cursor.fetchone()
        result["evidence_version"] = version["evidence_version"]
        result["earliest_signature"] = version["earliest"]
        evidence = proofs.latest(cursor, settlement_id, version["evidence_version"])
        result["evidence"] = evidence
        agreed = all(item and item["decision"] == "AGREE" for item in evidence.values())
        ready = agreed and not statement["unresolved_difference_count"] and not result["incoming_requests"]
        result["can_confirm"] = ready and statement["status"] == "GENERATED"
        result["can_issue"] = (ready and statement["status"] in ("CONFIRMED", "PAID")
                               and statement["invoice_available_amount"] > 0)
        cursor.execute("""SELECT evidence_id,evidence_version,party,signer,evidence_reference,signed_at,
                                 decision,recorded_by,recorded_at FROM settlement_evidence
                          WHERE settlement_id=%s ORDER BY evidence_id DESC LIMIT 101""", (settlement_id,))
        history = list(cursor.fetchall())
        result["evidence_history"] = history[:100]
        if len(history) > 100:
            result["truncated"].append("evidence_history")
        for invoice in result["invoices"]:
            data = invoice.pop("tax_number_ciphertext")
            invoice["buyer_type"] = "ENTERPRISE" if data is not None else "PERSONAL"
            invoice["tax_number_masked"] = members.masked("tax_number", data)
        return encode(result)


@router.get("/promotion-management", dependencies=[Depends(require_permission("members"))])
def promotion_list(page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100)):
    with database_connection() as conn, conn.cursor() as cur:
        cur.execute("START TRANSACTION READ ONLY")
        cur.execute("SELECT COUNT(*) AS n FROM promotion")
        total = cur.fetchone()["n"]
        cur.execute("""SELECT p.* FROM promotion p ORDER BY promotion_id DESC LIMIT %s OFFSET %s""",
                    (page_size, (page-1)*page_size))
        items = list(cur.fetchall())
        if items:
            cur.execute("SELECT promotion_id,station_id FROM promotion_station WHERE promotion_id IN %s ORDER BY station_id",
                        ([p["promotion_id"] for p in items],))
            stations = cur.fetchall()
            for item in items:
                item["station_ids"] = [str(s["station_id"]) for s in stations if s["promotion_id"] == item["promotion_id"]]
        return encode(dict(items=items, total=total))


@router.get("/promotions/{promotion_id}/statistics", dependencies=[Depends(require_permission("members"))])
def statistics(promotion_id: Id):
    with database_connection() as conn:
        try:
            return encode(membership.fetch_promotion_redemption_statistics(conn, promotion_id=promotion_id))
        except ValueError as exc:
            raise HTTPException(404, "未找到优惠活动") from exc


@router.get("/fleets/{fleet_id}/orders", dependencies=[Depends(require_permission("members"))])
def fleet_orders(fleet_id: Id, period_start: date, period_end: date,
                 page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100)):
    if not timedelta(0) < period_end - period_start <= timedelta(days=366):
        raise HTTPException(422, "账期须为 1 至 366 天，截止日不计入")
    period = dict(fleet_id=fleet_id, period_start=datetime.combine(period_start, time.min),
                  period_end=datetime.combine(period_end, time.min))
    with database_connection() as conn, conn.cursor() as cur:
        cur.execute("START TRANSACTION READ ONLY")
        try:
            summary = membership.fetch_fleet_monthly_bill_summary(conn, **period)
        except ValueError as exc:
            raise HTTPException(404, "未找到车队") from exc
        items = membership.list_fleet_monthly_charging_details(conn, **period, limit=page_size, offset=(page-1)*page_size)
        for item in items:
            item.pop("vehicle_owner", None)
        cur.execute("""SELECT quota_record_id FROM fleet_quota_record WHERE quota_scope='FLEET' AND fleet_id=%s
                       AND quota_type='AMOUNT' AND period_start=%s AND period_end=%s ORDER BY quota_record_id DESC LIMIT 1""",
                    (fleet_id, period_start, period_end))
        quota = cur.fetchone()
        usage = membership.fetch_quota_usage(conn, **quota) if quota else {}
        if usage:
            for key in ("remaining_value", "exceeded_value", "used_value"):
                usage[key] = format(usage[key], ".2f")
        cur.execute("""SELECT COUNT(*) AS n FROM charging_order o JOIN fleet_vehicle fv ON fv.vehicle_id=o.vehicle_id
                       AND fv.joined_at<=o.starts_at AND (fv.left_at IS NULL OR fv.left_at>o.starts_at)
                       WHERE fv.fleet_id=%s AND o.state='BILLED' AND o.confirmed_at IS NULL
                       AND o.starts_at>=%s AND o.starts_at<%s""", (fleet_id, period_start, period_end))
        pending = cur.fetchone()["n"]
        return encode(dict(items=items, unconfirmed_started_count=pending, total=summary["order_count"], used_amount=summary["payable_amount"],
                           remaining_amount=usage.get("remaining_value"), quota=usage, summary=summary))


@router.get("/fleets/{fleet_id}/drivers", dependencies=[Depends(require_permission("members"))])
def drivers(fleet_id: Id, page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100)):
    with database_connection() as conn, conn.cursor() as cur:
        cur.execute("START TRANSACTION READ ONLY")
        cur.execute("SELECT 1 FROM fleet WHERE fleet_id=%s", (fleet_id,))
        if not cur.fetchone():
            raise HTTPException(404, "未找到车队")
        cur.execute("""SELECT fv.vehicle_id,fv.joined_at,v.user_id,v.model,v.vehicle_status,u.real_name_status
                       FROM fleet_vehicle fv JOIN vehicle v USING(vehicle_id) JOIN `user` u USING(user_id)
                       WHERE fv.status='ACTIVE' AND fv.fleet_id=%s ORDER BY fv.vehicle_id LIMIT %s OFFSET %s""",
                    (fleet_id, page_size, (page-1)*page_size))
        return encode({"items": list(cur.fetchall())})

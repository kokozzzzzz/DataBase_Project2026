"""④⑤运营工作台读写入口，复用公共会话和操作事务。"""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
import pymysql

from app.database.connection import database_connection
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
    "settlement.generate": (settlements.generate_settlement, "settlement_statement", "settlement_id"),
    "settlement.confirm": (settlements.confirm_settlement, "settlement_statement", "settlement_id"),
    "difference.record": (settlements.record_difference, "reconciliation_difference", "difference_id"),
    "difference.adjust": (reconciliation.apply_reconciliation_adjustment, "settlement_detail", "adjustment_detail_id"),
    "invoice.issue": (invoices.issue_normal_invoice, "invoice_record", "invoice_id"),
    "invoice.red": (invoices.issue_red_letter_invoice, "invoice_record", "invoice_id"),
}


def operation_actor(body: Command, request: Request, user=Depends(current_principal)):
    return require_action(f"d.{body.action}")(request, user)


def execute(conn, body: Command, user):
    args = body.model_dump(exclude={"action"})
    action = body.action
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
    except (TargetedCouponError, reconciliation.SettlementOperationError, invoices.SettlementInvoiceError) as exc:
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
        cursor.execute("""SELECT promotion_id, promotion_name, valid_to FROM promotion
                          WHERE status='ACTIVE' AND valid_from<=CURRENT_TIMESTAMP AND valid_to>CURRENT_TIMESTAMP
                          ORDER BY promotion_id DESC LIMIT 100""")
        return encode({"items": list(cursor.fetchall())})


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
                                      p.platform_result, p.operator_result
                               FROM reconciliation_difference rd
                               LEFT JOIN v_reconciliation_pending p ON p.difference_id=rd.difference_id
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

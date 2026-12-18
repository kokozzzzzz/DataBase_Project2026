"""外部账单逐笔核对、调整申请与平台审核。"""
from .settlement_service import SettlementOperationError as Invalid, apply_reconciliation_adjustment
from .settlement_workflow import _lock_generated_statement, record_difference


def compare(connection, actor, *, settlement_id, settlement_detail_id, source_reference,
            metric, external_value, segment_start):
    with connection.cursor() as cur:
        _lock_generated_statement(cur, settlement_id)
        cur.execute("""SELECT order_id,order_kwh,success_paid_amount,refund_amount,detail_type
                       FROM v_settlement_order_detail WHERE settlement_id=%s AND settlement_detail_id=%s""",
                    (settlement_id, settlement_detail_id))
        row = cur.fetchone()
        if not row:
            raise Invalid("明细不属于所选结算单，请重新选择。")
        if metric == "PRICE":
            cur.execute("SELECT energy_price FROM order_fee_detail WHERE order_id=%s AND starts_at=%s",
                        (row["order_id"], segment_start))
            segment = cur.fetchone()
            if not segment:
                raise Invalid("未找到该时段，请按订单分时计费明细填写开始时间。")
            value, unit = segment["energy_price"], "CNY_per_kWh"
        elif metric == "ENERGY":
            value, unit = row["order_kwh"], "kWh"
        elif metric == "PAYMENT":
            value, unit = row["success_paid_amount"], "CNY"
        else:
            if row["detail_type"] != "REFUND_ADJUSTMENT":
                raise Invalid("请在退款调整明细上核对单笔退款金额。")
            value, unit = row["refund_amount"], "CNY"
        if value is None:
            raise Invalid("系统侧缺少可供比对的数值。")
        cur.execute("""SELECT 1 FROM settlement_comparison WHERE settlement_detail_id=%s
                       AND source_reference=%s AND metric=%s LIMIT 1 FOR UPDATE""",
                    (settlement_detail_id, source_reference, metric))
        if cur.fetchone():
            raise Invalid("该明细已核对过这笔外部凭证和指标，请检查来源行编号。")
        diff = None
        if value != external_value:
            diff = record_difference(connection, settlement_id=settlement_id, order_id=row["order_id"],
                difference_type=metric, expected_value=value, actual_value=external_value,
                difference_unit=unit, description="外部账单行 " + source_reference)["difference_id"]
        cur.execute("""INSERT INTO settlement_comparison(settlement_detail_id,source_reference,metric,segment_start,
                       system_value,external_value,difference_id,recorded_by) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (settlement_detail_id, source_reference, metric, segment_start, value, external_value, diff, actor))
        return dict(comparison_id=cur.lastrowid, difference_id=diff, system_value=value, external_value=external_value,
                    matched=diff is None, unit=unit)


def submit(connection, actor, *, difference_id, target_settlement_id, adjustment_amount, description, effective_at):
    with connection.cursor() as cur:
        cur.execute("""SELECT d.status,s.operator_id,s.station_id,s.period_end FROM reconciliation_difference d
                       JOIN settlement_statement s USING(settlement_id) WHERE d.difference_id=%s FOR UPDATE""",
                    (difference_id,))
        row = cur.fetchone()
        if not row or row["status"] != "CONFIRMED":
            raise Invalid("请选择双方已同意且尚未调整的差异。")
        cur.execute("""SELECT period_start,period_end FROM settlement_statement WHERE settlement_id=%s
                       AND operator_id=%s AND station_id=%s AND status='GENERATED' AND period_start>=%s FOR UPDATE""",
                    (target_settlement_id, row["operator_id"], row["station_id"], row["period_end"]))
        target = cur.fetchone()
        if not target or not target["period_start"] <= effective_at.date() < target["period_end"]:
            raise Invalid("请选择同一运营商、同一场站的后续未确认账期，并填写该期内的生效时间。")
        if not adjustment_amount:
            raise Invalid("调整金额不能为零。")
        cur.execute("""INSERT INTO settlement_adjustment_request(difference_id,target_settlement_id,
                       adjustment_amount,description,effective_at,submitted_by) VALUES(%s,%s,%s,%s,%s,%s)""",
                    (difference_id, target_settlement_id, adjustment_amount, description, effective_at, actor))
        return dict(request_id=cur.lastrowid, status="PENDING", difference_id=difference_id)


def review(connection, actor, *, request_id, approve, review_note):
    with connection.cursor() as cur:
        cur.execute("""SELECT submitted_by,status,difference_id,target_settlement_id,adjustment_amount,
                       description,effective_at FROM settlement_adjustment_request WHERE request_id=%s FOR UPDATE""",
                    (request_id,))
        row = cur.fetchone()
        if not row or row.pop("status") != "PENDING":
            raise Invalid("调整申请不存在或已办理，请刷新后核对。")
        if row.pop("submitted_by") == actor:
            raise Invalid("申请人不能审核自己的调整，请换另一位管理员。")
        result = apply_reconciliation_adjustment(connection, **row) if approve else {}
        state = "APPROVED" if approve else "REJECTED"
        cur.execute("""UPDATE settlement_adjustment_request SET status=%s,reviewed_by=%s,
                       review_note=%s,reviewed_at=NOW() WHERE request_id=%s""", (state, actor, review_note, request_id))
        return dict(result, request_id=request_id, status=state)

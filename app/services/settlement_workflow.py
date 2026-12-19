"""生成结算单、登记差异、确认结算单。事务由调用方管理。"""

import pymysql

from .settlement_evidence import require_agreement

from .settlement_service import SettlementOperationError


PROCEDURE_ERRORS = {
    "SETTLEMENT_STATION_NOT_FOUND": "场站不存在。",
    "SETTLEMENT_OPERATOR_STATION_MISMATCH": "场站不属于所填运营商。",
    "SETTLEMENT_PERIOD_ALREADY_EXISTS": "该账期已生成且状态或费率不同，请核对已有结算单。",
    "SETTLEMENT_GENERATED_AT_INVALID": "账期尚未结束，暂不能生成结算单。",
    "SETTLEMENT_ORDER_AMOUNT_INVALID": "账期内有订单金额或费用明细不一致，请先核对 B 交易凭证。",
    "SETTLEMENT_REFUND_ORIGINAL_DETAIL_INVALID": "退款缺少可追溯的原结算明细，请先核对原支付账期。",
    "SETTLEMENT_NO_ELIGIBLE_DATA": "账期内没有符合条件的订单或退款。",
}


def generate_settlement(connection, *, operator_id, station_id, period_start, period_end,
                        electricity_share_rate, service_share_rate, platform_fee_rate,
                        operator_discount_rate):
    with connection.cursor() as cursor:
        try:
            cursor.execute(
                "CALL sp_generate_settlement_statement(%s,%s,%s,%s,%s,%s,%s,%s,"
                "CURRENT_TIMESTAMP,@d_console_settlement_id)",
                (operator_id, station_id, period_start, period_end, electricity_share_rate,
                 service_share_rate, platform_fee_rate, operator_discount_rate),
            )
            while cursor.nextset():
                pass
        except pymysql.MySQLError as exc:
            if exc.args[0] == 1644:
                raise SettlementOperationError(
                    PROCEDURE_ERRORS.get(exc.args[1], "结算生成条件不满足。")
                ) from exc
            raise
        cursor.execute(
            "SELECT settlement_id, statement_no, payable_amount, status FROM settlement_statement "
            "WHERE settlement_id = @d_console_settlement_id"
        )
        return cursor.fetchone()


def _lock_generated_statement(cursor, settlement_id):
    cursor.execute(
        "SELECT status, generated_at, evidence_version, CURRENT_TIMESTAMP AS database_time "
        "FROM settlement_statement WHERE settlement_id=%s FOR UPDATE",
        (settlement_id,),
    )
    statement = cursor.fetchone()
    if not statement or statement["status"] != "GENERATED":
        raise SettlementOperationError("结算单不存在或尚未处于已生成状态。")
    return statement


def record_difference(connection, *, settlement_id, order_id, difference_type, expected_value,
                      actual_value, difference_unit, description):
    with connection.cursor() as cursor:
        _lock_generated_statement(cursor, settlement_id)
        cursor.execute(
            "SELECT 1 FROM settlement_detail WHERE settlement_id=%s AND order_id=%s LIMIT 1",
            (settlement_id, order_id),
        )
        if not cursor.fetchone():
            raise SettlementOperationError("订单不属于该结算单的明细。")
        cursor.execute(
            """INSERT INTO reconciliation_difference
               (settlement_id, order_id, difference_type, expected_value, actual_value,
                difference_unit, description)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (settlement_id, order_id, difference_type, expected_value, actual_value,
             difference_unit, description),
        )
        return {"difference_id": cursor.lastrowid, "settlement_id": settlement_id, "status": "PENDING"}


def confirm_settlement(connection, *, settlement_id):
    with connection.cursor() as cursor:
        statement = _lock_generated_statement(cursor, settlement_id)
        if statement["generated_at"] > statement["database_time"]:
            raise SettlementOperationError("当前时间早于结算单生成时间。")
        cursor.execute("""SELECT 1 FROM settlement_adjustment_request WHERE target_settlement_id=%s
                          AND status='PENDING' LIMIT 1 FOR SHARE""", (settlement_id,))
        if cursor.fetchone():
            raise SettlementOperationError("有待审核的调整将计入该账期，请先完成审批。")
        require_agreement(cursor, settlement_id, statement["evidence_version"])
        cursor.execute(
            "UPDATE settlement_statement SET status='CONFIRMED', confirmed_at=%s WHERE settlement_id=%s",
            (statement["database_time"], settlement_id),
        )
        return {"settlement_id": settlement_id, "status": "CONFIRMED"}

"""双方结算凭证。录入账号与凭证上的签署人分别记录。"""
from .settlement_service import SettlementOperationError


def latest(cursor, settlement_id, version, *, lock=False):
    result = {}
    for party in ("PLATFORM", "OPERATOR"):
        cursor.execute("""SELECT evidence_id,party,signer,evidence_reference,signed_at,decision,recorded_by,recorded_at
                          FROM settlement_evidence WHERE settlement_id=%s AND evidence_version=%s AND party=%s
                          ORDER BY evidence_id DESC LIMIT 1""" + (" FOR SHARE" if lock else ""),
                       (settlement_id, version, party))
        result[party] = cursor.fetchone()
    return result


def require_agreement(cursor, settlement_id, version):
    cursor.execute("""SELECT 1 FROM reconciliation_difference WHERE settlement_id=%s
                      AND status <> 'RESOLVED' LIMIT 1 FOR SHARE""", (settlement_id,))
    if cursor.fetchone():
        raise SettlementOperationError("结算单还有未解决的差异，请先完成处理。")
    records = latest(cursor, settlement_id, version, lock=True)
    for party, title in (("PLATFORM", "平台"), ("OPERATOR", "运营商")):
        if not records[party]:
            raise SettlementOperationError(f"请先登记{title}对当前结算单的签署凭证。")
        if records[party]["decision"] != "AGREE":
            raise SettlementOperationError(f"{title}最近一次签署未同意，请核对后登记新的认可凭证。")


def record(connection, *, settlement_id, party, signer, evidence_reference, signed_at, decision, recorded_by):
    with connection.cursor() as cursor:
        cursor.execute("""SELECT status,evidence_version,COALESCE(evidence_from,generated_at) AS earliest,
                          CURRENT_TIMESTAMP AS db_time FROM settlement_statement WHERE settlement_id=%s FOR UPDATE""",
                       (settlement_id,))
        row = cursor.fetchone()
        if not row or row["status"] not in ("GENERATED", "CONFIRMED", "PAID"):
            raise SettlementOperationError("请选择已生成的有效结算单。")
        if not row["earliest"] <= signed_at <= row["db_time"]:
            raise SettlementOperationError("签署时间不得早于结算单生成或最近调整时间，也不能晚于当前时间。")
        cursor.execute("""SELECT 1 FROM reconciliation_difference WHERE settlement_id=%s
                          AND status <> 'RESOLVED' LIMIT 1 FOR SHARE""", (settlement_id,))
        if cursor.fetchone():
            raise SettlementOperationError("请先解决全部差异，再登记结算凭证。")
        version = row["evidence_version"]
        current = latest(cursor, settlement_id, version, lock=True)
        if row["status"] != "GENERATED" and (current[party] or decision != "AGREE"):
            raise SettlementOperationError("历史已确认结算单仅允许补录缺失的认可凭证。")
        if current[party] and signed_at < current[party]["signed_at"]:
            raise SettlementOperationError("本次签署时间早于该方最近一次签署时间。")
        cursor.execute("""INSERT INTO settlement_evidence
                          (settlement_id,evidence_version,party,signer,evidence_reference,signed_at,decision,recorded_by)
                          VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                       (settlement_id, version, party, signer, evidence_reference, signed_at, decision, recorded_by))
        decisions = {k: v["decision"] if v else None for k, v in current.items()}
        decisions[party] = decision
        return dict(settlement_id=settlement_id, evidence_id=cursor.lastrowid, evidence_version=version,
                    decisions=decisions, status=row["status"])

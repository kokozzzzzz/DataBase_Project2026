"""Run the D HTTP workflow against a fresh disposable MySQL fixture schema.

Run `python tests/verify_d_operations.py --schema SCHEMA` from the repository
root with the repository root on PYTHONPATH. The fixture
requires B-FORMAL-v1, D core data, the D procedures/views and shared web migrations,
with empty settlement and console-account tables. All new records remain there.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
import re
from secrets import token_urlsafe
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import pymysql

from app.database.config import DatabaseConfig
from app.database.connection import database_connection
from app.services.charging_service import record_refund
from app.web import auth, d_operations
from app.web.main import app


def verify(schema):
    if not re.fullmatch(r"charging_platform_d_verify_[0-9]{8}(?:_[0-9]{1,6})?", schema):
        raise ValueError("必须使用专用隔离库 charging_platform_d_verify_YYYYMMDD[_编号]")
    config = replace(DatabaseConfig.from_env(), database=schema)
    if config.host not in {"localhost", "127.0.0.1"}:
        raise ValueError("只允许本机实例")

    def query(sql, args=()):
        with database_connection(config) as conn, conn.cursor() as cursor:
            cursor.execute(sql, args)
            return cursor.fetchone()

    accounts = {role: (f"d-test-{role.lower()}", token_urlsafe(24)) for role in ("MEMBERSHIP", "FINANCE", "VIEWER", "ADMIN")}
    with database_connection(config) as conn, conn.cursor() as cursor:
        cursor.execute("SELECT DATABASE() AS db, VERSION() AS version, CURRENT_DATE() AS today")
        env = cursor.fetchone()
        assert env["db"] == schema and env["version"].startswith("8.4.")
        assert str(env["today"]) >= "2026-12-05", "样例退款截至 2026-12-05 才可验收"
        for table in ("console_account", "settlement_statement"):
            cursor.execute(f"SELECT COUNT(*) AS n FROM {table}")
            assert cursor.fetchone()["n"] == 0, f"隔离夹具必须为空：{table}"
        cursor.executemany("INSERT INTO console_account(username,password_hash,role) VALUES (%s,%s,%s)",
                           [(name, auth.password_hash(password), role) for role, (name, password) in accounts.items()])
        cursor.execute("""SELECT p.payment_id, p.order_id FROM payment_record p
                          JOIN charging_order o ON o.order_id=p.order_id
                          JOIN charging_gun g ON g.gun_id=o.gun_id
                          WHERE g.station_id=7200001 AND p.status='SUCCESS' AND p.amount>=3
                          AND NOT EXISTS (SELECT 1 FROM refund_record r WHERE r.payment_id=p.payment_id)
                          ORDER BY p.order_id DESC, p.amount DESC LIMIT 1""")
        payment = cursor.fetchone()
        refund_id = record_refund(conn, payment_id=payment["payment_id"], refund_ref="D-WEB-VERIFY-REFUND",
                                  amount="3.00", reason="隔离验收：B 外部退款凭证",
                                  at_time=datetime(2026, 12, 4, 9))
        conn.commit()

    checks = []
    with patch.object(DatabaseConfig, "from_env", return_value=config), TestClient(app) as member, \
            TestClient(app) as admin, TestClient(app) as finance, TestClient(app) as viewer, TestClient(app) as guest:
        tokens = {}
        for client, role in ((admin, "ADMIN"), (member, "MEMBERSHIP"), (finance, "FINANCE"), (viewer, "VIEWER")):
            name, password = accounts[role]
            result = client.post("/api/auth/login", json={"username": name, "password": password},
                                 headers={"X-Console-Request": "1"})
            assert result.status_code == 200, (role, result.status_code)
            tokens[client] = result.json()["csrf_token"]

        def submit(client, body, status=200, key=None, csrf=True):
            response = client.post("/api/d-operations/commands", json=body, headers={
                "X-Console-Request": "1", "X-CSRF-Token": tokens.get(client, "") if csrf else "",
                "Idempotency-Key": key or uuid4().hex,
            })
            assert response.status_code == status, (body["action"], response.status_code, response.text)
            checks.append(response.status_code)
            return response.json()

        batch = {"action": "coupon.issue", "promotion_id": "40007", "user_ids": ["10004", "10005"]}
        submit(guest, batch, 401)
        submit(viewer, batch, 403)
        submit(finance, batch, 403)
        submit(member, batch, 403, csrf=False)
        submit(member, {**batch, "user_ids": [True]}, 422)
        submit(member, {**batch, "actor_id": "5"}, 422)

        real_issue = d_operations.issue_coupons_batch

        def fail_after_insert(*args, **kwargs):
            real_issue(*args, **kwargs)
            raise pymysql.err.OperationalError(1644, "fixture: fail after coupon write")

        def coupon_count():
            return query("SELECT COUNT(*) AS n FROM coupon WHERE promotion_id=40007 AND user_id IN (10004,10005)")["n"]

        before = coupon_count()
        key = uuid4().hex
        with patch.object(d_operations, "issue_coupons_batch", fail_after_insert):
            submit(member, batch, 409, key=key)
        assert coupon_count() == before
        assert query("SELECT COUNT(*) AS n FROM console_security_event WHERE request_key=%s", (key,))["n"] == 0
        assert query("SELECT COUNT(*) AS n FROM console_security_event WHERE outcome='WRITE_FAIL'")["n"] == 1

        with ThreadPoolExecutor(max_workers=2) as pool:
            replays = list(pool.map(lambda _: submit(member, batch, key=key), range(2)))
        assert sorted(result["replayed"] for result in replays) == [False, True]
        assert all(result["issued_count"] == 2 for result in replays) and coupon_count() == before + 2
        submit(member, {**batch, "user_ids": ["10006"]}, 409, key=key)

        generation = {"action": "settlement.generate", "operator_id": "7200001", "station_id": "7200001",
                      "period_start": "2026-11-01", "period_end": "2026-12-01", "electricity_share_rate": "0.8",
                      "service_share_rate": "0.5", "platform_fee_rate": "0.03", "operator_discount_rate": "0.4"}
        submit(member, generation, 403)
        submit(finance, {**generation, "operator_id": "7200002"}, 409)
        source = submit(finance, generation)["settlement_id"]
        assert source == submit(finance, generation)["settlement_id"]
        target_data = submit(finance, {**generation, "period_start": "2026-12-01", "period_end": "2026-12-05"})
        target = target_data["settlement_id"]
        assert Decimal(target_data["payable_amount"]) < 0
        refund_detail = query("SELECT refund_id, refund_amount FROM settlement_detail "
                              "WHERE settlement_id=%s AND detail_type='REFUND_ADJUSTMENT'", (target,))
        assert refund_detail == {"refund_id": refund_id, "refund_amount": Decimal("3.00")}
        detail = finance.get(f"/api/d-operations/settlements/{source}")
        assert detail.status_code == 200
        orders = detail.json()["details"]
        assert len(orders) == 2 and sum(Decimal(item["detail_discount_amount"]) for item in orders) == Decimal("2.00")
        assert all(Decimal(item["success_paid_amount"]) == Decimal(item["order_payable_amount"]) for item in orders)

        difference = {"action": "difference.record", "settlement_id": source, "order_id": "18446744073709551615",
                      "difference_type": "PAYMENT", "expected_value": "1.00", "actual_value": "0.50",
                      "difference_unit": "CNY", "description": "隔离演示差异"}
        submit(finance, difference, 409)
        diff_id = submit(finance, {**difference, "order_id": str(payment["order_id"])})["difference_id"]
        confirm_statement = {"action": "settlement.confirm", "settlement_id": source}
        submit(finance, confirm_statement, 409)
        adjustment = {"action": "difference.adjust", "difference_id": diff_id, "target_settlement_id": target,
                      "adjustment_amount": "-0.50", "effective_at": "2026-12-04T10:00:00", "description": "按双方确认转下期"}
        submit(finance, adjustment, 409)
        confirmation = {"action": "difference.confirm", "difference_id": diff_id, "confirmation_result": "AGREE"}
        submit(finance, {**confirmation, "confirming_party": "OPERATOR"}, 422)
        platform = submit(finance, confirmation)
        assert platform["confirming_party"] == "PLATFORM"
        assert query("SELECT confirmer_name FROM reconciliation_confirmation WHERE confirmation_id=%s",
                     (platform["confirmation_id"],))["confirmer_name"] == accounts["FINANCE"][0]
        external = submit(finance, {**confirmation, "action": "difference.record-operator", "operator_signer": "测试签署人",
                                    "evidence_reference": "测试凭证-D-001"})
        assert external["difference_status"] == "CONFIRMED"
        proposal = submit(finance, adjustment)
        approved = submit(admin, dict(action="difference.review", request_id=proposal["request_id"],
                                      approve=True, review_note="核对通过"))
        assert Decimal(approved["target_payable_amount"]) == Decimal(target_data["payable_amount"]) - Decimal("0.50")
        submit(finance, confirm_statement, 409)
        for party in ("PLATFORM", "OPERATOR"):
            submit(finance, dict(action="settlement.evidence", settlement_id=source, party=party,
                                 signer="虚构签署人", evidence_reference="TEST-"+party, decision="AGREE",
                                 signed_at=str(query("SELECT CURRENT_TIMESTAMP AS t")["t"])))
        result = submit(finance, confirm_statement)
        assert result["status"] == "CONFIRMED"
        invoice = {"action": "invoice.issue", "settlement_id": source, "invoice_number": "D-VERIFY-NORMAL",
                   "invoice_title": "验收测试", "invoice_amount": "2.00"}
        submit(finance, {**invoice, "invoice_amount": "999999.00"}, 409)
        normal_id = submit(finance, invoice)["invoice_id"]
        red = {"action": "invoice.red", "original_invoice_id": normal_id, "invoice_number": "D-VERIFY-RED", "invoice_amount": "0.50"}
        assert Decimal(submit(finance, red)["net_invoice_amount"]) == Decimal("1.50")
        submit(finance, {**red, "invoice_number": "D-VERIFY-OVER", "invoice_amount": "2.00"}, 409)

    print(f"PASS {len(checks)} HTTP 请求；MySQL {env['version']}；隔离库 {schema}")
    print(f"PASS 事务回滚、并发幂等、B 支付/优惠/退款归集、双方确认及调整、开票/红冲；结算单 {source}/{target}，差异 {diff_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True)
    verify(parser.parse_args().schema)

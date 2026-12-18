"""结算与对账输入、权限和敏感字段保护。"""
from datetime import datetime
from secrets import token_hex

import pytest
from pydantic import TypeAdapter, ValidationError

from app.services.member_operations import masked, protect
from app.services.settlement_evidence import require_agreement
from app.services.settlement_service import SettlementOperationError
from app.web.auth import ACTION_ROLES
from app.web.d_models import Command

parse = TypeAdapter(Command).validate_python


def test_review_is_admin_only():
    assert ACTION_ROLES["d.difference.review"] == {"ADMIN"}
    for action in ("settlement.evidence", "settlement.compare", "difference.adjust"):
        assert ACTION_ROLES["d."+action] == {"FINANCE", "ADMIN"}


@pytest.mark.parametrize("changes", [
    {"recorded_by": 2}, {"signed_at": "2026-12-18T12:00:00Z"}, {"party": "OTHER"},
    {"decision": "PASS"}, {"evidence_reference": "   "}, {"signer": ""},
])
def test_signature_constraints(changes):
    data = dict(action="settlement.evidence", settlement_id="1", signer="甲", party="PLATFORM",
                signed_at="2026-12-18T12:00:00", decision="AGREE", evidence_reference="E-01")
    assert isinstance(parse(data).signed_at, datetime)
    with pytest.raises(ValidationError):
        parse(data | changes)


@pytest.mark.parametrize("changes", [
    {"metric":"PRICE"}, {"segment_start":"2026-12-15T08:00:00"}, {"external_value":"-1"},
    {"source_reference":""}, {"system_value":"10.00"},
])
def test_comparison_constraints(changes):
    data = dict(action="settlement.compare", settlement_id="1", settlement_detail_id="2",
                metric="ENERGY", external_value="10", source_reference="EXT-1")
    assert parse(data).metric == "ENERGY"
    with pytest.raises(ValidationError):
        parse(data | changes)


def test_tax_number(monkeypatch):
    data = dict(action="invoice.issue", invoice_number="N1", invoice_title="测试", invoice_amount="1", settlement_id=1)
    assert parse(data).buyer_type == "PERSONAL"
    number = "TESTFISCAL00001234"
    for update in (dict(tax_number=number), dict(buyer_type="ENTERPRISE"),
                   dict(buyer_type="ENTERPRISE", tax_number="BAD")):
        with pytest.raises(ValidationError):
            parse(data | update)
    monkeypatch.setenv("MEMBER_DATA_KEY", token_hex(32))
    cipher = protect("tax_number", number)["tax_number_ciphertext"]
    assert number.encode() not in cipher
    assert masked("tax_number", cipher) == "*" * (len(number)-4) + "1234"
    assert masked("phone", cipher) is None


@pytest.mark.parametrize("answers", [
    [{"pending":1}], [None, None, None], [None, {"decision":"AGREE"}, {"decision":"REJECT"}],
])
def test_missing_or_disputed_evidence(answers):
    from unittest.mock import Mock
    cur = Mock()
    cur.fetchone.side_effect = answers
    with pytest.raises(SettlementOperationError):
        require_agreement(cur, 1, 1)

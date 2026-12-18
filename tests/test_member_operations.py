import secrets

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from app.web.auth import ACTION_ROLES
from app.web.d_models import Command
from app.web.main import app
from app.services.member_operations import Invalid, protect, masked


@pytest.mark.parametrize("field,value,display", [
    ("phone", "13900000000", "139****0000"), ("plate", "京A12345", "京A***45")
])
def test_encryption_and_lookup(monkeypatch, field, value, display):
    monkeypatch.delenv("MEMBER_DATA_KEY", raising=False)
    with pytest.raises(Invalid):
        protect(field, value)
    monkeypatch.setenv("MEMBER_DATA_KEY", secrets.token_hex(32))
    one, two = protect(field, value), protect(field, value)
    data = one[field+"_ciphertext"]
    assert value.encode() not in data and data != two[field+"_ciphertext"]
    assert one[field+"_hash"] == two[field+"_hash"]
    assert masked(field, data) == display
    assert masked(field, data[:-1] + bytes([data[-1] ^ 1])) is None
    assert masked(field, b"legacy") is None
    monkeypatch.setenv("MEMBER_DATA_KEY", secrets.token_hex(32))
    assert masked(field, data) is None


@pytest.mark.parametrize("action", ["customer.verify", "promotion.review", "promotion.status"])
def test_admin_only(action):
    assert ACTION_ROLES["d."+action] == {"ADMIN"}


@pytest.mark.parametrize("patch", [
    {"station_ids": [1,"1"]}, {"discount_type": "PERCENTAGE", "discount_value": "1.1"},
    {"per_user_limit": 11}, {"valid_from": "2027-02-01T00:00:00"}, {"valid_to": "2027-01-30T00:00:00Z"},
    {"approval_status": "APPROVED"}, {"discount_value": "0"},
])
def test_invalid_promotion(patch):
    draft = dict(action="promotion.create", promotion_name="验收", station_ids=[1], discount_type="FIXED",
                 discount_value="2", minimum_spend="5", per_user_limit=1, total_quantity=10,
                 valid_from="2027-01-01T00:00:00", valid_to="2027-02-01T00:00:00")
    adapter = TypeAdapter(Command)
    adapter.validate_python(draft)
    with pytest.raises(ValidationError):
        adapter.validate_python(draft | patch)


def test_registration_validation_does_not_echo_input():
    with TestClient(app) as client:
        response = client.post("/api/d-operations/commands", json={"action":"customer.register",
            "phone":"13900000000x", "real_name":"测试资料"})
    assert response.status_code in (401, 403, 422)
    assert "13900000000" not in response.text and "测试资料" not in response.text

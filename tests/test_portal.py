"""检查客户身份边界和输入校验，不连接工作库。"""
import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from app.web.auth import ACTION_ROLES, ROLE_READS
from app.web.main import app
from app.web.portal import ROLES
from app.web.portal_models import Command


@pytest.mark.parametrize("role",["OWNER","ENTERPRISE"])
def test_customer_is_not_operator(role):
    assert not ROLE_READS.get(role)
    assert all(role not in allowed for allowed in ACTION_ROLES.values())
    assert ROLES[role].isdisjoint(ROLES["ADMIN"])


def test_each_action_has_one_role():
    schema=TypeAdapter(Command).json_schema()
    actions=set(schema["discriminator"]["mapping"])
    assert actions==set.union(*ROLES.values())
    assert len(actions)==sum(map(len,ROLES.values()))


@pytest.mark.parametrize("field",["role","user_id","enterprise_id","owner_id","account_id","amount","success"])
def test_server_determines_identity_and_amount(field):
    with pytest.raises(ValidationError):
        TypeAdapter(Command).validate_python({"action":"pay","order_id":"12",field:1})


@pytest.mark.parametrize("field",["assignments","fleet_id"])
def test_card_ids_must_be_integers(field):
    with pytest.raises(ValidationError):
        TypeAdapter(Command).validate_python(dict({"action":"disable","fleet_id":1,"assignments":[1]},
                                                 **{field:[True] if field=="assignments" else True}))


def test_password_preserved_and_not_echoed():
    password="  test-only-password "
    body=TypeAdapter(Command).validate_python(dict(action="account",kind="OWNER",username="sample",
                                                   subject_id=1,password=password))
    assert body.password==password
    from app.web.auth import auth_connection
    app.dependency_overrides[auth_connection]=lambda: None
    try:
        response=TestClient(app).post("/api/auth/login",headers={"X-Console-Request":"1"},
                                      json={"username":"?","password":password})
        assert response.status_code==422 and password.strip() not in response.text
    finally:
        app.dependency_overrides.pop(auth_connection)

"""C 运维与库存网页命令模型、角色矩阵和错误转换测试（不连接 MySQL）。"""
import pymysql
import pytest
from pydantic import TypeAdapter, ValidationError

pytest.importorskip("fastapi", reason="网页接口测试需安装 requirements-web.txt")
pytest.importorskip("httpx", reason="网页接口测试需安装 requirements-web.txt")
from fastapi.testclient import TestClient

from app.services import c_operation_service as service
from app.web import auth
from app.web import c_operations as router_module
from app.web.c_models import Command
from app.web.main import app
from app.web.operations import write_connection

BODIES = [
    dict(action="work-order.dispatch", alarm_id="1"),
    dict(action="work-order.advance", work_order_id="1", step="REPAIR", repair_result="更换故障模块"),
    dict(action="work-order.verify", work_order_id="1", passed=True),
    dict(action="work-order.cancel", work_order_id="1", reason="重复派单"),
    dict(action="work-order.plan-part", work_order_id="1", spare_part_id="2", warehouse_id="3", planned_qty=2),
    dict(action="work-order.install-part", work_order_id="1", spare_part_id="2", warehouse_id="3", quantity=1),
    dict(action="inventory.receive", warehouse_id="3", spare_part_id="2", quantity=5),
    dict(action="inventory.issue", work_order_id="1", spare_part_id="2", warehouse_id="3", quantity=2),
    dict(action="inventory.return", work_order_id="1", spare_part_id="2", warehouse_id="3", quantity=1),
    dict(action="inventory.adjust", warehouse_id="3", spare_part_id="2", delta=-1, reason="盘点差异"),
    dict(action="inventory.reverse", transaction_id="9", reason="录错数量"),
    dict(action="part.create", part_code="P-TEST-1", part_name="测试模块", unit="件"),
    dict(action="warehouse.create", warehouse_code="WH-TEST-1", warehouse_name="测试仓"),
]
WORK_ORDER_ACTIONS = {body["action"] for body in BODIES if body["action"].startswith("work-order.")}
INVENTORY_ACTIONS = {body["action"] for body in BODIES if body["action"].startswith("inventory.") or body["action"] in {"part.create", "warehouse.create"}}


@pytest.mark.parametrize("body", BODIES)
def test_valid_command_bodies(body):
    parsed = TypeAdapter(Command).validate_python(body)
    assert parsed.action == body["action"]


@pytest.mark.parametrize("body", [
    dict(BODIES[0], role="MAINTENANCE"),
    dict(BODIES[0], alarm_id="0"),
    dict(BODIES[0], work_order_no="含 空格"),
    dict(action="work-order.advance", work_order_id="1", step="REPAIR"),
    dict(BODIES[1], step="ACCEPT", repair_result="不应填写"),
    dict(BODIES[2], passed="true"),
    dict(BODIES[3], reason=" "),
    dict(BODIES[4], planned_qty=0),
    dict(BODIES[5], quantity=-1),
    dict(BODIES[9], delta=0),
    dict(BODIES[10], reason=""),
    dict(BODIES[11], part_code="编码 含空格"),
    dict(BODIES[12], warehouse_name=" "),
    dict(BODIES[6], operator_id="999"),
])
def test_invalid_inputs_are_rejected(body):
    with pytest.raises(ValidationError):
        TypeAdapter(Command).validate_python(body)


@pytest.mark.parametrize("body", BODIES)
@pytest.mark.parametrize("role", ["ADMIN", "MAINTENANCE", "WAREHOUSE", "VIEWER"])
def test_c_role_matrix(body, role, monkeypatch):
    action = body["action"]
    if role == "ADMIN":
        allowed = True
    elif role == "MAINTENANCE":
        allowed = action in WORK_ORDER_ACTIONS
    elif role == "WAREHOUSE":
        allowed = action in INVENTORY_ACTIONS
    else:
        allowed = False
    app.dependency_overrides[auth.current_principal] = lambda: {
        "role": role, "account_id": "1", "auth_version": 1, "username": role.lower()
    }
    app.dependency_overrides[write_connection] = lambda: object()
    monkeypatch.setattr(router_module, "verify_actor", lambda conn, user: None)
    monkeypatch.setattr(router_module, "run_operation", lambda *args, **kwargs: {
        "object_type": "test", "object_id": "1", "replayed": False
    })
    try:
        with TestClient(app) as client:
            token = "a-valid-test-cookie-for-csrf-checks"
            client.cookies.set(auth.COOKIE, token)
            response = client.post(
                "/api/c/commands",
                json=body,
                headers={
                    "x-console-request": "1",
                    "x-csrf-token": auth.csrf_token(token),
                    "idempotency-key": "test-c-operation",
                },
            )
            assert response.status_code == (200 if allowed else 403), response.text
    finally:
        app.dependency_overrides.clear()


def test_missing_csrf_is_rejected(monkeypatch):
    app.dependency_overrides[auth.current_principal] = lambda: {
        "role": "ADMIN", "account_id": "1", "auth_version": 1, "username": "admin"
    }
    app.dependency_overrides[write_connection] = lambda: object()
    try:
        with TestClient(app) as client:
            client.cookies.set(auth.COOKIE, "a-valid-test-cookie-for-csrf-checks")
            response = client.post(
                "/api/c/commands",
                json=BODIES[0],
                headers={"x-console-request": "1", "idempotency-key": "test-c-operation"},
            )
            assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_dispatch_generates_number_and_uses_actor_as_maintainer(monkeypatch):
    captured = {}

    def fake_dispatch(connection, **kwargs):
        captured.update(kwargs)
        return 42

    monkeypatch.setattr(service.c_service, "dispatch_alarm", fake_dispatch)
    body = TypeAdapter(Command).validate_python(dict(action="work-order.dispatch", alarm_id="7"))
    result = service.execute(object(), body, actor_id=99)

    assert result["object_type"] == "maintenance_work_order"
    assert result["object_id"] == "42"
    assert result["work_order_no"].startswith("CWO-")
    assert captured["alarm_id"] == 7
    assert captured["maintainer_id"] == 99
    assert captured["work_order_type"] == "REPAIR"


def test_inventory_operations_use_actor_and_generated_transaction_number(monkeypatch):
    captured = {}

    def fake_issue(connection, **kwargs):
        captured.update(kwargs)
        return 88

    monkeypatch.setattr(service.c_service, "issue_stock_to_work_order", fake_issue)
    body = TypeAdapter(Command).validate_python(dict(
        action="inventory.issue", work_order_id="3", spare_part_id="4", warehouse_id="5", quantity=2
    ))
    result = service.execute(object(), body, actor_id=123)

    assert result["object_type"] == "inventory_transaction"
    assert result["object_id"] == "88"
    assert result["transaction_no"].startswith("CTX-")
    assert captured["operator_id"] == 123
    assert captured["work_order_id"] == 3
    assert captured["quantity"] == 2


def test_verify_does_not_claim_immediate_recovery(monkeypatch):
    called = []
    monkeypatch.setattr(service.c_service, "verify_work_order", lambda connection, **kwargs: called.append(kwargs))
    body = TypeAdapter(Command).validate_python(dict(action="work-order.verify", work_order_id="5", passed=True))
    result = service.execute(object(), body, actor_id=8)
    assert result["object_type"] == "maintenance_work_order"
    assert "健康样本" in result["note"]
    assert called == [{"work_order_id": 5, "passed": True, "remark": None}]


def test_database_errors_map_to_readable_messages():
    duplicate = pymysql.err.IntegrityError(1062, "Duplicate entry 'CWO-1'")
    assert service.translate_database_error("work-order.dispatch", duplicate).code == "DUPLICATE"
    conflict = pymysql.err.DatabaseError(1644, "C_PARTS_NOT_RECONCILED")
    translated = service.translate_database_error("work-order.verify", conflict)
    assert translated.status == 409
    assert "备件数量" in translated.message
    stock = pymysql.err.DatabaseError(1644, "C_INSUFFICIENT_AVAILABLE_STOCK")
    translated = service.translate_database_error("inventory.issue", stock)
    assert translated.code == "INSUFFICIENT_STOCK"
    foreign = pymysql.err.IntegrityError(1452, "Cannot add or update a child row")
    assert service.translate_database_error("work-order.plan-part", foreign).status == 409
    assert service.translate_database_error("inventory.issue", pymysql.err.OperationalError(1045, "denied")).status == 503

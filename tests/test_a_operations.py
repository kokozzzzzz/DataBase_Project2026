"""A 模块网页命令模型、角色矩阵与错误转换测试（不连接 MySQL）。"""
from datetime import datetime

import pymysql
import pytest
from pydantic import TypeAdapter, ValidationError

pytest.importorskip("fastapi", reason="网页接口测试需安装 requirements-web.txt")
pytest.importorskip("httpx", reason="网页接口测试需安装 requirements-web.txt")
from fastapi.testclient import TestClient

from app.services import a_operation_service as service
from app.web import a_operations as router_module
from app.web import auth
from app.web.a_models import Command
from app.web.main import app
from app.web.operations import write_connection

NOW = "2026-12-18T10:00:00"
LATER = "2026-12-18T11:00:00"

BODIES = [
    dict(action="reservation.create", user_id="1", vehicle_id="2", gun_id="3", starts_at=NOW, ends_at=LATER),
    dict(action="reservation.reschedule", reservation_id="1", starts_at=NOW, ends_at=LATER),
    dict(action="reservation.change-gun", reservation_id="1", new_gun_id="4", starts_at=NOW, ends_at=LATER),
    dict(action="reservation.cancel", reservation_id="1", reason="用户临时取消"),
    dict(action="reservation.check-in", reservation_id="1", method="STAFF"),
    dict(action="queue.join", station_id="1", user_id="1", vehicle_id="2", gun_id="3", priority_class="WALK_IN", hold_minutes=10),
    dict(action="queue.call-next", station_id="1"),
    dict(action="queue.cancel", queue_id="1", reason="用户离站"),
    dict(action="queue.check-in", queue_id="1", method="STAFF"),
    dict(action="occupancy.release", occupancy_id="1", reason="VEHICLE_LEFT"),
    dict(action="occupancy.release-stale", hold_minutes=30),
    dict(action="admission.expire-overdue"),
    dict(action="notice.create", station_id="1", notice_type="PUBLIC", severity="INFO", title="测试公告", content="测试内容",
         effective_from=NOW, effective_to=LATER),
    dict(action="notice.update", notice_id="1", title="更新标题"),
    dict(action="notice.publish", notice_id="1"),
    dict(action="notice.withdraw", notice_id="1", reason="内容有误"),
    dict(action="notice.publish-recovery", original_notice_id="1", title="恢复运营通知", content="已恢复运营",
         severity="WARNING", effective_from=NOW, effective_to=LATER),
    dict(action="notice.update-notification", notification_id="1", status="SENT", provider_message_id="MSG-1"),
    dict(action="notice.expire"),
]
RESERVATION_ACTIONS = {
    "reservation.create", "reservation.reschedule", "reservation.change-gun", "reservation.cancel",
    "reservation.check-in", "queue.join", "queue.call-next", "queue.cancel", "queue.check-in",
    "occupancy.release", "occupancy.release-stale", "admission.expire-overdue",
}
NOTICE_ACTIONS = {
    "notice.create", "notice.update", "notice.publish", "notice.withdraw",
    "notice.publish-recovery", "notice.update-notification", "notice.expire",
}


@pytest.mark.parametrize("body", BODIES)
def test_valid_command_bodies(body):
    parsed = TypeAdapter(Command).validate_python(body)
    assert parsed.action == body["action"]


@pytest.mark.parametrize("body", [
    dict(BODIES[0], role="STATION"),
    dict(BODIES[0], user_id="0"),
    dict(BODIES[0], starts_at="2026-12-18T10:00:00+08:00"),
    dict(BODIES[0], starts_at="2026-12-18T10:00:00.500"),
    dict(BODIES[0], ends_at="2026-12-18T10:03:00"),
    dict(BODIES[0], ends_at="2026-12-17T10:00:00"),
    dict(BODIES[0], source="INVALID"),
    dict(BODIES[0], late_grace_minutes=0),
    dict(BODIES[3], reason=" "),
    dict(BODIES[4], method="FACE"),
    dict(BODIES[5], hold_minutes=61),
    dict(BODIES[9], reason="LEFT"),
    dict(BODIES[10], hold_minutes=0),
    dict(BODIES[12], related_outage_plan_id="1"),
    dict(BODIES[12], title=""),
    dict(action="notice.create", station_id="1", notice_type="OUTAGE_TARGETED", title="停运", content="停运内容",
         effective_from=NOW),
    dict(action="notice.create", station_id="1", notice_type="PUBLIC", title="公告", content="内容",
         effective_from=NOW, effective_to="2026-12-18T09:00:00"),
    dict(BODIES[13], title=None),
    dict(BODIES[14], notice_id="0"),
    dict(BODIES[16], effective_to="2026-12-18T09:00:00"),
    dict(action="notice.update-notification", notification_id="1", status="FAILED"),
    dict(action="notice.update-notification", notification_id="1", status="SENT", failure_reason="不应填写"),
    dict(action="notice.update-notification", notification_id="1", status="UNKNOWN"),
    dict(action="notice.update", notice_id="1", operator="客户端伪造"),
])
def test_invalid_inputs_are_rejected(body):
    with pytest.raises(ValidationError):
        TypeAdapter(Command).validate_python(body)


@pytest.mark.parametrize("body", BODIES)
@pytest.mark.parametrize("role", ["ADMIN", "STATION", "NOTICE", "VIEWER", "MAINTENANCE", "WAREHOUSE", "MEMBERSHIP", "FINANCE"])
def test_a_role_matrix(body, role, monkeypatch):
    action = body["action"]
    if role == "ADMIN":
        allowed = True
    elif role == "STATION":
        allowed = action in RESERVATION_ACTIONS
    elif role == "NOTICE":
        allowed = action in NOTICE_ACTIONS
    else:
        allowed = False
    app.dependency_overrides[auth.current_principal] = lambda: {
        "role": role, "account_id": "1", "auth_version": 1, "username": role.lower(),
        "permissions": sorted(auth.ROLE_READS.get(role, ())),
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
                "/api/a/commands",
                json=body,
                headers={
                    "x-console-request": "1",
                    "x-csrf-token": auth.csrf_token(token),
                    "idempotency-key": "test-a-operation",
                },
            )
            assert response.status_code == (200 if allowed else 403), response.text
    finally:
        app.dependency_overrides.clear()


def test_missing_csrf_is_rejected(monkeypatch):
    app.dependency_overrides[auth.current_principal] = lambda: {
        "role": "ADMIN", "account_id": "1", "auth_version": 1, "username": "admin",
        "permissions": sorted(auth.ROLE_READS["ADMIN"]),
    }
    app.dependency_overrides[write_connection] = lambda: object()
    try:
        with TestClient(app) as client:
            client.cookies.set(auth.COOKIE, "a-valid-test-cookie-for-csrf-checks")
            response = client.post(
                "/api/a/commands", json=BODIES[0],
                headers={"x-console-request": "1", "idempotency-key": "test-a-operation"},
            )
            assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_create_reservation_uses_service_and_returns_object(monkeypatch):
    captured = {}

    def fake_create(conn, **kwargs):
        captured.update(kwargs)
        return {"reservation_id": 88}

    monkeypatch.setattr(service.reservation_service, "create_reservation", fake_create)
    body = TypeAdapter(Command).validate_python(BODIES[0])
    result = service.execute(object(), body, {"username": "station1", "account_id": "5"})
    assert result["object_type"] == "charging_reservation"
    assert result["object_id"] == "88"
    assert captured["user_id"] == 1 and captured["vehicle_id"] == 2 and captured["gun_id"] == 3
    assert captured["late_grace_minutes"] == 15 and captured["source"] == "STAFF"
    assert isinstance(captured["starts_at"], datetime)


def test_notice_actions_use_server_operator(monkeypatch):
    captured = {}

    def fake_create_notice(conn, **kwargs):
        captured.update(kwargs)
        return {"notice_id": 77, "status": "DRAFT"}

    monkeypatch.setattr(service.notice_service, "create_notice", fake_create_notice)
    body = TypeAdapter(Command).validate_python(BODIES[12])
    result = service.execute(object(), body, {"username": "notice_op", "account_id": "6"})
    assert result["object_type"] == "station_notice" and result["object_id"] == "77"
    assert captured["created_by"] == "notice_op"
    assert "operator" not in captured

    captured.clear()

    def fake_update_notice(conn, **kwargs):
        captured.update(kwargs)
        return {"notice_id": 77, "updated": True}

    monkeypatch.setattr(service.notice_service, "update_notice", fake_update_notice)
    body = TypeAdapter(Command).validate_python(BODIES[13])
    result = service.execute(object(), body, {"username": "notice_op", "account_id": "6"})
    assert captured["operator"] == "notice_op"
    assert result["object_id"] == "77"


def test_notification_transition_and_recovery_errors_translate():
    with pytest.raises(service.AOperationError) as info:
        raise service.translate_database_error(
            "notice.publish-recovery",
            pymysql.err.IntegrityError(1062, "Duplicate entry for key 'uk_notice_recovery_of'"),
        )
    assert info.value.code == "NOTICE_RECOVERY_ALREADY_PUBLISHED"
    assert info.value.status == 409
    assert "已发布过恢复通知" in info.value.message

    with pytest.raises(service.AOperationError) as info:
        raise service.translate_database_error(
            "reservation.cancel",
            pymysql.err.OperationalError(1644, "RESERVATION_NOT_FOUND"),
        )
    assert info.value.code == "RESERVATION_NOT_FOUND" and info.value.status == 404

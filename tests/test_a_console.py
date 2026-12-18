from pathlib import Path

from pydantic import TypeAdapter, ValidationError
import pytest

from app.web.a_models import Command
from app.web.a_operations import HANDLERS, database_message
from app.web.auth import ACTION_ROLES
from app.web.main import app

adapter = TypeAdapter(Command)
booking = dict(action="reservation.create", user_id="1", vehicle_id="2", gun_id="3",
               starts_at="2026-12-18T10:00:00", ends_at="2026-12-18T10:05:00")


def test_model_permission_and_handler_match():
    schema = app.openapi()["paths"]["/api/a/commands"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert set(schema["discriminator"]["mapping"]) == set(HANDLERS)
    assert {"a."+key for key in HANDLERS} == {key for key in ACTION_ROLES if key.startswith("a.")}
    for key in HANDLERS:
        expected = "NOTICE" if key.startswith(("notice.", "notification.")) else "STATION"
        assert ACTION_ROLES["a."+key] == {"ADMIN", expected}


@pytest.mark.parametrize("override", [
    {"actor_id": "99"}, {"role": "ADMIN"}, {"at_time": "2026-12-18T10:00:00"},
    {"user_id": True}, {"vehicle_id": 0}, {"gun_id": "100.00"},
    {"starts_at": "2026-12-18T10:00:00Z"}, {"starts_at": 1234567},
    {"ends_at": "2026-12-18T10:04:59"}, {"ends_at": "2026-12-19T10:00:01"},
    {"late_grace_minutes": 0}, {"late_grace_minutes": 121},
])
def test_invalid_booking(override):
    with pytest.raises(ValidationError):
        adapter.validate_python(booking | override)


def test_booking_defaults():
    data = adapter.validate_python(booking)
    assert data.source == "STAFF" and data.late_grace_minutes == 15
    assert data.gun_id == 3


@pytest.mark.parametrize("data", [
    dict(action="reservation.check-in", reservation_id=1, method="unknown"),
    dict(action="queue.join", user_id=1, station_id=1, gun_id=1, vehicle_id=1, hold_minutes=0),
    dict(action="queue.cancel", queue_id=1, reason=" "),
    dict(action="notification.status", notification_id=1, status="FAILED"),
    dict(action="notification.status", notification_id=1, status="READ", failure_reason="err"),
    dict(action="notice.publish", notice_id=1, operator="someone"),
    dict(action="notice.create", station_id=1, title="测试", content="测试", severity="INFO",
         notice_type="PUBLIC", effective_from="2026-01-01T00:00:00", effective_to="2026-01-01T00:00:00"),
])
def test_invalid_operation(data):
    with pytest.raises(ValidationError):
        adapter.validate_python(data)


def test_unknown_sql_errors_are_not_exposed():
    assert "secret" not in database_message(1644, "secret")[1]
    assert "secret" not in database_message(1062, "secret")[1]


def test_upgrade_matches_clean_install():
    root = Path(__file__).resolve().parents[1] / "sql" / "A"
    upgrade = (root / "12_release_guard.sql").read_text(encoding="utf-8")
    create = upgrade[upgrade.index("CREATE PROCEDURE"):upgrade.index("END$$")+5]
    assert create in (root / "03_procedures.sql").read_text(encoding="utf-8")
    assert "IF v_reason = 'VEHICLE_LEFT'" not in create

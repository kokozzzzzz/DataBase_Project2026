from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import cast

import pytest
from pymysql.connections import Connection

from app.services import c_service as service


def test_ingest_sample_rejects_negative_measurement(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_call(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"database must not be called: {args!r}, {kwargs!r}")

    monkeypatch.setattr(service.repository, "ingest_telemetry", unexpected_call)
    with pytest.raises(ValueError, match="voltage"):
        service.ingest_sample(
            object(),  # type: ignore[arg-type]
            pile_id=1,
            gun_id=None,
            collect_time=datetime(2026, 11, 20),
            voltage=Decimal("-1"),
        )


def test_ingest_sample_rejects_temperature_outside_supported_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_call(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"database must not be called: {args!r}, {kwargs!r}")

    monkeypatch.setattr(service.repository, "ingest_telemetry", unexpected_call)
    with pytest.raises(ValueError, match="module_temp"):
        service.ingest_sample(
            object(),  # type: ignore[arg-type]
            pile_id=1,
            gun_id=None,
            collect_time=datetime(2026, 11, 20),
            module_temp=Decimal("201"),
        )


def test_ingest_sample_normalizes_empty_fault_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    connection = object()

    def fake_ingest(
        received_connection: object, **kwargs: object
    ) -> dict[str, int | None]:
        assert received_connection is connection
        captured.update(kwargs)
        return {"telemetry_id": 7, "alarm_id": None}

    monkeypatch.setattr(service.repository, "ingest_telemetry", fake_ingest)
    result = service.ingest_sample(
        connection,  # type: ignore[arg-type]
        pile_id=1,
        gun_id=None,
        collect_time=datetime(2026, 11, 20),
        fault_code=" ",
    )

    assert result == {"telemetry_id": 7, "alarm_id": None}
    assert captured["fault_code"] is None


def test_scan_alarm_escalations_uses_repository(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    connection = cast(Connection, object())
    as_of = datetime(2026, 12, 1, 12)

    def fake_scan(
        received_connection: object, **kwargs: object
    ) -> int:
        captured["connection"] = received_connection
        captured.update(kwargs)
        return 3

    monkeypatch.setattr(service.repository, "scan_alarm_escalations", fake_scan)
    result = service.scan_alarm_escalations(
        connection,
        response_timeout_minutes=5,
        supervisor_id=9001,
        as_of=as_of,
    )

    assert result == 3
    assert captured == {
        "connection": connection,
        "response_timeout_minutes": 5,
        "supervisor_id": 9001,
        "as_of": as_of,
    }


def test_scan_heartbeat_offline_uses_repository(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    connection = cast(Connection, object())
    as_of = datetime(2026, 12, 1, 12)

    def fake_scan(received_connection: object, **kwargs: object) -> int:
        captured["connection"] = received_connection
        captured.update(kwargs)
        return 2

    monkeypatch.setattr(service.repository, "scan_heartbeat_offline", fake_scan)
    result = service.scan_heartbeat_offline(
        connection,
        offline_threshold_seconds=180,
        as_of=as_of,
    )

    assert result == 2
    assert captured == {
        "connection": connection,
        "offline_threshold_seconds": 180,
        "as_of": as_of,
    }

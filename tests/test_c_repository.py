from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, cast

import pytest
from pymysql.connections import Connection

from app.database import c_repository as repository


class FakeCursor:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = rows or []
        self.query: str | None = None
        self.parameters: Any = None
        self.rowcount = 1
        self.lastrowid = 17

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, query: str, parameters: Any = None) -> int:
        self.query = query
        self.parameters = parameters
        return 1

    def fetchall(self) -> list[dict[str, Any]]:
        return self.rows

    def fetchone(self) -> dict[str, Any] | None:
        return self.rows[0] if self.rows else None

    def nextset(self) -> bool:
        return False


class FakeConnection:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.cursor_instance = FakeCursor(rows)

    def cursor(self) -> FakeCursor:
        return self.cursor_instance


def test_list_alarms_uses_parameterized_filters() -> None:
    connection = FakeConnection([{"alarm_id": 1}])

    rows = repository.list_alarms(
        connection, pile_id=23, alarm_status="OPEN", limit=10, offset=5
    )

    assert rows == [{"alarm_id": 1}]
    assert "a.pile_id = %s" in connection.cursor_instance.query
    assert "a.alarm_status = %s" in connection.cursor_instance.query
    assert connection.cursor_instance.parameters == [23, "OPEN", 10, 5]


@pytest.mark.parametrize("limit", [0, 101, -1, True])
def test_list_inventory_rejects_invalid_page_size(limit: int) -> None:
    with pytest.raises(ValueError):
        repository.list_available_inventory(FakeConnection(), limit=limit)


def test_list_work_orders_rejects_unsupported_status() -> None:
    with pytest.raises(ValueError, match="Unsupported work_order_status"):
        repository.list_work_orders(FakeConnection(), work_order_status="IN_PROGRESS")


def test_list_telemetry_uses_half_open_time_range() -> None:
    connection = FakeConnection()
    since = datetime(2026, 11, 20, 9, 0)
    until = datetime(2026, 11, 20, 10, 0)

    repository.list_telemetry(
        connection, pile_id=3, since=since, until=until, limit=20
    )

    assert "FROM device_telemetry_partitioned" in connection.cursor_instance.query
    assert "collect_time >= %s AND collect_time < %s" in connection.cursor_instance.query
    assert connection.cursor_instance.parameters == (3, since, until, 20)


def test_list_telemetry_rejects_reversed_range() -> None:
    with pytest.raises(ValueError, match="earlier"):
        repository.list_telemetry(
            FakeConnection(),
            pile_id=3,
            since=datetime(2026, 11, 20, 10),
            until=datetime(2026, 11, 20, 9),
        )


def test_create_spare_part_uses_bound_values() -> None:
    connection = FakeConnection()

    part_id = repository.create_spare_part(
        connection, part_code="P-1", part_name="Fuse", unit="piece"
    )

    assert part_id == 17
    assert "%s" in connection.cursor_instance.query
    assert connection.cursor_instance.parameters == ("P-1", "Fuse", None, None, "piece")


def test_inventory_operation_name_is_allow_listed() -> None:
    with pytest.raises(ValueError, match="Unsupported inventory operation"):
        repository.record_inventory_movement(
            FakeConnection(), procedure="sp_c_injected", parameters=()
        )


def test_scan_alarm_escalations_calls_fixed_procedure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    as_of = datetime(2026, 12, 1, 12)

    def fake_call(
        received_connection: object,
        *,
        call_sql: str,
        parameters: tuple[object, ...],
        output_variables: tuple[str, ...],
    ) -> dict[str, int]:
        captured["connection"] = received_connection
        captured.update(
            call_sql=call_sql,
            parameters=parameters,
            output_variables=output_variables,
        )
        return {"c_notification_count": 2}

    monkeypatch.setattr(repository, "_call_for_id", fake_call)
    connection = cast(Connection, FakeConnection())
    result = repository.scan_alarm_escalations(
        connection,
        response_timeout_minutes=5,
        supervisor_id=9001,
        as_of=as_of,
    )

    assert result == 2
    assert captured["connection"] is connection
    assert captured["parameters"] == (as_of, 5, 9001)
    assert captured["output_variables"] == ("@c_notification_count",)


@pytest.mark.parametrize(
    ("timeout", "supervisor"),
    [(0, 9001), (5, 0), (True, 9001)],
)
def test_scan_alarm_escalations_rejects_invalid_configuration(
    timeout: int,
    supervisor: int,
) -> None:
    with pytest.raises(ValueError):
        repository.scan_alarm_escalations(
            cast(Connection, FakeConnection()),
            response_timeout_minutes=timeout,
            supervisor_id=supervisor,
            as_of=datetime(2026, 12, 1, 12),
        )


def test_scan_heartbeat_offline_calls_fixed_procedure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    as_of = datetime(2026, 12, 1, 12)

    def fake_call(
        received_connection: object,
        *,
        call_sql: str,
        parameters: tuple[object, ...],
        output_variables: tuple[str, ...],
    ) -> dict[str, int]:
        captured["connection"] = received_connection
        captured.update(
            call_sql=call_sql,
            parameters=parameters,
            output_variables=output_variables,
        )
        return {"c_offline_pile_count": 2}

    monkeypatch.setattr(repository, "_call_for_id", fake_call)
    connection = cast(Connection, FakeConnection())
    result = repository.scan_heartbeat_offline(
        connection,
        offline_threshold_seconds=180,
        as_of=as_of,
    )

    assert result == 2
    assert captured["connection"] is connection
    assert captured["parameters"] == (as_of, 180)
    assert captured["output_variables"] == ("@c_offline_pile_count",)


@pytest.mark.parametrize("threshold", [0, -1, True])
def test_scan_heartbeat_offline_rejects_invalid_threshold(threshold: int) -> None:
    with pytest.raises(ValueError):
        repository.scan_heartbeat_offline(
            cast(Connection, FakeConnection()),
            offline_threshold_seconds=threshold,
            as_of=datetime(2026, 12, 1, 12),
        )


def test_scan_heartbeat_offline_rejects_timezone_aware_as_of() -> None:
    with pytest.raises(ValueError, match="timezone-naive"):
        repository.scan_heartbeat_offline(
            cast(Connection, FakeConnection()),
            offline_threshold_seconds=180,
            as_of=datetime(2026, 12, 1, 12, tzinfo=timezone.utc),
        )

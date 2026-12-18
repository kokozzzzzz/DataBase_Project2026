"""Validation and orchestration for C-module persistence operations."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pymysql.connections import Connection

from app.database import c_repository as repository


def ingest_sample(
    connection: Connection,
    *,
    pile_id: int,
    gun_id: int | None,
    collect_time: datetime,
    voltage: Decimal | None = None,
    current: Decimal | None = None,
    power: Decimal | None = None,
    module_temp: Decimal | None = None,
    offline_duration_sec: int = 0,
    fault_code: str | None = None,
    offline_threshold_sec: int = 0,
    quality_flag: str = "NORMAL",
) -> dict[str, int | None]:
    """Validate a device sample before the DB transaction writes it and any alarm."""

    for name, value in (
        ("voltage", voltage),
        ("current", current),
        ("power", power),
    ):
        if value is not None and not isinstance(value, Decimal):
            raise TypeError(f"{name} must be Decimal or None.")
        if value is not None and value < 0:
            raise ValueError(f"{name} cannot be negative.")
    if module_temp is not None and not isinstance(module_temp, Decimal):
        raise TypeError("module_temp must be Decimal or None.")
    if module_temp is not None and not Decimal("-50") <= module_temp <= Decimal("200"):
        raise ValueError("module_temp must be between -50 and 200.")
    if fault_code is not None and not fault_code.strip():
        fault_code = None
    return repository.ingest_telemetry(
        connection,
        pile_id=pile_id,
        gun_id=gun_id,
        collect_time=collect_time,
        voltage=voltage,
        current=current,
        power=power,
        module_temp=module_temp,
        offline_duration_sec=offline_duration_sec,
        fault_code=fault_code,
        quality_flag=quality_flag,
        offline_threshold_sec=offline_threshold_sec,
    )


def dispatch_alarm(
    connection: Connection,
    *,
    alarm_id: int,
    work_order_no: str,
    maintainer_id: int,
    work_order_type: str = "REPAIR",
) -> int:
    """Create a new work order for an active alarm; repeat dispatches stay auditable."""

    return repository.dispatch_work_order(
        connection,
        alarm_id=alarm_id,
        work_order_no=work_order_no,
        work_order_type=work_order_type,
        maintainer_id=maintainer_id,
    )


def advance_work_order(
    connection: Connection,
    *,
    work_order_id: int,
    action: str,
    maintainer_id: int | None = None,
    repair_result: str | None = None,
) -> None:
    """Advance one work order through accept, arrive or repair transitions."""

    repository.advance_work_order(
        connection,
        work_order_id=work_order_id,
        action=action,
        maintainer_id=maintainer_id,
        repair_result=repair_result,
    )


def verify_work_order(
    connection: Connection,
    *,
    work_order_id: int,
    passed: bool,
    remark: str | None = None,
) -> None:
    """Verify a repaired work order; passing no longer immediately resolves the alarm."""

    repository.verify_work_order(
        connection,
        work_order_id=work_order_id,
        passed=passed,
        remark=remark,
    )


def cancel_work_order(
    connection: Connection,
    *,
    work_order_id: int,
    reason: str,
) -> None:
    """Cancel an unaccepted work order."""

    repository.cancel_work_order(
        connection,
        work_order_id=work_order_id,
        reason=reason,
    )


def plan_work_order_part(
    connection: Connection,
    *,
    work_order_id: int,
    spare_part_id: int,
    warehouse_id: int,
    planned_qty: int,
    remark: str | None = None,
) -> int:
    """Add one planned spare-part line to an active work order."""

    return repository.plan_work_order_part(
        connection,
        work_order_id=work_order_id,
        spare_part_id=spare_part_id,
        warehouse_id=warehouse_id,
        planned_qty=planned_qty,
        remark=remark,
    )


def record_part_installation(
    connection: Connection,
    *,
    work_order_id: int,
    spare_part_id: int,
    warehouse_id: int,
    quantity: int,
) -> None:
    """Record installed quantities from parts already issued to the work order."""

    repository.record_part_installation(
        connection,
        work_order_id=work_order_id,
        spare_part_id=spare_part_id,
        warehouse_id=warehouse_id,
        quantity=quantity,
    )


def receive_stock(
    connection: Connection,
    *,
    warehouse_id: int,
    spare_part_id: int,
    quantity: int,
    operator_id: int,
    transaction_no: str,
) -> int:
    """Receive stock into a warehouse and append one immutable ledger row."""

    return repository.receive_stock(
        connection,
        warehouse_id=warehouse_id,
        spare_part_id=spare_part_id,
        quantity=quantity,
        operator_id=operator_id,
        transaction_no=transaction_no,
    )


def issue_stock_to_work_order(
    connection: Connection,
    *,
    work_order_id: int,
    spare_part_id: int,
    warehouse_id: int,
    quantity: int,
    operator_id: int,
    transaction_no: str,
) -> int:
    """Issue a planned spare part from stock to an arrived work order."""

    return repository.issue_stock_to_work_order(
        connection,
        work_order_id=work_order_id,
        spare_part_id=spare_part_id,
        warehouse_id=warehouse_id,
        quantity=quantity,
        operator_id=operator_id,
        transaction_no=transaction_no,
    )


def return_stock_from_work_order(
    connection: Connection,
    *,
    work_order_id: int,
    spare_part_id: int,
    warehouse_id: int,
    quantity: int,
    operator_id: int,
    transaction_no: str,
) -> int:
    """Return unused issued parts from a work order back to stock."""

    return repository.return_stock_from_work_order(
        connection,
        work_order_id=work_order_id,
        spare_part_id=spare_part_id,
        warehouse_id=warehouse_id,
        quantity=quantity,
        operator_id=operator_id,
        transaction_no=transaction_no,
    )


def adjust_stock(
    connection: Connection,
    *,
    warehouse_id: int,
    spare_part_id: int,
    delta: int,
    operator_id: int,
    transaction_no: str,
    reason: str,
) -> int:
    """Apply a signed stock adjustment and append the audit ledger row."""

    return repository.adjust_stock(
        connection,
        warehouse_id=warehouse_id,
        spare_part_id=spare_part_id,
        delta=delta,
        operator_id=operator_id,
        transaction_no=transaction_no,
        reason=reason,
    )


def reverse_stock_transaction(
    connection: Connection,
    *,
    transaction_id: int,
    transaction_no: str,
    operator_id: int,
    reason: str,
) -> int:
    """Reverse one reversible inventory transaction with a compensating ledger row."""

    return repository.reverse_stock_transaction(
        connection,
        transaction_id=transaction_id,
        transaction_no=transaction_no,
        operator_id=operator_id,
        reason=reason,
    )


def create_spare_part(
    connection: Connection,
    *,
    part_code: str,
    part_name: str,
    unit: str,
    model: str | None = None,
    spec: str | None = None,
) -> int:
    """Create a spare-part master record."""

    return repository.create_spare_part(
        connection,
        part_code=part_code,
        part_name=part_name,
        unit=unit,
        model=model,
        spec=spec,
    )


def create_warehouse(
    connection: Connection,
    *,
    warehouse_code: str,
    warehouse_name: str,
    location: str | None = None,
) -> int:
    """Create a warehouse master record."""

    return repository.create_warehouse(
        connection,
        warehouse_code=warehouse_code,
        warehouse_name=warehouse_name,
        location=location,
    )


def scan_alarm_escalations(
    connection: Connection,
    *,
    response_timeout_minutes: int,
    supervisor_id: int,
    as_of: datetime | None = None,
) -> int:
    """Escalate overdue open alarms and queue supervisor notifications."""

    return repository.scan_alarm_escalations(
        connection,
        response_timeout_minutes=response_timeout_minutes,
        supervisor_id=supervisor_id,
        as_of=as_of,
    )


def scan_heartbeat_offline(
    connection: Connection,
    *,
    offline_threshold_seconds: int,
    as_of: datetime | None = None,
) -> int:
    """Detect stale commissioned-pile heartbeats and create offline tasks."""

    return repository.scan_heartbeat_offline(
        connection,
        offline_threshold_seconds=offline_threshold_seconds,
        as_of=as_of,
    )


def list_alarm_board(
    connection: Connection,
    *,
    pile_id: int | None = None,
    alarm_status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    return repository.list_alarms(
        connection,
        pile_id=pile_id,
        alarm_status=alarm_status,
        limit=limit,
        offset=offset,
    )


def list_work_order_board(
    connection: Connection,
    *,
    work_order_status: str | None = None,
    alarm_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    return repository.list_work_orders(
        connection,
        work_order_status=work_order_status,
        alarm_id=alarm_id,
        limit=limit,
        offset=offset,
    )

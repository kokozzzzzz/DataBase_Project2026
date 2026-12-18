"""C 设备运维与备件库存工作台接口：只读查询与受保护写命令。"""
from fastapi import APIRouter, Depends, HTTPException, Path, Request
import pymysql

from app.database.connection import database_connection
from app.services.c_operation_service import COperationError, execute, translate_database_error

from .auth import current_principal, require_action, require_permission
from .c_models import Command
from .facilities import encode
from .operations import failure_audit, run_operation, verify_actor, write_connection

router = APIRouter(prefix="/api/c", tags=["C设备运维与备件库存"])

WORK_ORDER_DETAIL = """
SELECT wo.work_order_id, wo.work_order_no, wo.work_order_type, wo.maintainer_id,
       wo.dispatch_time, wo.accept_time, wo.arrive_time, wo.repair_finish_time,
       wo.verify_time, wo.work_order_status, wo.repair_result,
       wo.verify_result, wo.verify_remark,
       a.alarm_id, a.alarm_code, a.alarm_level, a.alarm_status, a.occur_time,
       a.recover_time, a.recover_verify_status, a.pile_id, a.gun_id,
       p.serial_no AS pile_serial_no, p.status AS pile_status,
       g.status AS gun_status, s.station_id, s.name AS station_name
FROM maintenance_work_order AS wo
JOIN alarm AS a ON a.alarm_id = wo.alarm_id
JOIN charging_pile AS p ON p.pile_id = a.pile_id
LEFT JOIN charging_gun AS g ON g.gun_id = a.gun_id
JOIN station AS s ON s.station_id = p.station_id
"""
WORK_ORDER_PART_SELECT = """
SELECT wop.work_order_part_id, wop.work_order_id, wo.work_order_no,
       wop.spare_part_id, sp.part_code, sp.part_name, sp.unit,
       wop.warehouse_id, w.warehouse_code, w.warehouse_name,
       wop.planned_qty, wop.issued_qty, wop.installed_qty, wop.returned_qty,
       wop.issued_qty - wop.installed_qty - wop.returned_qty AS unresolved_quantity,
       wop.part_usage_status, wop.remark
FROM work_order_part AS wop
JOIN maintenance_work_order AS wo ON wo.work_order_id = wop.work_order_id
JOIN spare_part AS sp ON sp.spare_part_id = wop.spare_part_id
JOIN warehouse AS w ON w.warehouse_id = wop.warehouse_id
"""
TRANSACTION_SELECT = """
SELECT it.transaction_id, it.transaction_no, it.transaction_type,
       it.quantity_change, it.before_quantity, it.after_quantity,
       it.occurred_at, it.operator_id, it.work_order_id, wo.work_order_no,
       it.warehouse_id, w.warehouse_code, w.warehouse_name,
       it.spare_part_id, sp.part_code, sp.part_name,
       EXISTS (
           SELECT 1 FROM inventory_transaction AS rev
           WHERE rev.related_transaction_id = it.transaction_id
             AND rev.transaction_type = 'REVERSAL'
       ) AS is_reversed
FROM inventory_transaction AS it
JOIN warehouse AS w ON w.warehouse_id = it.warehouse_id
JOIN spare_part AS sp ON sp.spare_part_id = it.spare_part_id
LEFT JOIN maintenance_work_order AS wo ON wo.work_order_id = it.work_order_id
"""


def operation_actor(body: Command, request: Request, user=Depends(current_principal)):
    return require_action(f"c.{body.action}")(request, user)


@router.post("/commands")
def command(
    body: Command,
    request: Request,
    user=Depends(operation_actor),
    conn=Depends(write_connection),
):
    try:
        verify_actor(conn, user)
        return encode(run_operation(
            conn,
            actor_id=int(user["account_id"]),
            source_ip=request.client.host if request.client else "unknown",
            request_key=request.headers.get("idempotency-key", ""),
            command=body.model_dump(mode="json"),
            callback=lambda: execute(conn, body, int(user["account_id"])),
        ))
    except HTTPException:
        conn.rollback()
        raise
    except COperationError as exc:
        failure_audit(conn, user, request, exc.code)
        raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
    except pymysql.MySQLError as exc:
        code = exc.args[0] if exc.args else None
        if code in (1644, 1062, 1452, 3819, 1264, 1205, 1213):
            failure_audit(conn, user, request, f"DATABASE_{code}")
            translated = translate_database_error(body.action, exc)
            raise HTTPException(
                translated.status,
                detail={"code": translated.code, "message": translated.message},
            ) from exc
        raise


@router.get("/options", dependencies=[Depends(require_permission("inventory"))])
def options():
    with database_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute("""
                SELECT a.alarm_id, a.pile_id, a.gun_id, p.serial_no AS pile_serial_no,
                       s.station_id, s.name AS station_name, a.alarm_code, a.alarm_level,
                       a.alarm_status, a.occur_time, a.recover_verify_status,
                       (SELECT COUNT(*) FROM maintenance_work_order AS wo
                        WHERE wo.alarm_id = a.alarm_id) AS work_order_count
                FROM alarm AS a
                JOIN charging_pile AS p ON p.pile_id = a.pile_id
                JOIN station AS s ON s.station_id = p.station_id
                WHERE a.alarm_status IN ('OPEN', 'ACKNOWLEDGED')
                ORDER BY a.occur_time DESC, a.alarm_id DESC
                LIMIT 200
            """)
            alarms = list(cursor.fetchall())
            cursor.execute(WORK_ORDER_DETAIL + " ORDER BY wo.work_order_id DESC LIMIT 200")
            work_orders = list(cursor.fetchall())
            cursor.execute(WORK_ORDER_PART_SELECT + " ORDER BY wop.work_order_part_id DESC LIMIT 400")
            work_order_parts = list(cursor.fetchall())
            cursor.execute("""
                SELECT spare_part_id, part_code, part_name, model, spec, unit
                FROM spare_part WHERE part_status = 'ACTIVE'
                ORDER BY spare_part_id DESC LIMIT 500
            """)
            parts = list(cursor.fetchall())
            cursor.execute("""
                SELECT warehouse_id, warehouse_code, warehouse_name, location
                FROM warehouse WHERE warehouse_status = 'ACTIVE'
                ORDER BY warehouse_id DESC LIMIT 500
            """)
            warehouses = list(cursor.fetchall())
            cursor.execute("""
                SELECT inventory_id, warehouse_id, warehouse_name, spare_part_id,
                       part_code, part_name, model, unit, quantity, locked_quantity,
                       available_quantity, version_no, updated_at
                FROM v_c_inventory_available
                ORDER BY warehouse_code, part_code LIMIT 500
            """)
            inventory = list(cursor.fetchall())
            cursor.execute(TRANSACTION_SELECT + " ORDER BY it.transaction_id DESC LIMIT 200")
            transactions = list(cursor.fetchall())
        conn.rollback()
    return encode({
        "alarms": alarms,
        "work_orders": work_orders,
        "work_order_parts": work_order_parts,
        "parts": parts,
        "warehouses": warehouses,
        "inventory": inventory,
        "transactions": transactions,
    })


@router.get("/work-orders/{work_order_id}", dependencies=[Depends(require_permission("work-orders"))])
def work_order_detail(work_order_id: int = Path(ge=1, le=18446744073709551615)):
    with database_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute(WORK_ORDER_DETAIL + " WHERE wo.work_order_id = %s", (work_order_id,))
            work_order = cursor.fetchone()
            if not work_order:
                raise HTTPException(404, "未找到该维修工单")
            cursor.execute(WORK_ORDER_PART_SELECT + " WHERE wop.work_order_id = %s ORDER BY wop.work_order_part_id", (work_order_id,))
            parts = list(cursor.fetchall())
            cursor.execute(TRANSACTION_SELECT + " WHERE it.work_order_id = %s ORDER BY it.transaction_id DESC LIMIT 100", (work_order_id,))
            transactions = list(cursor.fetchall())
        conn.rollback()
    return encode({"work_order": work_order, "parts": parts, "transactions": transactions})


@router.get("/inventory/{inventory_id}", dependencies=[Depends(require_permission("inventory"))])
def inventory_detail(inventory_id: int = Path(ge=1, le=18446744073709551615)):
    with database_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute("SELECT * FROM v_c_inventory_available WHERE inventory_id = %s", (inventory_id,))
            inventory = cursor.fetchone()
            if not inventory:
                raise HTTPException(404, "未找到该库存记录")
            cursor.execute(
                TRANSACTION_SELECT + " WHERE it.warehouse_id = %s AND it.spare_part_id = %s "
                "ORDER BY it.transaction_id DESC LIMIT 100",
                (inventory["warehouse_id"], inventory["spare_part_id"]),
            )
            transactions = list(cursor.fetchall())
        conn.rollback()
    return encode({"inventory": inventory, "transactions": transactions})

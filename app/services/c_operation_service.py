"""C 网页操作适配：复用正式 C 服务与数据库过程，不在此重算库存规则。"""
from uuid import uuid4

import pymysql

from . import c_service


class COperationError(ValueError):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


PROCEDURE_ERRORS = (
    ("C_PART_NOT_PLANNED_OR_OVER_PLAN", "PART_NOT_PLANNED", "该工单尚未计划此仓库备件，或领用数量将超过计划数量", 409),
    ("C_INSUFFICIENT_AVAILABLE_STOCK", "INSUFFICIENT_STOCK", "可用库存不足或被其他操作占用", 409),
    ("C_PARTS_NOT_RECONCILED", "PARTS_NOT_RECONCILED", "工单备件数量尚未闭合，请完成领用、安装和退库后再复核通过", 409),
    ("C_WORK_ORDER_NOT_READY_FOR_VERIFY", "WORK_ORDER_STATE", "当前工单不在待复核状态，请刷新后核对", 409),
    ("C_WORK_ORDER_NOT_READY_FOR_INSTALL", "WORK_ORDER_STATE", "当前工单不在可记录安装的状态", 409),
    ("C_WORK_ORDER_NOT_READY_FOR_ISSUE", "WORK_ORDER_STATE", "仅已到场或需返修的工单可以领用备件", 409),
    ("C_WORK_ORDER_NOT_READY_FOR_RETURN", "WORK_ORDER_STATE", "当前工单状态不允许退库", 409),
    ("C_WORK_ORDER_NOT_FOUND", "WORK_ORDER_NOT_FOUND", "工单不存在", 404),
    ("C_INVALID_WORK_ORDER_TRANSITION", "WORK_ORDER_STATE", "当前工单状态不允许该流转", 409),
    ("C_ALARM_NOT_DISPATCHABLE", "ALARM_NOT_DISPATCHABLE", "该告警已关闭或不能派单，请刷新告警列表", 409),
    ("C_ONLY_UNACCEPTED_ORDER_CAN_CANCEL", "WORK_ORDER_STATE", "只有尚未接单的工单可以取消", 409),
    ("C_PART_PLAN_ORDER_CLOSED", "WORK_ORDER_STATE", "工单已进入维修或复核阶段，不能再新增备件计划", 409),
    ("C_INSTALL_EXCEEDS_UNINSTALLED_ISSUE", "INSTALL_EXCEEDS_ISSUE", "安装数量不能超过尚未安装或退回的领用数量", 409),
    ("C_RETURN_EXCEEDS_UNINSTALLED_ISSUE", "RETURN_EXCEEDS_ISSUE", "退库数量不能超过尚未安装或退回的领用数量", 409),
    ("C_STOCK_ADJUSTMENT_BELOW_LOCKED", "STOCK_BELOW_LOCKED", "调整后库存不能低于已锁定数量", 409),
    ("C_INACTIVE_STOCK_REFERENCE", "INACTIVE_STOCK_REFERENCE", "仓库或备件已停用或不存在", 409),
    ("C_INVENTORY_NOT_FOUND", "INVENTORY_NOT_FOUND", "库存记录不存在", 404),
    ("C_TRANSACTION_NOT_REVERSIBLE", "NOT_REVERSIBLE", "该流水不能冲正，请核对流水类型", 409),
    ("C_WORK_ORDER_NOT_REVERSIBLE", "WORK_ORDER_STATE", "工单已关闭或取消，不能冲正其领退料流水", 409),
    ("C_TRANSACTION_ALREADY_REVERSED", "ALREADY_REVERSED", "该流水已经冲正，不能重复操作", 409),
    ("C_INVENTORY_VERSION_CONFLICT", "VERSION_CONFLICT", "库存记录已被其他操作更新，请刷新后重试", 409),
    ("C_INVALID_", "INVALID_INPUT", "操作参数不符合当前业务规则", 409),
    ("C_ALARM_", "ALARM_CONFLICT", "告警状态冲突，请刷新后重试", 409),
    ("C_WORK_ORDER_", "WORK_ORDER_STATE", "工单状态冲突，请刷新后重试", 409),
    ("C_STOCK_", "INVENTORY_CONFLICT", "库存状态冲突，请刷新后重试", 409),
    ("C_PART_", "PART_CONFLICT", "备件数量或计划冲突，请刷新后重试", 409),
    ("C_INVENTORY_", "INVENTORY_CONFLICT", "库存操作冲突，请刷新后重试", 409),
    ("C_RETURN_", "RETURN_CONFLICT", "退库数量或状态冲突，请刷新后重试", 409),
    ("C_REVERSAL_", "REVERSAL_CONFLICT", "冲正操作冲突，请刷新后重试", 409),
)
DUPLICATE_MESSAGES = {
    "work-order.dispatch": "工单编号已存在，请更换编号或刷新后重试",
    "work-order.plan-part": "该工单已计划此仓库和备件，请直接查看或办理领料",
    "inventory.receive": "库存流水编号已存在，请使用新的流水编号",
    "inventory.issue": "库存流水编号已存在，请使用新的流水编号",
    "inventory.return": "库存流水编号已存在，请使用新的流水编号",
    "inventory.adjust": "库存流水编号已存在，请使用新的流水编号",
    "inventory.reverse": "冲正流水编号已存在，请使用新的流水编号",
    "part.create": "备件编码已存在",
    "warehouse.create": "仓库编码已存在",
}


def _generated(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:16]}"


def _optional_text(value):
    return None if value is None or value == "" else value


def translate_database_error(action: str, exc: pymysql.MySQLError) -> COperationError:
    code = exc.args[0] if exc.args else None
    raw = str(exc.args[1]) if len(exc.args) > 1 else ""
    if code == 1644:
        for marker, error_code, message, status in PROCEDURE_ERRORS:
            if marker in raw:
                return COperationError(error_code, message, status)
        return COperationError("C_OPERATION_REJECTED", "设备运维或库存操作未通过业务校验", 409)
    if code == 1062:
        return COperationError("DUPLICATE", DUPLICATE_MESSAGES.get(action, "记录与已有数据重复"), 409)
    if code == 1452:
        return COperationError("MISSING_REFERENCE", "关联的告警、工单、备件、仓库或场站不存在", 409)
    if code in (3819, 1264):
        return COperationError("CONSTRAINT_VIOLATION", "数量或状态不符合数据库约束", 409)
    if code in (1205, 1213):
        return COperationError("LOCK_CONFLICT", "记录正在被其他操作处理，请稍后重试", 409)
    return COperationError("DATABASE_ERROR", "数据库暂时无法完成该操作，请稍后重试", 503)


def execute(conn, body, actor_id: int):
    action = body.action
    data = body.model_dump(exclude={"action"}, exclude_none=True)
    if action == "work-order.dispatch":
        work_order_no = data.pop("work_order_no", None) or _generated("CWO")
        maintainer_id = data.pop("maintainer_id", None) or actor_id
        work_order_id = c_service.dispatch_alarm(
            conn,
            alarm_id=data["alarm_id"],
            work_order_no=work_order_no,
            maintainer_id=maintainer_id,
            work_order_type=data.get("work_order_type", "REPAIR"),
        )
        return {"object_type": "maintenance_work_order", "object_id": str(work_order_id), "work_order_no": work_order_no}
    if action == "work-order.advance":
        step = data.pop("step")
        work_order_id = data.pop("work_order_id")
        maintainer_id = data.pop("maintainer_id", None)
        if step == "ACCEPT" and maintainer_id is None:
            maintainer_id = actor_id
        c_service.advance_work_order(
            conn,
            work_order_id=work_order_id,
            action=step,
            maintainer_id=maintainer_id,
            repair_result=data.get("repair_result"),
        )
        return {"object_type": "maintenance_work_order", "object_id": str(work_order_id), "step": step}
    if action == "work-order.verify":
        c_service.verify_work_order(
            conn,
            work_order_id=data["work_order_id"],
            passed=data["passed"],
            remark=data.get("remark"),
        )
        return {
            "object_type": "maintenance_work_order",
            "object_id": str(data["work_order_id"]),
            "note": "复核已记录；告警仍需满足复核后连续健康样本窗口方可恢复",
        }
    if action == "work-order.cancel":
        c_service.cancel_work_order(conn, work_order_id=data["work_order_id"], reason=data["reason"])
        return {"object_type": "maintenance_work_order", "object_id": str(data["work_order_id"])}
    if action == "work-order.plan-part":
        work_order_part_id = c_service.plan_work_order_part(
            conn,
            work_order_id=data["work_order_id"],
            spare_part_id=data["spare_part_id"],
            warehouse_id=data["warehouse_id"],
            planned_qty=data["planned_qty"],
            remark=data.get("remark"),
        )
        return {"object_type": "work_order_part", "object_id": str(work_order_part_id)}
    if action == "work-order.install-part":
        c_service.record_part_installation(
            conn,
            work_order_id=data["work_order_id"],
            spare_part_id=data["spare_part_id"],
            warehouse_id=data["warehouse_id"],
            quantity=data["quantity"],
        )
        return {"object_type": "maintenance_work_order", "object_id": str(data["work_order_id"])}
    if action in {"inventory.receive", "inventory.issue", "inventory.return", "inventory.adjust", "inventory.reverse"}:
        transaction_no = data.pop("transaction_no", None) or _generated("CTX")
        if action == "inventory.receive":
            transaction_id = c_service.receive_stock(
                conn,
                warehouse_id=data["warehouse_id"],
                spare_part_id=data["spare_part_id"],
                quantity=data["quantity"],
                operator_id=actor_id,
                transaction_no=transaction_no,
            )
        elif action == "inventory.issue":
            transaction_id = c_service.issue_stock_to_work_order(
                conn,
                work_order_id=data["work_order_id"],
                spare_part_id=data["spare_part_id"],
                warehouse_id=data["warehouse_id"],
                quantity=data["quantity"],
                operator_id=actor_id,
                transaction_no=transaction_no,
            )
        elif action == "inventory.return":
            transaction_id = c_service.return_stock_from_work_order(
                conn,
                work_order_id=data["work_order_id"],
                spare_part_id=data["spare_part_id"],
                warehouse_id=data["warehouse_id"],
                quantity=data["quantity"],
                operator_id=actor_id,
                transaction_no=transaction_no,
            )
        elif action == "inventory.adjust":
            transaction_id = c_service.adjust_stock(
                conn,
                warehouse_id=data["warehouse_id"],
                spare_part_id=data["spare_part_id"],
                delta=data["delta"],
                operator_id=actor_id,
                transaction_no=transaction_no,
                reason=data["reason"],
            )
        else:
            transaction_id = c_service.reverse_stock_transaction(
                conn,
                transaction_id=data["transaction_id"],
                transaction_no=transaction_no,
                operator_id=actor_id,
                reason=data["reason"],
            )
        return {"object_type": "inventory_transaction", "object_id": str(transaction_id), "transaction_no": transaction_no}
    if action == "part.create":
        part_id = c_service.create_spare_part(
            conn,
            part_code=data["part_code"],
            part_name=data["part_name"],
            unit=data["unit"],
            model=_optional_text(data.get("model")),
            spec=_optional_text(data.get("spec")),
        )
        return {"object_type": "spare_part", "object_id": str(part_id)}
    if action == "warehouse.create":
        warehouse_id = c_service.create_warehouse(
            conn,
            warehouse_code=data["warehouse_code"],
            warehouse_name=data["warehouse_name"],
            location=_optional_text(data.get("location")),
        )
        return {"object_type": "warehouse", "object_id": str(warehouse_id)}
    raise COperationError("UNKNOWN_ACTION", "未支持的设备运维或库存操作", 422)

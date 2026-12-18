"""A 模块网页操作适配：复用正式预约/排队/核验/公告服务，不在此重写业务规则。

课内对应：每个写命令是一个事务（Transaction）内的一个不可分割工作单位，遵守
原子性（要么全做、要么不做）、一致性（事务前后数据库满足完整性约束）、隔离性
（并发事务互不干扰）和持久性（提交后改变持久保存）；事务由公共 write_connection
统一 COMMIT/ROLLBACK，服务层和存储过程内部不单独提交。预约/核验等过程使用
SELECT ... FOR UPDATE 排它锁（X 锁）并锁定到事务结束，用当前读避免“丢失更新、
污读、不可重读”，统一锁顺序（如先锁充电枪再锁预约/排队）以预防死锁；公共请求键
实现重复提交的幂等处理。存储过程封装业务规则，体现课内“模块化程序设计、一次编译
提高执行效率、减少网络流量、可作为安全机制使用”的优点；触发器负责状态机、版本
留痕、占位与冲突兜底等复杂动态完整性约束。数据库安全性通过服务端身份认证、角色
授权、数据库最小权限角色和只读/写入权限分层实现，完整性通过主码/外码、唯一索引、
CHECK 与触发器/存储过程共同保证。
"""
from __future__ import annotations

import pymysql

from app.database.procedure import translate_database_error as translate_procedure_error

from . import notice_service
from . import reservation_service


class AOperationError(ValueError):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def translate_database_error(action: str, exc: pymysql.MySQLError) -> AOperationError:
    err = translate_procedure_error(exc)
    raw = (err.detail or "").strip()
    code_num = err.code
    if code_num == 1062:
        if action == "notice.publish-recovery":
            return AOperationError("NOTICE_RECOVERY_ALREADY_PUBLISHED", "该停运公告已发布过恢复通知，不能重复发送。", 409)
        return AOperationError("DUPLICATE", "记录与已有数据重复，请刷新后核对重试", 409)
    if code_num == 1452:
        return AOperationError("MISSING_REFERENCE", "关联的场站、充电枪、用户、车辆或停运计划不存在，请刷新后重试", 409)
    if code_num == 3819:
        return AOperationError("CONSTRAINT_VIOLATION", err.message, 409)
    if code_num in (1205, 1213):
        return AOperationError("LOCK_CONFLICT", "记录正在被其他操作处理，请稍后重试", 409)
    if code_num == 1644:
        key = raw or "A_OPERATION_REJECTED"
        status = 404 if key.endswith("_NOT_FOUND") else 409
        return AOperationError(key, err.message, status)
    if code_num == 1264:
        return AOperationError("OUT_OF_RANGE", "输入数值超出允许范围，请核对后重试", 422)
    return AOperationError("DATABASE_ERROR", "数据库暂时无法完成该操作，请稍后重试", 503)


def execute(conn, body, user: dict):
    """执行 A 模块写命令。调用方负责事务、幂等与审计（run_operation）。"""
    action = body.action
    operator = user["username"]
    if action == "reservation.create":
        result = reservation_service.create_reservation(
            conn,
            user_id=body.user_id,
            vehicle_id=body.vehicle_id,
            gun_id=body.gun_id,
            starts_at=body.starts_at,
            ends_at=body.ends_at,
            source=body.source,
            late_grace_minutes=body.late_grace_minutes,
        )
        return {**result, "object_type": "charging_reservation", "object_id": str(result["reservation_id"])}
    if action == "reservation.reschedule":
        result = reservation_service.reschedule_reservation(
            conn,
            reservation_id=body.reservation_id,
            starts_at=body.starts_at,
            ends_at=body.ends_at,
            source=body.source,
            late_grace_minutes=body.late_grace_minutes,
        )
        return {**result, "object_type": "charging_reservation", "object_id": str(result["new_reservation_id"])}
    if action == "reservation.change-gun":
        result = reservation_service.change_reservation_gun(
            conn,
            reservation_id=body.reservation_id,
            new_gun_id=body.new_gun_id,
            starts_at=body.starts_at,
            ends_at=body.ends_at,
            source=body.source,
            late_grace_minutes=body.late_grace_minutes,
        )
        return {**result, "object_type": "charging_reservation", "object_id": str(result["new_reservation_id"])}
    if action == "reservation.cancel":
        result = reservation_service.cancel_reservation(
            conn, reservation_id=body.reservation_id, reason=body.reason
        )
        return {**result, "object_type": "charging_reservation", "object_id": str(result["reservation_id"])}
    if action == "reservation.check-in":
        result = reservation_service.check_in_reservation(
            conn, reservation_id=body.reservation_id, method=body.method
        )
        return {**result, "object_type": "arrival_checkin", "object_id": str(result["checkin_id"])}
    if action == "queue.join":
        result = reservation_service.join_queue(
            conn,
            station_id=body.station_id,
            user_id=body.user_id,
            vehicle_id=body.vehicle_id,
            gun_id=body.gun_id,
            priority_class=body.priority_class,
            hold_minutes=body.hold_minutes,
        )
        return {**result, "object_type": "queue_record", "object_id": str(result["queue_id"])}
    if action == "queue.call-next":
        result = reservation_service.call_next_queue(conn, station_id=body.station_id)
        return {**result, "object_type": "queue_record", "object_id": str(result["queue_id"])}
    if action == "queue.cancel":
        result = reservation_service.cancel_queue(
            conn, queue_id=body.queue_id, reason=body.reason
        )
        return {**result, "object_type": "queue_record", "object_id": str(result["queue_id"])}
    if action == "queue.check-in":
        result = reservation_service.check_in_queue(
            conn, queue_id=body.queue_id, method=body.method
        )
        return {**result, "object_type": "arrival_checkin", "object_id": str(result["checkin_id"])}
    if action == "occupancy.release":
        result = reservation_service.release_parking_space(
            conn, occupancy_id=body.occupancy_id, reason=body.reason
        )
        return {**result, "object_type": "parking_occupancy", "object_id": str(result["occupancy_id"])}
    if action == "occupancy.release-stale":
        result = reservation_service.release_stale_checkins(conn, hold_minutes=body.hold_minutes)
        return {**result, "object_type": "parking_occupancy", "object_id": "0"}
    if action == "admission.expire-overdue":
        result = reservation_service.expire_overdue_admissions(conn)
        return {**result, "object_type": "charging_reservation", "object_id": "0"}
    if action == "notice.create":
        result = notice_service.create_notice(
            conn,
            station_id=body.station_id,
            notice_type=body.notice_type,
            severity=body.severity,
            title=body.title,
            content=body.content,
            effective_from=body.effective_from,
            effective_to=body.effective_to,
            created_by=operator,
            related_outage_plan_id=body.related_outage_plan_id,
        )
        return {**result, "object_type": "station_notice", "object_id": str(result["notice_id"])}
    if action == "notice.update":
        result = notice_service.update_notice(
            conn,
            notice_id=body.notice_id,
            operator=operator,
            title=body.title,
            content=body.content,
            severity=body.severity,
            effective_to=body.effective_to,
        )
        return {**result, "object_type": "station_notice", "object_id": str(result["notice_id"])}
    if action == "notice.publish":
        result = notice_service.publish_notice(
            conn, notice_id=body.notice_id, operator=operator
        )
        return {**result, "object_type": "station_notice", "object_id": str(result["notice_id"])}
    if action == "notice.withdraw":
        result = notice_service.withdraw_notice(
            conn, notice_id=body.notice_id, operator=operator, reason=body.reason
        )
        return {**result, "object_type": "station_notice", "object_id": str(result["notice_id"])}
    if action == "notice.publish-recovery":
        result = notice_service.publish_recovery_notice(
            conn,
            original_notice_id=body.original_notice_id,
            title=body.title,
            content=body.content,
            severity=body.severity,
            effective_from=body.effective_from,
            effective_to=body.effective_to,
            operator=operator,
        )
        return {**result, "object_type": "station_notice", "object_id": str(result["notice_id"])}
    if action == "notice.update-notification":
        result = notice_service.update_notification_status(
            conn,
            notification_id=body.notification_id,
            status=body.status,
            provider_message_id=body.provider_message_id,
            failure_reason=body.failure_reason,
        )
        return {**result, "object_type": "notification_record", "object_id": str(result["notification_id"])}
    if action == "notice.expire":
        result = notice_service.expire_notices(conn)
        return {**result, "object_type": "station_notice", "object_id": "0"}
    raise AOperationError("UNKNOWN_ACTION", "未支持的预约排队或公告通知操作", 422)

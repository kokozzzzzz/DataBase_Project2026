"""A 模块（⑥预约排队与到站 / ⑧公告与通知）工作台接口：只读查询与受保护写命令。

课内对应：查询接口使用只读事务，不在查询过程中修改数据；写接口在公共事务边界内
调用存储过程和触发器，按数据库完整性要求（实体完整性=主码非空且唯一、参照完整性=
外码引用有效记录、用户定义完整性=CHECK/唯一约束/过程 SIGNAL）返回明确业务错误。
并发控制采用排它锁（SELECT ... FOR UPDATE）与共享锁（FOR SHARE）配合事务的
两段锁协议；幂等请求键与操作审计表分别对应并发/重复提交控制和数据库安全性中的
审计追踪。接口返回统一使用关系代数查询结果/视图字段，不向前端暴露底层 SQL。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path, Request
import pymysql

from app.database.connection import database_connection
from app.database.procedure import DatabaseProcedureError
from app.services.a_operation_service import AOperationError, execute, translate_database_error

from .a_models import Command
from .auth import current_principal, require_action, require_permission
from .facilities import encode
from .operations import failure_audit, run_operation, verify_actor, write_connection

router = APIRouter(prefix="/api/a", tags=["A预约排队与公告通知"])

MAX_ID = 18446744073709551615


def operation_actor(body: Command, request: Request, user=Depends(current_principal)):
    return require_action(f"a.{body.action}")(request, user)


def _error_detail(raw: str, message: str, default_code: str) -> tuple[str, int]:
    code = raw.strip() if raw and raw.replace("_", "").isalnum() else default_code
    status = 404 if code.endswith("_NOT_FOUND") else 409
    return code, status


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
            callback=lambda: execute(conn, body, user),
        ))
    except HTTPException:
        conn.rollback()
        raise
    except AOperationError as exc:
        failure_audit(conn, user, request, exc.code)
        raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
    except DatabaseProcedureError as exc:
        raw = (exc.detail or "").strip()
        code, status = _error_detail(raw, exc.message, "A_OPERATION_REJECTED")
        failure_audit(conn, user, request, code)
        raise HTTPException(status, detail={"code": code, "message": exc.message}) from exc
    except ValueError as exc:
        failure_audit(conn, user, request, "INVALID_INPUT")
        raise HTTPException(422, detail={"code": "INVALID_INPUT", "message": str(exc)}) from exc
    except pymysql.MySQLError as exc:
        translated = translate_database_error(body.action, exc)
        failure_audit(conn, user, request, translated.code)
        raise HTTPException(
            translated.status,
            detail={"code": translated.code, "message": translated.message},
        ) from exc


def _a_reader(user=Depends(current_principal)):
    if not ({"reservations", "queues", "notices"} & set(user.get("permissions", []))):
        raise HTTPException(403, "当前账号无此查询权限")
    return user


@router.get("/options")
def options(user=Depends(_a_reader)):
    with database_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute("""
                SELECT s.station_id, s.name, s.address, s.status, s.opens_minute, s.closes_minute,
                       s.operator_id, o.name AS operator_name
                FROM station s JOIN `operator` o ON o.operator_id = s.operator_id
                ORDER BY s.station_id DESC LIMIT 500
            """)
            stations = list(cursor.fetchall())
            cursor.execute("""
                SELECT g.gun_id, g.station_id, g.pile_id, g.parking_space_id, g.gun_no,
                       g.gun_type, g.interface_type, g.max_kw, g.status,
                       ps.code AS space_code, s.name AS station_name,
                       p.serial_no AS pile_serial_no, p.model AS pile_model, p.status AS pile_status
                FROM charging_gun g
                JOIN station s ON s.station_id = g.station_id
                JOIN charging_pile p ON p.pile_id = g.pile_id
                JOIN parking_space ps ON ps.parking_space_id = g.parking_space_id
                ORDER BY g.gun_id DESC LIMIT 500
            """)
            guns = list(cursor.fetchall())
            cursor.execute("""
                SELECT user_id, real_name, real_name_status, user_status, balance, level_id
                FROM `user` ORDER BY user_id DESC LIMIT 500
            """)
            users = list(cursor.fetchall())
            cursor.execute("""
                SELECT vehicle_id, user_id, model, battery_capacity_kwh, max_charging_power_kw, vehicle_status
                FROM vehicle ORDER BY vehicle_id DESC LIMIT 500
            """)
            vehicles = list(cursor.fetchall())
            cursor.execute("""
                SELECT op.outage_plan_id, op.station_id, s.name AS station_name, op.gun_id,
                       op.starts_at, op.ends_at, op.reason, op.status
                FROM equipment_outage_plan op
                JOIN station s ON s.station_id = op.station_id
                ORDER BY op.starts_at DESC, op.outage_plan_id DESC LIMIT 300
            """)
            outage_plans = list(cursor.fetchall())
            cursor.execute("""
                SELECT r.reservation_id, r.station_id, s.name AS station_name, r.gun_id, g.gun_no,
                       g.gun_type, g.parking_space_id, ps.code AS space_code, r.user_id,
                       u.real_name AS user_name, r.vehicle_id, v.model AS vehicle_model,
                       r.starts_at, r.ends_at, r.late_grace_minutes,
                       TIMESTAMPADD(MINUTE, r.late_grace_minutes, r.ends_at) AS latest_checkin_at,
                       r.status, r.source, r.consumed_order_id, r.rescheduled_from_id, r.created_at
                FROM charging_reservation r
                JOIN station s ON s.station_id = r.station_id
                JOIN charging_gun g ON g.gun_id = r.gun_id
                JOIN parking_space ps ON ps.parking_space_id = g.parking_space_id
                JOIN `user` u ON u.user_id = r.user_id
                JOIN vehicle v ON v.vehicle_id = r.vehicle_id
                ORDER BY r.reservation_id DESC LIMIT 300
            """)
            reservations = list(cursor.fetchall())
            cursor.execute("""
                SELECT q.queue_id, q.station_id, s.name AS station_name, q.gun_id, g.gun_no,
                       q.ticket_no, q.queue_date, q.priority_class, q.priority_score, q.status,
                       q.user_id, u.real_name AS user_name, q.vehicle_id, v.model AS vehicle_model,
                       q.joined_at, q.called_at, q.call_expires_at, q.consumed_order_id
                FROM queue_record q
                JOIN station s ON s.station_id = q.station_id
                JOIN charging_gun g ON g.gun_id = q.gun_id
                JOIN `user` u ON u.user_id = q.user_id
                JOIN vehicle v ON v.vehicle_id = q.vehicle_id
                ORDER BY q.queue_id DESC LIMIT 300
            """)
            queues = list(cursor.fetchall())
            cursor.execute("""
                SELECT * FROM v_a_parking_occupancy_live
                ORDER BY occupied_at DESC, occupancy_id DESC LIMIT 300
            """)
            occupancies = list(cursor.fetchall())
            cursor.execute("""
                SELECT n.notice_id, n.station_id, s.name AS station_name, n.notice_type, n.severity,
                       n.title, n.status, n.effective_from, n.effective_to, n.published_at,
                       n.withdrawn_at, n.withdraw_reason, n.created_by, n.updated_by,
                       n.related_outage_plan_id, n.recovery_of_notice_id, n.created_at
                FROM station_notice n JOIN station s ON s.station_id = n.station_id
                ORDER BY n.notice_id DESC LIMIT 300
            """)
            notices = list(cursor.fetchall())
            cursor.execute("""
                SELECT nf.notification_id, nf.recipient_id, nr.notice_id, n.title AS notice_title,
                       nr.user_id, nr.vehicle_id, nf.channel, nf.status, nf.sent_at, nf.read_at,
                       nf.failure_reason, nf.retry_count, nf.provider_message_id, nf.created_at
                FROM notification_record nf
                JOIN notice_recipient nr ON nr.recipient_id = nf.recipient_id
                JOIN station_notice n ON n.notice_id = nr.notice_id
                ORDER BY nf.notification_id DESC LIMIT 300
            """)
            notifications = list(cursor.fetchall())
            cursor.execute("""
                SELECT 'RESERVATION' AS channel, reservation_id AS admission_id, user_id, vehicle_id,
                       gun_id, station_id, starts_at AS valid_from,
                       TIMESTAMPADD(MINUTE, late_grace_minutes, ends_at) AS valid_until
                FROM charging_reservation
                WHERE status = 'CHECKED_IN' AND starts_at <= CURRENT_TIMESTAMP
                  AND TIMESTAMPADD(MINUTE, late_grace_minutes, ends_at) > CURRENT_TIMESTAMP
                UNION ALL
                SELECT 'QUEUE', queue_id, user_id, vehicle_id, gun_id, station_id,
                       called_at, call_expires_at
                FROM queue_record
                WHERE status = 'CHECKED_IN' AND called_at <= CURRENT_TIMESTAMP
                  AND call_expires_at > CURRENT_TIMESTAMP
                ORDER BY valid_until LIMIT 100
            """)
            admissions = list(cursor.fetchall())
            cursor.execute("SELECT CURRENT_TIMESTAMP AS server_time")
            server_time = cursor.fetchone()["server_time"]
        conn.rollback()
    return encode({
        "server_time": server_time,
        "stations": stations,
        "guns": guns,
        "users": users,
        "vehicles": vehicles,
        "outage_plans": outage_plans,
        "reservations": reservations,
        "queues": queues,
        "occupancies": occupancies,
        "notices": notices,
        "notifications": notifications,
        "admissions": admissions,
    })


@router.get("/reservations/{reservation_id}", dependencies=[Depends(require_permission("reservations"))])
def reservation_detail(reservation_id: int = Path(ge=1, le=MAX_ID)):
    with database_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute("""
                SELECT r.reservation_id, r.station_id, s.name AS station_name, r.gun_id, g.gun_no,
                       g.gun_type, g.parking_space_id, ps.code AS space_code, r.user_id,
                       u.real_name AS user_name, r.vehicle_id, v.model AS vehicle_model,
                       r.starts_at, r.ends_at, r.late_grace_minutes,
                       TIMESTAMPADD(MINUTE, r.late_grace_minutes, r.ends_at) AS latest_checkin_at,
                       r.status, r.source, r.consumed_order_id, r.rescheduled_from_id,
                       r.cancelled_at, r.cancel_reason, r.consumed_at, r.created_at
                FROM charging_reservation r
                JOIN station s ON s.station_id = r.station_id
                JOIN charging_gun g ON g.gun_id = r.gun_id
                JOIN parking_space ps ON ps.parking_space_id = g.parking_space_id
                JOIN `user` u ON u.user_id = r.user_id
                JOIN vehicle v ON v.vehicle_id = r.vehicle_id
                WHERE r.reservation_id = %s
            """, (reservation_id,))
            reservation = cursor.fetchone()
            if not reservation:
                raise HTTPException(404, "未找到该预约")
            cursor.execute("""
                SELECT log_id, old_status, new_status, changed_at, change_reason
                FROM reservation_status_log WHERE reservation_id = %s ORDER BY log_id
            """, (reservation_id,))
            history = list(cursor.fetchall())
            cursor.execute("""
                SELECT checkin_id, checked_in_at, checkin_method, gun_id, parking_space_id, station_id
                FROM arrival_checkin WHERE reservation_id = %s ORDER BY checkin_id
            """, (reservation_id,))
            checkins = list(cursor.fetchall())
            cursor.execute("""
                SELECT occupancy_id, checkin_id, parking_space_id, gun_id, station_id,
                       occupied_at, released_at, release_reason
                FROM parking_occupancy
                WHERE checkin_id IN (SELECT checkin_id FROM arrival_checkin WHERE reservation_id = %s)
                ORDER BY occupancy_id
            """, (reservation_id,))
            occupancies = list(cursor.fetchall())
        conn.rollback()
    return encode({"reservation": reservation, "status_history": history,
                   "checkins": checkins, "occupancies": occupancies})


@router.get("/queues/{queue_id}", dependencies=[Depends(require_permission("queues"))])
def queue_detail(queue_id: int = Path(ge=1, le=MAX_ID)):
    with database_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute("""
                SELECT q.queue_id, q.station_id, s.name AS station_name, q.gun_id, g.gun_no,
                       q.ticket_no, q.queue_date, q.priority_class, q.priority_score, q.status,
                       q.user_id, u.real_name AS user_name, q.vehicle_id, v.model AS vehicle_model,
                       q.joined_at, q.called_at, q.call_expires_at, q.consumed_order_id,
                       q.cancelled_at, q.cancel_reason, q.consumed_at
                FROM queue_record q
                JOIN station s ON s.station_id = q.station_id
                JOIN charging_gun g ON g.gun_id = q.gun_id
                JOIN `user` u ON u.user_id = q.user_id
                JOIN vehicle v ON v.vehicle_id = q.vehicle_id
                WHERE q.queue_id = %s
            """, (queue_id,))
            queue = cursor.fetchone()
            if not queue:
                raise HTTPException(404, "未找到该排队记录")
            cursor.execute("""
                SELECT log_id, old_status, new_status, changed_at, change_reason
                FROM queue_status_log WHERE queue_id = %s ORDER BY log_id
            """, (queue_id,))
            history = list(cursor.fetchall())
            cursor.execute("""
                SELECT checkin_id, checked_in_at, checkin_method, gun_id, parking_space_id, station_id
                FROM arrival_checkin WHERE queue_id = %s ORDER BY checkin_id
            """, (queue_id,))
            checkins = list(cursor.fetchall())
            cursor.execute("""
                SELECT occupancy_id, checkin_id, parking_space_id, gun_id, station_id,
                       occupied_at, released_at, release_reason
                FROM parking_occupancy
                WHERE checkin_id IN (SELECT checkin_id FROM arrival_checkin WHERE queue_id = %s)
                ORDER BY occupancy_id
            """, (queue_id,))
            occupancies = list(cursor.fetchall())
        conn.rollback()
    return encode({"queue": queue, "status_history": history,
                   "checkins": checkins, "occupancies": occupancies})


@router.get("/notices/{notice_id}", dependencies=[Depends(require_permission("notices"))])
def notice_detail(notice_id: int = Path(ge=1, le=MAX_ID)):
    with database_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute("""
                SELECT n.*, s.name AS station_name
                FROM station_notice n JOIN station s ON s.station_id = n.station_id
                WHERE n.notice_id = %s
            """, (notice_id,))
            notice = cursor.fetchone()
            if not notice:
                raise HTTPException(404, "未找到该公告")
            cursor.execute("""
                SELECT revision_id, revision_no, action, title, content, changed_at, changed_by
                FROM notice_revision WHERE notice_id = %s ORDER BY revision_no
            """, (notice_id,))
            revisions = list(cursor.fetchall())
            cursor.execute("""
                SELECT nr.recipient_id, nr.user_id, u.real_name AS user_name, nr.vehicle_id,
                       nr.reservation_id, nr.queue_id, nr.recipient_reason, nr.created_at,
                       nf.notification_id, nf.channel, nf.status, nf.sent_at, nf.read_at,
                       nf.failure_reason, nf.retry_count, nf.provider_message_id
                FROM notice_recipient nr
                JOIN `user` u ON u.user_id = nr.user_id
                LEFT JOIN notification_record nf ON nf.recipient_id = nr.recipient_id
                WHERE nr.notice_id = %s
                ORDER BY nr.recipient_id, nf.notification_id
            """, (notice_id,))
            recipients = list(cursor.fetchall())
            cursor.execute("SELECT * FROM v_a_notice_delivery_stats WHERE notice_id = %s", (notice_id,))
            stats = cursor.fetchone()
            cursor.execute("SELECT * FROM v_a_outage_affected_users WHERE notice_id = %s ORDER BY recipient_id", (notice_id,))
            affected = list(cursor.fetchall())
        conn.rollback()
    return encode({"notice": notice, "revisions": revisions, "recipients": recipients,
                   "stats": stats, "affected_users": affected})

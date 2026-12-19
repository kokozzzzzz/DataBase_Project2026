"""运营人员办理预约、到站和公告。业务修改和成功记录使用同一个事务。"""
from fastapi import APIRouter, Depends, HTTPException, Request
import pymysql

from app.database.connection import database_connection
from app.database.procedure import DatabaseProcedureError, PROCEDURE_MESSAGES
from app.services import reservation_service as reservations, notice_service as notices
from .a_models import Command
from .auth import current_principal, require_action, require_permission
from .d_models import Id
from .facilities import encode
from .operations import failure_audit, run_operation, verify_actor, write_connection

router = APIRouter(prefix="/api/a", tags=["预约排队与公告通知"])

HANDLERS = {
    "reservation.create": reservations.create_reservation,
    "reservation.reschedule": reservations.reschedule_reservation,
    "reservation.change-gun": reservations.change_reservation_gun,
    "reservation.cancel": reservations.cancel_reservation,
    "reservation.check-in": reservations.check_in_reservation,
    "queue.join": reservations.join_queue,
    "queue.call-next": reservations.call_next_queue,
    "queue.check-in": reservations.check_in_queue,
    "queue.cancel": reservations.cancel_queue,
    "parking.release": reservations.release_parking_space,
    "admission.expire": reservations.expire_overdue_admissions,
    "checkin.release-stale": reservations.release_stale_checkins,
    "notice.create": notices.create_notice,
    "notice.update": notices.update_notice,
    "notice.publish": notices.publish_notice,
    "notice.withdraw": notices.withdraw_notice,
    "notice.recovery": notices.publish_recovery_notice,
    "notice.expire": notices.expire_notices,
    "notification.status": notices.update_notification_status,
}


def actor(body: Command, request: Request, user=Depends(current_principal)):
    return require_action("a." + body.action)(request, user)


def guard_release(cur, occupancy_id):
    # 兼容未更新释放过程的旧库。和开单一样先锁定资格，再检查订单。
    cur.execute("""SELECT ac.reservation_id, ac.queue_id, po.gun_id
        FROM parking_occupancy po JOIN arrival_checkin ac ON ac.checkin_id=po.checkin_id
        WHERE po.occupancy_id=%s""", (occupancy_id,))
    row = cur.fetchone()
    if not row:
        raise ValueError("未找到该车位占用记录")
    if row["reservation_id"]:
        cur.execute("SELECT status FROM charging_reservation WHERE reservation_id=%s FOR UPDATE",
                    (row["reservation_id"],))
    else:
        cur.execute("SELECT status FROM queue_record WHERE queue_id=%s FOR UPDATE", (row["queue_id"],))
    cur.execute("SELECT order_id FROM charging_order WHERE active_gun_id=%s FOR UPDATE", (row["gun_id"],))
    if cur.fetchone():
        raise ValueError("该枪仍有进行中的充电订单，请先结束充电再释放车位")


def guard_recovery(cur, original_id):
    # 串行处理同一原公告，核对不同操作账号和不同请求编号的重复发送。
    cur.execute("SELECT notice_id FROM station_notice WHERE notice_id=%s FOR UPDATE", (original_id,))
    if not cur.fetchone():
        raise ValueError("未找到原停运公告")
    cur.execute("""SELECT object_id FROM console_security_event
        WHERE outcome='WRITE_OK' AND object_type='station_notice'
          AND details->>'$.action'='notice.recovery'
          AND (details->>'$.result.original_notice_id'=%s OR object_id=%s)
        LIMIT 1""", (str(original_id), original_id))
    if cur.fetchone():
        raise ValueError("该公告已关联恢复通知，请查看原记录，勿重复发送")


def execute(conn, body, username):
    args = body.model_dump()
    action = args.pop("action")
    with conn.cursor() as cur:
        if action == "parking.release":
            guard_release(cur, args["occupancy_id"])
        if action == "notice.recovery":
            guard_recovery(cur, args["original_notice_id"])
        if action == "notice.create":
            args["created_by"] = username
        elif action in {"notice.publish", "notice.withdraw", "notice.update", "notice.recovery"}:
            args["operator"] = username

        result = HANDLERS[action](conn, **args)
        if action in {"admission.expire", "checkin.release-stale", "notice.expire"}:
            return dict(result, affected_count=sum(result.values()), object_type="batch", object_id="0")
        if action == "queue.call-next" and not result["has_waiting_queue"]:
            return dict(result, object_type="station", object_id=str(args["station_id"]))
        if "reservation_id" in result or "new_reservation_id" in result:
            key = result.get("new_reservation_id") or result["reservation_id"]
            kind = "charging_reservation"
            cur.execute("""SELECT status, starts_at AS valid_from,
                TIMESTAMPADD(MINUTE,late_grace_minutes,ends_at) AS valid_until
                FROM charging_reservation WHERE reservation_id=%s""", (key,))
        elif "queue_id" in result:
            key, kind = result["queue_id"], "queue_record"
            cur.execute("""SELECT status,called_at AS valid_from,call_expires_at AS valid_until,
                call_expires_at FROM queue_record WHERE queue_id=%s""", (key,))
        elif "notice_id" in result:
            key, kind = result["notice_id"], "station_notice"
            cur.execute("SELECT status FROM station_notice WHERE notice_id=%s", (key,))
        elif "occupancy_id" in result:
            key, kind = result["occupancy_id"], "parking_occupancy"
            cur.execute("SELECT released_at FROM parking_occupancy WHERE occupancy_id=%s", (key,))
        else:
            return dict(result, object_type="notification_record", object_id=str(result["notification_id"]))
        for name, value in cur.fetchone().items():
            result[name] = value.isoformat() if hasattr(value, "isoformat") else value
        if "checkin_id" in result:
            result.update(channel="RESERVATION" if kind == "charging_reservation" else "QUEUE",
                          admission_id=key)
            key, kind = result["checkin_id"], "arrival_checkin"
        return dict(result, object_type=kind, object_id=str(key))


def database_message(code, key):
    if code == 1644 and key in PROCEDURE_MESSAGES:
        return key, PROCEDURE_MESSAGES[key]
    return f"A_DB_{code}", {
        1062: "该记录已存在，请刷新后检查是否已办理",
        1452: "关联记录不存在，请重新选择",
        3819: "字段值与当前业务状态不符，请核对后重试",
        1205: "等待其他操作超时，请保持原内容重试",
        1213: "其他人员正在办理，请保持原内容重试",
    }.get(code, "当前状态不允许此操作，请刷新核对")


@router.post("/commands")
def command(body: Command, request: Request, user=Depends(actor), conn=Depends(write_connection)):
    try:
        verify_actor(conn, user)
        return encode(run_operation(
            conn, actor_id=int(user["account_id"]),
            source_ip=request.client.host if request.client else "unknown",
            request_key=request.headers.get("idempotency-key", ""),
            command=body.model_dump(mode="json"),
            callback=lambda: execute(conn, body, user["username"]),
        ))
    except ValueError as exc:
        code, message = "A_INVALID", str(exc)
    except (DatabaseProcedureError, pymysql.MySQLError) as exc:
        if isinstance(exc, DatabaseProcedureError):
            number, detail = exc.code, exc.detail
        else:
            number, detail = exc.args[0], None
        if number not in (1062, 1452, 3819, 1644, 1205, 1213):
            failure_audit(conn, user, request, "A_DATABASE_ERROR")
            raise HTTPException(503, "暂时无法办理，请检查数据库服务及过程安装情况") from exc
        code, message = database_message(number, detail)
    failure_audit(conn, user, request, code)
    raise HTTPException(409, detail={"code": code, "message": message})


@router.get("/options")
def options(station_id: Id | None = None, user_id: Id | None = None, user=Depends(current_principal)):
    if user["role"] not in ("ADMIN", "STATION", "NOTICE"):
        raise HTTPException(403, "当前账号无办理权限")
    with database_connection() as conn, conn.cursor() as cur:
        cur.execute("START TRANSACTION READ ONLY")
        def rows(sql, params=()):
            cur.execute(sql, params)
            return list(cur.fetchall())
        result = {"stations": rows("SELECT station_id,name,status FROM station ORDER BY station_id DESC LIMIT 500")}
        if user["role"] in ("ADMIN", "NOTICE"):
            result["outage_plans"] = rows("""SELECT outage_plan_id,station_id,gun_id,reason,starts_at,ends_at,status
                FROM equipment_outage_plan WHERE station_id=%s ORDER BY outage_plan_id DESC LIMIT 500""", (station_id,))
        if user["role"] in ("ADMIN", "STATION"):
            result["users"] = rows("""SELECT user_id,real_name_status FROM `user`
                WHERE user_status='ACTIVE' ORDER BY user_id DESC LIMIT 500""")
            result["vehicles"] = rows("""SELECT vehicle_id,user_id,model FROM vehicle
                WHERE user_id=%s AND vehicle_status='ACTIVE' ORDER BY vehicle_id DESC LIMIT 500""", (user_id,))
            result["guns"] = rows("""SELECT g.gun_id,g.station_id,g.gun_no,g.status,g.parking_space_id,
                p.serial_no,p.status AS pile_status,s.name AS station_name
                FROM charging_gun g JOIN charging_pile p ON p.pile_id=g.pile_id JOIN station s ON s.station_id=g.station_id
                WHERE g.station_id=%s ORDER BY g.gun_id DESC LIMIT 500""", (station_id,))
            result["occupancies"] = rows("""SELECT occupancy_id,vehicle_id,gun_id,parking_space_id,occupied_at
                FROM parking_occupancy WHERE station_id=%s AND released_at IS NULL ORDER BY occupancy_id DESC LIMIT 500""",
                (station_id,))
        return encode(result)


@router.get("/notices/{notice_id}", dependencies=[Depends(require_permission("notices"))])
def notice_detail(notice_id: Id):
    with database_connection() as conn, conn.cursor() as cur:
        cur.execute("START TRANSACTION READ ONLY")
        cur.execute("SELECT * FROM station_notice WHERE notice_id=%s", (notice_id,))
        notice = cur.fetchone()
        if not notice:
            raise HTTPException(404, "未找到公告")
        cur.execute("""SELECT revision_no,action,title,content,changed_at,changed_by FROM notice_revision
            WHERE notice_id=%s ORDER BY revision_no DESC LIMIT 100""", (notice_id,))
        revisions = list(cur.fetchall())
        source = """ FROM notification_record n JOIN notice_recipient r ON n.recipient_id=r.recipient_id
                     WHERE r.notice_id=%s"""
        cur.execute("SELECT n.status,COUNT(*) AS total" + source + " GROUP BY n.status", (notice_id,))
        counts = {row["status"]: row["total"] for row in cur.fetchall()}
        cur.execute("""SELECT n.notification_id,n.status,n.channel,n.failure_reason,n.retry_count,
                       n.sent_at,n.read_at""" + source + " ORDER BY n.notification_id DESC LIMIT 100", (notice_id,))
        return encode(dict(notice=notice, revisions=revisions, notifications=list(cur.fetchall()), delivery_counts=counts))

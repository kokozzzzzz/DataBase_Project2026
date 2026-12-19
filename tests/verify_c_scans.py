"""隔离库中分别用心跳扫描、告警扫描账号复验正反权限及两轮扫描。"""
import re

import pymysql

from app.database.connection import database_connection, transaction
from app.run_c_alarm_escalation import run_scan
from app.services.c_service import scan_heartbeat_offline


def verify(heartbeat, escalation, supervisor_id):
    if (not re.fullmatch(r"charging_platform_c_verify_[0-9_]+", heartbeat.database)
            or heartbeat.database != escalation.database or heartbeat.user == escalation.user
            or heartbeat.host != "127.0.0.1" or escalation.host != heartbeat.host or heartbeat.port != escalation.port):
        raise ValueError("仅允许同一本机专用还原库的两个独立账号")

    def deny(conn, sql):
        with conn.cursor() as cur:
            try:
                cur.execute(sql)
            except pymysql.MySQLError as exc:
                assert exc.args[0] in (1142, 1143, 1370), exc.args[0]
            else:
                raise AssertionError("越权请求未被拦截")

    with database_connection(heartbeat) as h, database_connection(escalation) as a:
        for conn in (h, a):
            deny(conn, "SELECT password_hash FROM console_account LIMIT 0")
            deny(conn, "UPDATE inventory SET quantity=quantity WHERE 1=0")
        deny(h, "SELECT alarm_id FROM alarm LIMIT 0")
        deny(a, "UPDATE charging_pile SET status=status WHERE 1=0")
        deny(a, "UPDATE alarm SET alarm_status=alarm_status WHERE 1=0")
        h.rollback()
        a.rollback()
        try:
            with transaction(a):
                run_scan(a, supervisor_id=0, response_timeout_minutes=5)
        except ValueError as exc:
            assert "负责人" in str(exc)
        else:
            raise AssertionError("无效负责人未被拒绝")
        print("PASS 7 项权限反例，拒绝无效负责人")
        for turn in (1, 2):
            with transaction(h):
                offline = scan_heartbeat_offline(h, offline_threshold_seconds=180)
            with transaction(a):
                queued = run_scan(a, supervisor_id=supervisor_id, response_timeout_minutes=5)
            print("扫描轮次", turn, "超时桩", offline, "新增通知", queued)
            if turn == 2:
                assert queued == 0


if __name__ == "__main__":
    import os
    from app.database.config import DatabaseConfig

    def config(prefix):
        return DatabaseConfig(host="127.0.0.1", port=int(os.environ["DB_PORT"]),
                              database=os.environ["C_TEST_SCHEMA"], user=os.environ[prefix+"_USER"],
                              password=os.environ[prefix+"_PASSWORD"])

    verify(config("HEARTBEAT"), config("ALARM"), int(os.environ["C_SUPERVISOR_ID"]))

"""Run one C alarm escalation scan from Task Scheduler or a shell."""

from __future__ import annotations

import argparse

from app.database.connection import database_connection, transaction
from app.services.c_service import scan_alarm_escalations


def run_scan(connection, *, supervisor_id, response_timeout_minutes):
    """在同一事务内校验运营账号，扫描时不读取密码和个人资料。"""
    with connection.cursor() as cursor:
        cursor.execute("""SELECT account_id FROM console_account
                          WHERE account_id=%s AND enabled=1 AND role IN ('ADMIN','MAINTENANCE')
                          FOR SHARE""", (supervisor_id,))
        if not cursor.fetchone():
            raise ValueError("告警负责人须为已启用的管理员或运维账号，请核对运营账号编号")
    return scan_alarm_escalations(connection, response_timeout_minutes=response_timeout_minutes,
                                  supervisor_id=supervisor_id)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--response-timeout-minutes", type=int, required=True)
    parser.add_argument("--supervisor-id", type=int, required=True)
    args = parser.parse_args()

    with database_connection() as connection:
        with transaction(connection):
            notification_count = run_scan(
                connection,
                response_timeout_minutes=args.response_timeout_minutes,
                supervisor_id=args.supervisor_id,
            )

    print(
        f"Queued {notification_count} supervisor notification(s) in "
        "c_alarm_escalation_notification."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

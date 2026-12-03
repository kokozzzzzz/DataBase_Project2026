"""Run one C alarm escalation scan from Task Scheduler or a shell."""

from __future__ import annotations

import argparse

from app.database.connection import database_connection, transaction
from app.services.c_service import scan_alarm_escalations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--response-timeout-minutes", type=int, required=True)
    parser.add_argument("--supervisor-id", type=int, required=True)
    args = parser.parse_args()

    with database_connection() as connection:
        with transaction(connection):
            notification_count = scan_alarm_escalations(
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

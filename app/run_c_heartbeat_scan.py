"""Run one C pile-heartbeat-timeout offline check from Task Scheduler or a shell."""

from __future__ import annotations

import argparse

from app.database.connection import database_connection, transaction
from app.services.c_service import scan_heartbeat_offline


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-threshold-seconds", type=int, required=True)
    args = parser.parse_args()

    with database_connection() as connection:
        with transaction(connection):
            offline_count = scan_heartbeat_offline(
                connection,
                offline_threshold_seconds=args.offline_threshold_seconds,
            )

    print(
        f"Detected {offline_count} commissioned pile(s) with a heartbeat age "
        f">= {args.offline_threshold_seconds} seconds."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

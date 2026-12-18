"""A ⑥⑧ 材料一致性核对：数据字典、ER 图、运行说明、个人报告。

在仓库根目录运行（目标库需已安装 A 结构）：
    python modules/a/工具/check_a_materials.py
    python modules/a/工具/check_a_materials.py --output modules/a/第四天材料/8.4复验_2026-12-02/原始输出/material_check.json

核对内容：
1. 数据字典字段数与 information_schema 的字段名、类型、NULL、主键一致；
2. 数据字典实体行数与数据库实际行数一致；
3. 数据字典“关系与约束”覆盖数据库全部外键、CHECK、唯一约束；
4. 两张局部 ER 图包含全部 A 表及关键键字段，并存在对应 PNG；
5. README 中引用的 SQL/Python/文档路径均存在；
6. 个人测试报告存在且包含 8.4 复验环境标识。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import pymysql
from openpyxl import load_workbook

from app.database.config import DatabaseConfig


ROOT = Path(__file__).resolve().parents[3]
DICTIONARY = ROOT / "modules" / "a" / "design" / "A_06_08_data_dictionary.xlsx"
ER_FILES = (
    ROOT / "modules" / "a" / "业务图" / "05_⑥预约排队_局部ER图.dot",
    ROOT / "modules" / "a" / "业务图" / "06_⑧公告通知_局部ER图.dot",
)
README_FILES = (
    ROOT / "modules" / "a" / "design" / "README.md",
    ROOT / "modules" / "a" / "README.md",
    ROOT / "sql" / "A" / "README.md",
)
REPORT = ROOT / "modules" / "a" / "design" / "A_TEST_REPORT.md"

A_TABLES = (
    "charging_reservation",
    "reservation_status_log",
    "queue_record",
    "queue_status_log",
    "arrival_checkin",
    "parking_occupancy",
    "station_notice",
    "notice_revision",
    "notice_recipient",
    "notification_record",
)

ER_KEY_COLUMNS = {
    "charging_reservation": (
        "reservation_id", "user_id", "vehicle_id", "gun_id", "station_id",
        "starts_at", "ends_at", "late_grace_minutes", "status", "consumed_order_id",
    ),
    "reservation_status_log": (
        "log_id", "reservation_id", "old_status", "new_status", "changed_at",
    ),
    "queue_record": (
        "queue_id", "station_id", "user_id", "vehicle_id", "gun_id",
        "ticket_no", "queue_date", "priority_class", "priority_score",
        "status", "call_expires_at", "consumed_order_id",
    ),
    "queue_status_log": (
        "log_id", "queue_id", "old_status", "new_status", "changed_at",
    ),
    "arrival_checkin": (
        "checkin_id", "reservation_id", "queue_id", "user_id", "vehicle_id",
        "station_id", "gun_id", "parking_space_id", "checked_in_at", "checkin_method",
    ),
    "parking_occupancy": (
        "occupancy_id", "checkin_id", "parking_space_id", "station_id", "gun_id",
        "user_id", "vehicle_id", "occupied_at", "released_at", "release_reason",
        "active_space_id", "active_vehicle_id",
    ),
    "station_notice": (
        "notice_id", "station_id", "notice_type", "severity", "title", "content",
        "status", "effective_from", "effective_to", "published_at", "withdrawn_at",
        "related_outage_plan_id",
    ),
    "notice_revision": (
        "revision_id", "notice_id", "revision_no", "action", "title", "content",
        "changed_at", "changed_by",
    ),
    "notice_recipient": (
        "recipient_id", "notice_id", "user_id", "vehicle_id", "reservation_id",
        "queue_id", "recipient_reason", "created_at",
    ),
    "notification_record": (
        "notification_id", "recipient_id", "channel", "status", "sent_at",
        "read_at", "failure_reason", "retry_count", "provider_message_id",
    ),
}

RUN_ENTRIES = (
    "app/run_reservation_demo.py",
    "app/run_notice_demo.py",
    "app/run_reservation_workflow_demo.py",
    "app/run_notice_workflow_demo.py",
    "app/run_reservation_concurrency_demo.py",
    "tests/verify_a_module.py",
    "tests/verify_a_boundaries.py",
    "modules/a/工具/generate_data_dictionary.py",
    "modules/a/工具/check_a_materials.py",
)


def _count(cursor, sql: str, parameters: tuple[Any, ...] = ()) -> int:
    cursor.execute(sql, parameters)
    return int(cursor.fetchone()["c"])


def check_dictionary(cursor, check) -> None:
    if not DICTIONARY.exists():
        check("数据字典文件存在", False, str(DICTIONARY))
        return
    check("数据字典文件存在", True, str(DICTIONARY))

    workbook = load_workbook(DICTIONARY, read_only=True, data_only=True)
    field_sheet = workbook.worksheets[1]
    field_rows = [
        row for row in field_sheet.iter_rows(min_row=5, values_only=True) if row[4]
    ]
    placeholders = ", ".join(["%s"] * len(A_TABLES))
    cursor.execute(
        f"""
        SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY
          FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE()
           AND TABLE_NAME IN ({placeholders})
        """,
        A_TABLES,
    )
    database_columns = {
        (row["TABLE_NAME"], row["COLUMN_NAME"]): row for row in cursor.fetchall()
    }
    dictionary_columns = {(row[4], row[6]) for row in field_rows}
    check(
        "数据字典字段数与数据库一致",
        len(field_rows) == len(database_columns) and len(database_columns) > 0,
        f"dict={len(field_rows)}, db={len(database_columns)}",
    )
    check(
        "数据字典字段清单与数据库完全一致",
        dictionary_columns == set(database_columns),
        f"missing={sorted(set(database_columns) - dictionary_columns)[:5]}, "
        f"extra={sorted(dictionary_columns - set(database_columns))[:5]}",
    )

    type_mismatch = []
    null_mismatch = []
    pk_mismatch = []
    for row in field_rows:
        key = (row[4], row[6])
        database = database_columns.get(key)
        if database is None:
            continue
        if str(row[9] or "").lower() != str(database["COLUMN_TYPE"]).lower():
            type_mismatch.append(key)
        expected_null = "是" if database["IS_NULLABLE"] == "YES" else "否"
        if str(row[14]) != expected_null:
            null_mismatch.append(key)
        expected_pk = "是" if database["COLUMN_KEY"] == "PRI" else "否"
        if str(row[11]) != expected_pk:
            pk_mismatch.append(key)
    check("数据字典字段类型与数据库一致", not type_mismatch, str(type_mismatch[:5]))
    check("数据字典 NULL 标记与数据库一致", not null_mismatch, str(null_mismatch[:5]))
    check("数据字典主键标记与数据库一致", not pk_mismatch, str(pk_mismatch[:5]))

    entity_sheet = workbook.worksheets[2]
    entity_counts = {}
    for row in entity_sheet.iter_rows(min_row=4, values_only=True):
        if row[2]:
            entity_counts[str(row[2])] = int(row[6] or 0)
    actual_counts = {}
    for table in A_TABLES:
        actual_counts[table] = _count(cursor, f"SELECT COUNT(*) AS c FROM `{table}`")
    check(
        "数据字典实体行数与数据库一致",
        entity_counts == actual_counts,
        f"dict={entity_counts}, db={actual_counts}",
    )

    relation_sheet = workbook.worksheets[3]
    dictionary_constraints = set()
    for row in relation_sheet.iter_rows(min_row=4, values_only=True):
        if row[2]:
            dictionary_constraints.add(
                (str(row[1]), str(row[3]), str(row[2]))
            )
    cursor.execute(
        f"""
        SELECT TABLE_NAME, CONSTRAINT_NAME, CONSTRAINT_TYPE
          FROM information_schema.TABLE_CONSTRAINTS
         WHERE CONSTRAINT_SCHEMA = DATABASE()
           AND TABLE_NAME IN ({placeholders})
           AND CONSTRAINT_TYPE IN ('FOREIGN KEY', 'CHECK', 'UNIQUE')
        """,
        A_TABLES,
    )
    database_constraints = {
        (row["TABLE_NAME"], row["CONSTRAINT_NAME"], row["CONSTRAINT_TYPE"])
        for row in cursor.fetchall()
    }
    missing_constraints = database_constraints - dictionary_constraints
    check(
        "数据字典关系与约束覆盖数据库全部外键/CHECK/唯一约束",
        not missing_constraints,
        f"missing={sorted(missing_constraints)[:8]}",
    )


def check_er(check) -> None:
    combined = ""
    for er_file in ER_FILES:
        if not er_file.exists():
            check(f"ER 图源文件存在：{er_file.name}", False, str(er_file))
            continue
        check(f"ER 图源文件存在：{er_file.name}", True, str(er_file))
        combined += er_file.read_text(encoding="utf-8")
        png = er_file.with_suffix(".png")
        check(
            f"ER 图 PNG 存在：{png.name}",
            png.exists() and png.stat().st_size > 0,
            str(png),
        )
    check(
        "局部 ER 图包含全部 10 张 A 表",
        all(table in combined for table in A_TABLES),
        str([table for table in A_TABLES if table not in combined]),
    )
    missing_fields = []
    for table, columns in ER_KEY_COLUMNS.items():
        for column in columns:
            if column not in combined:
                missing_fields.append(f"{table}.{column}")
    check("局部 ER 图包含主键/外键/业务键字段", not missing_fields, str(missing_fields[:8]))


def check_readme_paths(check) -> None:
    referenced: set[str] = set()
    for readme in README_FILES:
        if not readme.exists():
            check(f"运行说明存在：{readme.name}", False, str(readme))
            continue
        check(f"运行说明存在：{readme.name}", True, str(readme))
        text = readme.read_text(encoding="utf-8")
        referenced.update(re.findall(r"`([^`\n]+)`", text))
        check(
            f"运行说明包含 8.4 复验说明：{readme.name}",
            "8.4" in text,
            "未找到 8.4 字样",
        )
    missing = []
    checked = 0
    for path in sorted(referenced):
        if not re.match(r"^(sql|app|tests|docs|A)/", path):
            continue
        if any(token in path for token in ("*", "...", "<", ">", "..")):
            continue
        if not (path.endswith("/") or Path(path).suffix):
            continue
        checked += 1
        if not (ROOT / path).exists():
            missing.append(path)
    check(
        "README 引用的 SQL/Python/文档路径均存在",
        not missing,
        f"checked={checked}, missing={missing[:8]}",
    )
    missing_entries = [entry for entry in RUN_ENTRIES if not (ROOT / entry).exists()]
    check(
        "README 声明的运行入口全部存在",
        not missing_entries,
        str(missing_entries),
    )


def check_report(check) -> None:
    if not REPORT.exists():
        check("个人测试报告存在", False, str(REPORT))
        return
    content = REPORT.read_text(encoding="utf-8")
    check("个人测试报告存在", True, str(REPORT))
    check("个人测试报告包含 8.4.13 复验结论", "8.4.13" in content, "未找到 8.4.13")
    check(
        "个人测试报告包含边界复验结果",
        "35 PASS" in content or "边界复验" in content,
        "未找到边界复验结果",
    )


def run(output: Path | None = None) -> int:
    checks: list[dict[str, Any]] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        checks.append(
            {
                "检查": name,
                "结果": "PASS" if condition else "FAIL",
                "说明": detail,
            }
        )
        print(("PASS " if condition else "FAIL ") + name)

    config = DatabaseConfig.from_env()
    connection = pymysql.connect(
        host=config.host,
        port=config.port,
        user=config.user,
        password=config.password,
        database=config.database,
        charset=config.charset,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION time_zone='+08:00'")
            cursor.execute("SELECT VERSION() AS version, DATABASE() AS db")
            environment = cursor.fetchone()
            check_dictionary(cursor, check)
        check_er(check)
        check_readme_paths(check)
        check_report(check)
    finally:
        connection.close()

    passed = sum(1 for item in checks if item["结果"] == "PASS")
    failed = len(checks) - passed
    print(f"\n汇总：{passed} PASS / {failed} FAIL / {len(checks)} total")

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "environment": environment,
            "checks": checks,
            "summary": {
                "passed": passed,
                "failed": failed,
                "total": len(checks),
            },
        }
        output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"结果已写入 {output}")

    return 0 if failed == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="A ⑥⑧ 材料一致性核对")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="可选：JSON 结果输出文件",
    )
    args = parser.parse_args()
    try:
        return run(args.output)
    except pymysql.MySQLError as exc:
        print(f"数据库错误：{exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

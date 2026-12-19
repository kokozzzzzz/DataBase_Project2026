"""只读导出指定库（含独立演示库）的元数据快照，不导出业务明细。

与 tools/export_schema_snapshot.py 的差别：库名由 --schema 指定，便于核验
charging_platform_d_verify_20261219_88 这类独立演示库，不需要修改 .env 的 DB_NAME。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pymysql
from dotenv import load_dotenv

REPO = Path(__file__).resolve().parents[1]
ADMIN_ENV = REPO / ".demo-local/db-admin.env"

QUERIES = {
    "environment": "SELECT VERSION() AS version, @@session.time_zone AS zone, DATABASE() AS schema_name",
    "tables": (
        "SELECT TABLE_NAME, TABLE_COMMENT, ENGINE, TABLE_COLLATION FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME"
    ),
    "columns": (
        "SELECT TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, "
        "COLUMN_KEY, EXTRA, COLUMN_COMMENT, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE, "
        "DATETIME_PRECISION, GENERATION_EXPRESSION FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME, ORDINAL_POSITION"
    ),
    "keys": (
        "SELECT k.TABLE_NAME, k.CONSTRAINT_NAME, t.CONSTRAINT_TYPE, k.COLUMN_NAME, k.ORDINAL_POSITION, "
        "k.REFERENCED_TABLE_NAME, k.REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE k "
        "JOIN information_schema.TABLE_CONSTRAINTS t ON t.CONSTRAINT_SCHEMA=k.CONSTRAINT_SCHEMA "
        "AND t.TABLE_NAME=k.TABLE_NAME AND t.CONSTRAINT_NAME=k.CONSTRAINT_NAME "
        "WHERE k.TABLE_SCHEMA=DATABASE() ORDER BY k.TABLE_NAME, k.CONSTRAINT_NAME, k.ORDINAL_POSITION"
    ),
    "indexes": (
        "SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE, SEQ_IN_INDEX, COLUMN_NAME, INDEX_TYPE, EXPRESSION "
        "FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() "
        "ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX"
    ),
    "checks": (
        "SELECT t.TABLE_NAME, c.CONSTRAINT_NAME, c.CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS c "
        "JOIN information_schema.TABLE_CONSTRAINTS t ON t.CONSTRAINT_SCHEMA=c.CONSTRAINT_SCHEMA "
        "AND t.CONSTRAINT_NAME=c.CONSTRAINT_NAME WHERE c.CONSTRAINT_SCHEMA=DATABASE() "
        "ORDER BY t.TABLE_NAME, c.CONSTRAINT_NAME"
    ),
    "views": (
        "SELECT TABLE_NAME, VIEW_DEFINITION, DEFINER, SECURITY_TYPE FROM information_schema.VIEWS "
        "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME"
    ),
    "routines": (
        "SELECT ROUTINE_NAME, ROUTINE_TYPE, DEFINER, SECURITY_TYPE FROM information_schema.ROUTINES "
        "WHERE ROUTINE_SCHEMA=DATABASE() ORDER BY ROUTINE_TYPE, ROUTINE_NAME"
    ),
    "triggers": (
        "SELECT TRIGGER_NAME, EVENT_OBJECT_TABLE, ACTION_TIMING, EVENT_MANIPULATION, ACTION_STATEMENT "
        "FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE() ORDER BY TRIGGER_NAME"
    ),
}


def _apply_admin_env(path: Path) -> None:
    """读取本机管理员凭据（.demo-local/db-admin.env，不进版本库）覆盖 .env 的连接账号。"""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key in ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT") and value:
            os.environ[key] = value


def export(schema: str, output: Path, with_counts: bool, admin_env: Path | None = ADMIN_ENV) -> dict:
    load_dotenv(REPO / ".env")
    if admin_env is not None:
        _apply_admin_env(admin_env)
    conn = pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD") or "",
        database=schema,
        charset=os.getenv("DB_CHARSET", "utf8mb4"),
        connect_timeout=10,
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SET SESSION time_zone = '+08:00'")
            data: dict = {}
            for name, sql in QUERIES.items():
                cur.execute(sql)
                data[name] = cur.fetchall()
            base = {r["TABLE_NAME"] for r in data["tables"]}
            view_cols = [r for r in data["columns"] if r["TABLE_NAME"] not in base]
            data["view_columns"] = view_cols
            data["columns"] = [r for r in data["columns"] if r["TABLE_NAME"] in base]
            data["counts"] = {}
            if with_counts:
                for table in sorted(base):
                    if not table.replace("_", "").isalnum():
                        continue
                    cur.execute("SELECT COUNT(*) AS n FROM `" + table + "`")
                    data["counts"][table] = cur.fetchone()["n"]
    finally:
        conn.close()

    stats = {
        "schema": schema,
        "mysql": data["environment"][0]["version"],
        "base_tables": len(data["tables"]),
        "base_columns": len(data["columns"]),
        "views": len(data["views"]),
        "routines": len(data["routines"]),
        "procedures": sum(1 for r in data["routines"] if r["ROUTINE_TYPE"] == "PROCEDURE"),
        "functions": sum(1 for r in data["routines"] if r["ROUTINE_TYPE"] == "FUNCTION"),
        "triggers": len(data["triggers"]),
        "index_objects": len({(r["TABLE_NAME"], r["INDEX_NAME"]) for r in data["indexes"]}),
        "foreign_keys": len({(r["TABLE_NAME"], r["CONSTRAINT_NAME"]) for r in data["keys"]
                             if r["CONSTRAINT_TYPE"] == "FOREIGN KEY"}),
        "checks": len(data["checks"]),
    }
    data["stats"] = stats
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="只读导出指定库的元数据快照（含独立演示库）")
    parser.add_argument("--schema", default="charging_platform", help="要导出的库名")
    parser.add_argument("--output", type=Path, default=None, help="输出 JSON 路径")
    parser.add_argument("--no-counts", action="store_true", help="不统计每张表的行数（更快）")
    parser.add_argument("--admin-env", type=Path, default=ADMIN_ENV,
                        help="本机管理员凭据文件（默认 .demo-local/db-admin.env，不进版本库）")
    args = parser.parse_args()
    output = args.output or REPO / "docs/materials/01_数据字典" / f"schema_snapshot_{args.schema}.json"
    stats = export(args.schema, output, not args.no_counts, args.admin_env)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("saved", output)


if __name__ == "__main__":
    main()

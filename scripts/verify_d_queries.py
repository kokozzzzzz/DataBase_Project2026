"""Compare all six D SQL pairs in a read-only snapshot and save actual plans."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
import re

from app.database.config import DatabaseConfig
from app.database.connection import database_connection


def verify(config, output):
    script = Path(__file__).resolve().parents[1] / "sql/D/07_query_alternatives.sql"
    sections = re.split(r"(?m)^-- (Q[1-6][AB])$", script.read_text(encoding="utf-8"))
    queries = dict(zip(sections[1::2], sections[2::2], strict=True))
    output.mkdir(parents=True, exist_ok=True)
    with database_connection(config) as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        cursor.execute("SELECT DATABASE() AS schema_name, VERSION() AS mysql, CURRENT_TIMESTAMP AS tested_at")
        report = {"environment": cursor.fetchone(), "comparisons": []}
        for index in range(1, 7):
            data = []
            for variant in "AB":
                key = f"Q{index}{variant}"
                query = queries[key].strip().removesuffix(";")
                cursor.execute(query)
                data.append(cursor.fetchall())
                cursor.execute("EXPLAIN ANALYZE " + query)
                plan = cursor.fetchone()["EXPLAIN"]
                (output / f"{key}.txt").write_text(plan, encoding="utf-8")
            if not data[0] or data[0] != data[1]:
                raise AssertionError(f"Q{index} results are empty or differ: {len(data[0])}/{len(data[1])}")
            report["comparisons"].append({"query": f"Q{index}", "rows": len(data[0]), "result": "PASS"})
    (output / "results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = DatabaseConfig.from_env()
    if args.schema:
        if not re.fullmatch(r"charging_platform_d_verify_[0-9]{8}(?:_[0-9]{1,6})?",args.schema):
            parser.error("请指定 D 隔离库名")
        config = replace(config,database=args.schema)
    print(json.dumps(verify(config,args.output),ensure_ascii=False,indent=2,default=str))

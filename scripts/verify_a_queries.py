"""Compare all A SQL pairs in a read-only snapshot and save actual plans."""

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database.config import DatabaseConfig
from app.database.connection import database_connection


def verify(config, output):
    script = Path(__file__).resolve().parents[1] / "sql/A/12_query_alternatives.sql"
    sections = re.split(
        r"(?m)^-- (A\d+[AB])\b[^\r\n]*$", script.read_text(encoding="utf-8")
    )
    queries = dict(zip(sections[1::2], sections[2::2], strict=True))
    indices = sorted({int(key[1:-1]) for key in queries})
    expected = {f"A{index}{variant}" for index in indices for variant in "AB"}
    if not indices or set(queries) != expected:
        raise AssertionError(f"unexpected A query sections: {sorted(queries)}")

    output.mkdir(parents=True, exist_ok=True)
    with database_connection(config) as conn, conn.cursor() as cursor:
        cursor.execute("SET SESSION time_zone = '+08:00'")
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        cursor.execute(
            "SELECT DATABASE() AS schema_name, VERSION() AS mysql, CURRENT_TIMESTAMP AS tested_at"
        )
        report = {"environment": cursor.fetchone(), "comparisons": []}

        for index in indices:
            data = []
            columns = []
            for variant in "AB":
                key = f"A{index}{variant}"
                query = queries[key].strip().removesuffix(";").strip()
                cursor.execute(query)
                columns.append([description[0] for description in cursor.description])
                data.append(cursor.fetchall())

                cursor.execute("EXPLAIN ANALYZE " + query)
                plan = cursor.fetchone()["EXPLAIN"]
                (output / f"{key}.txt").write_text(plan + "\n", encoding="utf-8")

            if columns[0] != columns[1]:
                raise AssertionError(f"A{index} columns differ: {columns[0]} / {columns[1]}")
            if not data[0] or data[0] != data[1]:
                raise AssertionError(
                    f"A{index} results are empty or differ: {len(data[0])}/{len(data[1])}"
                )

            report["comparisons"].append(
                {
                    "query": f"A{index}",
                    "rows": len(data[0]),
                    "columns": columns[0],
                    "result": "PASS",
                    "plans": [f"A{index}A.txt", f"A{index}B.txt"],
                }
            )

    (output / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(DatabaseConfig.from_env(), args.output),
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )

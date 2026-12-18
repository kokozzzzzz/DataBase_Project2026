"""Compare all six C SQL pairs in a read-only snapshot and save actual plans."""

import argparse
import json
from pathlib import Path
import re

from app.database.config import DatabaseConfig
from app.database.connection import database_connection


def verify(config, output):
    script = Path(__file__).resolve().parents[1] / "sql/C/16_query_alternatives.sql"
    sections = re.split(r"(?m)^-- (C[1-6][AB])\b[^\r\n]*$", script.read_text(encoding="utf-8"))
    queries = dict(zip(sections[1::2], sections[2::2], strict=True))
    expected = {f"C{index}{variant}" for index in range(1, 7) for variant in "AB"}
    if set(queries) != expected:
        raise AssertionError(f"unexpected C query sections: {sorted(queries)}")

    output.mkdir(parents=True, exist_ok=True)
    with database_connection(config) as conn, conn.cursor() as cursor:
        cursor.execute("SET SESSION time_zone = '+08:00'")
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        cursor.execute(
            "SELECT DATABASE() AS schema_name, VERSION() AS mysql, CURRENT_TIMESTAMP AS tested_at"
        )
        report = {"environment": cursor.fetchone(), "comparisons": []}

        for index in range(1, 7):
            data = []
            columns = []
            for variant in "AB":
                key = f"C{index}{variant}"
                query = queries[key].strip().removesuffix(";").strip()
                cursor.execute(query)
                columns.append([description[0] for description in cursor.description])
                data.append(cursor.fetchall())

                cursor.execute("EXPLAIN ANALYZE " + query)
                plan = cursor.fetchone()["EXPLAIN"]
                (output / f"{key}.txt").write_text(plan + "\n", encoding="utf-8")

                cursor.execute("EXPLAIN " + query)
                explain = cursor.fetchall()
                (output / f"{key}.explain.json").write_text(
                    json.dumps(explain, ensure_ascii=False, indent=2, default=str) + "\n",
                    encoding="utf-8",
                )

            if columns[0] != columns[1]:
                raise AssertionError(f"C{index} columns differ: {columns[0]} / {columns[1]}")
            if not data[0] or data[0] != data[1]:
                raise AssertionError(
                    f"C{index} results are empty or differ: {len(data[0])}/{len(data[1])}"
                )

            report["comparisons"].append(
                {
                    "query": f"C{index}",
                    "rows": len(data[0]),
                    "columns": columns[0],
                    "result": "PASS",
                    "plans": [f"C{index}A.txt", f"C{index}B.txt"],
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

# -*- coding: utf-8 -*-
"""供各材料生成脚本共用的“最新统计口径”读取器：优先最终演示库快照。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DICT = ROOT / "docs/materials/01_数据字典"
DEMO = DICT / "schema_snapshot_charging_platform_d_verify_20261219_88.json"
MAIN = DICT / "schema_snapshot_charging_platform_20261219.json"


def snapshot_path() -> Path:
    return DEMO if DEMO.is_file() else MAIN


def stats() -> dict:
    snap = json.loads(snapshot_path().read_text(encoding="utf-8"))
    s = dict(snap.get("stats") or {})
    if not s:
        s = {
            "schema": "charging_platform",
            "base_tables": len(snap["tables"]),
            "base_columns": len(snap["columns"]),
            "views": len(snap.get("views", [])),
            "routines": len(snap.get("routines", [])),
            "triggers": len(snap.get("triggers", [])),
            "index_objects": len({(r["TABLE_NAME"], r["INDEX_NAME"]) for r in snap["indexes"]}),
            "foreign_keys": len({(k["TABLE_NAME"], k["CONSTRAINT_NAME"]) for k in snap["keys"]
                                 if k["CONSTRAINT_TYPE"] == "FOREIGN KEY"}),
            "checks": len(snap["checks"]),
        }
    s["snapshot_file"] = snapshot_path().name
    return s


def line() -> str:
    s = stats()
    return (f"{s['base_tables']} 张基表 / {s['base_columns']} 字段、{s['views']} 视图、{s['routines']} 存储过程、"
            f"{s['triggers']} 触发器、{s['index_objects']} 索引、{s['foreign_keys']} 物理外键、{s['checks']} CHECK")

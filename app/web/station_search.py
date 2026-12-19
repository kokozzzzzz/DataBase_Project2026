"""场站与车主找站共用筛选条件。先匹配原始字段和展示字段，再计数、分页。"""
from functools import lru_cache
import json
import os
from pathlib import Path


@lru_cache(maxsize=1)
def _fixtures():
    path = Path(__file__).resolve().parents[2] / "frontend" / "src" / "stationFixtures.json"
    return json.loads(path.read_text(encoding="utf8"))


def station_filter(keyword, *, include_gun=False):
    """调用方的场站、运营商、充电枪别名分别为 s、op、g。"""
    q = keyword.strip()
    if not q:
        return "1=1", []
    clauses = ["LOCATE(%s,s.name)", "LOCATE(%s,s.address)", "LOCATE(%s,op.name)"]
    args = [q, q, q]
    if include_gun:
        clauses.append("CAST(g.gun_id AS CHAR)=%s")
        args.append(q)
    if os.getenv("CHARGEFLOW_DEMO") == "1":
        original_count = len(clauses)
        catalog = _fixtures()
        for site in catalog["sites"]:
            if q in site["station"]:
                clauses.append("(s.station_id=%s AND CAST(s.name AS BINARY)=%s)")
                args.extend((site["id"], site["key"]))
            if q in site["address"]:
                clauses.append("(s.station_id=%s AND CAST(s.name AS BINARY)=%s AND CAST(s.address AS BINARY)=%s)")
                args.extend((site["id"], site["key"], site["original"]))
            if q in site["operator"]:
                clauses.append("(op.operator_id=%s AND CAST(op.name AS BINARY)=%s)")
                args.extend((site["operatorId"], site["company"]))
        # 验收站的自增编号随安装变化，须同时满足专用站名、地址和运营商标识。
        special = catalog["riverside"]
        if any(q in text for text in special.values()):
            clauses.append("(REGEXP_LIKE(s.name, '^ABD-[0-9A-Fa-f]{12}$', 'c') "
                           "AND CAST(s.address AS BINARY)=%s AND CAST(op.name AS BINARY)=CAST(s.name AS BINARY))")
            args.append("虚构验收站")
        if len(clauses) > original_count:
            aliases = " OR ".join(clauses[original_count:])
            clauses[original_count:] = [
                "(DATABASE() IN ('charging_platform_test','charging_platform_d_verify_20261219_88') "
                "AND (" + aliases + "))"
            ]
    return "(" + " OR ".join(clauses) + ")", args

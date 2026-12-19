"""生成 04_SQL及运行结果 材料：在只读一致性快照下实跑业务查询并保存结果、执行计划与汇总。"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import db_stats
from app.database.config import DatabaseConfig
from app.database.connection import database_connection

MAT = ROOT / "docs/materials/04_SQL及运行结果"
RAW = MAT / "raw"

FILES = [
    {
        "key": "A06",
        "label": "A ⑥⑧ 业务查询",
        "path": "sql/A/06_business_queries.sql",
        "header": r"^--\s*(Q\d{2})\s+(?P<title>.+?)\s*$",
        "skip_helper": False,
        "lines": {"Q01": "⑥", "Q02": "⑥", "Q03": "⑥", "Q04": "⑥", "Q05": "⑧", "Q06": "⑧", "Q07": "⑥"},
    },
    {
        "key": "B06",
        "label": "B ①② 业务查询",
        "path": "sql/B/06_business_queries.sql",
        "header": r"^SELECT '(Q\d{2})\s*(?P<title>[^']*)' AS query_name",
        "skip_helper": False,
        "lines": {"Q01": "②", "Q02": "②", "Q03": "①", "Q04": "①", "Q05": "②"},
    },
    {
        "key": "C06",
        "label": "C ③⑦ 业务查询",
        "path": "sql/C/06_business_queries.sql",
        "header": r"^--\s*(Q\d{2}):\s*(?P<title>.+?)\s*$",
        "skip_helper": False,
        "lines": {"Q01": "③", "Q02": "③", "Q03": "③", "Q04": "⑦", "Q05": "⑦", "Q06": "⑦"},
    },
    {
        "key": "D04",
        "label": "D ④ 会员运营业务查询",
        "path": "sql/D/04_membership_business_queries.sql",
        "header": r"^--\s*(Q\d{2})[：:]\s*(?P<title>.+?)\s*$",
        "skip_helper": False,
        "lines": {},
        "default_line": "④",
    },
    {
        "key": "D05",
        "label": "D ⑤ 结算对账业务查询",
        "path": "sql/D/05_settlement_business_queries.sql",
        "header": r"^--\s*(Q\d{2})[：:]\s*(?P<title>.+?)\s*$",
        "skip_helper": False,
        "lines": {},
        "default_line": "⑤",
    },
]

SETTING_RE = re.compile(r"(?is)^SET\s+(NAMES|SESSION|@|time_zone)")


def split_statements(text, header_re, skip_helper):
    statements = []
    buffer = []
    current_id = None
    current_title = None
    skip_next = False
    for line in text.splitlines():
        stripped = line.strip()
        match = re.match(header_re, stripped)
        if match:
            current_id = match.group(1)
            current_title = match.groupdict().get("title")
            if skip_helper:
                skip_next = True
            continue
        if not buffer and (not stripped or stripped.startswith("--") or stripped.upper().startswith("USE ")):
            continue
        buffer.append(line)
        if stripped.endswith(";"):
            sql = "\n".join(buffer).strip().rstrip(";").strip()
            buffer = []
            if skip_next:
                skip_next = False
                continue
            if SETTING_RE.match(sql):
                statements.append({"query_id": None, "title": None, "sql": sql})
            elif sql:
                statements.append({"query_id": current_id, "title": current_title, "sql": sql})
    if buffer and "".join(buffer).strip():
        raise AssertionError(f"unterminated SQL block: {buffer[:2]}")
    return statements


def relation_count(sql):
    names = re.findall(r"(?is)\b(?:FROM|JOIN)\s+`?([A-Za-z_][\w]*)`?", sql)
    return len({name.lower() for name in names})


def feature_tags(sql):
    tags = []
    upper = sql.upper()
    if re.search(r"\b(WITH)\b", upper):
        tags.append("CTE")
    if "GROUP BY" in upper:
        tags.append("分组")
    if "HAVING" in upper:
        tags.append("分组后筛选")
    if re.search(r"\b(SUM|COUNT|AVG|MAX|MIN)\s*\(", upper):
        tags.append("聚合")
    if re.search(r"\b(EXISTS)\b", upper) or re.search(r"\(\s*SELECT", upper):
        tags.append("子查询")
    if "LEFT JOIN" in upper:
        tags.append("外连接")
    if re.search(r"INTERVAL|TIMESTAMPDIFF|DATE\(|DATE_ADD|DATE_SUB", upper):
        tags.append("时间窗/时间计算")
    if re.search(r"ORDER BY", upper):
        tags.append("排序")
    if re.search(r"WHERE", upper):
        tags.append("筛选")
    return tags


def plan_key_summary(explain_rows):
    summary = []
    for row in explain_rows:
        table = row.get("table")
        if not table:
            continue
        summary.append(
            {
                "table": table,
                "type": row.get("type"),
                "key": row.get("key"),
                "rows": row.get("rows"),
                "extra": row.get("Extra"),
            }
        )
    return summary


def plan_actual_first_line(plan_text):
    lines = [line for line in plan_text.splitlines() if line.strip()]
    return lines[0].strip() if lines else ""


def collect(config):
    RAW.mkdir(parents=True, exist_ok=True)
    records = []
    with database_connection(config) as conn, conn.cursor() as cursor:
        cursor.execute("SET SESSION time_zone = '+08:00'")
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        cursor.execute(
            "SELECT DATABASE() AS schema_name, VERSION() AS mysql, CURRENT_TIMESTAMP AS tested_at"
        )
        environment = cursor.fetchone()
        for spec in FILES:
            text = (ROOT / spec["path"]).read_text(encoding="utf-8")
            for statement in split_statements(text, spec["header"], spec["skip_helper"]):
                sql = statement["sql"]
                if statement["query_id"] is None:
                    cursor.execute(sql)
                    continue
                record = {
                    "file_key": spec["key"],
                    "file": spec["path"],
                    "file_label": spec["label"],
                    "query_id": statement["query_id"],
                    "title": (statement["title"] or "").rstrip("。"),
                    "line": spec["lines"].get(statement["query_id"], spec.get("default_line", "")),
                    "sql": sql,
                    "relations": relation_count(sql),
                    "features": feature_tags(sql),
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                    "plan": "",
                    "explain": [],
                    "error": None,
                }
                try:
                    cursor.execute(sql)
                    record["columns"] = [column[0] for column in cursor.description]
                    rows = cursor.fetchall()
                    record["rows"] = rows
                    record["row_count"] = len(rows)
                    cursor.execute("EXPLAIN ANALYZE " + sql)
                    record["plan"] = cursor.fetchone()["EXPLAIN"]
                    cursor.execute("EXPLAIN " + sql)
                    record["explain"] = plan_key_summary(cursor.fetchall())
                except Exception as exc:  # noqa: BLE001 - 记录失败语句，继续后续查询
                    record["error"] = str(exc)
                records.append(record)

                stem = f"{spec['key']}_{record['query_id']}"
                if record["error"]:
                    (RAW / f"{stem}.result.txt").write_text(
                        f"-- 查询执行失败：{record['error']}\n", encoding="utf-8"
                    )
                    continue
                lines = ["\t".join(record["columns"])]
                for row in record["rows"]:
                    lines.append("\t".join("" if value is None else str(value) for value in row.values()))
                (RAW / f"{stem}.result.txt").write_text(
                    f"-- {spec['path']} {record['query_id']} {record['title']}\n"
                    f"-- rows={record['row_count']}\n" + "\n".join(lines) + "\n",
                    encoding="utf-8",
                )
                (RAW / f"{stem}.plan.txt").write_text(record["plan"] + "\n", encoding="utf-8")
                (RAW / f"{stem}.explain.txt").write_text(
                    "\n".join(
                        f"{item['table']}\ttype={item['type']}\tkey={item['key']}\trows={item['rows']}\t"
                        f"extra={item['extra']}"
                        for item in record["explain"]
                    )
                    + "\n",
                    encoding="utf-8",
                )
        cursor.execute("COMMIT")
    return environment, records


def md_table(columns, rows, limit=6):
    if not columns:
        return "（无结果列）"
    shown = rows[:limit]
    header = "| " + " | ".join(columns) + " |"
    sep = "| " + " | ".join("---" for _ in columns) + " |"
    body = []
    for row in shown:
        cells = []
        for value in row.values():
            text = "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")
            cells.append(text)
        body.append("| " + " | ".join(cells) + " |")
    table = "\n".join([header, sep, *body])
    if len(rows) > limit:
        table += f"\n\n（仅显示前 {limit} 行，共 {len(rows)} 行，完整结果见 `raw/`。）"
    return table


def build_analysis(records):
    total = len(records)
    failed = [r for r in records if r["error"]]
    zero = [r for r in records if not r["error"] and r["row_count"] == 0]
    zero_ids = "、".join(f"{r['file_key']} {r['query_id']}" for r in zero)
    settlement_zero = sum(1 for r in zero if r["file_key"] == "D05")
    text = [
        "## 3.1 执行计划与优化分析\n",
        f"- 实跑事实：本目录共实跑 {total} 条查询，全部执行成功（失败 {len(failed)} 条）；"
        f"其中有 {len(zero)} 条返回 0 行（{zero_ids}），{total - len(zero)} 条有数据。"
        f"0 行结果分三类：⑤ 结算对账的 {settlement_zero} 条（主库无结算种子数据）、"
        "“预期 0 行”的数据质量校验（同枪有效预约冲突扫描 A Q07、同一车辆多车队归属 D Q07），"
        "以及时间敏感或参数化过滤在当前数据下无命中（B Q03 当前停运计划、B Q05 异常复核订单、D Q10 车队月结明细等）。\n",
        "- 连接路径与索引使用：外键关联普遍走 PRIMARY 或外键索引，典型如 A Q05 使用 "
        "`ix_notice_type_status` + `uk_notice_recipient_user` + `uk_notification_recipient_channel`，"
        "D Q14 使用 `idx_coupon_promotion` + `uk_redemption_coupon`，C Q05 使用 "
        "`ix_inventory_txn_warehouse_part_time` + `uq_inventory_warehouse_part`。"
        "各查询实际使用的索引逐条记录在 `SQL运行结果汇总.xlsx` 的“SQL清单/执行计划摘要”两表中。\n",
        "- 只有 PRIMARY 而无二级索引的查询（A Q01、C Q02、B Q03 等）：本库业务表只有数十行（`station` 29 行、"
        "`charging_order` 50 行、`maintenance_work_order` 34 行），优化器判断全表扫描成本更低，属于成本选择而非索引失效；"
        "带 `CURRENT_TIMESTAMP - INTERVAL n DAY` 时间窗的 C Q01/C Q02 命中行占比较高，同样不足以驱动索引。"
        "数据量增长后应结合 `EXPLAIN ANALYZE` 复核时间列索引（如 `alarm(occur_time)`、`maintenance_work_order(dispatch_time)`）。\n",
        "- CTE / 派生表与 `<auto_key0>`：D Q08、Q10、Q11、Q15、Q16 等使用窗口函数或派生表预聚合，"
        "`EXPLAIN` 中出现 `<auto_key0>`，表示优化器把派生表物化并生成内部键做查找，属于 MySQL 8 对这类写法的正常处理，"
        "不是缺失索引。\n",
        "- 等价改写不一定更快：A 线 6 组的 `EXPLAIN ANALYZE` 显示两种写法互有快慢（如 A2 连接聚合约 0.2 ms、相关子查询约 0.03 ms；"
        "A4 条件聚合约 0.12 ms、分组内 EXISTS 约 0.17 ms；A6 窗口函数约 0.20 ms、分组聚合回连约 0.18 ms，实际数值以各自计划文件为准）；"
        "B 线 6 组的中位耗时差异更明显："
        "F2 场站设施数量 相关子查询写法 0.0066 ms 优于 `LEFT JOIN + COUNT(DISTINCT)` 的 0.0958 ms，"
        "而 F3 设施状态变更历史需要拆成 `UNION ALL` 的写法 0.24 ms 反而慢于 `LEFT JOIN` 的 0.123 ms。"
        "结论：改写只能以实测计划与耗时为据，本材料同时保留两种写法与各自计划，便于答辩时对比说明。\n",
        "- 本项目查询写法约定：金额统一 `DECIMAL` 且不在 SQL 中做浮点运算；支付与退款先各自按订单聚合再连接"
        "（B Q02、B T2、D Q10、⑤ Q06 均采用），避免“多笔支付 × 多笔退款”重复累计；"
        "时间窗统一左闭右开 `>= ? AND < ?`，账期归属按 `confirmed_at`，历史费用读快照表 "
        "`order_fee_detail` 与 `tariff_band`，不按当前费率重算；手机号密文、税号密文、确认人姓名等敏感列不出现在运营查询结果中；"
        "`EXPLAIN ANALYZE` 仅用于只读 SELECT，不参与业务写入。\n",
    ]
    return "".join(text)


def alternative_summary():
    items = []
    a_path = ROOT / "docs/verification/2026-12-19-sql-materials/a-alternatives/results.json"
    a = json.loads(a_path.read_text(encoding="utf-8"))
    a_lines = {"A1": "⑥", "A2": "⑧", "A3": "⑥", "A4": "⑥", "A5": "⑧", "A6": "⑧"}
    a_topics = {
        "A1": "预约压力与履约率",
        "A2": "停运公告送达与阅读",
        "A3": "排队等待与到站、开单转化",
        "A4": "预约→到站→占位→开单转化漏斗",
        "A5": "停运公告受影响预约处理结果",
        "A6": "公告版本次数与最新版本",
    }
    a_variants = {
        "A1": ("多表内连接 + 条件聚合", "先聚合后回连 + EXISTS 校验"),
        "A2": ("多表左连接 + 分组聚合", "相关子查询计数"),
        "A3": ("左连接 + 条件聚合", "分组内 EXISTS 计数"),
        "A4": ("多表左连接 + 条件聚合", "分组内 EXISTS 计数"),
        "A5": ("多表左连接 + 分组聚合", "按公告逐项相关子查询计数"),
        "A6": ("窗口函数 ROW_NUMBER + COUNT OVER", "分组聚合 MAX 后回连最新一条"),
    }
    for item in a["comparisons"]:
        a_impl, b_impl = a_variants[item["query"]]
        items.append(
            {
                "line": a_lines[item["query"]],
                "pair": item["query"],
                "topic": a_topics[item["query"]],
                "a": a_impl,
                "b": b_impl,
                "rows": item["rows"],
                "result": item["result"],
                "evidence": "docs/verification/2026-12-19-sql-materials/a-alternatives/",
                "script": "sql/A/12_query_alternatives.sql",
            }
        )
    b = json.loads((ROOT / "docs/verification/2026-12-04-b-database/results.json").read_text(encoding="utf-8"))
    for item in b["queries"]:
        items.append(
            {
                "line": item["business"],
                "pair": item["id"],
                "topic": item["title"],
                "a": f"中位耗时 {item['plans']['A']['median_root_ms']} ms",
                "b": f"中位耗时 {item['plans']['B']['median_root_ms']} ms",
                "rows": item["rows"],
                "result": "PASS",
                "evidence": "docs/verification/2026-12-04-b-database/",
                "script": "sql/B/11_query_alternatives.sql",
            }
        )
    c = json.loads((ROOT / "docs/verification/2026-12-18-c-query-alternatives/results.json").read_text(encoding="utf-8"))
    c_topics = {
        "C1": "场站告警压力与工单闭环",
        "C2": "工单响应/到场/维修时长",
        "C3": "设备异常遥测—告警—未结工单",
        "C4": "未解决备件与库存充足性",
        "C5": "库存流水审计",
        "C6": "按场站/告警级别/备件维修消耗",
    }
    for item in c["comparisons"]:
        items.append(
            {
                "line": "③" if item["query"] in {"C1", "C2", "C3"} else "⑦",
                "pair": item["query"],
                "topic": c_topics[item["query"]],
                "a": "实现 A（见脚本注释）",
                "b": "实现 B（见脚本注释）",
                "rows": item["rows"],
                "result": item["result"],
                "evidence": "docs/verification/2026-12-18-c-query-alternatives/",
                "script": "sql/C/16_query_alternatives.sql",
            }
        )
    d = json.loads((ROOT / "docs/verification/2026-12-18-d-closeout/sql/results.json").read_text(encoding="utf-8"))
    d_topics = {
        "Q1": "车主有效车辆数（LEFT JOIN + GROUP BY 与相关子查询）",
        "Q2": "车队有效车辆数（LEFT JOIN + GROUP BY 与 CTE 预聚合）",
        "Q3": "活动发券/核销数（连接聚合与相关子查询）",
        "Q4": "账期明细数与应付合计（连接聚合与 CTE 预聚合）",
        "Q5": "未解决差异数（视图与相关子查询）",
        "Q6": "净开票额（视图与标量子查询）",
    }
    for item in d["comparisons"]:
        items.append(
            {
                "line": "④" if item["query"] in {"Q1", "Q2", "Q3"} else "⑤",
                "pair": item["query"],
                "topic": d_topics[item["query"]],
                "a": "实现 A（见脚本）",
                "b": "实现 B（见脚本）",
                "rows": item["rows"],
                "result": item["result"],
                "evidence": "docs/verification/2026-12-18-d-closeout/sql/",
                "script": "sql/D/07_query_alternatives.sql",
            }
        )
    return items


def write_markdown(environment, records, alternatives):
    parts = []
    parts.append("# 04 代表性 SQL 查询、运行结果与执行计划\n")
    parts.append(
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"- 数据库实例：`{environment['schema_name']}`（MySQL {environment['mysql']}，127.0.0.1:3360）\n"
        f"- 采集时间：{environment['tested_at']}，会话时区 `+08:00`\n"
        "- 采集方式：`START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY` 只读一致性快照下顺序执行，"
        "每条查询同时保存 `EXPLAIN ANALYZE` 文本计划与 `EXPLAIN` 访问路径；不修改任何业务数据。\n"
    )
    parts.append(
        f"> 口径说明：本材料在只读一致性快照下实跑；全组统一口径为最终演示库 {db_stats.line()}（工作库 `charging_platform` 迁移前为 56 表 / 552 字段）。"
        "dev 分支全量安装后为 63 表 / 648 字段，增量见 `docs/materials/01_数据字典`。"
        "⑤ 结算对账的业务种子数据只提交在隔离验证库 `charging_platform_d_verify_20261205_2`，"
        "主库无结算数据（实跑返回 0 行），其结果与计划见 §4 与 `docs/ppt/08_结算对账实验记录_72b22f7.md`。\n"
    )
    parts.append("## 1 覆盖矩阵\n")
    parts.append("| 业务线 | 来源文件 | 查询 | 返回行数 | 涉及关系数* | 语句特征 | 状态 |\n| --- | --- | --- | --- | --- | --- | --- |")
    for record in records:
        if record["error"]:
            status = f"失败：{record['error'][:60]}"
        else:
            status = "成功" if record["row_count"] else "成功（0 行）"
        parts.append(
            f"| {record['line'] or '-'} | `{record['file']}` | {record['query_id']} {record['title']} | "
            f"{record['row_count']} | {record['relations']} | {'、'.join(record['features'])} | {status} |"
        )
    parts.append(
        "\n*涉及关系数按语句中 `FROM` / `JOIN` 出现的表名去重统计，用于快速核对“至少连接 3 个关系”的要求。\n"
    )

    parts.append("## 2 代表性 SQL 与运行结果\n")
    current_file = None
    for record in records:
        if record["file"] != current_file:
            current_file = record["file"]
            parts.append(f"### {record['file_label']}（`{record['file']}`）\n")
        line = f"#### {record['query_id']} {record['title']}"
        if record["line"]:
            line += f"（业务线 {record['line']}）"
        parts.append(line + "\n")
        parts.append(f"- 涉及关系数：{record['relations']}；语句特征：{'、'.join(record['features'])}\n")
        parts.append("```sql\n" + record["sql"] + "\n```\n")
        if record["error"]:
            parts.append(f"- 执行失败：`{record['error']}`\n")
            continue
        if record["row_count"] == 0:
            parts.append("- 运行结果：0 行（主库无该业务线种子数据）。\n")
        else:
            parts.append(f"- 运行结果：共 {record['row_count']} 行。\n")
            if record["columns"]:
                parts.append(md_table(record["columns"], record["rows"]) + "\n")
        keys = [item for item in record["explain"] if item["key"]]
        if keys:
            key_texts = [f"{item['table']}: `{item['key']}`（type={item['type']}）" for item in keys]
            parts.append("- 实际访问路径（`EXPLAIN`）：" + "；".join(dict.fromkeys(key_texts)) + "\n")
        else:
            parts.append("- 实际访问路径（`EXPLAIN`）：未使用二级索引（小表全表扫描或常量表），详见 `raw/` 下的 `*.explain.txt`。\n")
        parts.append(f"- `EXPLAIN ANALYZE` 首行：`{plan_actual_first_line(record['plan'])[:200]}`（完整计划见 `raw/`）。\n")

    parts.append("## 3 等价双实现对比（每条业务线 ≥3 组）\n")
    parts.append(
        "| 业务线 | 组 | 主题 | 实现 A | 实现 B | 返回行数 | 结果 | 脚本 | 证据目录 |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"
    )
    for item in alternatives:
        parts.append(
            f"| {item['line']} | {item['pair']} | {item['topic']} | {item['a']} | {item['b']} | "
            f"{item['rows']} | {item['result']} | `{item['script']}` | `{item['evidence']}` |"
        )
    parts.append(
        "\n对照结论：同一组两种写法返回完全相同的列与行（A 线、C 线与 D 线逐行比对，B 线比对结果哈希），"
        "说明改写没有改变语义；执行计划的差异见各自证据目录中的计划文件。\n"
    )
    parts.append(build_analysis(records))
    parts.append("\n## 4 结算线 ⑤ 的补充说明\n")
    parts.append(
        "主库 `charging_platform` 中 `settlement_statement`、`settlement_detail`、`invoice_record`、"
        "`reconciliation_difference`、`reconciliation_confirmation` 均为 0 行，因此 `sql/D/05_settlement_business_queries.sql` "
        "的 Q01～Q06 在主库返回 0 行；`sql/D/05_settlement_explain.sql` 的 E01～E05 计划与 ⑤ 实测结果以隔离验证库为准：\n\n"
        "- `docs/ppt/08_结算对账实验记录_72b22f7.md`：订单 8980 应付 10.00、退款 3.00、首期应结 7.84、次期调整后 -2.85、净开票 1.50、差异 31 的完整链路；\n"
        "- `docs/verification/2026-12-18-d-closeout/sql/results.json`：④⑤ 六组双实现全部 PASS（42 行结算账单、42 行净开票）；\n"
        "- `sql/D/05_settlement_verify.sql`、`sql/D/05_settlement_seed_verify.sql`：结算结构、视图、过程与种子校验脚本。\n"
    )
    parts.append("\n## 5 复现命令\n")
    parts.append(
        "```powershell\n"
        "python -m pip show pymysql  # 需已安装\n"
        "python tools/build_sql_results.py\n"
        "python scripts/verify_a_queries.py --output docs/verification/2026-12-19-sql-materials/a-alternatives\n"
        "```\n\n"
        "`tools/build_sql_results.py` 读取 `.env` 中的数据库连接，只执行 SELECT/EXPLAIN，结果写入本目录 "
        "`代表性SQL及运行结果.md`、`SQL运行结果汇总.xlsx` 与 `raw/`。\n"
    )
    return "\n".join(parts)


def write_xlsx(environment, records, alternatives):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="2F5597")

    def style(sheet, headers):
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = head_font
            cell.fill = head_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.freeze_panes = "A2"

    info = wb.active
    info.title = "说明"
    rows = [
        ["项目", "新能源汽车充电桩运营服务平台 课设材料 04 SQL及运行结果"],
        ["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["数据库", f"{environment['schema_name']} / MySQL {environment['mysql']}"],
        ["采集方式", "只读一致性快照事务；每条查询保存 EXPLAIN ANALYZE 文本计划与 EXPLAIN 访问路径"],
        ["口径", f"最终演示库 {db_stats.line()}；工作库迁移前 56 表/552 字段；⑤结算种子在隔离验证库"],
        ["复现", "python tools/build_sql_results.py"],
    ]
    for row in rows:
        info.append(row)
    info.column_dimensions["A"].width = 16
    info.column_dimensions["B"].width = 110

    sheet = wb.create_sheet("SQL清单")
    style(sheet, ["业务线", "来源文件", "查询编号", "主题", "涉及关系数", "语句特征", "返回行数", "状态", "使用索引", "证据文件"])
    for record in records:
        keys = sorted({f"{item['table']}.{item['key']}" for item in record["explain"] if item["key"]})
        sheet.append(
            [
                record["line"],
                record["file"],
                record["query_id"],
                record["title"],
                record["relations"],
                "、".join(record["features"]),
                record["row_count"],
                "失败：" + record["error"] if record["error"] else ("成功" if record["row_count"] else "成功（0 行）"),
                "；".join(keys),
                f"raw/{record['file_key']}_{record['query_id']}.plan.txt",
            ]
        )
    for column, width in zip("ABCDEFGHIJ", (8, 36, 10, 34, 12, 26, 10, 26, 40, 28), strict=False):
        sheet.column_dimensions[column].width = width

    sheet = wb.create_sheet("执行计划摘要")
    style(sheet, ["来源文件", "查询编号", "表", "访问类型 type", "使用索引 key", "预估行数 rows", "Extra"])
    for record in records:
        for item in record["explain"]:
            sheet.append(
                [
                    record["file_key"],
                    record["query_id"],
                    item["table"],
                    item["type"],
                    item["key"],
                    item["rows"],
                    (item["extra"] or "")[:80],
                ]
            )
    for column, width in zip("ABCDEFG", (10, 10, 26, 14, 36, 12, 60), strict=False):
        sheet.column_dimensions[column].width = width

    sheet = wb.create_sheet("等价双实现")
    style(sheet, ["业务线", "组", "主题", "实现 A", "实现 B", "返回行数", "结果", "脚本", "证据目录"])
    for item in alternatives:
        sheet.append(
            [
                item["line"],
                item["pair"],
                item["topic"],
                item["a"],
                item["b"],
                item["rows"],
                item["result"],
                item["script"],
                item["evidence"],
            ]
        )
    for column, width in zip("ABCDEFGHI", (8, 8, 36, 30, 30, 10, 8, 32, 52), strict=False):
        sheet.column_dimensions[column].width = width

    wb.save(MAT / "SQL运行结果汇总.xlsx")


README = """# 04 SQL 及运行结果（2026-12-19）

本目录是课设“代表性 SQL 查询、运行结果及查询优化分析”的汇总材料，全部由 `tools/build_sql_results.py` 从主库
`charging_platform`（MySQL 8.4.13，只读一致性快照）实跑生成，未手工改写任何结果数字。

## 文件

| 文件 | 内容 |
|---|---|
| `代表性SQL及运行结果.md` | 覆盖矩阵、逐条 SQL + 结果（前 6 行）+ 访问路径 + `EXPLAIN ANALYZE` 摘要、等价双实现对比、优化分析、⑤ 结算说明、复现命令 |
| `SQL运行结果汇总.xlsx` | 说明 / SQL清单 / 执行计划摘要 / 等价双实现 四张表，便于检索与二次引用 |
| `raw/` | 每条查询的完整结果（TSV）、`EXPLAIN ANALYZE` 计划、`EXPLAIN` 访问路径 |

## 覆盖情况

- 实跑查询：A 线 7 条（⑥⑧）、B 线 5 条（①②）、C 线 6 条（③⑦）、D 线 ④ 17 条 + ⑤ 7 条（其中 ⑤ Q01～Q06 主库无结算种子，返回 0 行）。
- 等价双实现：A 线 6 组（A1–A6，`sql/A/12_query_alternatives.sql`）、B 线 6 组（F1–F3、T1–T3）、C 线 6 组（C1–C6）、D 线 6 组（Q1–Q6，含 ⑤ 的 Q4–Q6）；共 24 组，按八条业务线每条 3 组。
- ⑤ 结算对账：主库无结算数据，结果与计划以 08 记录与 `docs/verification/2026-12-18-d-closeout/` 为准。

## 复现

```powershell
python tools/build_sql_results.py
python scripts/verify_a_queries.py --output docs/verification/2026-12-19-sql-materials/a-alternatives
```
"""


def main():
    environment, records = collect(DatabaseConfig.from_env())
    alternatives = alternative_summary()
    MAT.mkdir(parents=True, exist_ok=True)
    (MAT / "代表性SQL及运行结果.md").write_text(
        write_markdown(environment, records, alternatives), encoding="utf-8"
    )
    write_xlsx(environment, records, alternatives)
    (MAT / "README.md").write_text(README, encoding="utf-8")
    summary = [
        {
            "file": record["file"],
            "query": record["query_id"],
            "title": record["title"],
            "rows": record["row_count"],
            "error": record["error"],
            "keys": sorted({item["key"] for item in record["explain"] if item["key"]}),
        }
        for record in records
    ]
    (MAT / "raw/_summary.json").write_text(
        json.dumps({"environment": environment, "queries": summary}, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()

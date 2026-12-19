# -*- coding: utf-8 -*-
"""生成《关系模式及范式分析》材料（Markdown + docx）。

数据来源：
- 元数据快照（默认取最终演示库快照；不存在时回退到主库快照）
- tools/relation_analysis.py 中经仓库 DDL / CHECK / 过程核实的业务函数依赖、生成列与快照说明

用法：
    python tools/build_relation_schema.py [--snapshot <快照 JSON>]
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

import relation_analysis as RA

ROOT = Path(__file__).resolve().parents[1]
MAT = ROOT / "docs/materials/02_关系模式及范式分析"
DICT_DIR = ROOT / "docs/materials/01_数据字典"
DEMO_SNAPSHOT = DICT_DIR / "schema_snapshot_charging_platform_d_verify_20261219_88.json"
MAIN_SNAPSHOT = DICT_DIR / "schema_snapshot_charging_platform_20261219.json"
OLD_XLSX = next((ROOT / "docs/design/2026-12-01-global-design").glob("*物理数据字典*.xlsx"))

LINE_ORDER = {"①": 1, "②": 2, "③": 3, "④": 4, "⑤": 5, "⑥": 6, "⑦": 7, "⑧": 8, "公共": 9}
NEW_TABLES = {
    "device_telemetry_partitioned": ("③", "设备监控与故障工单", "C", "设备遥测分区查询副本（技术支持表）"),
    "c_alarm_escalation_notification": ("③", "设备监控与故障工单", "C", "告警升级通知队列（技术支持表）"),
    "console_account": ("公共", "运营认证与审计", "B", "运营账号"),
    "console_session": ("公共", "运营认证与审计", "B", "运营会话"),
    "console_security_event": ("公共", "运营认证与审计", "B", "安全与操作审计事件"),
}
DEV_LINE = {
    "customer_request": ("公共", "运营认证与审计", "车主/企业服务申请（dev 增量）"),
    "fleet_application": ("公共", "运营认证与审计", "车队入队申请（dev 增量）"),
    "fleet_reconciliation": ("公共", "运营认证与审计", "企业月结对账（dev 增量）"),
    "service_application": ("公共", "运营认证与审计", "平台服务申请审批（dev 增量）"),
    "settlement_evidence": ("⑤", "结算与对账", "结算单双方签署凭证（dev 增量）"),
    "settlement_adjustment_request": ("⑤", "结算与对账", "结算调整申请与审批（dev 增量）"),
    "settlement_comparison": ("⑤", "结算与对账", "外部账单逐笔比对（dev 增量）"),
}
DEV_ALTERS = [
    ("sql/web/03_customer_access.sql", "console_account", ["owner_id", "enterprise_id"]),
    ("sql/web/03_customer_access.sql", "fleet_vehicle", ["card_no", "card_issued_at", "card_disabled_at"]),
    ("sql/D/08_promotion_review.sql", "promotion", ["approval_status", "submitted_by", "reviewed_by", "review_reason"]),
    ("sql/D/09_settlement_evidence.sql", "settlement_statement", ["evidence_version", "evidence_from"]),
]
DEV_VIEWS = [
    ("sql/web/04_service_applications.sql", "v_station_capacity", "场站容量：车位数 / 桩数 / 枪数"),
    ("sql/web/04_service_applications.sql", "v_payment_refunds", "支付与退款汇总及退款状态"),
    ("sql/web/04_service_applications.sql", "v_charge_review", "待复核订单与最后读数"),
]


def load_old_meta():
    """旧统一物理字典：取表的中文名与所属业务线。"""
    wb = load_workbook(str(OLD_XLSX), read_only=True, data_only=True)
    ws = wb["实体清单"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    eh = [str(x).strip() if x is not None else "" for x in rows[4]]
    meta = {}
    for r in rows[5:]:
        if len(r) < 11:
            continue
        d = dict(zip(eh, r))
        t = str(d.get("正式表名") or "").strip()
        if t:
            meta[t] = (str(d.get("业务线") or "").strip(), str(d.get("业务模块") or "").strip(),
                       str(d.get("负责人") or "").strip(), str(d.get("实体中文名称") or "").strip())
    ws = wb["关系清单"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    rh = [str(x).strip() if x is not None else "" for x in rows[4]]
    logical = []
    for r in rows[5:]:
        if len(r) < 12:
            continue
        d = dict(zip(rh, r))
        if str(d.get("实现类型") or "").strip() not in ("", "物理外键"):
            logical.append(d)
    wb.close()
    return meta, logical


def minimal_keys(pk, uniques):
    """按最小性筛候选码：返回 (候选键列表[(列组, 标记)], 被排除的超码[(列组, 原因)])。"""
    pk = tuple(pk)
    candidates = [(pk, "主码")]
    excluded = []
    for cols in sorted(uniques, key=lambda c: (len(c), c)):
        cols = tuple(cols)
        if set(cols) == set(pk):
            continue
        if set(cols) > set(pk):
            excluded.append((cols, f"含主码 {'、'.join(pk)}，属超码而非候选码"))
            continue
        smaller = next((c for c, _ in candidates if set(c) < set(cols)), None)
        if smaller:
            excluded.append((cols, f"含更小的候选码 ({', '.join(smaller)})，不满足最小性"))
            continue
        candidates.append((cols, "SQL 唯一键"))
    return candidates, excluded


def analyse_table(t, cols, pks, fkg, uniques, col_nullable, logical_by_table):
    """产出一张关系模式的 8 项分析。"""
    colnames = [c["COLUMN_NAME"] for c in cols]
    pk = tuple(c[1] if isinstance(c, (tuple, list)) else c for c in pks[t])
    uq = [tuple(c) for _, c in uniques[t]]
    keys, excluded = minimal_keys(pk, uq)
    nullable_keys = [k for k, _ in keys if any(col_nullable.get((t, c)) for c in k)]
    prime = {c for k, _ in keys for c in k}
    fds = RA.FD_RULES.get(t, [])
    snapshots = RA.SNAPSHOT_NOTES.get(t, [])
    poly = RA.POLYMORPHIC.get(t, "")
    atomic_note = RA.NON_ATOMIC_NOTES.get(t, "")
    extra_note = RA.EXTRA_NOTES.get(t, "")

    def is_superkey(lhs):
        return any(set(lhs) >= set(k) for k, _ in keys)

    partial, transitive = [], []
    for lhs, rhs, kind, reason in fds:
        nonprime = [c for c in rhs if c not in prime]
        if not nonprime:
            continue
        if any(set(lhs) < set(k) for k, _ in keys):
            partial.append((lhs, rhs, kind, reason))
        elif not is_superkey(lhs):
            transitive.append((lhs, rhs, kind, reason))

    nf1 = "满足 1NF" + ("（见下方说明：" + atomic_note.split("；")[0][:38] + "…）" if atomic_note else "：属性均为原子值，无重复组")
    if partial:
        nf2 = ("不满足 2NF：存在非主属性对候选码真子集的依赖（"
               + "；".join(f"({'、'.join(lhs)}) → ({'、'.join(rhs)})" for lhs, rhs, *_ in partial) + "）。")
    elif len(pk) == 1:
        nf2 = "满足 2NF：主码为单属性，不存在非主属性对主码的部分依赖。"
    else:
        nf2 = "满足 2NF：主码为组合属性，非主属性由整个主码共同决定，无只依赖主码真子集的属性。"
    if partial:
        verdict = "不满足 2NF（受控例外）"
        nf3 = "因存在部分依赖而不满足 2NF，严格判定同样不满足 3NF；依赖链与规范化方案见第 8 项。"
    elif transitive:
        kinds = "、".join(sorted({item[2] for item in transitive}))
        verdict = f"满足 2NF，按严格 3NF 判定存在受控例外（{kinds}）"
        nf3 = (f"严格判定不满足 3NF：存在非候选码决定非主属性的函数依赖（{kinds}）；"
               "这些依赖是本设计有意保留的受控冗余，见第 8 项。")
    else:
        verdict = "满足 3NF"
        nf3 = "满足 3NF：在本文列出的函数依赖集下，不存在非主属性对候选码的传递依赖。"

    return {
        "table": t,
        "cols": cols,
        "pk": pk,
        "keys": keys,
        "excluded": excluded,
        "nullable_keys": nullable_keys,
        "prime": prime,
        "fds": fds,
        "snapshots": snapshots,
        "poly": poly,
        "atomic_note": atomic_note,
        "extra_note": extra_note,
        "partial": partial,
        "transitive": transitive,
        "nf1": nf1,
        "nf2": nf2,
        "nf3": nf3,
        "verdict": verdict,
        "fkg": [(n, v) for (tt, n), v in fkg.items() if tt == t],
        "logical": logical_by_table.get(t, []),
    }


def render_table(a, cname, out, indent=""):
    t = a["table"]
    cols = a["cols"]
    pk = set(a["pk"])
    attrs = ", ".join(c["COLUMN_NAME"] + ("（主码）" if c["COLUMN_NAME"] in pk else "") for c in cols)
    out.append(f"#### {t}　{cname}")
    out.append("")
    out.append(f"1) 关系模式：`{t}`({attrs})，共 {len(cols)} 个属性。")
    keys_txt = "；".join(
        f"({'、'.join(k)})" + ("〔主码〕" if mark == "主码" else "〔SQL 唯一键，最小〕")
        + ("（含可空列）" if k in a["nullable_keys"] else "")
        for k, mark in a["keys"])
    line = f"2) 候选码及主码：主码 ({'、'.join(a['pk'])})；候选码（满足最小性）：{keys_txt}。"
    if a["excluded"]:
        line += " 排除的非最小超码：" + "；".join(
            f"({'、'.join(c)})（{why}）" for c, why in a["excluded"]) + "。"
    if a["nullable_keys"]:
        line += (" 其中含可空列的 SQL 唯一键允许多个 NULL，严格理论下只是“条件候选码”，"
                 "此处按候选码列出并标注，不当作无条件候选码。")
    out.append(line)
    fk_txt = "；".join(
        f"`{n}` ({', '.join(x[1] for x in sorted(v))}) → {v[0][2]}({', '.join(x[3] for x in sorted(v))})"
        for n, v in a["fkg"]) or "无物理外键"
    line = f"3) 外码及参照关系：{fk_txt}。"
    if a["logical"]:
        line += " 逻辑引用：" + "；".join(
            f"`{d.get('关系/约束编号')}` {d.get('说明') or d.get('模块交接') or ''}".strip() for d in a["logical"]) + "。"
    if a["poly"]:
        line += " 多态引用：" + a["poly"] + "。"
    line += " 参照完整性：物理外键由 InnoDB 外键约束保证，逻辑引用由触发器、存储过程或服务层事务校验。"
    out.append(line)
    fd_lines = [f"主码 ({'、'.join(a['pk'])}) → 本关系全部非主属性〔声明键〕"]
    for k, mark in a["keys"]:
        if mark != "主码":
            fd_lines.append(f"({'、'.join(k)}) → 其余属性〔SQL 唯一键〕")
    for lhs, rhs, kind, reason in a["fds"]:
        fd_lines.append(f"({'、'.join(lhs)}) → ({'、'.join(rhs)})〔{kind}〕{reason}")
    out.append("4) 主要函数依赖：" + "；".join(fd_lines) + "。")
    out.append(f"5) 1NF 判定：{a['nf1']}。" + (a["atomic_note"] + "。" if a["atomic_note"] else ""))
    out.append(f"6) 2NF 判定：{a['nf2']}")
    out.append(f"7) 3NF 判定：{a['nf3']}")
    notes = []
    if a["extra_note"]:
        notes.append(a["extra_note"])
    if a["snapshots"]:
        notes.append("时点快照列：" + "；".join(
            f"{', '.join(c)}（{txt}）" for c, txt in a["snapshots"]) + "。快照与时点绑定，不构成表内函数依赖，不计入范式判定。")
    if a["partial"]:
        notes.append("部分依赖明细：" + "；".join(
            f"({'、'.join(lhs)}) → ({'、'.join(rhs)})〔{kind}〕{reason}" for lhs, rhs, kind, reason in a["partial"]) + "。")
    if a["transitive"]:
        notes.append("受控例外明细：" + "；".join(
            f"({'、'.join(lhs)}) → ({'、'.join(rhs)})〔{kind}〕{reason}" for lhs, rhs, kind, reason in a["transitive"]) + "。")
    if not notes:
        notes.append("未发现受控冗余、物化派生列或时点快照：在本文列出的函数依赖集下无需再规范化。")
    out.append("8) 冗余与规范化说明：" + " ".join(notes))
    out.append("")


def main(argv=None):
    parser = argparse.ArgumentParser(description="生成关系模式及范式分析材料")
    parser.add_argument("--snapshot", type=Path, default=None, help="元数据快照 JSON")
    parser.add_argument("--out-dir", type=Path, default=MAT)
    args = parser.parse_args(argv)
    snapshot = args.snapshot or (DEMO_SNAPSHOT if DEMO_SNAPSHOT.is_file() else MAIN_SNAPSHOT)
    snap = json.loads(snapshot.read_text(encoding="utf-8"))
    env = snap.get("environment")
    if isinstance(env, list):
        env = env[0]
    schema_name = (snap.get("stats") or {}).get("schema") or (env or {}).get("schema_name") or "charging_platform"
    mysql_version = (env or {}).get("version") or (snap.get("stats") or {}).get("mysql") or "8.4"
    old_meta, old_logical = load_old_meta()

    tables = {t["TABLE_NAME"]: t for t in snap["tables"]}
    cols = defaultdict(list)
    for c in snap["columns"]:
        cols[c["TABLE_NAME"]].append(c)
    for t in cols:
        cols[t].sort(key=lambda x: x["ORDINAL_POSITION"])
    col_nullable = {(c["TABLE_NAME"], c["COLUMN_NAME"]): c["IS_NULLABLE"] == "YES" for c in snap["columns"]}

    pks, fkg = defaultdict(list), defaultdict(list)
    for k in snap["keys"]:
        if k["CONSTRAINT_TYPE"] == "PRIMARY KEY":
            pks[k["TABLE_NAME"]].append((k["ORDINAL_POSITION"], k["COLUMN_NAME"]))
        elif k["CONSTRAINT_TYPE"] == "FOREIGN KEY":
            fkg[(k["TABLE_NAME"], k["CONSTRAINT_NAME"])].append(
                (k["ORDINAL_POSITION"], k["COLUMN_NAME"], k["REFERENCED_TABLE_NAME"], k["REFERENCED_COLUMN_NAME"]))
    for t in pks:
        pks[t].sort()
    idx = defaultdict(list)
    for ix in snap["indexes"]:
        idx[(ix["TABLE_NAME"], ix["INDEX_NAME"])].append(ix)
    uniques = defaultdict(list)
    for (t, name), rows in idx.items():
        if name == "PRIMARY":
            continue
        rows.sort(key=lambda x: x["SEQ_IN_INDEX"])
        if all(r["NON_UNIQUE"] == 0 for r in rows):
            uniques[t].append((name, [r["COLUMN_NAME"] for r in rows]))

    def meta(t):
        if t in old_meta:
            ln, module, _owner, cname = old_meta[t]
            return ln, module, cname
        if t in NEW_TABLES:
            ln, module, _owner, cname = NEW_TABLES[t]
            return ln, module, cname
        ln, module, cname = DEV_LINE[t]
        return ln, module, cname

    line_groups = defaultdict(list)
    for t in tables:
        line_groups[meta(t)[0]].append(t)
    for ln in line_groups:
        line_groups[ln].sort(key=lambda x: ((1 if x in NEW_TABLES and not x.startswith("console") else 0), x))

    logical_by_table = defaultdict(list)
    for d in old_logical:
        logical_by_table[str(d.get("引用实体") or "").strip()].append(d)

    analyses = {}
    for t in tables:
        analyses[t] = analyse_table(t, cols[t], pks, fkg, uniques, col_nullable, logical_by_table)

    dev_missing = [t for t in RA.DEV_TABLES if t not in tables]
    stats = snap.get("stats") or {}
    n_tables, n_cols = len(tables), sum(len(v) for v in cols.values())
    views = snap.get("views") or []
    fk_n = len(fkg)
    lg_n = len(old_logical) + 2
    n3 = sum(1 for a in analyses.values() if a["verdict"] == "满足 3NF")
    n3_ctrl = sum(1 for a in analyses.values() if a["verdict"].startswith("满足 2NF，按严格 3NF"))
    n2_bad = sum(1 for a in analyses.values() if a["verdict"].startswith("不满足 2NF"))

    L = []
    L.append("# 关系模式及范式分析（按最终数据库实测结构）")
    L.append("")
    L.append("## 1. 范围、数据来源与统计口径")
    L.append("")
    L.append(f"- 数据来源：`{schema_name}` 的 `information_schema` 只读元数据快照（MySQL {mysql_version}，"
             f"会话时区 +08:00），快照文件 `{snapshot.relative_to(ROOT).as_posix()}`。")
    L.append(f"- 本稿覆盖 {n_tables} 张基表、{n_cols} 个属性（字段）"
             + (f"；视图 {len(views)} 个、存储过程/函数 {stats.get('routines', '—')} 个、触发器 {stats.get('triggers', '—')} 个。"
                if views or stats else "。"))
    L.append("- 术语按课内关系模型口径：关系（表）、元组（行）、属性（列）、域、候选码、主码、主属性 / 非主属性、外码；"
             "完整性分实体完整性、参照完整性、用户定义完整性。")
    if dev_missing:
        L.append(f"- 本快照尚未包含 dev 增量脚本中的 {len(dev_missing)} 张新表（{'、'.join(dev_missing)}），第 6 节单列它们的分析；"
                 "迁移后重新导出快照并重跑本脚本，即可并入正文。")
    else:
        L.append("- 本快照为含 dev 增量的最终库结构：dev 增量 7 张新表、11 个新增列已在正文中与其余关系模式同等分析，"
                 "第 6 节列出新增列与新增视图。")
    L.append("")
    L.append("## 2. 分析口径：候选码、函数依赖与范式判定")
    L.append("")
    L.append("### 2.1 候选码的最小性")
    L.append("")
    L.append(f"候选码必须同时满足“能决定全部属性”与“不含多余属性”两条要求（最小性）。因此本节分析的 {n_tables} 张基表中的组合唯一键不能一律当作候选码：")
    L.append("")
    L.append("- 例 1：`charging_gun` 的 `uq_gun_station(gun_id, station_id)` 含主码 `gun_id`，是超码而非候选码——"
             "`gun_id` 已能唯一确定一行，`station_id` 在键中是多余的。")
    L.append("- 例 2：`charging_pile` 的 `uq_pile_station(pile_id, station_id)`、`parking_space` 的 `uq_space_station(parking_space_id, station_id)` 同理，"
             "它们的作用是给复合外键提供被参照的唯一键，不是新的候选码。")
    L.append("- 含可空列的 SQL 唯一键（如 `customer_request.invoice_no`）允许多个 NULL，严格理论中不能无条件当作候选码；"
             "本稿标为“含可空列的条件候选码”，并在此说明其边界。")
    L.append("")
    L.append("### 2.2 函数依赖的来源分级")
    L.append("")
    L.append("判定范式时使用的函数依赖只来自下面三类可核实来源，不使用未经证明的假设：")
    L.append("")
    L.append("1. **声明键**：主码、唯一键给出的依赖，由 DDL 直接可证。")
    L.append("2. **业务规则**：由外键、CHECK、触发器或存储过程体现的依赖，例如“枪属于唯一桩、桩属于唯一场站”“车辆属于唯一车主”“场站属于唯一运营商”“退款属于唯一支付”。")
    L.append("3. **生成列表达式**：`GENERATED ALWAYS AS (...) STORED` 给出的依赖，其右部在行内被唯一决定。")
    L.append("")
    L.append("时点快照（单价、分成率、金额、余额）不构成表内函数依赖：它们绑定业务发生时点，与当前配置不同源；"
             "本稿单独标注，不计入范式判定。")
    L.append("")
    L.append("### 2.3 范式判定规则")
    L.append("")
    L.append("- **1NF**：属性不可再分。MySQL 无嵌套表；对 JSON / TEXT 列单独说明其原子性边界。")
    L.append("- **2NF**：不存在非主属性对候选码真子集的依赖（只对组合主码的关系可能违反）。")
    L.append("- **3NF**（课内定义）：不存在非主属性对候选码的传递依赖；等价地，对每个非平凡函数依赖 X → Y，X 为超码或 Y 为主属性。")
    L.append("- **判定结论分三档**：满足 3NF；满足 2NF 但严格 3NF 存在受控例外；不满足 2NF（分区副本与同站冗余连带，逐表说明见第 4 节）。"
             "不采用“有主码就说明满足 3NF”的写法，也不宣称所有关系模式都无例外。")
    L.append("")
    L.append("### 2.4 判定结果统计")
    L.append("")
    L.append(f"- 满足 3NF：{n3} 张；满足 2NF 但严格 3NF 存在受控例外：{n3_ctrl} 张；不满足 2NF：{n2_bad} 张。")
    L.append(f"- 物理外键 {fk_n} 组；逻辑引用 / 条件引用 {lg_n} 组（见第 7 节）。")
    L.append("")
    L.append("## 3. 受控冗余与例外的分类")
    L.append("")
    L.append("| 类别 | 机制 | 典型关系模式 | 保留原因 |")
    L.append("|---|---|---|---|")
    L.append("| 同站 / 同母体冗余 | 子关系同时保存父关系的上级编号（如枪保存 `station_id`、订单保存 `user_id`） | `charging_gun`、`arrival_checkin`、`parking_occupancy`、`charging_reservation`、`charging_order`、`queue_record`、`settlement_statement`、`fleet_quota_record` | 支撑复合外键在存储引擎层保证“桩与枪同站、车位与枪同站”，避免逐次触发校验；也是按站 / 按人查询的常用条件列 |")
    L.append("| 物化生成列 | `STORED GENERATED` 列由行内其他属性唯一决定 | `charging_order.active_gun_id`、`queue_record.queue_date`、`parking_occupancy.active_space_id`、`reconciliation_difference.difference_value` 等 | 用来建立“活动行唯一”的部分唯一索引，把一个只能靠触发器保证的业务唯一约束交给唯一索引 |")
    L.append("| 应用层派生列 | 由过程在同事务内写入的计算结果 | `order_fee_detail.energy_amount`、`settlement_statement.payable_amount` | 结算、开票与对账需要可索引的结果列，避免每次重算；同时保留单价快照供复核 |")
    L.append("| 时点快照 | 业务发生时点的配置与结果副本 | `order_fee_detail` 单价、`settlement_detail` 分成与金额、`notice_revision` 正文 | 防止费率、分成、公告后续修改导致历史单据被重算或改写 |")
    L.append("| 多态引用 | 一个列组按类型列取不同含义 | `charging_order.admission_id`、`settlement_detail.order_id/payment_id/refund_id`、`service_application.*` | 不同来源共用一张表时避免拆表；由 CHECK 约束保证取值与类型配对 |")
    L.append("")
    L.append("各类的规范化方案与保留原因逐表写在第 4 节每条第 8 项；统一原则是："
             "**理论上可消除的冗余，只有在其消除了存储引擎层的跨表约束、历史可追溯性或多态拆分代价时才保留，并在设计说明中给出替代方案。**")
    L.append("")
    L.append("## 4. 逐业务线关系模式分析")
    L.append("")
    for ln in sorted(line_groups, key=lambda x: LINE_ORDER.get(x, 99)):
        ts = line_groups[ln]
        module = meta(ts[0])[1]
        L.append(f"### {ln} {module}（{len(ts)} 张）")
        L.append("")
        for t in ts:
            render_table(analyses[t], meta(t)[2], L)

    L.append("## 5. 范式判定汇总表")
    L.append("")
    L.append("| 业务线 | 关系模式 | 主码 | 候选码（最小） | 字段数 | 1NF | 2NF | 3NF 判定 | 主要依据 |")
    L.append("|---|---|---|---|---:|---|---|---|---|")
    for ln in sorted(line_groups, key=lambda x: LINE_ORDER.get(x, 99)):
        for t in line_groups[ln]:
            a = analyses[t]
            keys_txt = "；".join("(" + ", ".join(k) + ")" for k, _ in a["keys"])
            basis = "、".join(sorted({item[2] for item in a["fds"]})) or "声明键"
            nf1_txt = "满足" + ("（JSON 列说明）" if a["atomic_note"] and "JSON" in a["atomic_note"] else "")
            nf2_txt = "不满足" if a["partial"] else "满足"
            L.append(f"| {ln} | `{t}` | {'、'.join(a['pk'])} | {keys_txt} | {len(a['cols'])} | "
                     f"{nf1_txt} | {nf2_txt} | {a['verdict']} | {basis} |")
    L.append("")

    L.append("## 6. dev 增量（新表、新增列与新增视图）")
    L.append("")
    if dev_missing:
        L.append(f"下列 {len(dev_missing)} 张表在最终 dev 安装脚本中定义，当前快照尚未包含，按同一 8 项格式单独分析：")
        L.append("")
        for t in dev_missing:
            d = RA.DEV_TABLES[t]
            rows = [{"COLUMN_NAME": c, "IS_NULLABLE": "?"} for c in d["columns"]]
            pk = tuple(d["pk"])
            uq = {t: [(f"uq{i}", list(u)) for i, u in enumerate(d["unique"], start=1)]}
            fkg_grouped = defaultdict(list)
            for lhs, rhs in d["fk"]:
                fkg_grouped[(t, "fk_" + lhs[0])].append((1, lhs[0], rhs.split(".")[0], rhs.split(".")[1]))
            nullable: dict[tuple[str, str], bool] = {}
            a = analyse_table(t, rows, {t: list(pk)}, dict(fkg_grouped), uq, nullable, {})
            render_table(a, f"{d['desc']}（来源 {d['source']}）", L)
    L.append("### 6.1 新增列（11 列）")
    L.append("")
    L.append("| 来源脚本 | 表 | 新增列 |")
    L.append("|---|---|---|")
    for src, t, cs in DEV_ALTERS:
        L.append(f"| {src} | `{t}` | {', '.join('`%s`' % c for c in cs)} |")
    L.append("")
    L.append("新增列都是主码之外的普通属性，不改变所在关系的键结构：`promotion` 增加审核状态与提交 / 复核账号（由 CHECK 配对）；"
             "`settlement_statement` 增加凭证版本号与起始时间；`console_account` 增加 `owner_id`、`enterprise_id` 以区分车主 / 企业角色；"
             "`fleet_vehicle` 增加卡号与发卡、停用时间。")
    L.append("")
    L.append("### 6.2 新增视图（3 个，不是关系模式）")
    L.append("")
    for src, v, desc in DEV_VIEWS:
        L.append(f"- `{v}`（{src}）：{desc}。")
    L.append("")
    L.append("## 7. 物理外键与逻辑引用")
    L.append("")
    L.append(f"- 物理外键：{fk_n} 组（含复合外键，按实际 `information_schema` 统计；逐组见 `docs/materials/01_数据字典` 的“关系清单”工作表）。")
    L.append(f"- 逻辑引用 / 条件引用：{lg_n} 组：C 的设备编号（`pile_id`、`gun_id`）、`charging_order.admission_id`、"
             "`supervisor_id`、`console_security_event.object_id` 等，不建物理外键，由触发器、存储过程或服务事务校验。")
    L.append("- 参照完整性：物理外键由 InnoDB 外键约束保证删除 / 更新行为；逻辑引用在写入时校验存在性与同站同桩关系。")
    L.append("- 与第 4 节的对应关系：凡“外码及参照关系”中出现的列，均为实体之间联系的物理实现；"
             "同站冗余列正是复合外键的左部，属第 3 节“同站 / 同母体冗余”。")
    L.append("")
    L.append("## 8. 结论、局限与维护约定")
    L.append("")
    bad2 = [t for t, a in analyses.items() if a["partial"]]
    L.append("1. 所有关系模式都满足 1NF（JSON 列按整体读写并已给出拆分方案）；按严格判定不满足 2NF 的只有 "
             + ("、".join(f"`{t}`" for t in sorted(bad2)) if bad2 else "（无）")
             + "：`charging_gun` 是“枪保存场站编号”的同站冗余连带结果（`gun_id → pile_id → station_id`），"
               "`device_telemetry_partitioned` 是分区要求唯一键含分区列所致；两表的规范化方案与保留原因见第 4 节，业务口径分别以"
               "“去掉 `station_id` 后按 `pile_id` 连接”和 `device_telemetry` 为准。")
    L.append("2. 满足 2NF 但严格 3NF 存在受控例外的关系模式，全部集中在第 3 节列出的四类机制：同站冗余、物化生成列、应用层派生列、多态引用；"
             "每条都给出“规范化方案 + 保留原因”，并在 DDL 中有对应的复合外键、唯一索引或 CHECK 支撑。")
    L.append("3. 本稿的函数依赖集来自声明键、外键 / CHECK / 过程体现的业务规则与生成列表达式；未列入的经营性规则（如某些历史取值口径）"
             "需由各业务线确认后再补入本表，不能仅凭“主码能确定所有属性”就认定全部业务依赖已证明。")
    L.append("4. 维护约定：结构变更后先更新元数据快照（`tools/export_schema_snapshot*.py`），再重跑本脚本；"
             "新增函数依赖须同时登记到 `tools/relation_analysis.py`，否则判定结果只是“在本稿列出的依赖集下的结论”。")
    L.append("")

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    md = "\n".join(L) + "\n"
    (out_dir / "关系模式及范式分析.md").write_text(md, encoding="utf-8")

    try:
        import sys

        tools_dir = str(Path(__file__).resolve().parent)
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from md_to_docx import convert as convert_md_to_docx

        convert_md_to_docx(out_dir / "关系模式及范式分析.md", out_dir / "关系模式及范式分析.docx")
    except Exception as exc:  # docx 为可选
        print("docx skipped:", exc)

    print(f"snapshot={snapshot.name} tables={n_tables} cols={n_cols} "
          f"3nf={n3} controlled={n3_ctrl} not_2nf={n2_bad} dev_missing={dev_missing} md={len(md)}")


if __name__ == "__main__":
    main()

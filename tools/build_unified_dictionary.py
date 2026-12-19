# -*- coding: utf-8 -*-
"""从实际 MySQL 元数据快照 + 旧统一物理字典生成 2026-12-19 版的统一物理数据字典。

用法：
    python tools/export_schema_snapshot.py --output docs/materials/01_数据字典/schema_snapshot_charging_platform_20261219.json
    python tools/build_unified_dictionary.py
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
MAT = ROOT / "docs/materials/01_数据字典"
SNAPSHOT = MAT / "schema_snapshot_charging_platform_20261219.json"
OLD_XLSX = next((ROOT / "docs/design/2026-12-01-global-design").glob("*物理数据字典*.xlsx"))
OUT_XLSX = MAT / "八条业务线统一物理数据字典_MySQL8.4.13_20261219.xlsx"

# 新表（旧 51 张业务表之外）的归属；技术支持表与运营认证表不计入 51 张业务表口径
NEW_TABLES = {
    "device_telemetry_partitioned": ("③", "设备监控与故障工单", "C", "设备遥测分区查询副本（技术支持表）",
                                     "device_telemetry 的按月 RANGE(collect_time) + 按 pile_id HASH 子分区查询副本，由触发器同步；支持表"),
    "c_alarm_escalation_notification": ("③", "设备监控与故障工单", "C", "告警升级通知队列（技术支持表）",
                                        "告警超时升级的审计记录与上级通知待投递队列；支持表，入队不代表送达"),
    "console_account": ("公共", "运营认证与审计", "B", "运营账号",
                        "运营工作台账号、角色、认证版本与失败锁定（运营认证表）"),
    "console_session": ("公共", "运营认证与审计", "B", "运营会话",
                        "服务端会话摘要、账号认证版本与会话到期时间（运营认证表）"),
    "console_security_event": ("公共", "运营认证与审计", "B", "安全与操作审计事件",
                               "登录、失败、退出、账号变更与受保护写操作审计（运营认证表）"),
}

# 新增字段的中文名与业务含义（43 个字段）
NEW_FIELDS = {
    "device_telemetry_partitioned": {
        "telemetry_id": ("遥测编号", "与事实表同编号的遥测记录主键", "auto_increment"),
        "pile_id": ("充电桩编号", "采集所属充电桩编号（B 模块逻辑引用）", "逻辑引用；按桩哈希子分区"),
        "gun_id": ("充电枪编号", "采集所属充电枪编号，桩级采集可空（B 模块逻辑引用）", "逻辑引用"),
        "collect_time": ("采集时间", "遥测采集时间，微秒精度；分区键", "分区键：按月 RANGE"),
        "voltage": ("电压", "采集电压", ""),
        "current": ("电流", "采集电流", ""),
        "power": ("功率", "采集功率", ""),
        "module_temp": ("模块温度", "功率模块温度", ""),
        "offline_duration_sec": ("离线时长（秒）", "设备离线持续秒数", ""),
        "fault_code": ("故障码", "故障码（正常为空）", ""),
        "quality_flag": ("质量标记", "NORMAL 正常 / ABNORMAL 异常 / RECOLLECT 需重采", ""),
    },
    "c_alarm_escalation_notification": {
        "notification_id": ("通知编号", "告警升级通知队列主键", "auto_increment"),
        "alarm_id": ("告警编号", "被升级的告警编号", ""),
        "previous_level": ("升级前等级", "本次升级前的告警等级", ""),
        "new_level": ("升级后等级", "本次升级后的告警等级", ""),
        "supervisor_id": ("负责人编号", "接收入队列的上级负责人外部编号；不保存联系方式", "外部编号；非物理外键"),
        "escalated_at": ("升级时间", "本次升级写入队列的时间", ""),
        "delivery_status": ("投递状态", "队列投递状态，默认 QUEUED（已入队，不代表已送达）", ""),
    },
    "console_account": {
        "account_id": ("账号编号", "运营账号主键", "auto_increment"),
        "username": ("登录名", "运营账号登录名（ASCII 唯一）", ""),
        "password_hash": ("口令哈希", "scrypt 加盐口令哈希；不存明文", "敏感：不得外传或入日志"),
        "role": ("角色", "运营角色：ADMIN/VIEWER/STATION/MAINTENANCE/WAREHOUSE/MEMBERSHIP/FINANCE/NOTICE", ""),
        "enabled": ("是否启用", "账号是否启用；禁用后不能登录", ""),
        "auth_version": ("认证版本号", "口令或角色变更时自增，使旧会话失效", ""),
        "failed_count": ("连续失败次数", "15 分钟内连续登录失败次数，用于锁定", ""),
        "failed_since": ("首次失败时间", "连续失败计数的起始时间", ""),
        "locked_until": ("锁定截止时间", "达到失败阈值后的锁定截止时间", ""),
        "created_at": ("创建时间", "账号创建时间", ""),
    },
    "console_session": {
        "token_hash": ("会话令牌哈希", "服务端随机会话令牌的摘要（主键）", "敏感：不保存明文令牌"),
        "account_id": ("账号编号", "会话所属运营账号", ""),
        "auth_version": ("认证版本号", "建立会话时的账号认证版本", ""),
        "created_at": ("创建时间", "会话创建时间", ""),
        "last_seen_at": ("最近访问时间", "最近一次会话活动时间", ""),
        "expires_at": ("过期时间", "会话绝对过期时间", ""),
    },
    "console_security_event": {
        "event_id": ("事件编号", "安全/操作审计事件主键", "auto_increment"),
        "account_id": ("账号编号", "关联运营账号，匿名失败事件可空", ""),
        "source_ip": ("来源地址", "请求来源 IP 地址", ""),
        "outcome": ("结果", "事件结果（成功、失败等）", ""),
        "occurred_at": ("发生时间", "事件发生时间", ""),
        "object_type": ("对象类型", "审计对象类型（业务对象名）", ""),
        "object_id": ("对象编号", "审计对象编号（逻辑引用，未建物理外键）", "逻辑引用"),
        "request_key": ("请求键", "幂等/请求标识；与账号编号组合唯一", ""),
        "details": ("详情", "附加审计详情（JSON）", ""),
    },
}

SOURCE_BY_TABLE = {
    "device_telemetry_partitioned": "8.4.13实际结构；sql/C/10_c_gap_closure.sql",
    "c_alarm_escalation_notification": "8.4.13实际结构；sql/C/10_c_gap_closure.sql",
    "console_account": "8.4.13实际结构；sql/web/01_operator_auth.sql",
    "console_session": "8.4.13实际结构；sql/web/01_operator_auth.sql",
    "console_security_event": "8.4.13实际结构；sql/web/01_operator_auth.sql + 02_operation_audit.sql",
}


def q(s):
    return "" if s is None else str(s)


def logical_type(column_type: str) -> str:
    t = column_type.lower()
    if any(k in t for k in ("binary", "blob")):
        return "二进制型"
    if any(k in t for k in ("datetime", "date", "time", "year")):
        return "日期时间型"
    if any(k in t for k in ("char", "text", "enum", "set", "json")):
        return "文本型"
    return "数字型"


def length_precision(col: dict) -> str:
    if col.get("CHARACTER_MAXIMUM_LENGTH") is not None:
        return str(col["CHARACTER_MAXIMUM_LENGTH"])
    if col.get("NUMERIC_PRECISION") is not None:
        scale = col.get("NUMERIC_SCALE")
        return f"{col['NUMERIC_PRECISION']},{scale}" if scale is not None else str(col["NUMERIC_PRECISION"])
    if col.get("DATETIME_PRECISION") is not None:
        return str(col["DATETIME_PRECISION"])
    return ""


def default_text(col: dict) -> str:
    v = col.get("COLUMN_DEFAULT")
    if v is None:
        return "NULL" if col.get("IS_NULLABLE") == "YES" else "无显式默认值"
    return str(v)


def clean_check(expr: str) -> str:
    return expr.replace("\\'", "'").replace("\\\\", "\\")


def load_old():
    wb = load_workbook(str(OLD_XLSX), read_only=True, data_only=True)
    # 数据字典
    ws = wb["数据字典"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    headers = [q(x).strip() for x in rows[4]]
    old_fields = {}
    for r in rows[5:]:
        if len(r) < 24 or not r[6] and not r[7]:
            continue
        d = dict(zip(headers, r))
        t, c = q(d.get("表名（正式）")).strip(), q(d.get("字段名（snake_case）")).strip()
        if t and c:
            old_fields[(t, c)] = d
    # 实体清单
    ws = wb["实体清单"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    eh = [q(x).strip() for x in rows[4]]
    tables_meta = {}
    for r in rows[5:]:
        if len(r) < 11:
            continue
        d = dict(zip(eh, r))
        t = q(d.get("正式表名")).strip()
        if t:
            tables_meta[t] = d
    # 关系清单
    ws = wb["关系清单"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    rh = [q(x).strip() for x in rows[4]]
    old_rels = []
    for r in rows[5:]:
        if len(r) < 12:
            continue
        d = dict(zip(rh, r))
        if q(d.get("关系/约束编号")).strip():
            old_rels.append(d)
    wb.close()
    return old_fields, tables_meta, old_rels


def main():
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    old_fields, tables_meta, old_rels = load_old()

    tables = {t["TABLE_NAME"]: t for t in snap["tables"]}
    columns = snap["columns"]
    keys = snap["keys"]
    indexes = snap["indexes"]
    checks = snap["checks"]
    counts = snap.get("counts", {})

    col_by_table = defaultdict(list)
    for c in columns:
        col_by_table[c["TABLE_NAME"]].append(c)

    # 主键 / 外键 / 唯一
    pk_cols, fk_cols, fk_ref = set(), set(), defaultdict(list)
    fk_groups = defaultdict(list)
    for k in keys:
        t = k["TABLE_NAME"]
        if k["CONSTRAINT_TYPE"] == "PRIMARY KEY":
            pk_cols.add((t, k["COLUMN_NAME"]))
        elif k["CONSTRAINT_TYPE"] == "FOREIGN KEY":
            fk_cols.add((t, k["COLUMN_NAME"]))
            fk_groups[(t, k["CONSTRAINT_NAME"])].append(k)

    for (t, name), ks in fk_groups.items():
        ks.sort(key=lambda x: x["ORDINAL_POSITION"])
        for k in ks:
            style = f"{k['REFERENCED_TABLE_NAME']}.{k['REFERENCED_COLUMN_NAME']}"
            if style not in fk_ref[(t, k["COLUMN_NAME"])]:
                fk_ref[(t, k["COLUMN_NAME"])].append(style)

    idx_cols = defaultdict(list)
    for ix in indexes:
        idx_cols[(ix["TABLE_NAME"], ix["INDEX_NAME"])].append(ix)
    single_unique = set()
    for (t, name), rows in idx_cols.items():
        if all(r["NON_UNIQUE"] == 0 for r in rows) and len(rows) == 1:
            single_unique.add((t, rows[0]["COLUMN_NAME"]))

    # 表 -> 业务线等元数据
    def table_meta(t):
        if t in tables_meta:
            m = tables_meta[t]
            return (q(m.get("业务线")).strip() or "?", q(m.get("业务模块")).strip(), q(m.get("负责人")).strip(),
                    q(m.get("实体中文名称")).strip())
        return NEW_TABLES[t][:4]

    line_order = {"①": 1, "②": 2, "③": 3, "④": 4, "⑤": 5, "⑥": 6, "⑦": 7, "⑧": 8, "公共": 9}

    def table_sort(t):
        line = table_meta(t)[0]
        base = line.replace("（支持）", "")
        return (line_order.get(base, 99), 0 if "支持" not in t and t not in NEW_TABLES else (1 if t in ("device_telemetry_partitioned", "c_alarm_escalation_notification") else 2), t)

    table_names = sorted(tables, key=table_sort)

    # ---------- 数据字典行 ----------
    dd_header = ["业务线编号", "业务模块", "负责人", "实体中文名称", "表名（正式）", "字段中文名称", "字段名（snake_case）",
                 "字段含义/业务定义", "逻辑数据类型", "MySQL字段类型（8.4实测）", "长度/精度", "主键", "外键",
                 "外键引用（表.字段）", "允许NULL", "唯一", "默认值", "约束条件/取值范围", "敏感字段", "敏感级别",
                 "示例值", "来源依据", "确认状态", "备注"]
    dd_rows = []
    for t in table_names:
        line, module, owner, entity = table_meta(t)
        for col in sorted(col_by_table[t], key=lambda x: x["ORDINAL_POSITION"]):
            c = col["COLUMN_NAME"]
            old = old_fields.get((t, c), {})
            new = NEW_FIELDS.get(t, {}).get(c)
            if old:
                cn = q(old.get("字段中文名称"))
                meaning = q(old.get("字段含义/业务定义"))
                ltype = q(old.get("逻辑数据类型")) or logical_type(col["COLUMN_TYPE"])
                constraint = q(old.get("约束条件/取值范围"))
                sensitive = q(old.get("敏感字段")) or "否"
                slevel = q(old.get("敏感级别")) or "非敏感"
                example = q(old.get("示例值"))
                source = q(old.get("来源依据")) or SOURCE_BY_TABLE.get(t, "8.4.13实际结构")
                status = q(old.get("确认状态")) or "结构已实测"
                note = q(old.get("备注"))
            else:
                cn, meaning, note = new if new else (c, c, "")
                ltype = logical_type(col["COLUMN_TYPE"])
                names = [n for (tt, n), rs in idx_cols.items() if tt == t and any(r["COLUMN_NAME"] == c for r in rs)]
                names += [ck["CONSTRAINT_NAME"] for ck in checks if ck["TABLE_NAME"] == t and re.search(r"`?" + re.escape(c) + r"`?\b", ck["CHECK_CLAUSE"])]
                constraint = "；".join(dict.fromkeys(names)) or "—"
                sensitive = "是" if "password" in c or "token" in c else "否"
                slevel = "需受限" if sensitive == "是" else "非敏感"
                example = ""
                source = SOURCE_BY_TABLE.get(t, "8.4.13实际结构")
                status = "结构已实测；名称来自DDL与模块设计"
            refs = "; ".join(fk_ref.get((t, c), [])) if (t, c) in fk_cols else (q(old.get("外键引用（表.字段）")) if old else "—")
            if refs in ("", "None"):
                refs = "—"
            dd_rows.append([line, module, owner, entity, t, cn, c, meaning, ltype, col["COLUMN_TYPE"],
                            length_precision(col), "是" if (t, c) in pk_cols else "否",
                            "是" if (t, c) in fk_cols else "否", refs,
                            "是" if col["IS_NULLABLE"] == "YES" else "否",
                            "是" if (t, c) in single_unique else "否",
                            default_text(col), constraint, sensitive, slevel, example,
                            source, status, note])

    # ---------- 实体清单 ----------
    ent_header = ["业务线", "业务模块", "负责人", "实体中文名称", "正式表名", "表用途/注释", "字段数", "测试行数", "引擎", "排序规则"]
    ent_rows = []
    for t in table_names:
        line, module, owner, entity = table_meta(t)
        tb = tables[t]
        ent_rows.append([line, module, owner, entity, t, tb.get("TABLE_COMMENT") or "", len(col_by_table[t]),
                         counts.get(t, ""), tb.get("ENGINE") or "", tb.get("TABLE_COLLATION") or ""])

    # ---------- 关系清单 ----------
    rel_header = ["关系/约束编号", "所属业务线", "被引用实体", "父端基数", "引用实体", "子端基数",
                  "子表字段（顺序）", "父表字段（顺序）", "实现类型", "模块交接", "说明"]
    old_rel_by_name = {q(r.get("关系/约束编号")).strip(): r for r in old_rels}
    rel_rows = []
    for (t, name), ks in sorted(fk_groups.items(), key=lambda kv: (table_sort(kv[0][0]), kv[0][1])):
        ks.sort(key=lambda x: x["ORDINAL_POSITION"])
        parent = ks[0]["REFERENCED_TABLE_NAME"]
        child_cols = ",".join(k["COLUMN_NAME"] for k in ks)
        parent_cols = ",".join(k["REFERENCED_COLUMN_NAME"] for k in ks)
        nullable = any(c["IS_NULLABLE"] == "YES" for c in col_by_table[t] if c["COLUMN_NAME"] in [k["COLUMN_NAME"] for k in ks])
        # 子端是否唯一：外键列集合恰好是某个唯一索引的列集合
        unique = False
        for (tt, ix), rows in idx_cols.items():
            if tt == t and ix != "PRIMARY" and all(r["NON_UNIQUE"] == 0 for r in rows):
                if sorted(r["COLUMN_NAME"] for r in rows) == sorted(k["COLUMN_NAME"] for k in ks):
                    unique = True
        old = old_rel_by_name.get(name)
        if old:
            rel_rows.append([name, q(old.get("所属业务线")) or table_meta(t)[0], parent, q(old.get("父端基数")) or ("0..1" if nullable else "1"),
                             t, q(old.get("子端基数")) or ("0..1" if unique else "0..N"), child_cols, parent_cols,
                             q(old.get("实现类型")) or "物理外键", q(old.get("模块交接")), q(old.get("说明")) or "关系来自实际约束；可选性按NULL推导"])
        else:
            rel_rows.append([name, table_meta(t)[0], parent, "0..1" if nullable else "1", t,
                             "0..1" if unique else "0..N", child_cols, parent_cols, "物理外键",
                             f"公共→{table_meta(t)[0]}" if t.startswith("console") else table_meta(t)[0] + "→" + table_meta(t)[0],
                             "关系来自实际约束；可选性按NULL推导"])
    # 逻辑关系：沿用旧清单中非物理外键的行 + 新增表相关逻辑引用
    for r in old_rels:
        if q(r.get("实现类型")).strip() != "物理外键":
            rel_rows.append([q(r.get(k)) for k in rel_header])
    rel_rows.append(["logic_security_object", "公共", "业务对象（按 object_type 区分）", "0..1", "console_security_event", "0..N",
                     "object_id", "（不固定）", "逻辑引用", "公共→各业务线", "审计对象编号按 object_type 解释，不建物理外键"])
    rel_rows.append(["logic_alarm_supervisor", "③", "外部人员（supervisor_id）", "0..1", "c_alarm_escalation_notification", "0..N",
                     "supervisor_id", "（不固定）", "逻辑引用", "C→外部人员", "负责人编号为外部编号，不保存联系方式，非物理外键"])

    # ---------- 约束与索引 ----------
    ci_header = ["业务线", "表名", "对象名称", "对象类型", "字段/表达式顺序", "索引类型", "完整CHECK表达式"]
    ci_rows = []
    for (t, name), rows in sorted(idx_cols.items(), key=lambda kv: (table_sort(kv[0][0]), kv[0][1])):
        rows.sort(key=lambda x: x["SEQ_IN_INDEX"])
        cols = ",".join(r["COLUMN_NAME"] or (r.get("EXPRESSION") or "") for r in rows)
        uniq = "唯一" if all(r["NON_UNIQUE"] == 0 for r in rows) else "普通索引"
        otype = "主键" if name == "PRIMARY" else ("唯一键" if uniq == "唯一" else "普通索引")
        ci_rows.append([table_meta(t)[0], t, name, otype, cols, rows[0].get("INDEX_TYPE") or "", ""])
    for ck in sorted(checks, key=lambda x: (table_sort(x["TABLE_NAME"]), x["CONSTRAINT_NAME"])):
        ci_rows.append([table_meta(ck["TABLE_NAME"])[0], ck["TABLE_NAME"], ck["CONSTRAINT_NAME"], "CHECK", "",
                        "", clean_check(ck["CHECK_CLAUSE"])])

    # ---------- dev 增量（未迁移到当前主库） ----------
    dev_rows = [
        ("sql/web/03_customer_access.sql", "console_account", "ALTER TABLE 新增列", "owner_id, enterprise_id（角色约束扩展 OWNER/ENTERPRISE）", "2"),
        ("sql/web/03_customer_access.sql", "fleet_vehicle", "ALTER TABLE 新增列", "card_no, card_issued_at, card_disabled_at", "3"),
        ("sql/web/03_customer_access.sql", "customer_request", "CREATE TABLE", "车主/企业服务申请（申诉、开票、评价、价格）；16 个字段", "16"),
        ("sql/web/03_customer_access.sql", "fleet_application", "CREATE TABLE", "车队入队申请；9 个字段", "9"),
        ("sql/web/03_customer_access.sql", "fleet_reconciliation", "CREATE TABLE", "企业月结对账；10 个字段", "10"),
        ("sql/web/03_customer_access.sql", "trg_account_subject", "CREATE TRIGGER", "禁止修改账号的 owner_id/enterprise_id", "—"),
        ("sql/web/04_service_applications.sql", "service_application", "CREATE TABLE", "平台服务申请审批（调价/改造/移机/退役/退款/开票申诉/对公申请）；17 个字段", "17"),
        ("sql/web/04_service_applications.sql", "v_station_capacity", "CREATE VIEW", "场站容量：车位数/桩数/枪数", "—"),
        ("sql/web/04_service_applications.sql", "v_payment_refunds", "CREATE VIEW", "支付与退款汇总及退款状态", "—"),
        ("sql/web/04_service_applications.sql", "v_charge_review", "CREATE VIEW", "待复核订单与最后读数", "—"),
        ("sql/D/08_promotion_review.sql", "promotion", "ALTER TABLE 新增列", "approval_status, submitted_by, reviewed_by, review_reason 及审核 CHECK", "4"),
        ("sql/D/09_settlement_evidence.sql", "settlement_statement", "ALTER TABLE 新增列", "evidence_version, evidence_from", "2"),
        ("sql/D/09_settlement_evidence.sql", "settlement_evidence", "CREATE TABLE", "结算双方签署凭证；10 个字段", "10"),
        ("sql/D/10_settlement_review.sql", "settlement_adjustment_request", "CREATE TABLE", "结算调整申请与审批；13 个字段", "13"),
        ("sql/D/10_settlement_review.sql", "settlement_comparison", "CREATE TABLE", "外部账单逐笔比对；10 个字段", "10"),
        ("sql/D/10_settlement_review.sql", "trg_settlement_review_once", "CREATE TRIGGER", "禁止已审核申请再次改写（返回1644）", "—"),
    ]

    # ---------- 汇总 ----------
    line_tables = defaultdict(list)
    for t in table_names:
        line_tables[table_meta(t)[0]].append(t)
    summary_rows = []
    for line, ts in line_tables.items():
        cols_n = sum(len(col_by_table[t]) for t in ts)
        rows_n = sum(int(counts.get(t, 0) or 0) for t in ts)
        module = table_meta(ts[0])[1]
        owner = table_meta(ts[0])[2]
        if line == "公共":
            module, owner = "运营认证与审计", "B"
        summary_rows.append([line, module, owner, len(ts), cols_n, rows_n])

    # ---------- 写入 Excel ----------
    MAT.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    title_fill = PatternFill("solid", fgColor="16563E")
    sub_fill = PatternFill("solid", fgColor="E4F4EC")
    thin = Side(style="thin", color="CFE7DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style_header(ws, row_idx, ncol):
        for c in range(1, ncol + 1):
            cell = ws.cell(row=row_idx, column=c)
            cell.fill = title_fill
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border
        ws.freeze_panes = ws.cell(row=row_idx + 1, column=1)

    def write_sheet(name, headers, rows, widths, title, note):
        ws = wb.create_sheet(name)
        ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=14, color="0E3828")
        ws.cell(row=2, column=1, value=note).font = Font(size=9, color="5E7569")
        for j, h in enumerate(headers, 1):
            ws.cell(row=4, column=j, value=h)
        style_header(ws, 4, len(headers))
        for i, r in enumerate(rows, 5):
            for j, v in enumerate(r, 1):
                cell = ws.cell(row=i, column=j, value=v)
                cell.border = border
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.font = Font(size=9)
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
        ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{max(4, len(rows) + 4)}"
        return ws

    ws = wb.active
    ws.title = "说明"
    notes = [
        ("八条业务线统一物理数据字典（MySQL 8.4.13 实测快照）", ""),
        ("快照日期", "2026-12-19"),
        ("数据来源", "charging_platform 实际 INFORMATION_SCHEMA（56 张基表 / 552 字段）；业务释义沿用各模块字典并按实际结构核对"),
        ("统计口径", "51 张业务表（509 字段）+ 2 张 C 技术支持表（18 字段）+ 3 张运营认证表（25 字段）= 56 张基表 / 552 字段"),
        ("与旧版关系", "2026-12-01 版为 51 表 / 509 字段；本版补齐 C 技术支持表与运营认证表，并刷新主键/外键/唯一/索引/CHECK"),
        ("dev 增量提示", "最终 dev 安装脚本（sql/web/03、04 与 sql/D/08、09、10）另有 7 张新表和 11 个新增列，共 85+11=96 字段；迁移后应为 63 表 / 648 字段，见 dev增量说明 工作表"),
        ("关系口径", "物理外键来自实际约束；逻辑引用单列标注；未建物理外键的对象不冒充外键"),
        ("唯一键口径", "“唯一”列只表示单列唯一键；组合唯一键见“约束与索引”工作表"),
        ("敏感字段", "password_hash、token_hash 等字段标为敏感；不提供真实示例值"),
        ("维护方式", "结构变更并验收后：python tools/export_schema_snapshot.py --output ... ; python tools/build_unified_dictionary.py"),
        ("未覆盖", "视图字段、存储过程/触发器清单、测试数据明细不在本文件；见 docs/materials 其他材料与 sql/ 目录"),
    ]
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 110
    for i, (k, v) in enumerate(notes, 1):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True, size=10, color="0E3828")
        ws.cell(row=i, column=2, value=v).font = Font(size=10)
        ws.cell(row=i, column=2).alignment = Alignment(wrap_text=True, vertical="top")

    # 汇总
    ws = wb.create_sheet("汇总")
    ws.cell(row=1, column=1, value="统一物理数据字典汇总（2026-12-19，charging_platform，MySQL 8.4.13 / +08:00）").font = Font(bold=True, size=14, color="0E3828")
    ws.cell(row=2, column=1, value="按业务线统计当前主库实际基表字段数；技术支持表与运营认证表单独列示，不计入 51 张业务表口径。").font = Font(size=9, color="5E7569")
    hdr = ["业务线", "模块", "负责人", "业务表数", "字段数", "测试行数合计"]
    for j, h in enumerate(hdr, 1):
        ws.cell(row=4, column=j, value=h)
    style_header(ws, 4, len(hdr))
    i = 5
    for r in summary_rows:
        for j, v in enumerate(r, 1):
            ws.cell(row=i, column=j, value=v).border = border
        i += 1
    total = ["全组", "", "", len(table_names), len(dd_rows), sum(r[5] for r in summary_rows)]
    for j, v in enumerate(total, 1):
        c = ws.cell(row=i, column=j, value=v)
        c.font = Font(bold=True)
        c.border = border
    for col, w in zip("ABCDEF", [12, 24, 8, 10, 10, 14]):
        ws.column_dimensions[col].width = w

    write_sheet("数据字典", dd_header, dd_rows, [9, 20, 7, 18, 26, 18, 24, 34, 10, 24, 10, 6, 6, 26, 7, 6, 16, 30, 7, 8, 10, 34, 24, 24],
                "统一字段字典（每个基础表字段一行，按业务线/表名/字段顺序）",
                "2026-12-19 实测快照；共 %d 张基表 / %d 个字段。结构列以 INFORMATION_SCHEMA 为准；中文名与释义沿用模块字典并补新表。" % (len(table_names), len(dd_rows)))
    write_sheet("实体清单", ent_header, ent_rows, [9, 22, 7, 22, 28, 46, 8, 9, 8, 20],
                "实体清单（%d 张物理基表及数据量）" % len(table_names),
                "包含 51 张业务表、2 张 C 技术支持表、3 张运营认证表；测试行数为各表当前行数，含课程测试夹具。")
    write_sheet("关系清单", rel_header, rel_rows, [30, 9, 26, 9, 26, 9, 34, 30, 10, 14, 40],
                "关系清单（物理外键与逻辑引用分开标注）",
                "父端基数按子表列是否可空推导；子端 0..1 表示外键列组同时是唯一键，其他为 0..N。逻辑引用不建物理外键。")
    write_sheet("约束与索引", ci_header, ci_rows, [8, 26, 34, 10, 40, 10, 130],
                "索引、唯一键、主键与 CHECK 约束（来自实际元数据）",
                "共 %d 个索引对象、%d 个 CHECK 约束。" % (len(idx_cols), len(checks)))
    write_sheet("dev增量说明", ["来源脚本", "对象", "动作", "说明", "字段数（新表/新列）"], dev_rows, [32, 30, 22, 62, 16],
                "最终 dev 安装脚本中尚未迁移到当前主库的新增对象",
                "当前主库为 56 表 / 552 字段；执行 03/04/08/09/10 后新增 7 表、11 列（+96 字段），预计 63 表 / 648 字段；届时须重导本表并以实际元数据为准。")

    wb.save(str(OUT_XLSX))
    print("saved", OUT_XLSX, "fields", len(dd_rows), "tables", len(table_names), "rels", len(rel_rows), "ci", len(ci_rows))

    # 生成 README
    md = []
    md.append("# 01 数据字典（统一物理数据字典，2026-12-19）\n")
    md.append("## 内容\n")
    md.append(f"- `{OUT_XLSX.name}`：本目录主文件，工作簿含 说明/汇总/数据字典/实体清单/关系清单/约束与索引/dev增量说明 7 个工作表。")
    md.append(f"- `{SNAPSHOT.name}`：生成本字典所用的只读元数据快照（`tools/export_schema_snapshot.py` 导出，不含业务明细）。\n")
    md.append("## 当前口径（必须与其他材料保持一致）\n")
    md.append("| 项目 | 数量 |\n|---|---|")
    md.append(f"| 当前主库基表 | {len(table_names)} 张 |")
    md.append(f"| 当前主库基表字段 | {len(dd_rows)} 个 |")
    md.append("| 构成 | 51 张业务表（509 字段）+ 2 张 C 技术支持表（18 字段）+ 3 张运营认证表（25 字段） |")
    md.append(f"| 物理外键 | {sum(1 for r in rel_rows if r[8] == '物理外键')} 组 |")
    md.append(f"| 逻辑引用（非物理外键） | {sum(1 for r in rel_rows if r[8] != '物理外键')} 组 |")
    md.append(f"| 索引/主键对象 | {len(idx_cols)} 个；CHECK 约束 {len(checks)} 个 |")
    md.append("| 最终 dev 安装增量（未迁移） | +7 表 / +11 列（+96 字段）→ 63 表 / 648 字段（以迁移后实际元数据为准） |\n")
    md.append("## dev 增量（当前主库未包含）\n")
    md.append("| 来源脚本 | 对象 | 动作 | 说明 |\n|---|---|---|---|")
    for r in dev_rows:
        md.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |")
    md.append("\n> 08 结算对账实验记录中的隔离实测库为 59 张基表（当时已含 3 张结算新增表，未含 03/04 增量）；以 00_prepare_demo.sql 全量安装后为 63 表。对外口径建议：**“主库 56 表 552 字段；最终 dev 全量安装为 63 表 648 字段，最终迁移后按实际元数据重导”**。\n")
    md.append("## 如何重建\n")
    md.append("```powershell\n# 1) 导出当前库元数据快照（只读）\npython tools/export_schema_snapshot.py --output docs/materials/01_数据字典/schema_snapshot_charging_platform_20261219.json\n# 2) 生成统一物理数据字典\npython tools/build_unified_dictionary.py\n```\n")
    md.append("## 说明\n")
    md.append("- 业务释义与中文名沿用各模块字典（B 第二天物理字典、A ⑥⑧、C ③⑦、D ④⑤）并补充支持表与认证表；结构字段（类型、NULL、默认值、主外键、唯一键、生成列）以实际 `information_schema` 为准。")
    md.append("- 单列“唯一”列只表示单列唯一键；组合唯一键在“约束与索引”表列明。")
    md.append("- C 设备编号与 `charging_order.admission_id` 等逻辑引用不建物理外键，在“关系清单”中单独标注。")
    md.append("- 敏感字段只标注字段名，不抽取真实业务值作示例。")
    md.append("- 本文件不包含视图/过程/触发器清单与测试数据明细，见 `docs/materials` 其他材料与 `sql/` 目录。")
    (MAT / "README.md").write_text("\n".join(md), encoding="utf-8")
    print("wrote README", MAT / "README.md")


if __name__ == "__main__":
    main()

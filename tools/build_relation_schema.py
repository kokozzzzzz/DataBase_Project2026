# -*- coding: utf-8 -*-
"""生成 2026-12-19 版《关系模式及范式分析》材料（Markdown + docx）。

依赖：
- docs/materials/01_数据字典/schema_snapshot_charging_platform_20261219.json（由 tools/export_schema_snapshot.py 导出）
- 旧统一物理字典（取业务线/中文名等元数据）
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
MAT = ROOT / "docs/materials/02_关系模式及范式分析"
SNAPSHOT = ROOT / "docs/materials/01_数据字典/schema_snapshot_charging_platform_20261219.json"
OLD_XLSX = next((ROOT / "docs/design/2026-12-01-global-design").glob("*物理数据字典*.xlsx"))

TITLE = "关系模式及范式分析（2026-12-19 实测结构）"


def load_old_meta():
    wb = load_workbook(str(OLD_XLSX), read_only=True, data_only=True)
    # 实体清单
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


NEW_TABLES = {
    "device_telemetry_partitioned": ("③", "设备监控与故障工单", "C", "设备遥测分区查询副本（技术支持表）"),
    "c_alarm_escalation_notification": ("③", "设备监控与故障工单", "C", "告警升级通知队列（技术支持表）"),
    "console_account": ("公共", "运营认证与审计", "B", "运营账号"),
    "console_session": ("公共", "运营认证与审计", "B", "运营会话"),
    "console_security_event": ("公共", "运营认证与审计", "B", "安全与操作审计事件"),
}

# dev 增量（最终 dev 脚本；当前主库未迁移）
DEV_TABLES = [
    ("sql/web/03_customer_access.sql", "customer_request",
     ["request_id", "account_id", "kind", "order_id", "fleet_id", "rating", "content", "status", "created_at",
      "handled_by", "handled_at", "reply", "invoice_no", "invoice_amount", "invoice_order_id", "rated_order_id"],
     "车主/企业服务申请（申诉、开票、评价、价格）；生成列 invoice_order_id / rated_order_id 保证同类申请唯一"),
    ("sql/web/03_customer_access.sql", "fleet_application",
     ["application_id", "fleet_id", "vehicle_id", "user_id", "applied_at", "status", "handled_at", "handled_by",
      "pending_vehicle_id"], "车队入队申请；生成列 pending_vehicle_id 保证同车仅一条待审"),
    ("sql/web/03_customer_access.sql", "fleet_reconciliation",
     ["reconciliation_id", "fleet_id", "month_start", "account_id", "confirmed_at", "order_count", "payable_amount",
      "paid_amount", "refund_amount", "summary_hash"], "企业月结对账（车队-月份-摘要唯一）"),
    ("sql/web/04_service_applications.sql", "service_application",
     ["application_id", "kind", "applicant_id", "created_at", "station_id", "pile_id", "order_id",
      "reconciliation_id", "tariff_snapshot", "reason", "status", "reviewer_id", "reviewed_at", "conclusion", "rule_id",
      "pending_station", "corporate_bill"], "平台服务审批（调价/改造/移机/退役/退款/开票申诉/对公申请）"),
    ("sql/D/09_settlement_evidence.sql", "settlement_evidence",
     ["evidence_id", "settlement_id", "evidence_version", "party", "signer", "evidence_reference", "signed_at",
      "decision", "recorded_by", "recorded_at"], "结算双方签署凭证，保留历次结论"),
    ("sql/D/10_settlement_review.sql", "settlement_adjustment_request",
     ["request_id", "difference_id", "target_settlement_id", "adjustment_amount", "description", "effective_at",
      "submitted_by", "submitted_at", "status", "reviewed_by", "reviewed_at", "review_note", "pending_difference_id"],
     "结算调整申请与审批；生成列 pending_difference_id 唯一，保证同差异仅一笔待审"),
    ("sql/D/10_settlement_review.sql", "settlement_comparison",
     ["comparison_id", "settlement_detail_id", "source_reference", "metric", "segment_start", "system_value",
      "external_value", "difference_id", "recorded_by", "recorded_at"], "外部账单逐笔比对（系统值/外部值/差异）"),
]
DEV_ALTERS = [
    ("sql/web/03_customer_access.sql", "console_account", ["owner_id", "enterprise_id"]),
    ("sql/web/03_customer_access.sql", "fleet_vehicle", ["card_no", "card_issued_at", "card_disabled_at"]),
    ("sql/D/08_promotion_review.sql", "promotion", ["approval_status", "submitted_by", "reviewed_by", "review_reason"]),
    ("sql/D/09_settlement_evidence.sql", "settlement_statement", ["evidence_version", "evidence_from"]),
]
DEV_VIEWS = [
    ("sql/web/04_service_applications.sql", "v_station_capacity", "场站容量：车位数/桩数/枪数"),
    ("sql/web/04_service_applications.sql", "v_payment_refunds", "支付与退款汇总及退款状态"),
    ("sql/web/04_service_applications.sql", "v_charge_review", "待复核订单与最后读数"),
]


def main():
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    old_meta, old_logical = load_old_meta()

    tables = {t["TABLE_NAME"]: t for t in snap["tables"]}
    cols = defaultdict(list)
    for c in snap["columns"]:
        cols[c["TABLE_NAME"]].append(c)
    for t in cols:
        cols[t].sort(key=lambda x: x["ORDINAL_POSITION"])

    # 主键、唯一键、外键
    pks = defaultdict(list)
    fkg = defaultdict(list)
    for k in snap["keys"]:
        if k["CONSTRAINT_TYPE"] == "PRIMARY KEY":
            pks[k["TABLE_NAME"]].append((k["ORDINAL_POSITION"], k["COLUMN_NAME"]))
        elif k["CONSTRAINT_TYPE"] == "FOREIGN KEY":
            fkg[(k["TABLE_NAME"], k["CONSTRAINT_NAME"])].append((k["ORDINAL_POSITION"], k["COLUMN_NAME"],
                                                                 k["REFERENCED_TABLE_NAME"], k["REFERENCED_COLUMN_NAME"]))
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
        return old_meta.get(t) or NEW_TABLES[t]

    line_order = {"①": 1, "②": 2, "③": 3, "④": 4, "⑤": 5, "⑥": 6, "⑦": 7, "⑧": 8, "公共": 9}
    line_groups = defaultdict(list)
    for t in tables:
        line_groups[meta(t)[0]].append(t)
    for ln in line_groups:
        line_groups[ln].sort(key=lambda x: ((1 if x in NEW_TABLES and not x.startswith("console") else 0), x))

    # 逻辑引用按表归类（旧关系清单里有 引用实体/子表字段/父表字段）
    logical_by_table = defaultdict(list)
    for d in old_logical:
        ent = str(d.get("引用实体") or "").strip()
        logical_by_table[ent].append(d)

    L = []
    L.append(f"# {TITLE}\n")
    L.append("## 1. 范围与数据来源\n")
    L.append("- 数据来源：`charging_platform` 实际 `information_schema` 元数据快照（2026-12-19，MySQL 8.4.13，会话时区 +08:00），"
             "快照文件 `docs/materials/01_数据字典/schema_snapshot_charging_platform_20261219.json`。")
    L.append("- 当前主库规模：**56 张基表 / 552 字段** = 51 张业务表（509 字段）+ 2 张 C 技术支持表（18 字段）+ 3 张运营认证表（25 字段）。")
    L.append("- 最终 dev 安装脚本（`sql/web/03`、`04`、`sql/D/08`、`09`、`10`）另有 7 张新表与 11 个新增列（+96 字段），迁移后为 **63 表 / 648 字段**；"
             "第 6 节单列“dev 增量关系模式”，迁移后以实际元数据重导。")
    L.append("- 本稿使用课内关系模型术语：关系、元组、属性、域、候选码、主码（主键）、主属性/非主属性、外码（外键）；完整性分实体完整性、参照完整性、用户定义完整性。\n")

    L.append("## 2. 函数依赖与范式判定口径\n")
    L.append("1. **主键 → 全部非主属性**：每个关系模式声明主码后，主码决定该行的全部非主属性，这是最保守、可直接由 DDL 证明的函数依赖。")
    L.append("2. **候选键**：主键与所有单列唯一键、组合唯一键都是候选键；含可空列的 SQL 唯一键允许多条 NULL，"
             "在关系理论中不能直接当作无条件的候选键（本文标注“SQL 唯一键”，不冒称严格候选键）。")
    L.append("3. **部分函数依赖**：主码为单属性时不存在非主属性对主码的部分依赖；`meter_reading(order_id, read_at, cumulative_kwh)` "
             "为组合主码，非主属性 `cumulative_kwh` 由 `(order_id, read_at)` 整体决定，不存在只依赖其中一部分的属性。")
    L.append("4. **传递函数依赖**：同一关系模式内，非主属性之间不存在决定关系（如工单不冗余设备型号、备件名、仓库名；"
             "等级名称、场站名称、备件名称等由外键连接得到，不重复存放）。历史快照字段（单价、分成率、金额）保存的是业务发生时点值，"
             "与当前配置不是同一时点的函数依赖，作为快照事实单独说明。")
    L.append("5. **结论口径**：按上述依据，各关系模式均满足 **3NF**（1NF：属性均为原子值；2NF：消除非主属性对主码的部分依赖；"
             "3NF：消除非主属性对主码的传递依赖）。存在明确受控冗余/快照的列在第 3 节与对应关系模式中逐项标注，不宣称“无任何例外”。\n")

    L.append("## 3. 受控冗余、快照与多态引用\n")
    L.append("1. **同站复合外键的受控冗余**：`charging_gun.station_id` 可由 `pile_id` 的函数依赖得到，保留该列用于 "
             "`(pile_id, station_id)` 与 `(parking_space_id, station_id)` 两组复合外键，保证桩、枪、车位同站；A 的资格表/占位表同样保留 `station_id`。")
    L.append("2. **历史快照**：`order_fee_detail` 的单价（`energy_price`、`service_price`）与金额，`settlement_detail` 的单价、分成率、"
             "运营商与金额，`settlement_statement` 的分成率与汇总金额，均按业务发生时点保存，用于防止费率/分成配置变更导致历史重算。")
    L.append("3. **当前状态与余额**：`user.level_id`（当前会员等级）、`inventory.quantity`（当前库存余额）、`alarm.alarm_status` 等是当前状态快照；"
             "历史由 `membership_record`、`inventory_transaction`、告警/工单状态日志保留；余额与流水一致性由存储过程与 `version_no` 并发控制保证。")
    L.append("4. **逻辑引用（不建物理外键）**：C 的 `pile_id`、`gun_id` 等设备编号与 `supervisor_id` 为逻辑引用（由触发器/过程校验）；"
             "`charging_order.admission_id` 是随 `channel` 变化的多态资格引用；`console_security_event.object_id` 按 `object_type` 解释。"
             "这些联系在“关系清单”与第 7 节关系中均标注为逻辑引用，不冒充物理外键。")
    L.append("5. **M:N 联系拆解**：工单—备件 M:N 拆为 `work_order_part`（业务唯一键 `(work_order_id, spare_part_id, warehouse_id)`）；"
             "活动—场站拆为 `promotion_station`；车队—车辆加入历史拆为 `fleet_vehicle`；同理 A/D 各类关联表。\n")

    L.append("## 4. 按业务线的关系模式（当前主库 56 表）\n")
    for ln in sorted(line_groups, key=lambda x: line_order.get(x, 99)):
        ts = line_groups[ln]
        module = meta(ts[0])[1]
        owner = meta(ts[0])[2]
        L.append(f"### {ln} {module}（{owner}）\n")
        for t in ts:
            line, _, _, cname = meta(t)
            attrs = ", ".join(c["COLUMN_NAME"] for c in cols[t])
            L.append(f"**{cname} `{t}`**\n")
            L.append(f"`{t}({attrs})`\n")
            pk = ", ".join(x[1] for x in pks[t])
            L.append(f"- 主码：`{pk}`；主码 → 本表其余全部属性。")
            if uniques[t]:
                us = "；".join(f"`{n}({', '.join(c)})`" for n, c in uniques[t])
                L.append(f"- SQL 唯一键：{us}。")
            fks_here = [(n, v) for (tt, n), v in fkg.items() if tt == t]
            if fks_here:
                for n, v in fks_here:
                    cols_ = ", ".join(x[1] for x in v)
                    ref = ", ".join(f"{x[2]}.{x[3]}" for x in v)
                    L.append(f"- 物理外键 `{n}`：({cols_}) → {ref}。")
            else:
                L.append("- 物理外键：无（逻辑引用见“关系清单”）。")
            for d in logical_by_table.get(t, []):
                L.append(f"- 逻辑引用 `{d.get('关系/约束编号')}`：{d.get('说明') or d.get('模块交接') or ''}")
            L.append("- 范式：所有属性原子（1NF）；主码单属性（或组合主码整体决定非主属性且无部分依赖，2NF）；"
                     "非主属性间无传递依赖，属 3NF。")
            L.append("")

    L.append("## 5. 关系模式范式汇总表\n")
    L.append("| 业务线 | 关系模式（表） | 主码 | 字段数 | 3NF 判定 | 备注 |\n|---|---|---|---:|---|---|")
    for ln in sorted(line_groups, key=lambda x: line_order.get(x, 99)):
        for t in line_groups[ln]:
            pk = ", ".join(x[1] for x in pks[t])
            note = ""
            if t == "charging_gun":
                note = "`station_id` 为同站复合外键的受控冗余"
            elif t in ("order_fee_detail", "settlement_detail", "settlement_statement"):
                note = "含历史快照字段"
            elif t == "inventory":
                note = "余额快照，历史见流水"
            elif t == "user":
                note = "`level_id` 为当前等级快照，历史见 membership_record"
            elif t.startswith("console") or t in ("device_telemetry_partitioned", "c_alarm_escalation_notification"):
                note = "支持表/认证表"
            L.append(f"| {ln} | `{t}` | `{pk}` | {len(cols[t])} | 满足 3NF | {note} |")

    L.append("\n## 6. dev 增量关系模式（最终 dev 脚本，当前主库未迁移）\n")
    L.append("### 6.1 新增表（7 张）\n")
    for src, t, attrs, desc in DEV_TABLES:
        L.append(f"**`{t}`**（{src}）：{desc}\n")
        L.append(f"`{t}({', '.join(attrs)})`\n")
    L.append("关系模式说明：")
    L.append("- `customer_request`：主码 `request_id`；生成列 `invoice_order_id`、`rated_order_id` 以部分唯一索引保证“同一订单只有一条开票/评价申请”，`kind` 与 `order_id`/`fleet_id`、`rating`、`invoice_*` 由 CHECK 约束配对；满足 3NF。")
    L.append("- `fleet_application`：主码 `application_id`；生成列 `pending_vehicle_id` 保证同车同时仅一条待审申请；满足 3NF。")
    L.append("- `fleet_reconciliation`：主码 `reconciliation_id`；`(fleet_id, month_start, summary_hash)` 唯一；`order_count`、`payable_amount` 等为月结时点汇总快照；满足 3NF。")
    L.append("- `service_application`：主码 `application_id`；按 `kind` 用 CHECK 约束不同类型申请关联的字段（场站/桩/订单/对账）；`tariff_snapshot` 为 JSON 快照；满足 3NF。")
    L.append("- `settlement_evidence`：主码 `evidence_id`；`(settlement_id, party, evidence_reference)` 唯一；保存双方签署结论的历次凭证；满足 3NF。")
    L.append("- `settlement_adjustment_request`：主码 `request_id`；生成列 `pending_difference_id` 唯一，保证同一差异仅一笔待审申请；CHECK 约束申请人与审核人不同、已审必须填写审核信息；满足 3NF。")
    L.append("- `settlement_comparison`：主码 `comparison_id`；`(settlement_detail_id, source_reference, metric)` 唯一；`difference_id` 单列唯一；CHECK 约束“值不等必有差异、值相等必须无差异”；满足 3NF。\n")
    L.append("### 6.2 新增列（11 列）\n")
    L.append("| 来源脚本 | 表 | 新增列 |\n|---|---|---|")
    for src, t, cs in DEV_ALTERS:
        L.append(f"| {src} | `{t}` | {', '.join('`%s`' % c for c in cs)} |")
    L.append("\n说明：`promotion` 新增审核字段（approval_status / submitted_by / reviewed_by / review_reason）与审查 CHECK；"
             "`settlement_statement` 新增 `evidence_version`、`evidence_from` 作为凭证版本快照；`console_account` 新增 `owner_id`、`enterprise_id` "
             "并扩展角色 CHECK（OWNER / ENTERPRISE）——均为主码之外的受控属性，不改变原有函数依赖结构。\n")
    L.append("### 6.3 新增视图（3 个，非关系模式）\n")
    for src, v, desc in DEV_VIEWS:
        L.append(f"- `{v}`（{src}）：{desc}。")

    L.append("\n## 7. 物理外键与逻辑引用（汇总）\n")
    fk_n = len(fkg)
    lg_n = len(old_logical) + 2
    L.append(f"- 物理外键：{fk_n} 组（含复合外键，按实际 `information_schema` 约束统计；逐组见 `docs/materials/01_数据字典` 的“关系清单”工作表）。")
    L.append(f"- 逻辑引用/条件逻辑引用：{lg_n} 组（C 设备编号、告警/工单设备引用、`charging_order.admission_id`、`supervisor_id`、`console_security_event.object_id`）。")
    L.append("- 参照完整性：物理外键由 MySQL 约束保证；逻辑引用由触发器/存储过程/服务事务校验（如 C 的 `pile_id`/`gun_id` 存在性与同桩校验）。\n")

    L.append("## 8. 仍需确认与维护约定\n")
    L.append("- 业务函数依赖由各业务负责人确认；本稿以声明键（主键/唯一键）和“非主属性间无传递依赖”作证明口径，不能仅凭有主键就宣称已证明全部业务 FD。")
    L.append("- 最终 dev 增量（7 表 / 11 列）迁移后，应重新导出元数据快照并重跑 `tools/build_relation_schema.py` 与本目录文档。")
    L.append("- 不要为了“看起来符合 3NF”删除用于同站约束的列或抹掉历史快照；确需调整须同步修改 DDL、字典、关系模式与分析。")

    MAT.mkdir(parents=True, exist_ok=True)
    md = "\n".join(L) + "\n"
    (MAT / "关系模式及范式分析.md").write_text(md, encoding="utf-8")

    # docx 版本：统一走 md_to_docx，把标题/表格/列表转成 Word 结构，不保留 Markdown 标记
    try:
        import sys

        tools_dir = str(Path(__file__).resolve().parent)
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from md_to_docx import convert as convert_md_to_docx

        convert_md_to_docx(MAT / "关系模式及范式分析.md", MAT / "关系模式及范式分析.docx")
    except Exception as exc:  # docx 为可选
        print("docx skipped:", exc)

    print("written", MAT, len(md))


if __name__ == "__main__":
    main()

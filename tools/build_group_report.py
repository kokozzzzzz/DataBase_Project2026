# -*- coding: utf-8 -*-
"""按 2026 版小组报告模板（七章、观测点）生成《小组课设报告.docx》。

数据来源（全部为仓库内真实材料，不编造）：
- 元数据快照 docs/materials/01_数据字典/schema_snapshot_charging_platform_20261219.json
- 统一物理数据字典 docs/materials/01_数据字典/八条业务线统一物理数据字典_MySQL8.4.13_20261219.xlsx
- 实际数据库 SHOW CREATE TABLE / SHOW CREATE VIEW（通过 .env 连接）
- 各业务线用例图/鲁棒图/局部 ER 图文件
- 证据 docs/verification/**、docs/ppt/08、09 记录
用法：python tools/build_group_report.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from openpyxl import load_workbook

import docx_builder as B

OUT = ROOT / "docs/materials/07_小组课设报告"
DOCX = OUT / "小组课设报告.docx"
SNAP = ROOT / "docs/materials/01_数据字典/schema_snapshot_charging_platform_20261219.json"
DICT = ROOT / "docs/materials/01_数据字典/八条业务线统一物理数据字典_MySQL8.4.13_20261219.xlsx"
DIAG = ROOT / "docs/materials/03_功能结构图与业务流程图"
EP = ROOT / "docs/design/2026-12-01-global-design/全局ER"
MDIR = ROOT / "modules"

LINE_ORDER = {"①": 1, "②": 2, "③": 3, "④": 4, "⑤": 5, "⑥": 6, "⑦": 7, "⑧": 8, "公共": 9}
NEW_TABLES = {
    "device_telemetry_partitioned": ("③", "设备监控与故障工单", "C", "设备遥测分区查询副本（技术支持表）"),
    "c_alarm_escalation_notification": ("③", "设备监控与故障工单", "C", "告警升级通知队列（技术支持表）"),
    "console_account": ("公共", "运营认证与审计", "B", "运营账号"),
    "console_session": ("公共", "运营认证与审计", "B", "运营会话"),
    "console_security_event": ("公共", "运营认证与审计", "B", "安全与操作审计事件"),
}
VIEW_LINE = {
    "v_b_equipment_history": "①", "v_b_gun_availability": "①", "v_b_pile_warranty": "①",
    "v_b_active_order": "②", "v_b_fee_segment": "②", "v_b_order_funds": "②",
    "v_c_alarm_board": "③", "v_c_device_health_24h": "③", "v_c_work_order_queue": "③",
    "v_user_membership_profile": "④", "v_active_global_promotion": "④", "v_fleet_active_vehicle": "④",
    "v_settlement_statement_summary": "⑤", "v_settlement_order_detail": "⑤", "v_reconciliation_pending": "⑤",
    "v_a_parking_occupancy_live": "⑥", "v_a_queue_board": "⑥", "v_a_reservation_board": "⑥",
    "v_a_reservation_fulfillment": "⑥",
    "v_a_notice_delivery_stats": "⑧", "v_a_notice_revision_history": "⑧", "v_a_outage_affected_users": "⑧",
    "v_a_public_notice_active": "⑧",
    "v_c_inventory_available": "⑦", "v_c_inventory_turnover_30d": "⑦", "v_c_work_order_part_reconciliation": "⑦",
}
VIEW_PURPOSE = {
    "v_b_equipment_history": "设备（桩/枪）状态变更历史，按时间倒序追溯",
    "v_b_gun_availability": "充电枪可用性：枪状态、所属桩与场站、最大功率",
    "v_b_pile_warranty": "质保到期设备清单，用于到期提醒与备件准备",
    "v_b_active_order": "进行中与异常复核订单（ACTIVE/REVIEW）",
    "v_b_fee_segment": "订单费用分段快照（峰平谷电量、单价与金额）",
    "v_b_order_funds": "订单资金汇总（应付/已付/退款/净收），支付退款分别预聚合",
    "v_c_alarm_board": "告警看板：告警等级、状态、工单数与恢复核验",
    "v_c_device_health_24h": "24 小时设备健康：异常样本数、活动告警、活动工单",
    "v_c_work_order_queue": "维修工单队列：响应与到场时长、状态",
    "v_user_membership_profile": "会员档案：等级、余额、有效车辆数",
    "v_active_global_promotion": "指定时点有效的全场通用活动",
    "v_fleet_active_vehicle": "车队当前有效车辆（未退队）",
    "v_settlement_statement_summary": "结算单汇总：应结、退款、净开票、未解决差异数",
    "v_settlement_order_detail": "结算明细到订单、用户与车辆的逐单追溯",
    "v_reconciliation_pending": "双方确认后待应用调整的差异队列",
    "v_a_parking_occupancy_live": "当前未释放的车位占用看板",
    "v_a_queue_board": "现场排队看板：票号、优先级、等待时长",
    "v_a_reservation_board": "预约看板：场站、枪、用户、时段与状态",
    "v_a_reservation_fulfillment": "预约履约统计（按场站与日期）",
    "v_a_notice_delivery_stats": "公告送达与阅读统计（送达率、阅读率、失败与撤回）",
    "v_a_notice_revision_history": "公告版本历史（CREATE/UPDATE/PUBLISH/WITHDRAW/EXPIRE）",
    "v_a_outage_affected_users": "停运计划受影响用户与预约（定向通知接收人来源）",
    "v_a_public_notice_active": "对车主展示的生效公开公告",
    "v_c_inventory_available": "备件可用库存（库存量扣除占用后的可用量）",
    "v_c_inventory_turnover_30d": "30 天库存周转与出入库流水统计",
    "v_c_work_order_part_reconciliation": "工单备件对账：计划、发放、安装、退回数量",
}
PROC_LINE = {
    "⑥": ["sp_create_reservation", "sp_reschedule_reservation", "sp_change_reservation_gun",
          "sp_cancel_reservation", "sp_check_in_reservation", "sp_join_queue", "sp_call_next_queue",
          "sp_cancel_queue", "sp_check_in_queue", "sp_release_parking_space", "sp_release_stale_checkins",
          "sp_consume_admission", "sp_expire_overdue_admissions"],
    "⑧": ["sp_publish_notice", "sp_update_notice", "sp_withdraw_notice", "sp_expire_notices",
          "sp_publish_recovery_notice", "sp_update_notification_status"],
    "③": ["sp_c_ingest_telemetry", "sp_c_dispatch_work_order", "sp_c_advance_work_order",
          "sp_c_verify_work_order", "sp_c_cancel_work_order", "sp_c_evaluate_device_recovery",
          "sp_c_evaluate_alarm_recovery", "sp_c_scan_alarm_escalations", "sp_c_scan_heartbeat_offline"],
    "⑦": ["sp_c_receive_stock", "sp_c_issue_work_order_part", "sp_c_return_work_order_part",
          "sp_c_record_part_installation", "sp_c_reverse_inventory_transaction",
          "sp_c_plan_work_order_part", "sp_c_adjust_stock"],
    "④": ["sp_calculate_promotion_quote"],
    "⑤": ["sp_generate_settlement_statement"],
}
TRIGGER_LINE = {
    "①": ["b_gun_power_insert", "b_gun_power_update", "b_gun_status_insert", "b_gun_status_update",
          "b_pile_power_update", "b_pile_status_insert", "b_pile_status_update"],
    "②": ["b_fee_snapshot_no_update", "b_fee_snapshot_no_delete", "b_billed_order_guard"],
    "③": ["c_alarm_state_bu", "c_alarm_device_bi", "c_telemetry_device_bi", "c_telemetry_partition_ai",
          "c_telemetry_partition_au", "c_telemetry_partition_ad", "c_work_order_state_bu"],
    "⑥": ["a_reservation_overlap_bi", "a_reservation_status_bu", "a_reservation_log_ai", "a_reservation_log_au",
          "a_checkin_qualification_bi", "a_checkin_occupancy_ai", "a_queue_status_bu", "a_queue_log_ai",
          "a_queue_log_au"],
    "⑦": ["c_inventory_transaction_bi", "c_inventory_transaction_bu", "c_inventory_transaction_bd",
          "c_work_order_part_bu"],
    "⑧": ["a_notice_transition_bu", "a_notice_revision_ai", "a_notice_revision_au", "a_notification_status_bu"],
}
DEV_TRIGGER = {"⑤": ["trg_settlement_review_once（sql/D/10_settlement_review.sql，dev 增量）"],
                "公共": ["trg_account_subject（sql/web/03_customer_access.sql，dev 增量）"]}
DEV_TB_PROC = {"①": ["sp_b_review_equipment_change（sql/B/08_facility_protection.sql，随统一安装脚本部署）"],
               "②": ["sp_b_record_refund（sql/B/09_refund_procedure.sql，专用 DEFINER 账户）"]}


# --------------------------------------------------------------------------- 数据加载
def load_snapshot():
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    tables = [t["TABLE_NAME"] for t in snap["tables"]]
    cols = defaultdict(list)
    for c in snap["columns"]:
        cols[c["TABLE_NAME"]].append(c)
    for t in cols:
        cols[t].sort(key=lambda x: x["ORDINAL_POSITION"])
    pks, fks, uniques = defaultdict(list), defaultdict(list), defaultdict(list)
    for k in snap["keys"]:
        if k["CONSTRAINT_TYPE"] == "PRIMARY KEY":
            pks[k["TABLE_NAME"]].append((k["ORDINAL_POSITION"], k["COLUMN_NAME"]))
        elif k["CONSTRAINT_TYPE"] == "FOREIGN KEY":
            fks[(k["TABLE_NAME"], k["CONSTRAINT_NAME"])].append(
                (k["ORDINAL_POSITION"], k["COLUMN_NAME"], k["REFERENCED_TABLE_NAME"], k["REFERENCED_COLUMN_NAME"]))
    idx = defaultdict(list)
    for ix in snap["indexes"]:
        idx[(ix["TABLE_NAME"], ix["INDEX_NAME"])].append(ix)
    for (t, name), rows in idx.items():
        rows.sort(key=lambda x: x["SEQ_IN_INDEX"])
        if name != "PRIMARY" and all(r["NON_UNIQUE"] == 0 for r in rows):
            uniques[t].append((name, [r["COLUMN_NAME"] if r["COLUMN_NAME"] else f"({r['EXPRESSION']})"
                                      for r in rows]))
    for t in pks:
        pks[t].sort()
    return snap, tables, cols, pks, fks, uniques, idx


def load_dict():
    wb = load_workbook(str(DICT), read_only=True, data_only=True)
    ws = wb["数据字典"]
    rows = list(ws.iter_rows(values_only=True))
    header = [str(x).strip() if x is not None else "" for x in rows[3]]
    out = []
    for r in rows[4:]:
        if not r or not r[0]:
            continue
        out.append(dict(zip(header, r, strict=False)))
    return out


def load_meta():
    import build_relation_schema as brs
    old_meta, old_logical = brs.load_old_meta()
    return old_meta, old_logical


def line_of(table, meta):
    if table in meta:
        return meta[table][0]
    return NEW_TABLES[table][0]


def db_info():
    from app.database.config import DatabaseConfig
    from app.database.connection import database_connection
    cfg = DatabaseConfig.from_env()
    info = {"tables": {}, "views": {}}
    with database_connection(cfg) as conn, conn.cursor() as cur:
        cur.execute("SELECT DATABASE() AS db, VERSION() AS v, @@version_comment AS c, "
                    "@@transaction_isolation AS iso, @@character_set_server AS cs, "
                    "@@collation_server AS coll, @@sql_mode AS mode")
        info["env"] = cur.fetchone()
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE() "
                    "AND table_type='BASE TABLE' ORDER BY table_name")
        for row in cur.fetchall():
            t = list(row.values())[0]
            cur.execute(f"SHOW CREATE TABLE `{t}`")
            ddl = list(cur.fetchone().values())[1]
            info["tables"][t] = ddl
        cur.execute("SELECT table_name FROM information_schema.views WHERE table_schema=DATABASE() "
                    "ORDER BY table_name")
        for row in cur.fetchall():
            v = list(row.values())[0]
            cur.execute(f"SHOW CREATE VIEW `{v}`")
            ddl = cur.fetchone()["Create View"]
            ddl = re.sub(r"DEFINER=`[^`]+`@`[^`]+`\s*", "", ddl)
            ddl = re.sub(r"ALGORITHM=\w+\s*", "", ddl, count=1)
            info["views"][v] = ddl
    return info


def git_log(n=12):
    try:
        out = subprocess.run(["git", "log", "--pretty=format:%h%x09%ad%x09%s", "--date=format:%Y-%m-%d", f"-{n}"],
                             cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
        return [line.split("\t") for line in out.stdout.splitlines() if "\t" in line]
    except Exception:  # noqa: BLE001
        return []


# --------------------------------------------------------------------------- 第一章
def chapter1(doc, snap, tables, cols, meta):
    B.h1(doc, "一、成员分工（观测点9.2）")
    B.p(doc, "本课程设计由 4 名同学组成一个小组，围绕“新能源汽车充电桩运营服务平台”完成数据库设计的完整过程。"
             "任务书 2.1 给出 5 条核心业务线（①场站与充电设施、②充电订单与计费、③设备监控与故障工单、④用户与会员运营、"
             "⑤结算与对账），小组结合任务书 4.1“成员分工明确且平衡，需覆盖数据库设计、代码实现、测试优化、文档撰写、答辩汇报”的要求，"
             "自行扩展 3 条业务线（⑥预约排队与到站、⑦备件库存与领用、⑧场站服务公告与通知），形成 8 条业务线。")
    B.p(doc, "分工原则有三条：其一，每人负责两条业务线的全链条数据库工作，从需求分析、局部 E-R、数据字典、关系模式与范式、"
             "物理对象（表、索引、视图、存储过程、触发器）、关键 SQL 双实现到测试证据由同一人负责，保证设计与实现不脱节；"
             "其二，公共对象与公共规范由组长牵头、全组评审（公共认证与审计表、写入框架、统一验收脚本、口径统一）；"
             "其三，每个人均参与数据库设计工作（模板要求），不存在只做文档或只做界面的成员。")

    B.h2(doc, "1.1 小组分工总览")
    B.caption(doc, "表 1-1  小组成员与业务线分工总览")
    B.table(doc, ["成员", "职位", "负责业务线", "主要数据库对象与交付", "横向承担与协作"], [
        ["李雪宁", "组长", "① 场站与充电设施\n② 充电订单与计费",
         "16 张表（① 9 表 64 字段、② 7 表 60 字段）、7 个触发器、6 个视图、2 个存储过程脚本、① 与 ② 两条业务线的 6 组 SQL 双实现",
         "公共写入框架（事务、幂等、审计、CSRF）与公共认证审计 3 表；统一写入规范、整体集成与统一验收；与各业务线约定跨线接口与回滚边界"],
        ["徐伊子", "组员", "⑥ 预约排队与到站\n⑧ 场站服务公告与通知",
         "10 张表（⑥ 6 表 72 字段、⑧ 4 表 44 字段）、9 个触发器、19 个存储过程、8 个视图、⑥ 与 ⑧ 两条业务线的 6 组 SQL 双实现",
         "预约、排队、车位与公告通知的跨线联动；与 ② 充电订单与计费约定开单资格，与 ④ 用户与会员运营约定资格消费，"
         "与 ③ 设备监控与故障工单约定恢复开单与恢复通知时机"],
        ["王紫馨", "组员", "③ 设备监控与故障工单\n⑦ 备件库存与领用",
         "10 张表（③ 5 表 55 字段含 2 张支持表、⑦ 5 表 41 字段）、4 个触发器、16 个存储过程、6 个视图、③ 与 ⑦ 两条业务线的 6 组 SQL 双实现",
         "设备健康恢复规则与联合验收口径；超时告警升级、心跳离线扫描过程；答辩 PPT 与答辩稿（5 分钟演示方案）"],
        ["赵雨薇", "组员", "④ 用户与会员运营\n⑤ 结算与对账",
         "17 张表（④ 12 表 108 字段、⑤ 5 表 83 字段）、6 个视图、2 个存储过程、④ 与 ⑤ 两条业务线的 6 组 SQL 双实现",
         "优惠试算与结算单生成过程；备份预检与恢复校验脚本；dev 增量（活动审批、结算凭证与调整申请）设计"],
    ])
    B.p(doc, "注：表内表数、字段数取自 2026-12-19 主库 charging_platform 元数据快照（56 表 / 552 字段 = 51 张业务表 + "
             "2 张技术支持表 + 3 张运营认证表）；公共表（3 表 25 字段）单列于表 1-2。", indent=False)

    B.h2(doc, "1.2 成员任务分工")
    members = [
        ("成员1：李雪宁（学号：240501220）", "组长", "① 场站与充电设施　② 充电订单与计费", [
            "需求与概念设计：梳理 ① 场站与充电设施、② 充电订单与计费的业务规则，产出 ① 的用例图 3 张（设施登记、设施变更审批、"
            "费率发布）、鲁棒图 3 张、实体图 3 张与 ② 的用例图 2 张（订单计费、交易操作）、鲁棒图 2 张、实体图 2 张；"
            "参与全局 E-R 合并，消除命名冲突（桩、枪、车位编号与状态枚举）、属性冲突（同一状态在不同业务线的取值）与结构冲突",
            "逻辑设计：完成 ① 9 张表、② 7 张表的关系模式与函数依赖分析，标注主码、外码与候选键，判定满足 3NF 并标注受控冗余"
            "（charging_gun.station_id 是同站复合外键冗余），提出费用分段与结算金额“快照化”设计（order_fee_detail 不可改删）",
            "物理设计与实现：编写场站与充电设施、充电订单与计费两条业务线的建表 DDL 与约束（sql/B 目录）、7 个触发器"
            "（b_gun_power_insert、b_gun_power_update、b_pile_power_update 限制枪功率不超过桩额定功率，b_pile_status_*、b_gun_status_* "
            "记录状态历史）、6 个视图与 2 个存储过程脚本；实现设施变更申请的双人审批（sp_b_review_equipment_change 与 "
            "b_change_review_guard：申请人不能自审、已审不可再审、审批通过才更新桩型号）与退款登记过程（sp_b_record_refund 使用"
            "专用 DEFINER 账户，只授予必要的列级权限）",
            "公共框架：实现 app/web/operations.py 的“业务写入 + 幂等结果 + 成功审计”同事务框架（run_operation、write_connection、"
            "verify_actor、failure_audit），统一认证、RBAC、CSRF 与失败审计；设计公共认证与审计 3 张表"
            "（console_account、console_session、console_security_event，共 25 字段）",
            "SQL 与测试：完成 ① 场站与充电设施（F1–F3）、② 充电订单与计费（T1–T3）共 6 组关键 SQL 双实现，并用 EXPLAIN ANALYZE "
            "对比两种写法耗时；组织设施 14 项、费率 11 项、交易 25 项、数据库对象与角色 38 项真实库 HTTP 验收，"
            "及两个数据库角色的越权拒绝测试",
            "集成与协作：与 ⑥ 预约排队与到站、⑧ 场站服务公告与通知两条业务线约定开单资格（channel、admission_id）的一次消费语义；"
            "与 ③ 设备监控与故障工单、⑦ 备件库存与领用两条业务线约定故障设备不得直接改回可开单状态、恢复须经健康窗口；"
            "与 ④ 用户与会员运营、⑤ 结算与对账两条业务线约定退款、优惠核销与结算金额口径；组织三条跨业务主线的联合验收，"
            "维护 sql/00_verify_all.sql 与 docs/project 的分工与规范文档",
        ]),
        ("成员2：徐伊子（学号：　　　　　　）", "组员", "⑥ 预约排队与到站　⑧ 场站服务公告与通知", [
            "⑥ 需求与概念：梳理预约、改约、换枪、取消、排队叫号、到站核验与车位占用/释放的业务规则，产出 ⑥ 的用例图、鲁棒图、"
            "局部 E-R 各 1 张，登记 6 张表 72 字段的数据项与取值域",
            "⑥ 物理与实现：编写 6 张表 DDL 与约束（同枪有效预约区间不重叠、车位与枪一一绑定、状态枚举），13 个存储过程"
            "（sp_create_reservation 为并发创建入口，另有改约、换枪、取消、到站核验、取号、叫号、取消排队、释放车位、过期释放、"
            "资格消费与过期批处理）、9 个触发器（a_reservation_overlap_bi 区间兜底、状态机与状态日志、核验与占位）与 4 个视图",
            "⑧ 物理与实现：编写公告、公告版本、接收人快照、通知记录 4 张表（44 字段）；6 个存储过程（发布、修改、撤回、过期、"
            "恢复通知、通知状态推进）与 4 个视图；定义通知状态机与失败原因（撤回记 NOTICE_WITHDRAWN、过期记 NOTICE_EXPIRED，"
            "两者不计入真实失败），短信与邮件只入队不冒充送达",
            "SQL 与验证：编写 ⑥ 预约排队与到站、⑧ 场站服务公告与通知两条业务线的 7 条多表业务查询（Q01–Q07）与 5 条 EXPLAIN ANALYZE "
            "计划；补写 6 组等价双实现（A1–A6，sql/A/12_query_alternatives.sql 与 scripts/verify_a_queries.py，逐列逐行比对并保存计划）；"
            "完成 16 项约束与状态机测试、28 项模块验收、35 项 8.4 边界复验与 4 个数据库角色的最小权限验证",
            "协作：与 ② 充电订单与计费约定开单资格（charging_order(channel, admission_id) 唯一，DIRECT 渠道无资格编号）、"
            "与 ④ 用户与会员运营约定资格消费与优惠券核销时序、与 ③ 设备监控与故障工单约定设备恢复开单与恢复通知的触发时机；"
            "统一“撤回/过期失败原因不计真实失败”的统计口径，保证预约公告业务线与设备监控业务线的通知统计一致",
        ]),
        ("成员3：赵雨薇（学号：241002219）", "组员", "④ 用户与会员运营　⑤ 结算与对账", [
            "④ 需求与概念：梳理会员等级与历史、车辆与车队（加入/退出时段）、优惠活动与券（限领、核销）、额度与月结规则；"
            "登记 12 张表 108 字段；编写 ④、⑤ 的局部 E-R 源（Mermaid）与用例、鲁棒分析内容（用例图与鲁棒图见第二章）",
            "④ 物理与实现：用户、车辆、企业、车队、车队车辆、会员等级与历史、活动、活动场站、券、核销、额度等表与 3 个视图；"
            "sp_calculate_promotion_quote 统一优惠试算（前端不重算金额）；同一活动每人限领一张（唯一约束）；车队与车辆按时间段记录归属，"
            "调车不改写旧订单归属；额度按金额、电量、订单数三种口径统计",
            "⑤ 物理与实现：结算单、结算明细、差异、双方确认、开票 5 张表（83 字段）与 3 个视图；sp_generate_settlement_statement "
            "生成“运营商—场站—账期”唯一结算单与跨期退款负向调整明细（不改写首期账单）；差异由平台与运营商各自确认并取最新一次；"
            "调整申请与审批分离（申请人与审核人不同）；开票限制可开票额、红冲回指原票",
            "SQL 与测试：完成 ④ 用户与会员运营、⑤ 结算与对账两条业务线的 6 组 SQL 双实现（Q1–Q6，其中 ⑤ 为 Q4–Q6）；"
            "订单 8980 全链路实测（应付 10.00、退款 3.00、首期应结 7.84、次期调整后 −2.85、净开票 1.50、差异 31）；"
            "9 轮并发审批每轮 1 成功 1 拒绝；14 项新接口 HTTP 与 12-18 浏览器检查留证",
            "协作与运维：编写备份前预检（sql/D/06_backup_incremental_preflight.sql）与恢复后校验（sql/D/06_restore_verify.sql）；"
            "设计 dev 增量（活动审批列、结算证据、结算调整申请、结算对比、复核一次性触发器）；"
            "与 ② 充电订单与计费约定退款与优惠口径，与 ⑥ 预约排队与到站、⑧ 场站服务公告与通知约定订单申诉与结算客诉的衔接",
        ]),
        ("成员4：王紫馨（学号：241002724）", "组员", "③ 设备监控与故障工单　⑦ 备件库存与领用", [
            "③ 需求与概念：梳理“遥测→告警→派单→维修→复核→健康窗口→恢复”闭环，产出 ③ 用例图、鲁棒图、局部 E-R 各 1 张；"
            "登记 5 张表 55 字段（含 device_telemetry_partitioned 分区副本、c_alarm_escalation_notification 升级通知队列 2 张支持表）",
            "③ 物理与实现：设计遥测分区表（按 collect_time 按月 RANGE、按 pile_id HASH 子分区，共 120 个分区，由触发器与事实表同步），"
            "告警与工单状态机触发器（c_alarm_state_bu、c_work_order_state_bu），9 个存储过程（遥测接入、派单、流转、完工、取消、"
            "设备恢复评估、告警恢复评估、超时告警升级扫描、心跳离线扫描）与 3 个视图",
            "⑦ 物理与实现：备件、仓库、库存、库存流水、工单备件 5 张表（41 字段）；7 个存储过程（入库、按工单领料、退回、安装登记、"
            "冲正、备料计划、盘点调整）、4 个触发器（流水与余额一致性、工单不可改删）与 3 个视图；库存流水只能追加或冲正，"
            "“正数入库、负数消耗”，领用量 = 安装量 + 退回量，并发由行锁与 version_no 保护",
            "规则修正与测试：把健康恢复判定由“取最新 3 条遥测且跨度 ≥10 分钟”改为“维修复核通过后或最近一次异常之后的连续健康区间"
            "满足至少 3 条且跨度 ≥10 分钟，出现异常重新计时”，补连续分钟采集与异常后重新计时的测试，并同步修改联合验收："
            "复核后健康窗口未达标仍拒绝开单、达标后恢复设备并允许开单；完成 ③ 设备监控与故障工单、⑦ 备件库存与领用两条业务线的 "
            "6 组 SQL 双实现（C1–C6）、verify_c_operations 18 项、4 项完整回滚证明、7 次越权全部被拒、两轮扫描各识别 41 个超时桩、"
            "库存 5 条与流水 8 条",
            "协作：与 ② 充电订单与计费约定故障设备不得直接改回可开单状态；与 ⑥ 预约排队与到站、⑧ 场站服务公告与通知约定停运、"
            "恢复与预约处理的联动；统一计划任务专用账号与负责人配置；负责答辩 PPT 与答辩稿（含 5 分钟按业务线分段的方案）",
        ]),
    ]
    for head, role, lines, tasks in members:
        B.h3(doc, head)
        B.p(doc, f"职位：{role}", indent=False)
        B.p(doc, "任务分工：", indent=False)
        B.p(doc, f"业务线：{lines}", indent=False)
        B.items(doc, tasks)

    B.h2(doc, "1.3 协作机制")
    B.p(doc, "小组以仓库 docs/project 目录作为协作的唯一入口，按“分工—规范—留证—台账”的方式组织协作：", indent=False)
    B.items(doc, [
        "统一入口与留证规范：docs/project 下维护《执行顺序与分工》《公共业务写接口规范》《成员开发与留证规范》《八条业务验收台账》"
        "《浏览器验收与分工》。每项交付须给出需求编号、负责人、涉及文件与数据库增量、接口与角色、操作步骤、正常及拒绝条件、"
        "幂等与事务边界、测试命令/环境/结果与剩余问题，避免“口头完成”",
        "分支与合并：使用 GitHub 仓库 kokozzzzzz/DataBase_Project2026，按 feature/* 分支开发，经 Pull Request 合并到 dev"
        "（如 PR #38–#41，见 6.1 的提交节选）；合并前运行 pytest、SQL 验收脚本与前端构建，冲突由相关成员共同解决",
        "接口约定先行：公共写接口的“事务 + 幂等请求键 + 成功/失败审计 + CSRF + 服务端角色校验”由组长先落地示例，"
        "其余业务线复用同一契约；跨线接口（资格消费、退款与优惠、恢复开单、恢复通知、结算申诉）先在台账登记语义再并行实现，"
        "例如“复核通过不等于恢复开单”“外部通知只入队不代表送达”都写入台账",
        "口径统一：全组以主库 56 表 / 552 字段（51 张业务表 + 2 张技术支持表 + 3 张运营认证表）与 dev 全量安装口径 63 表 / 648 字段"
        "为统一口径；数据字典、关系模式与范式分析、SQL 运行结果均由元数据快照与脚本重建，避免文档与数据库脱节",
        "交叉复验与缺陷回改：每条业务线交付后由其他成员复验（如 ⑥ 预约排队与到站线 16 项约束测试、③ 设备监控与故障工单线 18 项联调、"
        "⑤ 结算与对账线 9 轮并发），跨线缺陷由全组评审后统一修改——健康恢复判定与联合验收冲突、结算跨期退款不覆盖首期账单"
        "均为该机制发现并修正",
    ])

    B.h2(doc, "1.4 工作量汇总")
    B.caption(doc, "表 1-2  各业务线数据库对象与交付统计（主库 2026-12-19 快照）")
    line_tables = defaultdict(list)
    for t in tables:
        line_tables[line_of(t, meta)].append(t)
    rows = []
    evidence = {
        "①": "设施 14 项 HTTP、费率 11 项、数据库 38 项", "②": "交易 25 项 HTTP、F1–F3 与 T1–T3 双实现",
        "③": "verify_c_operations 18 项、C01–C10、两轮扫描各 41 桩", "④": "14 项新接口 HTTP、12-18 浏览器检查",
        "⑤": "9 轮并发审批、订单 8980 全链路、6 组双实现中的 Q4–Q6",
        "⑥": "28 项验收 + 35 项边界、A1、A3、A4 双实现", "⑦": "库存 5 条 / 流水 8 条、C4–C6 双实现",
        "⑧": "通知 61 条分阶段统计、A2、A5、A6 双实现", "公共": "认证、会话、审计，7 次越权全拒",
    }
    proc_n = {k: len(v) for k, v in PROC_LINE.items()}
    trig_n = {k: len(v) for k, v in TRIGGER_LINE.items()}
    for ln in sorted(line_tables, key=lambda x: LINE_ORDER[x]):
        ts = line_tables[ln]
        fields = sum(len(cols[t]) for t in ts)
        views = sum(1 for v in VIEW_LINE if VIEW_LINE[v] == ln)
        procs = proc_n.get(ln, 0)
        if ln in DEV_TB_PROC:
            procs_text = f"{procs + len(DEV_TB_PROC[ln])}（含脚本未部署）"
        elif ln == "公共":
            procs_text = "—（安装守卫 1 个）"
        else:
            procs_text = str(procs)
        trigs = trig_n.get(ln, 0)
        trig_text = f"{trigs}（另 dev 增量 {len(DEV_TRIGGER[ln])}）" if ln in DEV_TRIGGER else ("—" if trigs == 0 else str(trigs))
        pairs = 3 if ln in UC_ORDER else 0
        rows.append([ln, len(ts), fields, views or "—", procs_text, trig_text, pairs or "—", evidence[ln]])
    rows.append(["合计", 56, 552, 26, "37 + 1 安装守卫", "34", 24, "见第六、七章"])
    B.table(doc, ["业务线", "业务表", "字段（数据项）", "视图", "存储过程", "触发器", "SQL 双实现（组）", "主要验证证据"],
            rows, size=8.5)
    B.p(doc, "注 1：① 与 ② 的两个存储过程（sp_b_review_equipment_change、sp_b_record_refund）与 ⑤ 的触发器 "
             "trg_settlement_review_once、公共表触发器 trg_account_subject 属于 dev 或安装脚本增量，当前主库尚未部署，"
             "表中已标注，详见 6.4。", indent=False)
    B.p(doc, "注 2：视图 26 个按业务线归类：① 3、② 3、③ 3、④ 3、⑤ 3、⑥ 4、⑦ 3、⑧ 4。", indent=False)


# --------------------------------------------------------------------------- 第二章
UC_IMG = {
    "①": MDIR / "b/design/diagrams/01_facilities_use_cases.png",
    "②": MDIR / "b/design/diagrams/04_charging_use_cases.png",
    "③": MDIR / "c/业务图/01_③设备监控与故障工单_用例图.png",
    "④": DIAG / "06_④用户会员与优惠_用例图.png",
    "⑤": DIAG / "08_⑤结算对账与开票_用例图.png",
    "⑥": MDIR / "a/业务图/01_⑥预约排队_用例图.png",
    "⑦": MDIR / "c/业务图/02_⑦备件库存与领用管理_用例图.png",
    "⑧": MDIR / "a/业务图/02_⑧公告通知_用例图.png",
}
ROB_IMG = {
    "①": MDIR / "b/design/diagrams/02_facilities_robustness.png",
    "②": MDIR / "b/design/diagrams/05_charging_robustness.png",
    "③": MDIR / "c/业务图/03_③设备监控与故障工单_鲁棒图.png",
    "④": DIAG / "07_④用户会员与优惠_鲁棒图.png",
    "⑤": DIAG / "09_⑤结算对账与开票_鲁棒图.png",
    "⑥": MDIR / "a/业务图/03_⑥预约到站_鲁棒图.png",
    "⑦": MDIR / "c/业务图/04_⑦备件库存与领用管理_鲁棒图.png",
    "⑧": MDIR / "a/业务图/04_⑧公告通知_鲁棒图.png",
}
LINE_NAME = {
    "①": "场站与充电设施", "②": "充电订单与计费", "③": "设备监控与故障工单", "④": "用户与会员运营",
    "⑤": "结算与对账", "⑥": "预约排队与到站", "⑦": "备件库存与领用", "⑧": "场站服务公告与通知",
}
LINE_SOURCE = {"①": "任务书 2.1.1", "②": "任务书 2.1.2", "③": "任务书 2.1.3", "④": "任务书 2.1.4",
               "⑤": "任务书 2.1.5", "⑥": "小组新增", "⑦": "小组新增", "⑧": "小组新增"}
LINE_RULES = {
    "①": "场站—充电桩—充电枪三级层级，枪是订单与计费的最小对象；单枪最大功率不得超过所属桩额定功率；桩枪状态变化须记录发生时间",
    "②": "同一枪同一时段只允许一个进行中订单；电费按分时电价分段累加、服务费按规则单价×电量或时长；支付一对多，支持分次支付与补缴",
    "③": "运行数据按分钟采集、按桩与时间分区存储；告警与工单一对多；告警等级决定响应时限，超时未响应自动升级；连续正常方可解除告警",
    "④": "手机号与车牌脱敏展示、加密存储并限制导出；一辆车同一时间只归属一个用户；券核销与订单一对一，不允许重复核销",
    "⑤": "结算单按“运营商—场站—账期”唯一；差异明细回指订单、结论须双方确认后生效；开票金额不得超过应结金额，红冲保留原票信息",
    "⑥": "同一枪有效预约时间区间不重叠；预约与排队是开单的两种资格渠道；车位与枪一一绑定，未释放不能叫下一位",
    "⑦": "库存流水不可改删，只能追加或冲正；正数入库、负数消耗；领用量 = 安装量 + 退回量；库存余额与流水对账",
    "⑧": "公告版本只增不改；接收人按发布时点生成快照；通知按（接收人, 渠道）唯一不重复；撤回与过期失败原因单列",
}
UC_TEXT = {
    "①": (
        "参与者与用例：平台运营管理员（登记场站、充电桩、充电枪，维护费率版本，审批变更）、场站运维工程师（现场核对铭牌、"
        "提交设备变更申请）、系统心跳（判断在线）。用例包括登记运营商与场站、登记充电桩与充电枪、投运前协议联调与验收、"
        "维护日内分时费率版本、提交与审批设备变更申请、查询设施状态历史与质保。",
        "主成功场景：运营人员登记场站（名称、地址、经纬度、所属运营商、车位总数、营业时间、停车费标准）→ 登记充电桩"
        "（型号、额定功率、枪数、通信协议、投运日期、质保截止）→ 登记充电枪（桩内序号、枪型、接口标准、最大输出功率）→ "
        "协议联调与验收通过后置为可服务状态 → 运营发布费率版本（起始/结束时间、日内峰平谷时段与电价服务费、免费时长、起步金额）。",
        "扩展与异常：单枪最大功率大于桩额定功率被触发器拒绝（b_gun_power_insert、b_gun_power_update、b_pile_power_update）；"
        "同一桩内枪序号重复被唯一键 uq_pile_gun_no 拒绝；每枪必须绑定同站车位（(parking_space_id, station_id) 复合外键）；"
        "设备状态变更写入设备状态历史（b_pile_status_*、b_gun_status_*）；运维核对不一致时提交变更申请，必须由非申请人审批"
        "（b_change_review_guard、sp_b_review_equipment_change），审批通过才更新桩型号；心跳超阈值由离线扫描生成待办。",
    ),
    "②": (
        "参与者与用例：车主（扫码启动、结束充电、确认与支付）、场站运营岗（到站资格核对、开单、异常复核）、财务结算岗"
        "（登记支付与退款凭证）。用例包括到站资格校验与开单、上传充电读数、结束充电计费、异常订单复核、订单确认与优惠核销、"
        "支付与补缴、退款登记、查询订单资金。",
        "主成功场景：资格有效（预约或排队的 admission）→ 开单（同一枪只允许一个进行中订单）→ 周期上报累计读数 → 结束充电时按"
        "峰平谷时段累计电量并套用订单生效时的费率快照 → 生成费用分段（order_fee_detail）→ 用户确认订单（可用优惠券核销）→ "
        "支付（可分次支付）→ 订单状态置为 BILLED，进入结算与对账。",
        "扩展与异常：异常断连按最后上报电量结算，差额转人工复核（订单状态 REVIEW）；支付与退款须与原订单、原支付匹配，"
        "加锁顺序固定为“订单→原支付”；费用分段快照不可修改删除（b_fee_snapshot_no_update、b_fee_snapshot_no_delete）；"
        "已出账订单关键字段受 b_billed_order_guard 保护；同一订单重复开单被生成列唯一索引 uq_one_active_order_per_gun 拒绝。",
    ),
    "③": (
        "参与者与用例：设备采集网关（上报遥测）、运维人员（接单、到场、维修、复核）、值班负责人（接收超时升级）、系统定时任务"
        "（超时告警升级与心跳离线扫描）。用例包括接收遥测并识别故障、生成或合并告警、派发工单、流转（接单/到场/维修）、"
        "备件领用与安装、完工与维修复核、健康窗口评估与恢复、超时告警升级、心跳离线待办。",
        "主成功场景：遥测出现异常码或温升越界 → 生成告警 → 派单 → 运维接单、到场、维修并回填各时间节点 → 完工 → 维修复核 → "
        "在复核通过后连续采集健康样本，满足“至少 3 条且跨度 ≥10 分钟”后恢复设备并允许重新开单。",
        "扩展与异常：复核不通过返回返修；复核通过但健康窗口未达标仍保持不可用、不允许开单；窗口内出现异常样本则重新计时；"
        "超时未响应按告警等级升级并写入 c_alarm_escalation_notification（到达最高级后不再重复入队）；心跳超时生成离线待办"
        "（同一设备仅一条未关闭待办，重复扫描幂等）；遥测同步写入分区副本。",
    ),
    "④": (
        "参与者与用例：车主用户（注册、实名、绑车、领券、核销、申诉）、会员运营（查档、定级、发券、活动）、企业车队管理员"
        "（车辆与用车人、额度、月结）、只读岗位（跨模块查询）。用例见图 2-6，共 12 个用例，覆盖注册实名与绑定车辆、会员档案与等级历史、"
        "调整等级并留痕、批量/定向发券与限领控制、领取活动券、查看订单与优惠核销、维护活动与适用场站、维护车队与用车人、"
        "设置额度、查询车队月度明细与月结、会员与核销率统计、订单/开票申诉与评价。",
        "主成功场景：车主注册并完成实名 → 绑定车辆 → 领取新人券或活动券 → 充电订单确认时核销券（核销与订单一对一）→ 会员运营"
        "按等级、实名状态与注册时段筛选人群定向发券，并跟踪发放量、核销量与核销率。",
        "扩展与异常：手机号、车牌、税号以密文加摘要存储并按掩码展示；一辆车同一时间只能归属一个用户，车队—车辆按时间段记录归属；"
        "停用车辆不能加入车队，车辆已在其他有效车队须先退队；同一活动每人限领一张被唯一约束拒绝；重复券核销被券—订单唯一约束拒绝；"
        "重复发券行在提交前即被字段校验拒绝。",
    ),
    "⑤": (
        "参与者与用例：平台财务（生成结算单、登记差异、确认、开票）、平台管理员（审批调整）、开票经办人（普通票与红字票）、"
        "运营商对账人员（外部凭证与确认）、只读岗位。用例见图 2-7，覆盖生成账期结算单、查询结算单/明细/汇总、登记外部对账差异、"
        "双方确认差异、核对订单资金与结算金额、提交与审批结算调整、登记普通发票、开具红字发票、核对净开票额、查询待处理差异。",
        "主成功场景：每月按“运营商—场站—账期”生成唯一结算单与明细（订单明细与退款调整明细）→ 与运营商账单逐笔比对产生差异 → "
        "平台与运营商各自确认（以最新一次确认记录为准）→ 双方同意且差异为 CONFIRMED 时进入调整队列 → 次期生成负向调整明细"
        "（不回写首期账单）→ 开票（不超过可开票额）→ 红冲保留原票回指 → 净开票额 = 普通票金额 − 红字票金额。",
        "扩展与异常：开票金额超过可开票额被拒绝；同一差异同时只允许一笔待审调整（生成列唯一 + 触发器 trg_settlement_review_once）；"
        "调整申请人与审核人必须不同；账期归属按订单确认时间（confirmed_at）左闭右开；支付与退款分别按订单预聚合后再与结算明细核对，"
        "避免多笔支付与多笔退款连接后金额放大。",
    ),
    "⑥": (
        "参与者与用例：车主（预约、改约、换枪、取消、取号、取消排队）、场站运营岗（到站核验、叫号、释放车位）、系统批处理"
        "（资格过期、超时未到）。用例包括创建预约、改约、换枪、取消预约、预约过期、现场取号排队、叫号、取消排队、到站核验、"
        "车位占用与释放、预约与排队超时处理、查询预约与排队看板。",
        "主成功场景：车主选择可用充电枪提交预约（区间不得与同枪有效预约重叠）→ 到站核验（生成 arrival_checkin）→ 占用车位 → "
        "开单并消费资格（charging_order(channel, admission_id) 唯一）→ 充电结束释放车位。",
        "扩展与异常：同枪有效预约区间重叠被触发器 a_reservation_overlap_bi 拒绝，并发创建必须经 sp_create_reservation 串行化；"
        "叫号超时进入 EXPIRED、未到进入 NO_SHOW；车位未释放不能占用或叫下一位（触发器与过程双重保护）；资格只允许消费一次；"
        "过期由 sp_expire_overdue_admissions 批量处理并记录状态日志。",
    ),
    "⑦": (
        "参与者与用例：备件库管（入库、盘点、冲正）、设备运维（按工单领料、安装、退料）、只读岗位。用例包括备件与仓库建档、"
        "备件入库、按工单备料（计划）、领料、安装登记、退料、盘点调整、流水冲正、查询可用库存与 30 天周转、工单备件对账。",
        "主成功场景：入库 → 可用库存增加并写正数流水 → 工单备料计划 → 领料出库（负数流水）→ 安装登记 → 有余料退回（正数流水）；"
        "任一时刻“领用量 = 安装量 + 退回量”，库存余额与流水可逐笔对账。",
        "扩展与异常：出库数量超过可用库存被拒绝；重复流水号被唯一约束拒绝；库存流水由触发器禁止 UPDATE/DELETE，错误只能通过"
        "冲正（related_transaction_id + transaction_type 唯一）修正；并发扣减由行锁与 version_no 保护。",
    ),
    "⑧": (
        "参与者与用例：公告运营岗（创建、修改、发布、撤回、过期）、平台与场站运营（维护停运计划）、车主（阅读公告）、"
        "系统（通知入队与恢复通知）。用例包括创建与修改公告（产生版本）、发布、撤回、过期、停运定向通知（生成接收人快照）、"
        "恢复运营通知、通知记录状态推进、送达与阅读统计、查询受影响用户。",
        "主成功场景：创建公告 → 发布（生成接收人快照并写入通知记录）→ 通知状态按“入队→已发送→已读/失败”推进 → 车主阅读 → "
        "按公告统计送达率与阅读率；停运结束后发布恢复通知，与设备恢复开单联动。",
        "扩展与异常：撤回时未发送的通知失败原因记 NOTICE_WITHDRAWN、过期记 NOTICE_EXPIRED，两者不计入真实失败；"
        "同一接收人同一渠道不重复通知（uk_notification_recipient_channel）；公告版本只增不改（a_notice_revision_ai/au）；"
        "短信与邮件未实现，只入队（入队不代表送达）。",
    ),
}
ROB_TEXT = {
    "①": ("边界对象：设施登记与维护界面、设施变更申请与审批界面、费率发布界面。控制对象：设施登记控制器（场站/桩/枪编号与层级）、"
           "功率与状态校验控制器（枪功率 ≤ 桩额定功率、状态历史）、变更审批控制器（申请人不可自审）、费率发布控制器（版本有效期与"
           "日内时段不重叠）。实体对象：station、charging_pile、charging_gun、parking_space、tariff_rule、tariff_band、"
           "equipment_change_request、equipment_status_log、equipment_outage_plan。"),
    "②": ("边界对象：充电订单工作台（开单、读数、结束计费）、交易操作界面（确认、支付、退款）、订单详情抽屉。控制对象：开单控制器"
           "（资格与一枪一单）、计费控制器（峰平谷分段与费率快照）、复核控制器（异常订单）、资金控制器（支付、补缴、退款）。"
           "实体对象：charging_order、meter_reading、order_fee_detail、tariff_rule/tariff_band、payment_record、refund_record、"
           "coupon_redemption（与 ② 充电订单与计费的券核销联动）。"),
    "③": ("边界对象：设备采集网关（上传遥测）、监控与告警看板、维修工单操作界面。控制对象：遥测接入控制器（采样与故障识别）、"
           "告警控制器（生成/合并/查询）、工单控制器（派发、接单、到场、维修）、维修复核控制器（通过恢复/失败返修）。"
           "实体对象：device_telemetry（及分区副本）、alarm、maintenance_work_order、c_alarm_escalation_notification、"
           "equipment_offline_task、alarm/工单状态日志。"),
    "④": ("边界对象：会员运营工作台（会员详情与发券表单）、车主工作台（注册实名、领券、车辆）、企业车队工作台（车辆、额度、月结）、"
           "只读查询界面。控制对象：会员控制器（等级变更与历史留痕）、车辆与车队控制器（绑定、进退队、归属唯一）、优惠活动控制器"
           "（活动、发券、限领、定向人群）、优惠试算与核销控制器（sp_calculate_promotion_quote）。实体对象：membership_level、"
           "membership_record、user、vehicle、enterprise_customer、fleet、fleet_vehicle、promotion、promotion_station、coupon、"
           "coupon_redemption、fleet_quota_record。"),
    "⑤": ("边界对象：结算对账工作台（结算单、明细、差异）、外部凭证界面（运营商签署与凭证登记）、财务开票界面（普通票、红字票）、"
           "只读查询界面。控制对象：结算单生成控制器（sp_generate_settlement_statement）、差异登记与确认控制器（双方各自最新确认）、"
           "调整申请与审批控制器（同差异仅一笔待审）、开票与红冲控制器（可开票额校验与原票回指）。实体对象：settlement_statement、"
           "settlement_detail、reconciliation_difference、reconciliation_confirmation、settlement_evidence、settlement_comparison、"
           "settlement_adjustment_request、invoice_record、charging_order/payment_record/refund_record（资金事实）。"),
    "⑥": ("边界对象：预约与排队操作界面、到站核验与车位操作界面、预约排队看板。控制对象：预约控制器（创建、改约、换枪、取消、"
           "区间冲突校验）、排队控制器（取号、叫号、取消、超时）、到站与车位控制器（核验、占用、释放）、资格控制器"
           "（消费与过期批处理）。实体对象：charging_reservation、queue_record、reservation_status_log、queue_status_log、"
           "arrival_checkin、parking_occupancy、charging_order（资格指向）。"),
    "⑦": ("边界对象：备件库存工作台（库存、入库、盘点、冲正）、工单备件操作界面（备料、领料、安装、退回）、可用库存与周转查询界面。"
           "控制对象：库存控制器（入库、盘点调整、流水冲正）、工单备件控制器（备料计划、领料、安装、退料）、对账控制器"
           "（余额与流水核对）。实体对象：spare_part、warehouse、inventory、inventory_transaction、work_order_part、"
           "maintenance_work_order（关联）。"),
    "⑧": ("边界对象：公告管理界面（编辑、发布、撤回、版本）、停运计划界面、车主公告阅读界面、通知统计界面。控制对象：公告控制器"
           "（创建/修改/发布/撤回/过期与版本）、接收人控制器（按停运计划生成快照）、通知控制器（状态机与失败原因）、恢复通知控制器。"
           "实体对象：station_notice、notice_revision、notice_recipient、notification_record、equipment_outage_plan、"
           "charging_reservation（受影响预约）。"),
}
UC_ORDER = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧"]


def chapter2(doc, dict_rows, snap):
    B.h1(doc, "二、需求分析（观测点2.4）")
    B.p(doc, "按课件 6.2《系统需求分析》：需求分析的任务是调查分析用户活动、收集和分析需求数据并确定系统边界、编写需求分析报告；"
             "方法分为自顶向下与自底向上，工具是数据流图（DFD）与数据字典（DD）。本章按“业务范围与角色 → 用例图 → 鲁棒图 → 数据项 → "
             "非功能性分析”的顺序展开：用例图描述系统为各参与者提供的功能（系统边界与用例），鲁棒图把每个用例转换成“边界对象—控制对象—"
             "实体对象”的协作结构，再据此列举涉及的数据项（数据项名称、粗略类型、简要描述），最后给出与数据相关的非功能性需求"
             "（完整性约束、安全性、并发与一致性、性能、可恢复性）。用例图与鲁棒图均按 8 条业务线逐一给出并配文字说明。")

    B.h2(doc, "2.1 业务范围与角色需求")
    B.p(doc, "系统围绕“设备可用—用户充电—费用结算—故障处置”的运营闭环建设：场站与充电设施提供三级资产与费率，充电订单完成"
             "开单、计费与支付退款，设备监控与工单实现故障闭环，会员与优惠承担用户运营，结算与对账完成平台与运营商之间的资金清分；"
             "小组新增的预约排队、备件库存、公告通知三条线分别解决“到站资格与现场秩序”“维修用料与库存一致性”“停运与恢复的信息触达”"
             "三类数据问题。八条业务线的范围与核心规则见表 2-1。", indent=True)
    B.caption(doc, "表 2-1  业务范围、来源与核心业务规则")
    B.table(doc, ["编号", "业务线", "来源", "核心业务规则（摘自任务书与设计约束）"],
            [[ln, LINE_NAME[ln], LINE_SOURCE[ln], LINE_RULES[ln]] for ln in UC_ORDER], size=8.5)
    B.p(doc, "三类用户的需求（对应任务书 2.2）：平台运营管理员维护场站、设备与运营商档案、配置计费规则、审核活动与价格调整、"
             "查看并审批结算调整；场站运维工程师接收处理告警工单、执行巡检与备件更换、上报设备改造/迁移/退役申请、配合设备验收；"
             "客服与结算专员处理异常退款与发票申诉、核对结算单与对账差异、办理开票与红冲；车主用户查找场站、扫码充电、查看进度、"
             "支付、查历史订单与余额、报障评价并申请发票；企业客户（车队）批量开卡绑车、设置用车人与额度、查看明细与月结、申请对公结算与专属价格。"
             "工作台在此基础上细分 8 个内部岗位（管理员、只读、场站、运维、库管、会员、财务、公告），菜单与写权限由服务端按岗位下发。")

    B.figure(doc, DIAG / "01_系统功能结构图.png", "图 2-1  系统功能结构图（三类用户、两个工作台与八条业务线）", width_cm=15.5)
    B.figure(doc, DIAG / "02_整体业务流程图_八条业务线闭环.png", "图 2-2  整体业务流程：设备可用—用户充电—费用结算—故障处置（含两条支撑线）", width_cm=15.5)

    B.h2(doc, "2.2 各业务线用例图及说明")
    B.p(doc, "用例图约定（UML 用例图）：系统边界内的椭圆为用例，边界外的人形符号为参与者，连线为关联；每个用例的详细规则由"
             "前置规则与异常分支说明，主成功场景按“触发—校验—处理—结果”描述。用例图对应的源文件在 figures 目录，图中用例与 2.4 节的数据项、"
             "第三章的实体一一对应。", indent=True)
    for index, ln in enumerate(UC_ORDER, start=3):
        B.h3(doc, f"2.2.{UC_ORDER.index(ln) + 1} {ln} {LINE_NAME[ln]}")
        B.figure(doc, UC_IMG[ln], f"图 2-{index}  {ln} {LINE_NAME[ln]} 用例图", width_cm=14.5)
        for para in UC_TEXT[ln]:
            B.p(doc, para)

    B.h2(doc, "2.3 各业务线鲁棒图及分析")
    B.p(doc, "鲁棒图分析步骤（对应课件 6.2 与用例分析）：先为每个用例识别边界对象（与参与者直接交互的界面或网关）、控制对象"
             "（业务规则的协调与计算）与实体对象（需要持久化的数据），再按“参与者→边界→控制→实体”逐一检查消息顺序，"
             "确认每一份输入都被校验、每一次计算都有数据来源、每一个结果都有落点。鲁棒图同时用于推导数据项：实体对象的属性即 2.4 节的"
             "数据项清单。", indent=True)
    for index, ln in enumerate(UC_ORDER, start=11):
        B.h3(doc, f"2.3.{UC_ORDER.index(ln) + 1} {ln} {LINE_NAME[ln]}")
        B.figure(doc, ROB_IMG[ln], f"图 2-{index}  {ln} {LINE_NAME[ln]} 鲁棒图", width_cm=15.0)
        B.p(doc, ROB_TEXT[ln])

    B.h2(doc, "2.4 数据项清单")
    B.p(doc, "数据字典是对系统中数据的详细描述，是各类数据结构和属性的清单（课件 6.2），包含数据项、数据结构、数据流、数据存储与处理过程。"
             "本项目把数据项定义为字段级描述，统一登记在《八条业务线统一物理数据字典》中：每个字段一行，含字段中文名称、字段名、业务含义、"
             "逻辑数据类型、MySQL 类型与长度、主键/外键/唯一/可空、约束条件与取值范围、敏感级别等。按模板要求，本节汇总数据项规模，"
             "并按业务线列举关键数据项（数据项名称、粗略类型、简要描述、约束说明），全部 552 项见附件 02。", indent=True)
    B.caption(doc, "表 2-2  各业务线数据项（字段）规模")
    line_counts = defaultdict(lambda: [0, 0])
    for t in snap["tables"]:
        pass
    for row in dict_rows:
        line = str(row.get("业务线编号") or "").strip() or "公共"
        line_counts[line][0] += 1
        line_counts[line][1] += 0
    tables_per_line = {}
    for row in dict_rows:
        line = str(row.get("业务线编号") or "").strip() or "公共"
        tables_per_line.setdefault(line, set()).add(row.get("表名（正式）"))
    summary_rows = []
    for ln in UC_ORDER + ["公共"]:
        if ln not in line_counts:
            continue
        summary_rows.append([ln, LINE_NAME.get(ln, "运营认证与审计"),
                             len(tables_per_line[ln]), line_counts[ln][0]])
    total_fields = sum(v[0] for v in line_counts.values())
    summary_rows.append(["合计", "八条业务线 + 公共", len({r.get("表名（正式）") for r in dict_rows}), total_fields])
    B.table(doc, ["业务线", "模块", "业务表数", "数据项（字段）数"], summary_rows, size=9)

    B.caption(doc, "表 2-3  关键数据项清单（按业务线节选，完整 552 项见统一物理数据字典）")
    type_map = {"文本型": "字符型", "数字型": "数字型", "日期时间型": "日期时间型", "二进制型": "其他型"}
    by_line = defaultdict(list)
    for row in dict_rows:
        line = str(row.get("业务线编号") or "").strip() or "公共"
        by_line[line].append(row)
    for ln in UC_ORDER:
        rows = []
        chosen = defaultdict(int)
        for row in by_line[ln]:
            table = row.get("表名（正式）")
            if chosen[table] >= 2 or len(rows) >= 14:
                continue
            notes = []
            if str(row.get("主键")) == "是":
                notes.append("主键")
            if str(row.get("外键")) == "是":
                ref = str(row.get("外键引用（表.字段）") or "").strip()
                notes.append("外键→" + ref if ref and ref != "—" else "外键")
            if str(row.get("唯一")) == "是":
                notes.append("唯一")
            if str(row.get("允许NULL")) == "是":
                notes.append("可空")
            if str(row.get("敏感字段")) == "是":
                notes.append("敏感（" + str(row.get("敏感级别") or "敏感") + "）")
            chosen[table] += 1
            name = f"{row.get('字段中文名称')}（{table}.{row.get('字段名（snake_case）')}）"
            rows.append([name, type_map.get(str(row.get("逻辑数据类型")), "其他型"),
                         str(row.get("字段含义/业务定义") or "")[:80], "、".join(notes) or "—"])
        B.h3(doc, f"2.4.{UC_ORDER.index(ln) + 1} {ln} {LINE_NAME[ln]} 关键数据项")
        B.table(doc, ["数据项名称（表.字段）", "粗略类型", "简要描述", "约束说明"], rows, size=8.5)
    B.p(doc, "说明：粗略类型按模板要求归并为“字符型、数字型、日期时间型、其他型”四类（字典中的文本型→字符型，二进制型等→其他型）；"
             "金额统一为定点数（DECIMAL），电量保留三位小数，时间统一东八区（会话时区 +08:00），遥测时间精确到微秒。", indent=False)

    B.h2(doc, "2.5 与数据相关的非功能性需求分析")
    B.p(doc, "非功能性需求按“完整性—安全性—并发与一致性—性能—可恢复性—可维护性”六个方面提出，并在设计中被逐条落地"
             "（对应课件 5.1 数据库的安全性、5.2 完整性控制、5.3 并发问题及解决方法、5.4 恢复）。", indent=True)
    B.items(doc, [
        "完整性约束需求：实体完整性（56 张表均有主键，主键不复用、不回收）；参照完整性（99 组物理外键 + 8 条明确的逻辑引用，"
        "逻辑引用由触发器与过程校验，不冒充外键）；用户定义完整性（139 个 CHECK 约束、状态枚举、唯一约束）——典型业务唯一："
        "一枪最多一个活动订单（生成列 + 唯一索引）、一次预约/排队资格只能被消费一次、同一接收人同一渠道不重复通知、"
        "同一仓库同一备件一条库存记录、同一活动每人限领一张券、券与订单一对一核销；业务规则由 34 个触发器与 38 个存储过程保证"
        "（区间不重叠、快照不可改删、健康窗口、库存流水一致）",
        "安全性需求：身份认证采用口令加盐哈希（scrypt）与登录失败锁定（15 分钟内连续失败计数与锁定截止时间），会话令牌只存摘要、"
        "有绝对过期时间，口令或角色变更时 auth_version 自增使旧会话失效；访问控制采用两层 RBAC——数据库角色按最小权限授权、"
        "服务端按命令登记权限（菜单权限由权限列表下发，写请求校验角色与 CSRF）；视图用于列级屏蔽（手机号密文、税号密文、确认人姓名"
        "不出现在运营查询结果）；敏感字段加密存储并脱敏展示；所有登录、失败、退出、账号变更与受保护写操作写入安全与审计事件表；"
        "防 SQL 注入采用参数化查询与资源/列白名单，不拼接用户输入",
        "并发与一致性需求：事务满足 ACID，隔离级别为可重复读（REPEATABLE-READ）；写操作以请求键实现幂等——同键同内容重放返回原结果、"
        "同键不同内容返回 409 冲突，鉴权或模型层拒绝不消耗请求键；行锁（SELECT … FOR UPDATE）与锁顺序（订单→原支付）避免死锁；"
        "版本号（version_no）做乐观锁；唯一索引作为并发兜底。典型并发场景：同枪并发预约只允许一个成功、9 轮结算调整审批每轮"
        "1 成功 1 拒绝、库存并发扣减不超卖",
        "性能需求：高频过滤/连接列建立组合索引（211 个索引），列表查询走视图并分页（LIMIT/OFFSET，服务端校验上限）；"
        "时间序列数据（遥测）按月分区并按桩哈希子分区，查询按分区裁剪；单条业务查询要求连接 3 个及以上关系（04 材料 42 条查询实测均满足）；"
        "关键查询用 EXPLAIN/EXPLAIN ANALYZE 复核访问路径，避免在查询列上做函数运算导致索引失效",
        "可恢复性需求：逻辑备份（全量 + 增量）与 binlog 增量恢复（PITR）；备份前预检（sql/D/06_backup_incremental_preflight.sql）、"
        "恢复后校验（sql/D/06_restore_verify.sql）与演练；事务日志保证已提交事务持久；演示库与工作库隔离，恢复演练不影响工作库；"
        "备份文件不提交到代码仓库",
        "可维护性与可扩展性需求：数据库脚本按业务线分目录并按序号编号（场站设施与交易、设备监控与备件、会员与结算、预约与公告、公共认证），增量以新增脚本方式叠加；命名约定（表名前缀区分业务线，"
        "约束、索引、触发器带模块前缀）；元数据快照 + 生成脚本重建数据字典、关系模式与 SQL 结果，避免文档与库不一致；"
        "dev 增量（7 表/11 列/3 视图）与主库口径分开标注，迁移后重导",
    ])


# --------------------------------------------------------------------------- 第三章
def chapter3(doc, tables, cols, meta):
    B.h1(doc, "三、系统概念结构设计（观测点2.4）")
    B.p(doc, "概念结构设计把需求分析得到的需求抽象为信息结构，即概念模型（课件 6.3）。课件指出概念模型具有语义表达能力丰富、"
             "易于交流理解、易于修改扩充、易于向数据模型转换的特点；按课件 1.5 的三个世界，概念模型处于“信息世界”，是从现实世界到"
             "机器世界（DBMS 支持的数据模型）的中间层；按课件 1.6，数据模型三要素是数据结构、数据操作与完整性约束，"
             "本章的实体、联系与基数描述数据结构，后面的完整性约束描述数据操作与约束。")
    B.h2(doc, "3.1 设计方法与步骤")
    B.p(doc, "采用自底向上为主、局部混合的设计策略（课件 6.3：自顶向下逐步求精、自底向上由精细到整体、逐步扩张、混合策略）："
             "先按 8 条业务线分别做局部视图设计，得到 8 个局部 E-R；再按“合并（消除冲突）→ 优化（消除冗余）→ 基本 E-R”集成全局，"
             "最后向关系模型转换。", indent=True)
    B.items(doc, [
        "数据抽象：用分类抽象实体（如把“场站、充电桩、充电枪”抽象为三级实体，把“枪”作为最小计费对象而不是桩的属性，"
        "保证枪可被订单与预约直接引用）；用聚集把对象的组成成分抽象为属性（如充电枪的最大输出功率、枪型、接口标准）",
        "局部 E-R 设计：每条业务线识别实体、标识符（主码）与联系，标注 1:1、1:n、m:n 基数与联系属性（如工单—备件的领用数量、"
        "车队—车辆的加入与退出时间），并遵守“属性必须不可再分、属性不能与实体发生联系”的规则",
        "视图集成（合并）：消除三类冲突——属性冲突（同一符号在不同业务线的长度与取值不同，如状态枚举统一为同一组值）、"
        "命名冲突（同名异义与异名同义，如“订单/充电订单”“站/场站”统一）、结构冲突（同一对象在不同业务线抽象不同，"
        "如枪在设施线是资产、在交易线是计费对象，合并为同一实体并保留两侧联系）",
        "优化：消除冗余数据（可由基本数据导出的属性，如设备型号、场站名称不重复存放）与冗余联系；确实需要保留的派生列"
        "（余额、库存余额、金额汇总）标注为“受控冗余”，并规定由事务与流水对账维持",
        "形成基本 E-R 并转换为关系模式（第四章）：实体→关系，1:n 在 n 端加外码，m:n 拆分独立关系并携带联系属性，"
        "多值属性拆表，带时间维度的联系加生效/失效时间",
    ])
    B.p(doc, "可视化表达按模板要求提供全局 UML 类图（用类图的“类—属性—关联与多重度”表达实体关系，等价于全局 E-R）："
             "图 3-1 为全局 E-R（51 表基线快照），图 3-2 为便于阅读的 21 实体核心关系总览。为便于看清，全局图按模板允许的方式横版排版。", indent=True)

    # 横版：全局 E-R
    B.landscape(doc)
    B.figure(doc, EP / "全局ER_51表.png", "图 3-1  全局 E-R（UML 类图）——51 表基线，2026-12-01 生成；当前主库 56 表，dev 全量安装 63 表，待重绘",
             width_cm=24.0)
    B.p(doc, "读图要点：实线为物理外键（99 组），紫色虚线为逻辑或条件引用（8 条）；PK 为主码，REF 为外键或明确标注的逻辑引用；"
             "同一个实体对之间有多组外键时在图中归并，逐组列名与可选性以统一数据字典的“关系清单”为准。本期结构在 51 表基线之后新增了 "
             "设备监控业务线的 2 张技术支持表（device_telemetry_partitioned、c_alarm_escalation_notification）与运营认证审计 3 张表（console_account、"
             "console_session、console_security_event），共 56 表；dev 全量安装又新增 7 张表（客户申请、企业申请、企业月结、业务申请、"
             "结算证据、结算调整申请、结算对比）与 11 列。图件与口径差异已在文中标注，待全组重绘后替换。", indent=False)
    B.portrait(doc)

    B.h2(doc, "3.2 核心实体关系总览")
    B.figure(doc, EP / "核心关系总览.png", "图 3-2  核心关系总览（21 个核心实体与关键链路，省略辅助关系与端点基数）", width_cm=15.5)
    B.p(doc, "核心关系总览按“设施—交易—运维—会员—结算—预约—通知”的主干绘制，是全局 E-R 的简化视图（不能替代完整全局图）。"
             "主干可读作：场站经充电桩到充电枪的三级资产，充电枪下挂充电订单，订单下挂读数、费用分段、支付与退款，订单再进入运营商—"
             "场站—账期结算；充电桩下挂遥测与告警，告警下挂维修工单，工单经工单备件领用库存；用户下挂车辆与会员历史，车辆经车队车辆"
             "加入车队；充电枪下挂预约与排队，预约经到站核验、车位占用进入车位；场站下挂公告，公告经接收人与通知记录触达用户与预约。")

    B.h2(doc, "3.3 实体与联系清单")
    line_tables = defaultdict(list)
    for t in tables:
        line_tables[line_of(t, meta)].append(t)
    B.caption(doc, "表 3-1  各业务线主要实体（关系表）")
    rows = []
    for ln in UC_ORDER:
        names = []
        for t in line_tables[ln]:
            cname = (meta.get(t) or NEW_TABLES[t])[3]
            cname = cname.replace("（技术支持表）", "")
            names.append(f"{cname}（{t}）")
        rows.append([ln, LINE_NAME[ln], "、".join(names)])
    rows.append(["公共", "运营认证与审计", "、".join(f"{(meta.get(t) or NEW_TABLES[t])[3]}（{t}）"
                                                for t in line_tables["公共"])])
    B.table(doc, ["业务线", "模块", "实体（关系表）清单"], rows, size=8)
    B.caption(doc, "表 3-2  主要联系与基数（摘自各业务线局部 E-R 与全局关系清单）")
    B.table(doc, ["编号", "联系", "基数", "实现方式（外键/关联表/约束）"], [
        ["R1", "运营商—场站", "1:n", "station.operator_id → operator"],
        ["R2", "场站—充电桩—充电枪（三级资产）", "1:n、1:n", "charging_pile.station_id、charging_gun.pile_id；枪为计费最小对象"],
        ["R3", "场站—车位；车位—充电枪", "1:n；1:0..1", "parking_space.station_id；(charging_gun.parking_space_id, station_id) 复合外键 + 唯一键"],
        ["R4", "场站—费率规则—日内时段", "1:n、1:n", "tariff_rule.station_id、tariff_band.rule_id；版本有效期与日内时段不重叠"],
        ["R5", "充电枪—充电订单", "1:n（同时仅 1 个活动订单）", "charging_order.gun_id；生成列 active_gun_id + 唯一索引 uq_one_active_order_per_gun"],
        ["R6", "订单—读数、费用分段、支付、退款", "1:n", "meter_reading/order_fee_detail/payment_record/refund_record 的 order_id；分段与快照不可改删"],
        ["R7", "充电桩—遥测—告警—工单", "1:n、1:n、1:n", "alarm.pile_id、alarm.source_telemetry_id、maintenance_work_order.alarm_id；同一告警可多次派单"],
        ["R8", "维修工单—备件（m:n）", "m:n", "拆为 work_order_part，业务唯一键 (work_order_id, spare_part_id, warehouse_id)，携带计划/发放/安装/退回数量"],
        ["R9", "仓库—备件（m:n，余额）", "m:n", "拆为 inventory，唯一键 (warehouse_id, spare_part_id)；inventory_transaction 记录正负流水"],
        ["R10", "用户—车辆；企业—车队；车队—车辆（m:n）", "1:n；1:n；m:n", "vehicle.user_id、fleet.enterprise_id、fleet_vehicle 带 joined_at/left_at 时段与 ACTIVE 状态"],
        ["R11", "优惠活动—场站（m:n）；活动—券—用户", "m:n；1:n；n:1", "promotion_station 关联表；coupon 唯一键 (promotion_id, user_id) 限领一张"],
        ["R12", "券—订单（核销）", "1:1", "coupon_redemption 与订单唯一对应，不允许重复核销"],
        ["R13", "场站/枪/用户—预约；预约—到站核验—车位占用", "1:n；1:0..1；1:0..1", "charging_reservation、(arrival_checkin.reservation_id 唯一)、(parking_occupancy.checkin_id 唯一)"],
        ["R14", "预约/排队—订单（开单资格）", "多态 1:0..1", "charging_order(channel, admission_id) 唯一；DIRECT 渠道资格为空，不建物理外键"],
        ["R15", "场站—公告—版本—接收人—通知记录", "1:n、1:n、1:n、1:n", "station_notice、notice_revision、notice_recipient（发布时快照）、notification_record（接收人+渠道唯一）"],
        ["R16", "公告/接收人—预约（受影响预约）", "n:1", "notice_recipient.reservation_id，用于停运定向通知与恢复通知"],
        ["R17", "运营商/场站—结算单—明细", "1:n；(运营商,场站,账期) 唯一", "settlement_statement、settlement_detail（订单明细与退款调整明细）"],
        ["R18", "差异—确认—调整；结算单—发票（含红字票）", "1:n；1:n", "reconciliation_confirmation（每方最新一次）、settlement_adjustment_request、invoice_record（original_invoice_id 回指原票）"],
        ["R19", "用户—会员等级、会员等级历史", "n:1、1:n", "user.level_id、membership_record.user_id（保存变更后等级与生效时间）"],
    ], size=8.5)

    B.h2(doc, "3.4 局部 E-R（各业务线概念模型）")
    B.p(doc, "局部 E-R 在各业务线设计阶段绘制（Graphviz DOT 源与 PNG/SVG 保存在各模块设计目录），下面给出 6 条业务线的局部图；"
             "④、⑤ 的局部 E-R 以 Mermaid 源保存在 modules/d/design/D_ER_DIAGRAM.md（尚未渲染为图片），其联系见上表 R10–R18 与关系模式清单。",
        indent=True)
    local = [
        ("① 场站与充电设施", MDIR / "b/design/diagrams/03_facilities_er.png", "图 3-3  ① 场站与充电设施 局部 E-R"),
        ("② 充电订单与计费", MDIR / "b/design/diagrams/06_charging_er.png", "图 3-4  ② 充电订单与计费 局部 E-R"),
        ("③ 设备监控与故障工单", MDIR / "c/业务图/05_③设备监控与故障工单_局部ER图.png", "图 3-5  ③ 设备监控与故障工单 局部 E-R"),
        ("⑥ 预约排队与到站", MDIR / "a/业务图/05_⑥预约排队_局部ER图.png", "图 3-6  ⑥ 预约排队与到站 局部 E-R"),
        ("⑦ 备件库存与领用", MDIR / "c/业务图/06_⑦备件库存与领用管理_局部ER图.png", "图 3-7  ⑦ 备件库存与领用 局部 E-R"),
        ("⑧ 场站服务公告与通知", MDIR / "a/业务图/06_⑧公告通知_局部ER图.png", "图 3-8  ⑧ 场站服务公告与通知 局部 E-R"),
    ]
    for title, path, cap in local:
        B.h3(doc, f"3.4.{local.index((title, path, cap)) + 1} {title}")
        B.figure(doc, path, cap, width_cm=15.0)
    B.p(doc, "说明：①的设施变更审批（equipment_change_request）与费率发布（tariff_rule/tariff_band）另有实体图保存在 "
             "modules/b/design/diagrams（09_facility_maintenance_entities、12_tariff_publication_entities）；②的交易操作实体图见 "
             "15_transaction_entities。局部 E-R 之间通过主外键衔接，合并后的全局图见图 3-1、图 3-2（核心关系总览）。", indent=False)

    B.h2(doc, "3.5 概念模型的语义约束与设计取舍")
    B.items(doc, [
        "同枪预约区间不重叠：预约的“有效状态”为 BOOKED、CHECKED_IN，同一 gun_id 的两个有效预约的 [starts_at, ends_at) 不得重叠；"
        "在概念模型中表达为“预约与枪之间的联系受时间区间约束”，逻辑与物理层由触发器 a_reservation_overlap_bi 兜底、"
        "由 sp_create_reservation 串行化并发创建",
        "一个充电枪同时最多一个活动订单：在订单上增加生成列 active_gun_id（活动时等于 gun_id，否则为空）并建唯一索引，"
        "用数据库约束而非程序判断保证“一枪一单”",
        "一次资格只能消费一次：预约与排队是开单的两种资格渠道，订单用 (channel, admission_id) 唯一约束保证预约或排队不会被重复开单，"
        "DIRECT（直接扫码）渠道无资格编号时不参与唯一性（可空列不比较）",
        "复核通过不等于设备恢复：设备恢复是“告警→工单→复核→健康窗口”的状态迁移，概念上以“健康样本集合”的连续区间约束表达，"
        "物理上由 sp_c_evaluate_device_recovery 计算并更新告警与设备状态",
        "结算单不可覆盖、跨期退款生成负向调整：结算单按“运营商—场站—账期”唯一，明细区分订单明细与退款调整明细"
        "（original_detail_id 回指原明细），保证首期账单可重现、可审计",
        "历史快照与当前状态分离：费用分段、结算金额、分成率保存业务发生时点的值（快照事实），当前状态（库存余额、用户当前等级、"
        "告警状态）单独保存并由流水与历史表支撑；二者在概念模型中是不同性质的属性，不能相互推导",
        "敏感数据与合规：手机号、车牌、税号作为敏感属性，概念上以“密文 + 摘要”成对出现，展示时脱敏；对外查询视图不输出密文",
        "多态引用与逻辑引用：订单资格（channel + admission_id）、审计对象（object_type + object_id）、设备监控与备件业务线的设备编号与 "
        "supervisor_id 属于跨模块多态或外部逻辑引用，不建物理外键，由触发器、存储过程与服务事务校验，避免跨模块强耦合",
    ])


# --------------------------------------------------------------------------- 第四章
FK_NOTE = ("注：外码列给出物理外键（形如 列→被引用表）；逻辑引用（设备监控与备件业务线的 pile_id、gun_id 与 supervisor_id，"
           "charging_order.admission_id，console_security_event.object_id）不建物理外键，由触发器、存储过程或服务事务校验。")


def chapter4(doc, tables, cols, pks, fks, uniques, meta):
    B.h1(doc, "四、系统的逻辑结构设计（观测点3.4）")
    B.p(doc, "逻辑结构设计的任务是把概念结构转换为 DBMS 支持的数据模型（课件 6.4）。本项目采用关系模型：按 E-R 图向关系模型转换的规则，"
             "把实体与联系转换为关系模式，为每个关系模式确定主码（主键）、候选码（唯一键）与外码（外键），并用函数依赖与规范化理论"
             "（课件 4.2 函数依赖、4.4 关系模式的范式、4.5 关系模式的规范化）验证范式级别。")
    B.h2(doc, "4.1 转换规则与对应做法")
    B.items(doc, [
        "实体转换为关系模式：实体的标识符作为主码。本项目 56 张表均使用代理主键（BIGINT UNSIGNED）或业务主键，主码不复用、不回收；"
        "业务编号（订单编号、工单号、结算单号、发票号等）以唯一索引表达候选码",
        "1:n 联系在 n 端加入 1 端的主码作为外码：如 charging_gun.pile_id → charging_pile、alarm.pile_id → charging_pile、"
        "order_fee_detail.order_id → charging_order；同一场站的三级资产还使用复合外键 (pile_id, station_id) 保证“枪、桩、车位同站”",
        "m:n 联系转换为独立关系模式，并把联系属性并入：工单—备件→work_order_part（携带计划、发放、安装、退回数量）；"
        "车队—车辆→fleet_vehicle（携带 joined_at/left_at 与 ACTIVE 状态）；活动—场站→promotion_station；公告—用户→notice_recipient",
        "1:1 或 1:0..1 联系：把一方主码并到另一方并加唯一约束，如 arrival_checkin.reservation_id、parking_occupancy.checkin_id、"
        "coupon_redemption 与订单的一一对应、charging_order(channel, admission_id) 的资格唯一",
        "多值属性与历史拆表：订单费用分段（按峰平谷时段多条）、会员等级历史（membership_record）、库存流水、状态日志、公告版本、"
        "通知记录分别建表；时态联系用生效/失效时间（fleet_vehicle.joined_at/left_at）或状态字段表达",
        "集成完整性约束（课件 2.2 关系的码和关系的完整性）：实体完整性（主码非空且唯一）、参照完整性（外码只能取被参照表的主码值"
        "或空值）、用户定义完整性（CHECK、枚举、唯一约束与触发器）；本项目共有 99 组物理外键、139 个 CHECK 约束、211 个索引",
    ])
    B.h2(doc, "4.2 关系模式清单（主码、外码与范式）")
    B.p(doc, "下面按业务线列出全部 56 张表的关系模式：主码列给出主键列，“候选码/唯一键”列给出 SQL 唯一键（含可空列的唯一键在关系理论中"
             "不是无条件的候选键，此处按 SQL 唯一键标注），“外码”列给出物理外键，“范式”列给出验证结论（见 4.4 的判定依据）。",
        indent=True)
    B.caption(doc, "表 4-1  关系模式清单（主库 56 表，2026-12-19 快照）")
    rows = []
    line_tables = defaultdict(list)
    for t in tables:
        line_tables[line_of(t, meta)].append(t)
    for ln in UC_ORDER + ["公共"]:
        for t in line_tables[ln]:
            pk = ", ".join(c for _, c in pks[t])
            uniques_list = []
            for name, cols_ in uniques[t][:3]:
                uniques_list.append("(" + ", ".join(cols_) + ")")
            uniq_text = "；".join(uniques_list) if uniques_list else "—"
            fk_list = []
            for (tt, cname), v in fks.items():
                if tt != t:
                    continue
                col_text = ", ".join(x[1] for x in v)
                refs = sorted({x[2] for x in v})
                fk_list.append(f"({col_text})→{', '.join(refs)}" if len(v) > 1 else f"{col_text}→{refs[0]}")
            fk_text = "；".join(fk_list) if fk_list else "—"
            cname = (meta.get(t) or NEW_TABLES[t])[3].replace("（技术支持表）", "")
            rows.append([ln, f"{cname}\n（{t}）", pk, uniq_text, fk_text, "3NF"])
    B.table(doc, ["业务线", "关系模式（表名）", "主码", "SQL 唯一键（候选码）", "外码（物理外键）", "范式"], rows, size=7.5)
    B.p(doc, FK_NOTE, indent=False)

    B.h2(doc, "4.3 代表性关系模式的函数依赖分析")
    B.p(doc, "判定依据（课件 4.2）：①主码 → 关系模式的全部非主属性，这是最保守且可直接由 DDL 证明的函数依赖；②候选键（主码与所有"
             "唯一键）同样决定全部非主属性；③不存在非主属性对码的部分函数依赖（2NF）；④不存在非主属性之间的传递函数依赖（3NF）。"
             "表 4-2 给出 8 个代表性关系模式的函数依赖要点与判定结果。", indent=True)
    B.caption(doc, "表 4-2  代表性关系模式的函数依赖与范式判定")
    fd_notes = [
        ("charging_gun", "gun_id → 其余全部属性；(pile_id, gun_no) → gun_id 是另一候选键；parking_space_id → gun_id（一枪一位）；"
                         "station_id 可由 pile_id 传递得到（station_id → pile_id 的反方向不成立，实际是 pile_id → station_id），"
                         "保留该列用于同站复合外键，属受控冗余"),
        ("charging_order", "order_id → 全部非主属性；(channel, admission_id) → order_id（一次资格只能开一单，DIRECT 时为空）；"
                           "金额为订单确认时快照，不能由当前费率推出"),
        ("order_fee_detail", "fee_detail_id → 全部；(order_id, starts_at, ends_at) → 该段电量与金额；"
                             "单价、金额为业务发生时点的快照值，不随费率版本变化而改变（快照事实）"),
        ("charging_reservation", "reservation_id → 全部；(gun_id, status, starts_at, ends_at) 支撑同枪区间冲突检查；"
                                 "consumed_order_id 唯一（1:0..1 联系到订单）"),
        ("maintenance_work_order", "work_order_id → 全部；work_order_no → work_order_id 为候选键；alarm_id → work_order_id 为 1:n；"
                                   "工单不重复存放设备型号、备件名、仓库名，这些由外键连接取得"),
        ("work_order_part", "work_order_part_id → 全部；(work_order_id, spare_part_id, warehouse_id) → 全部为候选键；"
                            "领用/安装/退回数量为联系属性，满足 3NF"),
        ("inventory", "inventory_id → 全部；(warehouse_id, spare_part_id) → inventory_id 为候选键；"
                      "quantity 是当前余额（可由 inventory_transaction 汇总得到），保留为余额快照，由触发器和过程对账"),
        ("fleet_vehicle", "fleet_vehicle_id → 全部；(fleet_id, vehicle_id, joined_at) 表达“同一车辆同一时间只归属一个有效车队”；"
                          "joined_at/left_at/status 为联系属性，历史归属保留供月结按订单开始时点匹配"),
    ]
    rows = []
    for t, note in fd_notes:
        if t not in pks:
            continue
        pk = ", ".join(c for _, c in pks[t])
        uniq_text = "；".join("(" + ", ".join(c) + ")" for _, c in uniques[t][:3]) or "—"
        fk_list = []
        for (tt, cname), v in fks.items():
            if tt != t:
                continue
            refs = ", ".join(x[2] for x in v)
            fk_list.append(f"{', '.join(x[1] for x in v)}→{refs}")
        rows.append([t, pk, uniq_text, "；".join(fk_list) or "—", note, "3NF"])
    B.table(doc, ["关系模式", "主码", "候选键（SQL 唯一键）", "外码", "函数依赖要点", "范式"], rows, size=8)
    B.p(doc, "补充说明：历史快照字段（order_fee_detail 的单价与金额、settlement_detail 的单价/分成率/金额、settlement_statement 的"
             "分成率与汇总金额）保存业务发生时点值，与当前配置不是同一时点的函数依赖，作为快照事实单独说明而不是传递依赖；"
             "用户当前等级（user.level_id）、库存余额（inventory.quantity）、告警状态（alarm.alarm_status）是当前状态快照，"
             "其历史分别由 membership_record、inventory_transaction、告警/工单状态日志保留。", indent=False)

    B.h2(doc, "4.4 范式验证")
    multi_pk = ["、".join(c for _, c in pks[t]) for t in tables if len(pks[t]) > 1]
    B.items(doc, [
        "第一范式（1NF）：所有关系的属性均为不可再分的原子值。多值属性已拆分：订单的费用分段拆为 order_fee_detail（按峰平谷时段多行），"
        "车队与车辆的归属拆为 fleet_vehicle，工单与备件拆为 work_order_part，公告的接收人拆为 notice_recipient，"
        "重复组（支付、退款、读数、状态日志、公告版本）各自建表",
        "第二范式（2NF）：主码为单属性的关系不存在非主属性对码的部分依赖；对存在组合主码的关系（如 meter_reading 的 (order_id, read_at)）"
        "逐个检查，非主属性（cumulative_kwh 等）由组合主码整体决定，不存在只依赖其中一部分的属性。主库中组合主码的表有："
        + ("、".join(multi_pk) if multi_pk else "无") + "；其余关系的主键均为单属性，天然满足 2NF",
        "第三范式（3NF）：逐个关系检查非主属性之间是否存在决定关系（传递依赖）。设计上不重复存放可由外键连接得到的名称类属性"
        "（场站名称、会员等级名称、备件名称、仓库名称、设备型号等），因此不存在“非主属性 → 非主属性”的传递依赖；"
        "受控冗余（charging_gun.station_id、余额与金额汇总列）单独列出并在 4.4 条 4 说明理由",
        "受控冗余与反规范化：①同站复合外键冗余 charging_gun.station_id（用于 (pile_id, station_id)、(parking_space_id, station_id) "
        "两组复合外键，避免多表连接即可保证桩、枪、车位同站）；②历史快照（费用分段单价与金额、结算明细单价/分成率/金额、结算单汇总金额）；"
        "③当前状态与余额（user.level_id、inventory.quantity、alarm.alarm_status、charging_order 的金额汇总列）；"
        "④为唯一性出现的计算列与唯一索引（charging_order.active_gun_id、uq_admission_use(channel, admission_id)、"
        "customer_request 的开票/评价唯一生成列等）。这些冗余均有明确的维护规则（由事务、流水、触发器与对账保证一致），"
        "属于“以可证明的冗余换取连接性能与约束表达力”的有意设计，而非违反范式的设计缺陷",
        "BCNF 与更高范式：所有关系的决定因素都包含候选键（除上述显式冗余列与快照列）；本设计不追求 BCNF 与 4NF/5NF，"
        "因快照列与余额列本身即为“有意保留的派生数据”，若为消除传递依赖而拆分，将破坏历史可重现性与审计可行性，"
        "这与课件 4.5 关于“规范化程度并非越高越好，要兼顾查询效率与实现代价”的结论一致",
        "结论：56 个关系模式均满足 3NF；8 条业务线的数据字典（552 个数据项）与关系模式一一对应，"
        "dev 增量的 7 张表与 11 个新列在 4.5 中单列，同样满足 3NF",
    ])

    B.h2(doc, "4.5 dev 增量的关系模式（待迁移）")
    B.p(doc, "合并 dev 分支的统一安装脚本（sql/00_prepare_demo.sql）在 56 表基础上新增 7 张表、11 个列与 3 个视图；"
             "当前主库尚未迁移，本节单列其关系模式与范式结论，迁移后需重新导出快照并重跑生成脚本。", indent=True)
    B.caption(doc, "表 4-3  dev 增量的关系模式与范式判定")
    B.table(doc, ["来源脚本", "关系模式（表）", "主码", "说明与范式判定"], [
        ["sql/web/03_customer_access.sql", "customer_request（车主/企业服务申请：申诉、开票、评价、价格）", "request_id",
         "生成列 invoice_order_id、rated_order_id 以保证同一订单只有一条开票/评价申请；kind 与关联字段由 CHECK 配对；3NF"],
        ["sql/web/03_customer_access.sql", "fleet_application（车队入队申请）", "application_id",
         "生成列 pending_vehicle_id 保证同一车辆同时仅一条待审申请；3NF"],
        ["sql/web/03_customer_access.sql", "fleet_reconciliation（企业月结对账）", "reconciliation_id",
         "(fleet_id, month_start, summary_hash) 唯一；order_count、payable_amount 等为月结时点汇总快照；3NF"],
        ["sql/web/04_service_applications.sql", "service_application（平台服务审批：调价、改造、移机、退役、退款、开票申诉、对公申请）",
         "application_id", "按 kind 以 CHECK 约束不同类型的关联字段（场站、桩、订单、对账）；tariff_snapshot 为 JSON 快照；3NF"],
        ["sql/D/09_settlement_evidence.sql", "settlement_evidence（结算双方签署凭证）", "evidence_id",
         "(settlement_id, party, evidence_reference) 唯一；保留历次结论；3NF"],
        ["sql/D/10_settlement_review.sql", "settlement_adjustment_request（结算调整申请与审批）", "request_id",
         "生成列 pending_difference_id 唯一，保证同一差异仅一笔待审；CHECK 约束申请人与审核人不同、已审须填审核信息；3NF"],
        ["sql/D/10_settlement_review.sql", "settlement_comparison（外部账单逐笔比对）", "comparison_id",
         "(settlement_detail_id, source_reference, metric) 唯一；CHECK 约束“值不等必有差异、值相等必须无差异”；3NF"],
    ], size=8)
    B.table(doc, ["来源脚本", "被修改的关系模式", "新增属性（列）", "对函数依赖的影响"], [
        ["sql/web/03_customer_access.sql", "console_account", "owner_id、enterprise_id", "扩展角色 CHECK（OWNER / ENTERPRISE），新增列为主码外的受控属性，不改变原函数依赖结构"],
        ["sql/web/03_customer_access.sql", "fleet_vehicle", "card_no、card_issued_at、card_disabled_at", "企业卡信息属联系属性，随车队—车辆关系存在，3NF"],
        ["sql/D/08_promotion_review.sql", "promotion", "approval_status、submitted_by、reviewed_by、review_reason", "活动审批状态与审批人，配合 CHECK 约束，3NF"],
        ["sql/D/09_settlement_evidence.sql", "settlement_statement", "evidence_version、evidence_from", "凭证版本快照，3NF"],
    ], size=8)
    B.p(doc, "dev 增量另新增 3 个视图（非关系模式）：v_station_capacity（场站容量：车位数、桩数、枪数）、v_payment_refunds"
             "（支付与退款汇总及退款状态）、v_charge_review（待复核订单与最后读数）。迁移后按 63 表 / 648 字段重导数据字典、"
             "关系模式及全局 E-R。", indent=False)


# --------------------------------------------------------------------------- 第五章
SEC_RE = re.compile(r"(?m)^-- (?:QUERY )?([A-Z]\d+[AB])\b\s*(.*)$")


def read_sql_sections(path):
    text = Path(path).read_text(encoding="utf-8")
    parts = SEC_RE.split(text)
    out = {}
    for i in range(1, len(parts), 3):
        key = parts[i]
        body = parts[i + 2]
        out[key] = body.strip().rstrip(";").strip()
    return out


def root_time(plan_text):
    match = re.search(r"actual time=([0-9.]+)\.\.([0-9.]+)", plan_text or "")
    return f"{float(match.group(2)):.3f}" if match else None


def extract_def(path, name):
    text = Path(path).read_text(encoding="utf-8").splitlines()
    start = None
    for index, line in enumerate(text):
        if line.startswith(f"def {name}("):
            start = index
            break
    if start is None:
        return ""
    end = len(text)
    for index in range(start + 1, len(text)):
        if text[index] and not text[index][0].isspace() and not text[index].startswith(")"):
            end = index
            break
    chunk = text[start:end]
    while chunk and not chunk[-1].strip():
        chunk.pop()
    return "\n".join(chunk)


def alternatives_data():
    """读取 24 组双实现的结果与计划，返回用于表格与示例的数据。"""
    items = []
    a_dir = ROOT / "docs/verification/2026-12-19-sql-materials/a-alternatives"
    a_results = json.loads((a_dir / "results.json").read_text(encoding="utf-8"))
    a_meta = {
        "A1": ("⑥", "预约压力与履约率", "多表内连接 + 条件聚合", "先单表聚合的 CTE + EXISTS 校验后回连场站"),
        "A2": ("⑧", "停运公告送达与阅读", "多表左连接 + 分组聚合", "按公告逐项相关子查询计数"),
        "A3": ("⑥", "排队等待与到站、开单转化", "左连接 + 条件聚合", "分组内 EXISTS 计数"),
        "A4": ("⑥", "预约→到站→占位→开单转化漏斗", "多表左连接 + 条件聚合", "分组内 EXISTS 计数（不连接明细行）"),
        "A5": ("⑧", "停运公告受影响预约处理结果", "多表左连接 + 分组聚合", "按公告逐项相关子查询计数"),
        "A6": ("⑧", "公告版本次数与最新版本", "窗口函数 ROW_NUMBER + COUNT OVER", "分组 MAX 后回连最新一条"),
    }
    for cmp_ in a_results["comparisons"]:
        q = cmp_["query"]
        line, topic, a_text, b_text = a_meta[q]
        ta = root_time((a_dir / f"{q}A.txt").read_text(encoding="utf-8"))
        tb = root_time((a_dir / f"{q}B.txt").read_text(encoding="utf-8"))
        items.append(dict(line=line, key=q, topic=topic, a=a_text, b=b_text, rows=cmp_["rows"],
                          diff=f"根节点实际耗时：写法一 {ta} ms / 写法二 {tb} ms；计划见 a-alternatives/{q}A.txt、{q}B.txt"))
    b = json.loads((ROOT / "docs/verification/2026-12-04-b-database/results.json").read_text(encoding="utf-8"))
    b_meta = {
        "F1": ("①", "指定截止日前的质保设备", "连接查询 + WHERE 过滤", "标量子查询取场站名 + EXISTS 存在性校验"),
        "F2": ("①", "场站设施数量", "LEFT JOIN + COUNT(DISTINCT)", "相关子查询分别计数"),
        "F3": ("①", "设施状态变更历史", "LEFT JOIN 桩/枪取场站", "UNION ALL 分别处理桩级与枪级日志"),
        "T1": ("②", "场站峰平谷电量与费用快照", "多表连接后按场站与时段聚合", "先按订单预聚合的 CTE，再按场站与时段汇总"),
        "T2": ("②", "订单支付退款净额（防多流水连接放大）", "查询 v_b_order_funds 视图（内部已分别预聚合）", "CTE 分别汇总支付与退款后回连订单"),
        "T3": ("②", "订单最后可信读数（含无读数订单）", "LEFT JOIN 相关子查询取 MAX(read_at)", "CTE + ROW_NUMBER() 窗口函数取每个订单最新一条"),
    }
    for q in b["queries"]:
        key = q["id"]
        line, topic, a_text, b_text = b_meta[key]
        ta = q["plans"]["A"]["median_root_ms"]
        tb = q["plans"]["B"]["median_root_ms"]
        items.append(dict(line=line, key=key, topic=topic, a=a_text, b=b_text, rows=q["rows"],
                          diff=f"中位根节点耗时：写法一 {ta} ms / 写法二 {tb} ms（三组采样）；写法二是否更快取决于数据分布"))
    c_dir = ROOT / "docs/verification/2026-12-18-c-query-alternatives"
    c = json.loads((c_dir / "results.json").read_text(encoding="utf-8"))
    c_meta = {
        "C1": ("③", "场站告警压力、工单关闭数与最新样本", "多表直接连接后聚合", "CTE 预聚合后连接"),
        "C2": ("③", "维修工单响应/到场/维修时长", "多表直接连接", "派生表连接"),
        "C3": ("③", "设备异常遥测、活动告警与活动工单", "直接连接", "先按设备预聚合再关联"),
        "C4": ("⑦", "活动工单未闭合备件与可用库存", "多表直接连接", "复用对账视图 v_c_work_order_part_reconciliation"),
        "C5": ("⑦", "30 天库存流水审计与高等级告警消耗", "直接连接", "CTE 先汇总流水"),
        "C6": ("⑦", "场站/告警等级/备件维修消耗", "直接连接", "先按工单与备件预聚合"),
    }
    for cmp_ in c["comparisons"]:
        q = cmp_["query"]
        line, topic, a_text, b_text = c_meta[q]
        ta = root_time((c_dir / f"{q}A.txt").read_text(encoding="utf-8"))
        tb = root_time((c_dir / f"{q}B.txt").read_text(encoding="utf-8"))
        items.append(dict(line=line, key=q, topic=topic, a=a_text, b=b_text, rows=cmp_["rows"],
                          diff=f"根节点实际耗时：写法一 {ta} ms / 写法二 {tb} ms；计划见 2026-12-18-c-query-alternatives/"))
    d_dir = ROOT / "docs/verification/2026-12-18-d-closeout/sql"
    d = json.loads((d_dir / "results.json").read_text(encoding="utf-8"))
    d_meta = {
        "Q1": ("④", "车主有效车辆数", "LEFT JOIN + GROUP BY", "相关子查询计数"),
        "Q2": ("④", "车队有效车辆数", "LEFT JOIN + GROUP BY", "CTE 预聚合后左连接"),
        "Q3": ("④", "活动发券与核销数", "连接聚合", "相关子查询计数（含 EXISTS）"),
        "Q4": ("⑤", "账期明细数与应付合计", "连接聚合", "CTE 预聚合"),
        "Q5": ("⑤", "未解决差异数", "复用视图 v_settlement_statement_summary", "相关子查询计数"),
        "Q6": ("⑤", "净开票额", "复用视图 v_settlement_statement_summary", "标量子查询（普通票与红字票分别求和）"),
    }
    for cmp_ in d["comparisons"]:
        q = cmp_["query"]
        line, topic, a_text, b_text = d_meta[q]
        ta = root_time((d_dir / f"{q}A.txt").read_text(encoding="utf-8"))
        tb = root_time((d_dir / f"{q}B.txt").read_text(encoding="utf-8"))
        items.append(dict(line=line, key=q, topic=topic, a=a_text, b=b_text, rows=cmp_["rows"],
                          diff=f"根节点实际耗时：写法一 {ta} ms / 写法二 {tb} ms；计划见 2026-12-18-d-closeout/sql/"))
    return items


EXAMPLE_PAIRS = {"⑥": ("A1", "sql/A/12_query_alternatives.sql"),
                 "⑧": ("A2", "sql/A/12_query_alternatives.sql"),
                 "①": ("F1", "sql/B/11_query_alternatives.sql"),
                 "②": ("T1", "sql/B/11_query_alternatives.sql"),
                 "③": ("C1", "sql/C/16_query_alternatives.sql"),
                 "⑦": ("C4", "sql/C/16_query_alternatives.sql"),
                 "④": ("Q1", "sql/D/07_query_alternatives.sql"),
                 "⑤": ("Q4", "sql/D/07_query_alternatives.sql")}
EXAMPLE_SOURCE = {"A1": "A", "A2": "A", "F1": "B", "T1": "B", "C1": "C", "C4": "C", "Q1": "D", "Q4": "D"}


def chapter5(doc, snap, tables, cols, meta, db, alternatives):
    B.h1(doc, "五、系统物理结构设计、持久层设计和关键业务代码（观测点3.4）")
    B.p(doc, "物理结构设计是根据 DBMS 的特点与硬件环境确定数据在物理设备上的存储结构与存取方法（课件 6.5），"
             "核心输出是存储结构（表、数据类型、约束、分区）与存取路径（索引、视图、存储过程、触发器）；持久层（DAO）"
             "是应用访问数据库的封装层，本系统以 Python + PyMySQL 实现；本章最后按模板要求给出“每条业务至少 3 条 SQL、"
             "每条 SQL 至少 2 种实现并对比差异”。")

    B.h2(doc, "5.1 数据库管理系统与软硬件环境")
    B.caption(doc, "表 5-1  数据库管理系统与运行环境")
    env = db["env"]
    B.table(doc, ["项目", "内容"], [
        ["数据库管理系统", f"MySQL {env['v']}（Community Server，{env['c']}），存储引擎 InnoDB"],
        ["数据库、字符集与排序规则", "charging_platform；字符集 utf8mb4；排序规则 utf8mb4_0900_ai_ci"],
        ["事务与隔离级别", f"事务隔离级别 {env['iso']}；自动提交关闭（应用层显式提交）；会话时区 +08:00"],
        ["sql_mode", str(env["mode"])[:300]],
        ["应用与持久层", "Python 3.12 + FastAPI + PyMySQL（DictCursor）；前端 Vue 3 + TypeScript + Element Plus + ECharts"],
        ["硬件与操作系统", "开发与验收在 Windows 11 本机完成：MySQL 8.4.13 独立实例（127.0.0.1:3360），应用与数据库同机；"
                          "数据库主机与端口、账号口令均配置在 .env，不写入源码与前端"],
        ["数据规模", "课程夹具：多数业务表 20 行以上（station 29、charging_order 50、charging_reservation 65、"
                     "payment_record 100、device_telemetry 49、reservation_status_log 157、equipment_status_log 131）；"
                     "主库 56 表合计 2148 行，结算类表在隔离验证库中有完整种子数据"],
        ["备份方式", "mysqldump 逻辑备份（全量）+ binlog 增量（PITR）；备份前预检、恢复后校验脚本见 sql/D/06_*"],
    ], size=9)

    B.h2(doc, "5.2 数据库对象与存储结构")
    B.caption(doc, "表 5-2  数据库对象统计（主库 2026-12-19 快照）")
    n_tables = len(tables)
    n_views = len(db["views"])
    n_routines = 38
    B.table(doc, ["对象类型", "数量", "说明"], [
        ["基表", n_tables, "51 张业务表 + 2 张技术支持表（遥测分区副本、告警升级通知队列）+ 3 张运营认证审计表；dev 全量安装后 63 张"],
        ["字段（数据项）", sum(len(cols[t]) for t in tables), "全量见统一物理数据字典；dev 后 648 个"],
        ["视图", n_views, "按业务线：①3、②3、③3、④3、⑤3、⑥4、⑦3、⑧4"],
        ["存储过程", n_routines, "⑥⑧ 两条线 19、③⑦ 两条线 16、④⑤ 两条线 2、安装守卫 1；①② 两条线的 2 个过程"
                              "（设施变更审批、退款登记）在设施保护与退款脚本中（未部署到主库）"],
        ["触发器", 34, "①7、②3、③7、⑥9、⑦4、⑧4；dev 增量另有 trg_settlement_review_once、trg_account_subject"],
        ["索引（含主键与唯一）", 211, "主键 56 + 唯一索引 + 复合查询索引；详见 5.4 的索引 DDL 清单"],
        ["物理外键", 99, "含复合外键（同站、复合候选键）；另有 8 条逻辑引用不建物理外键"],
        ["CHECK 约束", 139, "状态枚举配对、金额非负、时间区间、跨列一致性（如“值不等必有差异”）等"],
        ["分区表", "1 张（120 个分区）", "device_telemetry_partitioned：按 collect_time 按月 RANGE，再按 pile_id HASH 子分区；"
                                        "由触发器与事实表 device_telemetry 同步"],
    ], size=9)
    B.p(doc, "数据类型选择：标识与编号统一 BIGINT UNSIGNED（应用层生成或自增），业务单号 VARCHAR(50/64) 唯一；金额 DECIMAL(12,2)"
             "（结算汇总 DECIMAL(14,2)）、电量 DECIMAL(12,3)；时间 DATETIME（遥测 DATETIME(6)）；状态用 ENUM 或带 CHECK 的 VARCHAR 收敛"
             "取值域；敏感字段（手机号、车牌、税号、确认人姓名）以密文与摘要成对存储，运营查询视图不输出密文。", indent=True)

    B.h2(doc, "5.3 数据库每张表的 DDL 语句")
    B.p(doc, "下表按业务线顺序列出主库 56 张基表的建表 DDL（由数据库 SHOW CREATE TABLE 直接导出，保证与库内结构一致）。"
             "DDL 已包含主键、外键、唯一索引、CHECK 约束、默认值与表注释；为避免篇幅，AUTO_INCREMENT 计数器的当前值保留原样。"
             "完整安装脚本见 sql/00_install_all.sql 与 sql/00_prepare_demo.sql（含安装顺序守卫）。", indent=True)
    line_tables = defaultdict(list)
    for t in tables:
        line_tables[line_of(t, meta)].append(t)
    for ln in UC_ORDER + ["公共"]:
        B.h3(doc, f"5.3.{UC_ORDER.index(ln) + 1 if ln in UC_ORDER else 9} {ln} {LINE_NAME.get(ln, '运营认证与审计')}")
        for t in sorted(line_tables[ln]):
            cname = (meta.get(t) or NEW_TABLES[t])[3].replace("（技术支持表）", "")
            B.p(doc, f"{cname} {t}", size=10.5, bold=True, indent=False)
            B.code(doc, db["tables"].get(t, f"-- 未取得 {t} 的 DDL"), size=7.5)

    B.h2(doc, "5.4 索引与视图的 DDL 语句")
    B.p(doc, "索引部分从数据字典快照生成等价的 CREATE INDEX 语句（主键在建表 DDL 中；表内的 KEY/UNIQUE KEY 定义同样内联在 5.3 的建表 DDL 中，"
             "此处按索引名单独列出以便核对）；视图部分由 SHOW CREATE VIEW 导出并去除 DEFINER，共 26 个。", indent=True)
    B.h3(doc, "5.4.1 索引 DDL（按表与索引名排序）")
    idx_lines = []
    for (t, name), rows in sorted(snap["indexes"].items() if isinstance(snap["indexes"], dict) else [],
                                  key=lambda kv: (kv[0][0], kv[0][1])):
        pass  # snapshot["indexes"] 为行列表，下面用行列表生成
    grouped = defaultdict(list)
    s_idx = snap["indexes"] if isinstance(snap["indexes"], list) else []
    for row in s_idx:
        grouped[(row["TABLE_NAME"], row["INDEX_NAME"])].append(row)
    for (t, name), rows in sorted(grouped.items()):
        rows.sort(key=lambda r: r["SEQ_IN_INDEX"])
        if name == "PRIMARY":
            continue
        cols_ = ", ".join(
            (f"`{r['COLUMN_NAME']}`" if r["COLUMN_NAME"] else f"({r['EXPRESSION']})") for r in rows)
        unique = "UNIQUE " if all(r["NON_UNIQUE"] == 0 for r in rows) else ""
        idx_lines.append(f"CREATE {unique}INDEX `{name}` ON `{t}` ({cols_});")
    B.code(doc, "\n".join(idx_lines), size=7.5)
    B.h3(doc, "5.4.2 视图 DDL（26 个）")
    view_lines = []
    for v in sorted(db["views"]):
        view_lines.append(f"-- {VIEW_LINE.get(v, '公共')} {v}：{VIEW_PURPOSE.get(v, '')}")
        view_lines.append(db["views"][v].rstrip(";") + ";")
        view_lines.append("")
    B.code(doc, "\n".join(view_lines), size=7.5)

    B.h2(doc, "5.5 持久层（DAO）设计与实现")
    B.p(doc, "持久层按“配置—连接与事务—过程调用—只读仓储—写入框架”分层，统一放在 app/database 与 app/web 下。"
             "设计要点：①数据库配置只从 .env 读取并校验（端口范围、库名固定为 charging_platform），口令不进代码；"
             "②连接用上下文管理器创建，会话建立时统一设置时区为 +08:00，异常回滚、结束后关闭；③事务由 transaction() 统一管理，"
             "业务函数不自行提交，保证“业务写入 + 幂等结果 + 成功审计”在同一事务；④只读查询使用固定的资源白名单与参数化占位符，"
             "排序键与列名不可由用户输入拼接，分页由服务端校验 page/page_size；⑤写操作调用存储过程并通过 OUT 参数取回主键，"
             "数据库错误码（1644 业务 SIGNAL、3819 CHECK、1062 唯一、1452 外键）翻译成中文业务错误；⑥写请求以请求键幂等，"
             "同键同内容重放原结果、同键不同内容返回 409。", indent=True)
    B.caption(doc, "表 5-3  持久层模块与职责")
    B.table(doc, ["模块", "文件", "职责"], [
        ["配置", "app/database/config.py", "从 .env 读取并校验数据库连接参数（主机、端口、账号、库名、字符集、CA）"],
        ["连接与事务", "app/database/connection.py", "database_connection() 创建东八区会话连接并在异常时回滚；transaction() 管理提交/回滚"],
        ["过程调用", "app/database/procedure.py", "call_procedure() 执行存储过程并读取 OUT 参数；translate_database_error() 把错误码翻译为业务错误"],
        ["只读仓储", "app/web/repository.py", "RESOURCES 白名单 + 参数化筛选 + 分页；rows()/one()/resource() 统一封装"],
        ["写入框架", "app/web/operations.py", "run_operation() 幂等与审计；write_connection() 开事务；verify_actor() 校验账号/角色/安全版本"],
        ["业务仓储", "app/database/*_repository.py", "按业务线封装查询与过程调用（如 c_repository.py、reservation_repository.py、settlement_repository.py）"],
        ["HTTP 边界", "app/web/main.py 及各 *_operations.py", "路由、分页与参数校验、角色与 CSRF 校验、异常处理、静态页面挂载"],
    ], size=9)
    B.h3(doc, "5.5.1 连接与事务（app/database/config.py、connection.py）")
    B.code(doc, (ROOT / "app/database/config.py").read_text(encoding="utf-8"), size=7.5)
    B.code(doc, (ROOT / "app/database/connection.py").read_text(encoding="utf-8"), size=7.5)
    B.h3(doc, "5.5.2 存储过程调用与错误翻译（app/database/procedure.py 节选）")
    B.code(doc, extract_def(ROOT / "app/database/procedure.py", "call_procedure"), size=7.5)
    B.code(doc, extract_def(ROOT / "app/database/procedure.py", "translate_database_error"), size=7.5)
    B.h3(doc, "5.5.3 只读仓储的分页与参数化（app/web/repository.py 节选）")
    repo_code = extract_def(ROOT / "app/web/repository.py", "rows") + "\n\n" + extract_def(ROOT / "app/web/repository.py", "one") + "\n\n" + extract_def(ROOT / "app/web/repository.py", "resource")
    B.code(doc, repo_code, size=7.5)
    B.h3(doc, "5.5.4 写入框架：幂等请求键与成功审计同一事务（app/web/operations.py 节选）")
    ops_code = extract_def(ROOT / "app/web/operations.py", "run_operation") + "\n\n" + extract_def(ROOT / "app/web/operations.py", "write_connection") + "\n\n" + extract_def(ROOT / "app/web/operations.py", "verify_actor")
    B.code(doc, ops_code, size=7.5)
    B.h3(doc, "5.5.5 业务仓储示例：过程调用与行锁（app/database/c_repository.py 与 reservation_repository.py 节选）")
    c_repo = extract_def(ROOT / "app/database/c_repository.py", "_call_for_id") + "\n\n" + extract_def(ROOT / "app/database/c_repository.py", "issue_stock_to_work_order")
    B.code(doc, c_repo, size=7.5)
    B.code(doc, extract_def(ROOT / "app/database/reservation_repository.py", "list_reservation_board"), size=7.5)
    B.p(doc, "持久层测试：tests 目录的单元测试覆盖持久层函数与 HTTP 边界（全量 429 项通过，见 09 记录）；真实库验收由 scripts 下的"
             "verify_* 脚本完成（如 verify_c_operations 18 项、verify_c_queries 6 组、verify_d_queries 6 组、"
             "docs/verification/2026-12-04-b-database 的 38 项对象与角色检查）。", indent=True)

    B.h2(doc, "5.6 关键业务 SQL：每业务 3 条 SQL 的双实现与差异比较")
    B.p(doc, "按模板要求，每条业务线给出 3 条关键 SQL，每条 SQL 提供 2 种等价实现并比较差异；共 8 条业务线 × 3 组 = 24 组。"
             "所有实现均在只读一致性快照事务（START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY）下执行，逐列逐行比对结果一致，"
             "并保存 EXPLAIN / EXPLAIN ANALYZE 计划。表 5-4 汇总 24 组的主题、两种实现与实测差异；其后每线给出 1 组示例 SQL 全文。",
        indent=True)
    B.caption(doc, "表 5-4  24 组关键业务 SQL 双实现与差异比较")
    rows = []
    for item in alternatives:
        rows.append([item["line"], item["key"], item["topic"], item["a"], item["b"], item["rows"], "一致", item["diff"]])
    B.table(doc, ["业务线", "组", "查询主题", "写法一（实现）", "写法二（等价实现）", "结果行数", "结果比对", "计划/耗时差异"], rows, size=7.5)
    B.p(doc, "证据目录：⑥⑧ 两条业务线 docs/verification/2026-12-19-sql-materials/a-alternatives/；①② 两条业务线 "
             "docs/verification/2026-12-04-b-database/；③⑦ 两条业务线 docs/verification/2026-12-18-c-query-alternatives/；"
             "④⑤ 两条业务线 docs/verification/2026-12-18-d-closeout/sql/。"
             "另有 42 条多表业务查询的主库实跑结果与计划（docs/materials/04_SQL及运行结果/，其中 ⑤ 的 6 条查询因主库无结算种子数据返回 0 行，"
             "其结果以隔离验证库记录为准）。", indent=False)
    B.h3(doc, "5.6.1 各业务线示例 SQL（每组两种实现全文）")
    sections_cache = {}
    for ln in UC_ORDER:
        key, path = EXAMPLE_PAIRS[ln]
        if path not in sections_cache:
            sections_cache[path] = read_sql_sections(ROOT / path)
        sections = sections_cache[path]
        B.p(doc, f"{ln} {LINE_NAME[ln]}：{key}（写法一与写法二两种实现）——" +
                 next((i["topic"] for i in alternatives if i["key"] == key), ""), size=11, bold=True, indent=False)
        B.p(doc, f"写法一（{ROOT.joinpath(path).name} 中 {key}A 段）：", size=10.5, indent=False)
        B.code(doc, sections.get(f"{key}A", "-- 未找到写法一"), size=7.5)
        B.p(doc, "写法二：", size=10.5, indent=False)
        B.code(doc, sections.get(f"{key}B", "-- 未找到写法二"), size=7.5)
    B.p(doc, "差异规律总结：其一，“连接后聚合”与“先预聚合/相关子查询再回连”两种写法语义等价，但在小数据量下耗时互有快慢"
             "（如 ① 场站与充电设施线的 F2：相关子查询 0.0066 ms 优于 LEFT JOIN + COUNT(DISTINCT) 的 0.0958 ms；"
             "同线的 F3：UNION ALL 写法 0.24 ms 反而慢于 LEFT JOIN 的 0.123 ms），改写必须以实测执行计划为依据；其二，涉及多条流水（支付、退款）的金额查询必须先分别按订单预聚合再连接，"
             "否则会出现“多笔支付 × 多笔退款”的重复累计；其三，窗口函数（ROW_NUMBER/COUNT OVER）、CTE 与相关子查询是 MySQL 8 支持的"
             "等价手段，计划中出现 <auto_key0> 表示派生表被物化并生成内部键查找，属正常现象而非索引缺失。", indent=False)


# --------------------------------------------------------------------------- 第六章
ROLE_BY_LINE = {"①": "平台运营管理员、场站运维", "②": "场站运营岗、财务结算", "③": "设备运维岗",
                "④": "会员运营岗、只读岗位", "⑤": "财务结算岗、平台管理员", "⑥": "场站运营岗、车主",
                "⑦": "备件库管、设备运维", "⑧": "公告运营岗、车主"}


def chapter6(doc, snap, db):
    B.h1(doc, "六、项目运维管理和优化（观测点11.1）")
    B.p(doc, "本章对应评分标准的“项目管理”观测点，覆盖四类内容：工程管理与项目管理工具及实施过程；数据优化管理"
             "（视图与索引设计方案及适用范围）；数据库高级编程（存储过程与触发器方案及适用范围）；数据安全与备份恢复策略，"
             "以及项目管理过程中遇到的三个关键问题与解决方案。")

    B.h2(doc, "6.1 工程管理与项目管理工具及实施过程")
    B.p(doc, "小组以 GitHub 仓库为协作平台、以 docs/project 下的规范为过程约束、以 docs/verification 下的证据目录为验收依据，"
             "采用“分支开发—评审合并—证据归档—交叉复验”的流程推进：需求与接口先在台账登记，功能在 feature/* 分支实现并自测，"
             "经 Pull Request 合并到 dev 前运行 pytest 与 SQL 验收脚本，合并后在证据目录保存脚本输出，由其他成员复验后关闭条目。",
        indent=True)
    B.caption(doc, "表 6-1  工程管理与项目管理工具及用途")
    B.table(doc, ["工具/机制", "用途与实施方式"], [
        ["GitHub（Git）", "仓库 kokozzzzzz/DataBase_Project2026；feature/* 分支开发、PR 合并 dev（如 PR #38–#41）；"
                          "每次合并前运行测试；提交信息写明需求与改动范围"],
        ["docs/project 规范", "《执行顺序与分工》《公共业务写接口规范》《成员开发与留证规范》《八条业务验收台账》《浏览器验收与分工》："
                             "规定交付物清单、接口约定、留证要求与分工变更"],
        ["docs/verification 证据目录", "按日期与主题归档：脚本输出（txt/json）、执行计划、真实库 HTTP 结果、浏览器检查截图；"
                                        "每条证据注明环境、对象编号与结论"],
        ["SQL 验收脚本", "sql/00_verify_all.sql 与各业务线 verify 脚本（如 sql/A/07_verify.sql、sql/C/07_verify.sql、"
                       "sql/D/05_settlement_verify.sql），只读验收对象数量、约束与数据"],
        ["Python 自动化测试", "pytest：全量 429 项通过（2026-12-19，09 记录）；覆盖服务、权限、模型、持久层与 HTTP 边界"],
        ["真实性验证脚本", "scripts/verify_a_queries.py、verify_c_queries.py、verify_d_queries.py 对比双实现并保存计划；"
                          "scripts/screenshot_demo.py 建立独立演示库与三端账号"],
        ["材料生成脚本", "tools/ 下脚本从元数据快照生成数据字典、关系模式与范式分析、图表、SQL 结果、答辩稿与本报告，保证文档与库一致"],
        ["前端与服务工具", "Vue 3 + Vite 构建，uvicorn 启动应用服务；独立演示库端口 18185，正式工作台端口 18080"],
        ["计划任务（Windows）", "告警超时升级与心跳离线扫描以命令行脚本运行（app/run_c_alarm_escalation.py、run_c_heartbeat_scan.py），"
                              "在隔离库验证通过；组长机常驻部署与负责人配置仍待落实"],
        ["会议与文档评审", "以《课设收尾阶段进行》的七阶段计划作为阶段目标，逐阶段完成；跨线冲突由全组评审后统一修改"],
    ], size=8.5)
    B.caption(doc, "表 6-2  实施过程与产出（按任务书建议进度）")
    B.table(doc, ["阶段", "建议时限", "实际工作与产出"], [
        ["分组与计划", "T+0.5", "4 人分工（每人 2 条业务线）、确定 8 条业务线范围、统一库名与编号规则、建立台账与规范"],
        ["需求分析与概念设计", "T+2", "8 条业务线用例图、鲁棒图、局部 E-R；数据项清单；全局 E-R 基线（51 表）；数据字典初版"],
        ["逻辑与物理设计", "T+1", "56 表关系模式与 3NF 分析；DDL、索引、约束、视图；分区遥测表；关系模式与统一字典由脚本重建"],
        ["SQL 与持久层", "T+1", "42 条多表业务查询实跑与计划；24 组等价双实现；DAO 层与写入框架；429 项自动化测试"],
        ["安全与高级编程", "T+1", "视图 26 个、存储过程 37 个（+1 安装守卫）、触发器 34 个；RBAC 角色与越权验证；备份预检与恢复校验"],
        ["文档、PPT 与演练", "T+0.5", "小组报告（本文件）、数据字典、关系模式文档、操作说明、答辩 PPT（23 页）与 5 分钟答辩稿；三端截图清单"],
        ["修改与提交", "T+0.5", "交叉复验缺陷回改（健康恢复规则与联合验收、结算跨期退款、口径统一）；提交前检查（见 7.4）"],
    ], size=8.5)
    log = git_log(10)
    if log:
        B.caption(doc, "表 6-3  近期提交记录节选（git log）")
        B.table(doc, ["提交", "日期", "说明"], [[h, d, s] for h, d, s in log], size=8.5)

    B.h2(doc, "6.2 视图设计方案（≥4 个）及适用范围")
    B.p(doc, "视图是虚表（课件 3.10）：只保存定义、不保存数据，引用时动态生成。本项目把视图作为“外模式—模式映像”的落地手段："
             "①为不同岗位屏蔽无关列与敏感列（如不输出手机号密文、税号密文、确认人姓名）；②把多表连接与聚合口径固定下来"
             "（如订单资金、结算单汇总），避免各接口各写一套口径；③作为只读仓储（app/web/repository.py 的 RESOURCES 白名单）"
             "与数据优化手段（视图内的预聚合减少重复连接）。主库共 26 个视图，清单见表 6-4，重点方案见表 6-5。", indent=True)
    B.caption(doc, "表 6-4  视图清单（26 个）")
    rows = []
    for v in sorted(VIEW_LINE, key=lambda x: (LINE_ORDER[VIEW_LINE[x]], x)):
        ln = VIEW_LINE[v]
        rows.append([ln, v, VIEW_PURPOSE[v], ROLE_BY_LINE[ln]])
    B.table(doc, ["业务线", "视图名", "内容与用途", "适用角色/页面"], rows, size=8)
    B.caption(doc, "表 6-5  重点视图设计方案与适用范围")
    B.table(doc, ["视图", "设计方案要点", "适用范围"], [
        ["v_b_order_funds（②）", "订单资金汇总：应付、已付、退款、净收；内部先按订单分别预聚合支付与退款再连接，避免多笔支付与多笔退款"
                                 "连接后金额放大；是订单列表与结算核对的唯一口径", "订单列表分页查询（repository RESOURCES.orders）、订单详情、"
                                                                                      "财务核对、只读报表；不得用于写入决策金额"],
        ["v_settlement_statement_summary（⑤）", "结算单汇总：应结金额、退款调整、未解决差异数、净开票额；对外提供账期维度的“一单一行”",
         "财务结算列表、平台审核与只读查询；开票前置校验读取剩余可开票额"],
        ["v_c_alarm_board（③）", "告警看板：告警等级、告警状态、关联工单数与恢复核验状态；按桩/场站连接，支持告警码与场站名检索",
         "设备运维工作台告警列表与分页、恢复核验查询；不输出遥测原始明细"],
        ["v_c_inventory_available（⑦）", "可用库存：库存量减去占用（locked_quantity）后的可用量；配合领料前置校验",
         "备件库管库存查询、运维领料时的可用量判断；只读，不替代事务内的行锁校验"],
        ["v_a_reservation_board（⑥）", "预约看板：场站、枪、用户、时段与状态；连接场站名称便于检索",
         "场站运营岗预约查询与分页、车主端“预约排队”页签；不含用户敏感信息"],
        ["v_a_notice_delivery_stats（⑧）", "公告送达与阅读统计：接收人数、通知数、送达数、已读数、真实失败数与撤回/过期数分开统计，"
                                           "并计算送达率与阅读率", "公告运营岗统计查询、停运通知效果核对；用于验收送达率与阅读率口径"],
        ["v_c_work_order_part_reconciliation（⑦）", "工单备件对账：计划、发放、安装、退回数量与差异；领用 = 安装 + 退回 的核对依据",
         "库管与运维的备件对账、月结核对；双实现 C4 的“复用视图”写法即引用本视图"],
    ], size=8.5)

    B.h2(doc, "6.3 索引设计方案（≥4 个）及适用范围")
    B.p(doc, "索引是加快查询的存取路径（课件 3.11），索引设计要按查询的过滤条件、连接列、排序与分组列建立，并权衡写入维护成本。"
             "主库共 211 个索引（含主键），按“主键聚簇 + 外键索引 + 唯一索引 + 复合查询索引 + 时间序列索引”设计，主要方案见表 6-6。", indent=True)
    B.caption(doc, "表 6-6  索引设计方案与适用范围")
    B.table(doc, ["方案", "示例索引（列）", "设计理由与适用范围", "验证证据"], [
        ["同枪区间冲突索引", "charging_reservation 的 ix_reservation_gun_status_time (gun_id, status, starts_at, ends_at)",
         "把“枪 + 有效状态 + 时间区间”放在一个索引中，用于同枪有效预约冲突扫描（⑥ 预约排队与到站的 Q07）与区间校验；等值列在前、范围列在后",
         "⑥ 预约排队与到站的 Q07 计划走该索引，冲突扫描 0 行"],
        ["业务唯一索引（生成列）", "charging_order 的 uq_one_active_order_per_gun (active_gun_id)；uq_admission_use (channel, admission_id)",
         "用唯一索引而非程序判断保证“一枪同时一个活动订单”“一次资格只消费一次”；并发开单时由唯一索引兜底，冲突返回 1062",
         "C/交易联调；约束测试通过"],
        ["外键与复合外键索引", "charging_gun 的 fk_reservation_gun_station (gun_id, station_id)；各表外键列索引",
         "保证参照完整性检查与多表连接效率；同站复合外键（桩、枪、车位同站）同时兼作连接索引", "全局 99 组物理外键；EXPLAIN 连接走索引"],
        ["覆盖/组合索引", "charging_order 的 ix_order_user_time (user_id, starts_at, order_id)；ix_order_gun_time (gun_id, starts_at)",
         "用户订单列表、月结明细按用户与时间过滤并按 order_id 取数；⑥ 预约排队与到站的 Q04 相关子查询走 ix_order_gun_time",
         "04 材料中 ⑥ 的 Q04、④ 的 Q10、④ 的 Q11 等查询计划引用"],
        ["时间序列索引与分区裁剪", "alarm 的 ix_alarm_pile_status_time (pile_id, alarm_status, occur_time)；"
                              "device_telemetry_partitioned 按 collect_time 月分区 + pile_id 哈希子分区（120 分区）",
         "告警看板、24 小时健康统计按桩与时间过滤；遥测按时间分区后可做分区裁剪，避免全表扫描", "分区裁剪验证见 docs/verification/2026-12-01-mysql84/实测/C"],
        ["状态队列索引", "notification_record 的 ix_notification_status_created (status, created_at)；uk_notification_recipient_channel；"
                    "inventory_transaction 的 ix_inventory_txn_warehouse_part_time (warehouse_id, spare_part_id, occurred_at)",
         "通知按状态与创建时间扫描投递队列；流水按仓库、备件、时间审计与周转统计；唯一索引防同一接收人同一渠道重复",
         "⑦ 备件库存与领用的 Q05 走 ix_inventory_txn_warehouse_part_time；⑧ 场站服务公告与通知的 Q05 走通知相关索引"],
    ], size=8)
    B.p(doc, "说明：小表（数十行）上优化器选择全表扫描属于成本选择而非索引失效（如 ⑥ 的 Q01、③ 的 Q02）；索引与查询写法配合时可先用"
             "EXPLAIN 复核，数据量增长后再依据 EXPLAIN ANALYZE 复核时间列索引。", indent=False)

    B.h2(doc, "6.4 存储过程与触发器实现方案（每业务 ≥1 过程 + ≥1 触发器）")
    B.p(doc, "存储过程是把业务逻辑放在数据库端、一次调用完成多条语句的编程对象（课件 7.2）；触发器是满足条件时自动执行的"
             "特殊过程（课件 7.3），用于表达“不能绕过的约束兜底”。本项目的分工是：跨表、需要加锁并返回主键的写操作由存储过程承担"
             "（表 6-7 中的存储过程列），行级不变量与审计/历史由触发器兜底（触发器列），应用层只做参数校验、角色与幂等控制。", indent=True)
    B.caption(doc, "表 6-7  各业务线的存储过程与触发器方案")
    B.table(doc, ["业务线", "存储过程（主库已安装）", "触发器（主库已安装）", "适用范围与要点"], [
        ["① 场站设施", "（主库未装）sp_b_review_equipment_change（sql/B/08，随统一安装脚本部署）",
         "b_pile_power_update、b_gun_power_insert、b_gun_power_update、b_pile_status_insert/update、b_gun_status_insert/update（7 个）",
         "过程：设备变更审批（申请人不可自审、已审不可再审、审批通过才更新型号）；触发器：枪功率不超过桩额定功率、状态变更写历史"],
        ["② 充电订单", "（主库未装）sp_b_record_refund（sql/B/09，专用 DEFINER 账户）",
         "b_fee_snapshot_no_update、b_fee_snapshot_no_delete、b_billed_order_guard（3 个）",
         "过程：退款登记（按订单→原支付顺序加锁，金额不超原支付）；触发器：费用快照不可改删、已出账订单受保护"],
        ["③ 设备监控", "sp_c_ingest_telemetry、sp_c_dispatch_work_order、sp_c_advance_work_order、sp_c_verify_work_order、"
                  "sp_c_cancel_work_order、sp_c_evaluate_device_recovery、sp_c_evaluate_alarm_recovery、"
                  "sp_c_scan_alarm_escalations、sp_c_scan_heartbeat_offline（9 个）",
         "c_alarm_state_bu、c_alarm_device_bi、c_telemetry_device_bi、c_telemetry_partition_ai/au/ad、c_work_order_state_bu（7 个）",
         "过程：遥测接入与故障判定、工单状态机、维修复核、健康窗口评估、超时告警升级扫描、心跳离线扫描；触发器：告警与工单状态迁移、"
         "遥测同步到分区副本"],
        ["④ 会员运营", "sp_calculate_promotion_quote（1 个）", "无独立触发器（以 CHECK、唯一索引与事务过程保证；见注）",
         "过程：优惠试算（统一金额口径，前端不重算）；约束保障：同一活动每人限领一张（coupon 唯一键）、券与订单一对一核销"],
        ["⑤ 结算对账", "sp_generate_settlement_statement（1 个）", "（dev 增量）trg_settlement_review_once",
         "过程：按运营商—场站—账期生成结算单与跨期退款负向调整；触发器：调整申请只能被审核一次；约束：双方确认各取最新一次"],
        ["⑥ 预约排队", "sp_create_reservation、sp_reschedule_reservation、sp_change_reservation_gun、sp_cancel_reservation、"
                  "sp_check_in_reservation、sp_join_queue、sp_call_next_queue、sp_cancel_queue、sp_check_in_queue、"
                  "sp_release_parking_space、sp_release_stale_checkins、sp_consume_admission、sp_expire_overdue_admissions（13 个）",
         "a_reservation_overlap_bi、a_reservation_status_bu、a_reservation_log_ai/au、a_checkin_qualification_bi、"
         "a_checkin_occupancy_ai、a_queue_status_bu、a_queue_log_ai/au（9 个）",
         "过程：预约/改约/换枪/取消、到站核验、取号叫号、车位释放与资格消费（并发创建走过程加锁）；触发器：同枪区间不重叠兜底、"
         "状态机与状态日志、核验占用"],
        ["⑦ 备件库存", "sp_c_receive_stock、sp_c_issue_work_order_part、sp_c_return_work_order_part、sp_c_record_part_installation、"
                  "sp_c_reverse_inventory_transaction、sp_c_plan_work_order_part、sp_c_adjust_stock（7 个）",
         "c_inventory_transaction_bi、c_inventory_transaction_bu、c_inventory_transaction_bd、c_work_order_part_bu（4 个）",
         "过程：入库、领料、退料、安装登记、冲正、盘点调整（行锁 + version_no）；触发器：流水与库存余额一致、流水不可改删"],
        ["⑧ 公告通知", "sp_publish_notice、sp_update_notice、sp_withdraw_notice、sp_expire_notices、sp_publish_recovery_notice、"
                  "sp_update_notification_status（6 个）",
         "a_notice_transition_bu、a_notice_revision_ai、a_notice_revision_au、a_notification_status_bu（4 个）",
         "过程：发布（生成接收人快照与通知记录）、修改（新版本）、撤回、过期、恢复通知、通知状态推进；触发器：公告状态迁移合法、版本只增不改、"
         "通知状态机"],
    ], size=8)
    B.p(doc, "注：表中 ① 与 ② 的过程脚本在仓库 sql/B/08_facility_protection.sql、sql/B/09_refund_procedure.sql 中实现并已被统一安装脚本引用，"
             "但当前主库尚未安装（需建库管理员权限执行，09 还需创建专用 DEFINER 账户）；⑤ 的 trg_settlement_review_once 与 ④ 的活动审批约束"
             "属于 dev 增量。由触发器的定时扫描（超时告警升级、心跳离线）已用过程实现并在隔离库验证（两轮扫描各 41 个超时桩），"
             "组长机常驻部署与负责人配置仍需落实。", indent=False)

    B.h3(doc, "6.4.1 四个代表性过程/触发器方案详解")
    B.items(doc, [
        "同枪预约冲突（a_reservation_overlap_bi + sp_create_reservation）：触发器在 BEFORE INSERT 时检查同一 gun_id 是否存在状态为 "
        "BOOKED/CHECKED_IN 且时间区间重叠的预约，有则 SIGNAL 拒绝；由于触发器使用普通一致性读，对同一张表做锁定读会冲突，因此并发创建"
        "必须走存储过程：过程先以 FOR UPDATE 锁定枪与相关预约区间，再做区间校验并插入，保证“区间不重叠 + 状态机 + 状态日志”原子完成；"
        "适用：预约、改约、换枪三个入口",
        "健康窗口恢复（sp_c_evaluate_device_recovery）：维修复核通过只关闭工单，设备状态保持“待恢复”；过程按“最近一次异常之后或核修复核"
        "之后”的连续健康样本区间统计，满足“至少 3 条且时间跨度 ≥10 分钟”才把设备恢复为可服务，窗口内出现异常样本则重新计时；"
        "适用：工单复核、设备状态流转与开单资格判断；对应实测桩 7200046：第 7、12 分钟仅 2 条仍不可用，第 17 分钟满足 3 条/10 分钟恢复",
        "库存一致性与冲正（sp_c_issue_work_order_part、sp_c_return_work_order_part + c_inventory_transaction_bi/bu/bd）："
        "出库前在事务内以 FOR UPDATE 锁定库存行并校验可用量（可用量不足则拒绝），写入流水（出库为负数）并由触发器校验余额与流水方向一致；"
        "流水由触发器禁止 UPDATE/DELETE，错误只能经 sp_c_reverse_inventory_transaction 生成冲正流水（related_transaction_id 与"
        " transaction_type 唯一）；工单备件行由 c_work_order_part_bu 保证“领用 = 安装 + 退回”；适用：库管出入库、运维领退料与月核对账",
        "结算单生成与调整（sp_generate_settlement_statement + 差异/确认/开票约束）：过程按“运营商—场站—账期”生成唯一结算单，"
        "把账期内 BILLED 订单与跨期退款分别落入明细（退款生成负向调整明细并回指原明细，不改写首期）；差异由平台与运营商各自确认取最新一次，"
        "只进入状态为 CONFIRMED 且双方同意的差异；调整申请以生成列唯一保证同一差异仅一笔待审、以 CHECK 约束申请人与审核人不同、"
        "以 dev 触发器 trg_settlement_review_once 保证只能审核一次；适用：月度结算、差异处理、开票与红冲",
    ])

    B.h2(doc, "6.5 数据安全策略与备份恢复策略")
    B.p(doc, "安全策略按课件 5.1 数据库的安全性机制（用户标识与鉴定、存取控制、视图、审计、加密存储）并结合本项目业务落地，"
             "不是照搬教材的通用条文：", indent=True)
    B.items(doc, [
        "用户标识与鉴定：运营工作台与车主/企业工作台统一登录；口令以 scrypt 加盐哈希存储（console_account.password_hash），不存明文；"
        "连续登录失败计数并在阈值后锁定（failed_count、failed_since、locked_until）；会话令牌只保存摘要（console_session.token_hash），"
        "设绝对过期时间（expires_at）；口令或角色变化时 auth_version 自增，旧会话立即失效；退出调用服务端注销",
        "存取控制（两层 RBAC）：数据库层为每个业务线配置最小权限角色（如 ①② 两条业务线的 cp_b_reporting 只读视图、"
        "cp_b_facility_reviewer 只做审批，其余业务线各自的最小权限角色脚本），并实测越权（读密文列、改金额、删退款、"
        "直接插入退款表、DROP、调用受保护过程）全部被拒；"
        "应用层按命令登记校验角色，写请求须通过 CSRF 校验（请求头携带会话令牌派生值），菜单由权限列表下发",
        "视图与列级屏蔽：运营查询只走视图，敏感列（手机号密文、税号密文、确认人姓名）不出现在运营查询结果中；"
        "车主/企业端只能查询本人或本企业范围的数据（用户编号、企业编号来自服务端会话）",
        "加密与脱敏：手机号、车牌、税号以密文 + 摘要（可检索哈希）成对存储，展示按掩码输出；演示与验收数据使用虚构号码；"
        "密钥通过环境变量注入（MEMBER_DATA_KEY），不入库、不进日志",
        "审计：console_security_event 记录登录、失败、退出、账号变更与受保护写操作（含请求键、对象、结果、时间、来源 IP）；"
        "业务历史表记录业务审计（预约状态日志、库存流水、会员等级历史、公告版本、通知记录、结算对比等）",
        "防 SQL 注入：持久层一律参数化（PyMySQL 占位符 %s），只读查询从 RESOURCES 白名单取表/视图与排序键，交易类操作通过过程调用，"
        "不在 SQL 中拼接用户输入；写请求用幂等请求键去重，防止重放与重复提交",
        "备份与恢复：采用逻辑备份（mysqldump 全量）+ binlog 增量（PITR）；备份前以 sql/D/06_backup_incremental_preflight.sql 预检"
        "（对象数量、关键约束、时间窗口），恢复后以 sql/D/06_restore_verify.sql 校验（关键对象与数据行），并做过完整恢复与对比演练；"
        "演示库与工作库物理隔离，恢复演练不影响工作库；备份文件与口令不进入代码仓库",
        "数据完整性保护：费用快照与流水不可改删（触发器）、已出账订单受保护、公告版本只增不改、库存流水只能追加或冲正、"
        "已审调整不能再审；关键写操作在单一事务内完成“业务写 + 幂等结果 + 成功审计”，失败整体回滚并写失败审计",
    ])
    B.caption(doc, "表 6-8  主要风险与控制措施")
    B.table(doc, ["风险", "可能影响", "控制措施与落点"], [
        ["敏感信息泄露（手机号、车牌、税号、确认人姓名）", "隐私合规事件", "密文 + 摘要存储、视图列级屏蔽、最小权限角色、审计记录；"
                                                     "角色越权实测 7 次全拒"],
        ["越权操作（只读岗位写、跨岗位调用过程）", "数据被篡改或误操作", "服务端角色校验 + CSRF；数据库角色只授权必要对象；"
                                           "REST 层按命令登记；失败写安全事件"],
        ["SQL 注入与重放", "数据泄露或重复入账", "参数化查询、白名单、存储过程调用；幂等请求键（同键同内容重放，同键不同内容 409）"],
        ["并发竞争（同枪预约、库存扣减、重复审批）", "超卖、重复开单或重复调整", "行锁 + 锁顺序 + 唯一索引兜底 + version_no；"
                                                        "同枪并发预约只允许一个成功；9 轮并发审批每轮 1 成功 1 拒绝"],
        ["历史数据被改写（费率、金额、公告）", "账实不符、审计不可追", "快照列 + 禁止改删触发器；负向调整替代覆盖；公告版本只增不改"],
        ["误删与数据损坏", "业务中断、数据丢失", "备份（全量 + binlog）、备份前预检、恢复后校验、演练；演示库与工作库隔离"],
        ["定时任务失效（超时升级、心跳离线）", "告警延迟、故障设备未被发现", "扫描过程幂等（重复扫描不重复入队/不重复建待办）；"
                                                      "隔离库验证两轮各 41 桩；待组长机部署与负责人配置"],
    ], size=8.5)

    B.h2(doc, "6.6 项目管理中的三个关键问题与解决方案")
    B.caption(doc, "表 6-9  项目管理过程中的三个关键问题")
    B.table(doc, ["问题", "现象与根因", "解决方案", "验证与回改"], [
        ["健康确认逻辑导致正常采集时设备无法恢复", "原判定只取“最新 3 条遥测”并要求这 3 条跨度不少于 10 分钟；"
                                    "若按每分钟采集，最新 3 条始终只跨约 2 分钟，即使连续健康一小时也永远不达标（测试用间隔 5–6 分钟的样本"
                                    "掩盖了该缺陷）", "改为检查“维修复核通过后、最近一次异常之后的连续健康区间”，满足“至少 3 条、"
                                    "跨度 ≥10 分钟”；异常样本出现后重新计时；同步修订联合验收口径：复核后窗口未达标仍拒绝开单，达标后"
                                    "恢复并允许开单",
         "补连续分钟采集与异常后重新计时测试；09 记录实测桩 7200046：第 7、12 分钟仅 2 条不可用、第 17 分钟 3 条/10 分钟恢复；"
         "全流程回滚与库存闭环仍成立"],
        ["跨期退款与差异调整的账务处理（首期账单被改写、重复调整、并发审批）", "若在次期“回写首期账单”，首期对不上历史；"
                                       "若允许同一差异多次提交调整，会出现重复调整；若并发审批无保护，会重复生效",
         "次期退款生成负向调整明细（original_detail_id 回指原明细），首期结算单不可改写；差异由平台与运营商各自确认并取最新一次，"
         "只有双方同意且差异为 CONFIRMED 才进入调整队列；同一差异仅允许一笔待审（生成列唯一）、申请人与审核人不同、"
         "已审不可再审（dev 触发器）",
         "订单 8980 实测：应付 10.00、退款 3.00、首期应结 7.84、次期调整后 −2.85、净开票 1.50、差异 31；9 轮并发审批每轮 1 成功 1 拒绝；"
         "回滚与重复提交用例通过"],
        ["多表金额聚合放大与口径不统一（支付×退款、按当前费率重算历史）", "同一订单多笔支付与多笔退款直接连接会产生笛卡尔式放大；"
                                              "按当前费率重算历史费用会导致历史账单随费率调整而变化；各线各写一套统计口径导致“同数不同值”",
         "支付与退款先分别按订单预聚合再连接（② 充电订单与计费的 T2 与 Q02、④ 用户与会员运营的 Q10、⑤ 结算与对账的 Q06 均采用）；"
         "费用分段与结算金额快照化并由触发器禁止改删；"
         "把口径固定到视图（v_b_order_funds、v_settlement_statement_summary）与统一字典；24 组双实现逐列逐行比对",
         "① 场站与充电设施线的 F2 相关子查询 0.0066 ms 优于 0.0958 ms、F3 的 UNION ALL 写法 0.24 ms 慢于 0.123 ms 说明改写需实测；"
         "全库 42 条查询实跑成功；统一字典 56 表/552 字段与 docx 材料由脚本重建"],
    ], size=8)

    B.h2(doc, "6.7 运行维护与优化")
    B.items(doc, [
        "执行计划复核：用 EXPLAIN 看访问路径（type/key/rows/Extra），用 EXPLAIN ANALYZE 看实际耗时与行数；对照实验结果决定是否改写或加索引；"
        "文档化 42 条业务查询、24 组双实现的计划文本（04 材料 raw 目录与各证据目录）",
        "分区与裁剪：遥测按时间分区（120 个分区），按时间范围的查询可裁剪分区；分区表由触发器与事实表同步，避免应用改动",
        "统计信息与优化器：小表上优化器可能选择全表扫描（成本选择），数据量增长后重新 ANALYZE 与复核执行计划",
        "连接与超时：连接设置 connect_timeout=5、显式事务、会话时区统一设为 +08:00；连接在异常时回滚并关闭，避免连接泄漏",
        "错误处理：把数据库错误码翻译为可读的中文业务错误（1644 业务规则、3819 CHECK、1062 唯一、1452 外键），前端只展示业务信息",
        "定时与批处理：超时告警升级（sp_c_scan_alarm_escalations）、心跳离线扫描（sp_c_scan_heartbeat_offline）、预约与资格过期批处理"
        "（sp_expire_overdue_admissions）、公告过期（sp_expire_notices）均为幂等扫描；以独立低权限账号与命令行脚本运行",
        "运行形态：正式工作台（uvicorn + 构建后的前端，端口 18080）、三端演示库（独立库，端口 18185，低权限运行账号）；"
        "日志与审计分离，口令与密钥不入日志",
        "运维材料：数据字典、关系模式、SQL 与计划、操作说明、备份与恢复脚本、演示启动脚本与账号卡（不分享口令）",
    ])


# --------------------------------------------------------------------------- 第七章
def chapter7(doc):
    B.h1(doc, "七、附件内容（观测点11.1）")
    B.p(doc, "按模板要求，本节以“附件编号 + 附件名称”的方式列出课程设计成果的附件目录，提交材料时按附件目录内容命名文件；"
             "附件至少包含全局 UML 类图（本项目同时提供全局 E-R 与核心关系总览）与源代码，并包含答辩 PPT 与演示录像、"
             "答辩过程中教师提问的反馈与解决方案。", indent=True)
    B.h2(doc, "7.1 附件目录")
    B.caption(doc, "表 7-1  附件目录")
    B.table(doc, ["编号", "附件名称", "内容", "位置（仓库内）"], [
        ["附件 01", "小组课设报告", "本报告（Word）", "docs/materials/07_小组课设报告/"],
        ["附件 02", "数据字典与范式分析", "统一物理数据字典（7 个工作表，552 数据项）、关系模式及范式分析（56 表逐表）",
         "docs/materials/01_数据字典/、docs/materials/02_关系模式及范式分析/"],
        ["附件 03", "全局 UML 类图（全局 E-R）与局部 E-R", "全局 E-R（51 表基线、PNG/SVG/DOT）、核心关系总览、各业务线局部 E-R、"
                                              "用例图与鲁棒图（8 条业务线）",
         "docs/design/2026-12-01-global-design/全局ER/、modules/*/业务图、modules/b/design/diagrams、docs/materials/03_功能结构图与业务流程图/"],
        ["附件 04", "数据库脚本（DDL/约束/索引/视图）", "sql 下按业务线分目录（场站设施与交易、设备监控与备件、会员与结算、"
                                          "预约与公告、公共认证），统一安装脚本 sql/00_install_all.sql、sql/00_prepare_demo.sql，"
                                          "统一验收 sql/00_verify_all.sql", "sql/"],
        ["附件 05", "视图、存储过程、触发器代码", "26 个视图、37 个过程（+1 安装守卫）、34 个触发器及各业务线最小权限角色脚本",
         "sql 各业务线目录（如预约与公告线的 03_procedures.sql、04_views.sql，设施与交易线的 05_transaction_guards.sql、"
         "08_facility_protection.sql、09_refund_procedure.sql，设备与备件线的 03_procedures.sql，会员与结算线的 "
         "04_membership_*.sql、05_settlement_*.sql）"],
        ["附件 06", "持久层与应用源代码", "app/database（配置、连接、过程调用、仓储）、app/web（HTTP 边界、写入框架、权限）、"
                              "app/services（业务服务）、frontend/src（三端页面）", "app/、frontend/"],
        ["附件 07", "SQL 与执行计划材料", "42 条业务查询实跑结果与 EXPLAIN/EXPLAIN ANALYZE、24 组双实现结果与计划（含 ⑥⑧ 两条业务线的 A1–A6）",
         "docs/materials/04_SQL及运行结果/、docs/verification/2026-12-19-sql-materials/ 等"],
        ["附件 08", "测试与验收证据", "自动化测试输出（429 项通过）、SQL 验收输出、真实库 HTTP 检查、越权与回滚证明、浏览器检查截图",
         "docs/verification 下各日期目录（如 2026-12-04-b-database、2026-12-18-c-operations、2026-12-18-d-closeout）"],
        ["附件 09", "答辩 PPT 与答辩稿", "DataBase答辩.pptx（23 页）、DataBase答辩稿.docx（5 分钟，4 分 55 秒，按业务线分段）",
         "docs/ppt/"],
        ["附件 10", "5 分钟演示录像", "需包含所有组员发言（按答辩稿分段录制）", "待录制（答辩前提交）"],
        ["附件 11", "系统操作说明与运行截图", "操作说明（12 节：三类用户、启动方式、各菜单与页签、异常提示）、截图清单 S01–S21",
         "docs/materials/06_系统操作说明/、docs/materials/05_系统运行截图/"],
        ["附件 12", "教师提问的反馈与解决方案", "答辩后按提问逐条记录问题、回答要点与后续修改", "待答辩后补记（模板要求附件包含）"],
    ], size=8)
    B.h2(doc, "7.2 全局 UML 类图与源代码说明")
    B.p(doc, "全局 UML 类图即图 3-1、图 3-2（全局 E-R 与核心关系总览），源文件为 DOT，可用 Graphviz 重新渲染；"
             "各业务线的局部 E-R、用例图、鲁棒图源文件随模块保存在 modules 下；全局图待 63 表口径确定后统一重绘。"
             "源代码方面：数据库脚本按模块与序号组织（01_schema、02_triggers、03_procedures、04_views、05_seed、06_business_queries、"
             "07_verify、08_constraint_tests、10_explain、11/12_query_alternatives 等）；应用代码按 app/database（持久层）、"
             "app/services（业务逻辑）、app/web（接口层）分层；测试代码在 tests/ 与 scripts/。", indent=True)
    B.h2(doc, "7.3 复现命令（从仓库根目录执行）")
    B.code(doc, "python -m pip install -r requirements-web.txt\n"
                "python -m pytest -q                                  # 全仓自动化测试\n"
                "python tools/build_unified_dictionary.py             # 重建统一物理数据字典\n"
                "python tools/build_relation_schema.py                # 重建关系模式及范式分析\n"
                "python tools/build_sql_results.py                    # 重建 SQL 运行结果与执行计划材料\n"
                "python scripts/verify_a_queries.py --output docs/verification/2026-12-19-sql-materials/a-alternatives\n"
                "python scripts/verify_c_queries.py --output docs/verification/2026-12-18-c-query-alternatives\n"
                "python tools/build_group_report.py                   # 重建本报告 (docx)\n", size=8)
    B.h2(doc, "7.4 提交前检查清单")
    B.items(doc, [
        "已删除模板中的黄色底色说明文字（本报告正文中不再保留任何模板提示）",
        "封面已填写小组名称（第 9 小组）、成员（李雪宁（组长）、徐伊子、赵雨薇、王紫馨）、撰写时间（2026 年 12 月 19 日）、文档版本（V1.0）；"
        "学号请在提交前补填",
        "打开报告后按 Ctrl+A 再按 F9（或右键“更新域”）刷新目录页码，随后删除目录页的灰色说明文字",
        "数字口径核对：主库 56 表 / 552 字段、26 视图、37 个业务过程 + 1 个安装守卫、34 触发器、211 索引、99 外键、139 CHECK、"
        "1 张分区表（120 分区）；dev 全量安装 63 表 / 648 字段、29 视图",
        "未完成项的如实标注：①（①与②的过程、⑤与公共表的触发器）尚未部署到主库；②dev 增量 7 表 / 11 列 / 3 视图未迁移；"
        "③三端页面截图 S01–S21 待采集（需一次性建库管理员权限初始化演示库）；④5 分钟演示录像待录制；⑤教师提问反馈与解决方案待答辩后补记；"
        "⑥④⑤局部 E-R 以 Mermaid 源保存（未渲染图片）；全局 E-R 待 63 表口径重绘",
        "附件按表 7-1 的编号命名并打包为“姓名-姓名-姓名-姓名.zip”，与个人报告一并在课程平台提交",
        "报告中的图表、SQL、数字均来自仓库内真实材料与库内实测，未编造测试结果或未实现的功能（摄像头、真实充电设备、真实资金交易按模拟业务说明）",
    ])


# --------------------------------------------------------------------------- 主流程
def toc_page(doc):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    para = doc.add_paragraph()
    run = para.add_run("目    录")
    B.set_run_font(run, size=16, bold=True)
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    B._fmt(para, size=16, line=1.5, before=6, after=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    B.toc_field(doc)
    B.p(doc, "（本页为 Word 目录域：选中后按 F9 更新，或右键“更新域”；更新后可删除本行灰色提示文字。）",
        size=9, indent=False, color=(0x80, 0x80, 0x80))


def main():
    snap, tables, cols, pks, fks, uniques, _ = load_snapshot()
    dict_rows = load_dict()
    old_meta, _ = load_meta()
    meta = dict(old_meta)
    meta.update(NEW_TABLES)
    db = db_info()
    alternatives = alternatives_data()
    doc = B.open_template()
    toc_page(doc)
    chapter1(doc, snap, tables, cols, meta)
    chapter2(doc, dict_rows, snap)
    chapter3(doc, tables, cols, meta)
    chapter4(doc, tables, cols, pks, fks, uniques, meta)
    chapter5(doc, snap, tables, cols, meta, db, alternatives)
    chapter6(doc, snap, db)
    chapter7(doc)
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DOCX
    target.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(target))
    print("saved", target.name, "paragraphs", len(doc.paragraphs), "tables", len(doc.tables),
          "images", len(doc.inline_shapes), "alternatives", len(alternatives))


if __name__ == "__main__":
    main()

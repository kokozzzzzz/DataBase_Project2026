# -*- coding: utf-8 -*-
"""按个人报告模板生成 C 模块（③ 设备监控与故障工单 + ⑦ 备件库存与领用）个人报告。

用法：python tools/build_personal_report.py
输出：docs/materials/07_小组课设报告/个人课设报告_王紫馨.docx
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import docx
from docx.shared import Cm, Pt
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
TPL = ROOT / "docs/materials/07_小组课设报告/数据库系统课程设计报告模板2026（个人）.docx"
OUT = ROOT / "docs/materials/07_小组课设报告/个人课设报告_王紫馨.docx"
SNAP = ROOT / "docs/materials/01_数据字典/schema_snapshot_charging_platform_d_verify_20261219_88.json"
FIG = ROOT / "modules/c/业务图"
SHOT = ROOT / "docs/materials/05_系统运行截图/C_运维与库存"

# ---------- 统计（从最终演示库快照读取，不写死） ----------
snap = json.loads(SNAP.read_text(encoding="utf-8"))
C3 = ["alarm", "device_telemetry", "device_telemetry_partitioned", "maintenance_work_order",
      "c_alarm_escalation_notification"]
C7 = ["spare_part", "warehouse", "inventory", "inventory_transaction", "work_order_part"]
C_TABLES = set(C3) | set(C7)
cols = {}
for c in snap["columns"]:
    cols.setdefault(c["TABLE_NAME"], []).append(c["COLUMN_NAME"])
fks = {(k["TABLE_NAME"], k["CONSTRAINT_NAME"]) for k in snap["keys"] if k["CONSTRAINT_TYPE"] == "FOREIGN KEY"}
idx = {(i["TABLE_NAME"], i["INDEX_NAME"]) for i in snap["indexes"]}
chk = {c["CONSTRAINT_NAME"] for c in snap["checks"]}
c_fk = len({x for x in fks if x[0] in C_TABLES})
c_idx = len({x for x in idx if x[0] in C_TABLES})
c_chk = len([c for c in snap["checks"] if c["TABLE_NAME"] in C_TABLES])
c3_fields = sum(len(cols[t]) for t in C3)
c7_fields = sum(len(cols[t]) for t in C7)
all_stats = snap["stats"]


def set_cell(cell, blocks):
    """blocks: ("p", text) / ("img", path, width_cm) / ("note", text)"""
    for p in list(cell.paragraphs)[1:]:
        p._element.getparent().remove(p._element)
    first = cell.paragraphs[0]
    for r in list(first.runs):
        r._element.getparent().remove(r._element)

    def write(par, text, size=10.5, bold=False):
        run = par.add_run(text)
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.name = "宋体"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        par.paragraph_format.line_spacing = 1.5
        par.paragraph_format.space_after = Pt(0)

    first_block = True
    for block in blocks:
        par = first if first_block else cell.add_paragraph()
        first_block = False
        if block[0] == "p":
            write(par, block[1])
        elif block[0] == "note":
            write(par, block[1], size=9)
        elif block[0] == "img":
            par.alignment = 1
            run = par.add_run()
            run.add_picture(str(block[1]), width=Cm(block[2]))
            if len(block) > 3:
                write(par, "　" + block[3], size=9)


d = docx.Document(str(TPL))
t = d.tables[0]
rows = t.rows
# 封面信息
rows[0].cells[2].text = "王紫馨"
rows[1].cells[2].text = "241002724"
rows[2].cells[2].text = "第9小组"
members = [("李雪宁（组长）", "240501220"), ("徐伊子", ""), ("赵雨薇", "241002219")]
for i, (name, sid) in enumerate(members):
    rows[5 + i].cells[0].text = name
    rows[5 + i].cells[3].text = sid

OVERVIEW = (
    "本次课程设计以“新能源汽车充电桩运营服务平台”为对象，按数据库设计六阶段完成从需求分析到运行维护的完整过程。"
    "平台面向运营商平台岗、车主与企业车队三类用户，共划分八条业务线：场站与充电设施、充电订单与计费、设备监控与故障工单、用户与会员运营、结算与对账五条来自任务书，"
    "预约排队与到站、备件库存与领用、场站服务公告与通知三条为小组扩展。"
    f"最终演示库为 MySQL 8.4.13，含 {all_stats['base_tables']} 张基表 / {all_stats['base_columns']} 个字段、{all_stats['views']} 个视图、{all_stats['routines']} 个存储过程、"
    f"{all_stats['triggers']} 个触发器与 {all_stats['index_objects']} 个索引。本人负责设备监控与故障工单、备件库存与领用两条业务线的数据库设计与实现，并承担答辩 PPT 与答辩稿编制。"
)

TASK = (
    "本人负责 ③ 设备监控与故障工单（5 表 55 字段）与 ⑦ 备件库存与领用（5 表 41 字段）的数据库工作：用例图、鲁棒图与局部 E-R，"
    "数据字典、关系模式与范式判定，10 张表 DDL，6 视图、16 存储过程、11 触发器与 6 组等价 SQL 双实现，以及 18 项操作验证与越权测试。"
    "目标是把“遥测→告警→派单→维修→领料→复核→恢复”与“入库→领料→退料→冲正”两个闭环强制落到数据库层。"
)

COLLAB = (
    "本人与三条业务线协作：与 ② 充电订单与计费约定“故障设备不得直接改回可开单、恢复须经健康窗口”；与 ⑥ 预约排队、⑧ 公告通知约定停运计划与恢复通知的处理顺序；"
    "并维护公共写接口约定与统一验收脚本。组长在 PR 审查中指出“健康确认只看最新 3 条遥测、按分钟采集永远达不到 10 分钟跨度”，"
    "本人据此改为“复核后或最近异常后的连续健康区间至少 3 条且跨度 ≥ 10 分钟”，并补测试与联合验收用例。"
)

REQ = (
    "③ 设备监控与故障工单的参与者为设备采集网关、运维人员、值班负责人与系统定时任务，用例包括接收遥测并识别故障、生成或合并告警、派发工单、"
    "接单 / 到场 / 维修完工、备件领用与安装、完工与维修复核、健康窗口评估与恢复、超时告警升级、心跳离线待办；"
    "⑦ 备件库存与领用的参与者为库管员与运维人员，用例包括备件与仓库建档、入库、按工单计划领料、退料、安装登记、盘点调整与冲正。"
    "鲁棒图把每个用例拆成边界（操作界面 / 扫描任务）、控制（存储过程）与实体（遥测、告警、工单、库存、流水），"
    "可以看到业务规则集中在控制对象上：状态机只允许合法流转、库存余额与流水必须同事务变化、复核通过不等于设备恢复。"
)
FIG_BLOCKS = [
    ("img", FIG / "01_③设备监控与故障工单_用例图.png", 8.0, "图 2-1 ③ 设备监控与故障工单用例图"),
    ("img", FIG / "03_③设备监控与故障工单_鲁棒图.png", 8.0, "图 2-2 ③ 设备监控与故障工单鲁棒图"),
    ("img", FIG / "02_⑦备件库存与领用管理_用例图.png", 8.0, "图 2-3 ⑦ 备件库存与领用用例图"),
    ("img", FIG / "04_⑦备件库存与领用管理_鲁棒图.png", 8.0, "图 2-4 ⑦ 备件库存与领用鲁棒图"),
]

NONFUNC = (
    "安全性方面：本模块的数据库账号按最小权限授权，只读岗位只有视图查询权、写入只能通过存储过程与受控接口；"
    "告警升级与心跳离线扫描使用独立的计划任务角色，避免与业务写角色混用；实测 7 次越权操作（改历史流水、删流水等）全部被拒。"
    "存储过程统一参数化调用，动态标识符只允许白名单匹配。"
    "完整性方面：实体完整性由主键与生成列唯一索引保证，例如工单主码 work_order_id、库存唯一键 (warehouse_id, spare_part_id)、"
    "“每桩至多一条未关闭离线待办”的 active_pile_id 唯一索引；参照完整性由物理外键与逻辑引用共同保证——工单引用告警为物理外键，"
    "遥测与告警中的 pile_id、gun_id 属跨模块引用，不建物理外键，改由 BEFORE INSERT 触发器校验设备存在与同站同桩关系；"
    f"用户定义完整性由 CHECK 约束表达状态枚举、数量非负与时间先后，本模块 10 张表共 {c_idx} 个索引对象、{c_fk} 组外键、{c_chk} 个 CHECK。"
    "并发与恢复方面：库存扣减使用行锁加 version_no 乐观锁，流水只能追加或冲正；遥测按月分区，缩小备份与查询的数据范围。"
)

CONCEPT = (
    "③ 的概念模型围绕“一次采集、一个告警、一张工单”建模：设备遥测（device_telemetry）与设备是多对一联系，一个采集样本可触发至多一条告警（可选外键 source_telemetry_id），"
    "一条告警可派发多张维修工单（保留每次派单记录），告警升级时进入升级通知队列（alarm_id + 等级唯一的审计队列）；"
    "为满足按月查询与分区裁剪，另设遥测的分区副本，与原表由触发器保持同步。"
    "⑦ 的概念模型是“仓库—备件—库存—流水—工单备件”：仓库与备件之间的 m:n 联系落为库存实体（含数量、锁定量与版本号），"
    "库存流水与库存、备件、仓库、工单都是多对一联系，冲正流水通过 related_transaction_id 自关联原流水；"
    "工单与备件之间的 m:n 联系落为工单备件表，携带计划、发放、安装、退回数量与使用状态。"
    "两个局部模型通过“工单”实体衔接：维修工单既是 ③ 的终点，也是 ⑦ 领用与退回的主体，这一点在合并全局 E-R 时作为相关实体处理。"
)
ER_BLOCKS = [
    ("img", FIG / "05_③设备监控与故障工单_局部ER图.png", 8.0, "图 3-1 ③ 设备监控与故障工单局部 E-R 图"),
    ("img", FIG / "06_⑦备件库存与领用管理_局部ER图.png", 8.0, "图 3-2 ⑦ 备件库存与领用局部 E-R 图"),
]

DETAIL = (
    "（1）逻辑结构设计。③ 共 5 张关系模式，设备遥测 device_telemetry（主码 telemetry_id）、遥测分区副本 device_telemetry_partitioned（主码 collect_time、pile_id、telemetry_id）、"
    "告警 alarm（主码 alarm_id，外码 source_telemetry_id → device_telemetry）、维修工单 maintenance_work_order（主码 work_order_id，外码 alarm_id → alarm）、"
    "告警升级通知 c_alarm_escalation_notification（主码 notification_id，唯一键 alarm_id + new_level）；"
    "⑦ 共 5 张关系模式，备件 spare_part（主码 spare_part_id，备件编码唯一）、仓库 warehouse（主码 warehouse_id）、库存 inventory（主码 inventory_id，唯一键 warehouse_id + spare_part_id）、"
    "库存流水 inventory_transaction（主码 transaction_id，流水号唯一，冲正对 related_transaction_id + transaction_type 唯一）、工单备件 work_order_part（主码 work_order_part_id，唯一键 work_order_id + spare_part_id + warehouse_id）。"
    "范式判定按“声明键 + 业务规则 + 生成列表达式”三类函数依赖进行：⑦ 五张表均满足 3NF；"
    "③ 中 alarm 与 device_telemetry 保存的 pile_id 由枪编号唯一确定（gun_id → pile_id），属同母体冗余；遥测分区副本因分区要求每个唯一键都含分区列 collect_time，"
    "其主码是含多余属性的超码，严格判定不满足 2NF。上述冗余均给出规范化方案与保留原因：去掉 pile_id 可由枪连接得到，但分区与按桩聚合都需要它，故保留并在关系模式说明中标注。"
    "（2）物理结构设计。全部使用 InnoDB、utf8mb4，会话时区统一为 +08:00。device_telemetry_partitioned 按 collect_time 按月 RANGE 分区、再按 pile_id HASH 子分区，共 120 个分区，"
    "由 device_telemetry 的 AFTER INSERT / UPDATE / DELETE 触发器同步；遥测表与告警表按 (pile_id, collect_time)、(alarm_status, occur_time) 等组合索引支持看板查询；"
    "库存表唯一键兼作查询索引，流水表按 (work_order_id, occurred_at) 建组合索引；工单备件表按 work_order_id 建索引。"
    "（3）SQL 代码与视图。业务查询位于 sql/C/06_business_queries.sql（Q01–Q06：告警压力、工单响应与维修耗时、异常遥测、活动工单未闭合备件、可用库存、库存周转），"
    "等价双实现位于 sql/C/16_query_alternatives.sql（C01–C06 各两写法，逐列逐行比对一致并保存 EXPLAIN ANALYZE 计划）。"
    "视图 6 个：v_c_alarm_board（告警看板）、v_c_device_health_24h（设备 24 小时健康）、v_c_work_order_queue（工单队列）、v_c_inventory_available（可用库存）、"
    "v_c_inventory_turnover_30d（30 天周转）、v_c_work_order_part_reconciliation（工单备件对账）。"
    "（4）存储过程与触发器。存储过程 16 个：遥测接入、派单、工单流转、取消工单、完工复核、告警恢复评估、设备恢复评估、超时告警升级扫描、心跳离线扫描（③ 共 9 个），"
    "入库、计划领料、领料、退料、安装登记、盘点调整、冲正（⑦ 共 7 个）；触发器 11 个：遥测设备校验与分区同步 4 个、告警设备校验与状态机 2 个、工单状态机 1 个、"
    "库存流水不可改删与一致性 3 个、工单备件数量校验 1 个。"
    "（5）关键业务规则与验证。健康恢复判定为“维修复核通过后或最近一次异常之后，连续健康区间至少 3 条且跨度 ≥ 10 分钟，出现异常重新计时”；"
    "复核通过只改复核状态，设备是否可开单由恢复评估过程控制。验证包括 verify_c_operations 18 项、4 项完整回滚证明、7 次越权全部被拒、两轮定时扫描各识别 41 个超时桩、"
    "单测补齐连续分钟采集与异常后重新计时用例、库存余额 5 条与流水 8 条对账一致。"
)
SHOTS = [
    ("img", SHOT / "S06_C_04_派单成功_已受理.png", 9.5, "图 3-3 告警派单成功（告警 51 → 工单 CWO-91f3926371d24bcf）"),
    ("img", SHOT / "S07_C_02_库存流水.png", 9.5, "图 3-4 备件库存流水"),
]

ENGMGT = (
    "本模块开发在 GitHub 仓库的 feature/c-upload 分支上进行，按“一个交付一个提交”推送，并通过 Pull Request 合入 dev。"
    "每次提交前先跑 pytest 与 sql/C 下的验证脚本，把结果、执行计划与截图留在 docs/verification 的对应目录，做到材料与代码同仓留证。"
    "sql/C 目录按 01_schema、02_triggers、03_procedures、04_views、06_business_queries、07_verify、16_query_alternatives 顺序编号，由统一安装脚本按序引用。"
    "组长在 PR #42 评审中提出健康确认窗口与联合验收冲突两项问题，本人按意见修改规则、补测试并更新联合验收用例后重新提交。"
)

RISK = (
    "本模块的主要风险有：① 遥测数据量大，单表增长会导致查询与备份变慢——控制手段是按月 RANGE 分区、按桩 HASH 子分区，并对历史分区做归档策略，同时用质量标记 quality_flag 过滤无效样本；"
    "② 库存并发扣减可能超卖——控制手段是事务内先按 (warehouse_id, spare_part_id) 加行锁、配合 version_no 乐观锁，且余额只能由存储过程修改，直接 UPDATE 库存会被拒绝；"
    "③ 历史流水被篡改或删除——控制手段是触发器禁止 UPDATE/DELETE，更正只能新增冲正流水（related_transaction_id 唯一，防止重复冲正），并保留操作人 operator_id；"
    "④ 越权与注入——最小权限账号、计划任务专用角色、存储过程参数化调用、动态标识符白名单，7 次越权测试全部被拒；"
    "⑤ 工单状态被绕过流程改写——BEFORE UPDATE 触发器校验状态机与字段配对，非法流转直接 SIGNAL 报错并回滚；"
    "⑥ 故障恢复判断失真——健康窗口规则明确“复核不等于恢复”，异常后重新计时，并有连续分钟采集与异常后重新计时测试覆盖；"
    "⑦ 数据恢复——按日完整备份 + 增量日志，配套备份前预检与恢复后校验脚本，恢复后逐表核对行数与关键约束。"
)

OPS = (
    "运维与优化以存储过程、触发器和视图为主：定时任务调用 sp_c_scan_alarm_escalations 与 sp_c_scan_heartbeat_offline 扫描超时告警与失联设备，"
    "两轮实测各识别 41 个超时桩且重复执行不会重复入队（唯一键 alarm_id + new_level、active_pile_id 保证幂等）；"
    "告警升级通知只入队不冒充送达，避免“已发送”误判。工单从派单到复核全部通过 sp_c_* 过程流转，过程在同事务内写状态与状态日志，失败整体回滚（4 项完整回滚证明）。"
    "触发器承担三类不可绕过的约束：遥测与告警的设备校验、状态机只允许合法流转、库存流水不可改删且与余额一致；"
    "视图 v_c_alarm_board、v_c_device_health_24h、v_c_inventory_available 等把看板需要的聚合与过滤固化下来，运营页面只读视图，减少复杂联表与重复计算。"
    "性能方面，用 EXPLAIN ANALYZE 比较等价写法（如相关子查询与 JOIN 聚合、EXISTS 与半连接），保留更优写法并记录计划；"
    "遥测分区表把查询裁剪到目标月份，减少扫描行数；对高选择性的组合索引（(pile_id, collect_time)、(work_order_id, occurred_at)）按查询模式设计，避免在低选择性列上单独建索引。"
    "运维上保留 scripts/verify_c_queries.py 与 verify_c_operations 作为回归脚本，结构或规则变更后重跑即可确认没有破坏既有约束。"
)

for ri, blocks in (
    (9, [("p", OVERVIEW)]),
    (10, [("p", TASK)]),
    (11, [("p", COLLAB)]),
    (13, [("p", REQ)] + FIG_BLOCKS),
    (14, [("p", NONFUNC)]),
    (15, [("p", CONCEPT)] + ER_BLOCKS),
    (17, [("p", DETAIL)] + SHOTS),
    (19, [("p", ENGMGT)]),
    (20, [("p", RISK)]),
    (21, [("p", OPS)]),
):
    set_cell(rows[ri].cells[1], blocks)

OUT.parent.mkdir(parents=True, exist_ok=True)
d.save(str(OUT))
print("saved", OUT)
print("chars:", {k: len(v) for k, v in
                  dict(overview=OVERVIEW, task=TASK, collab=COLLAB, req=REQ, nonfunc=NONFUNC,
                       concept=CONCEPT, detail=DETAIL, engmgt=ENGMGT, risk=RISK, ops=OPS).items()})
print("c line stats: tables", len(C_TABLES), "fields", c3_fields + c7_fields, "idx", c_idx, "fk", c_fk, "chk", c_chk)

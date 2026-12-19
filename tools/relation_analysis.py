# -*- coding: utf-8 -*-
"""关系模式及范式分析的语义知识库。

这里只记录“由业务规则或 DDL 明确给出、可对照仓库脚本核实”的非平凡函数依赖、
派生列、时点快照与多态引用。未列出的关系模式只使用声明键（主码/唯一键）给出的依赖，
判定时按 tools/build_relation_schema.py 的口径说明其边界，不冒称已证明全部业务 FD。
"""

from __future__ import annotations

SITE_DUP = "同站/同母体冗余"
GENERATED = "物化生成列"
DERIVED = "应用层派生列"
CONDITIONAL = "条件依赖"

# 表 -> [(左部, 右部, 类别, 依据)]
FD_RULES: dict[str, list[tuple[tuple[str, ...], tuple[str, ...], str, str]]] = {
    # ① 场站与充电设施
    "charging_gun": [
        (("pile_id",), ("station_id",), SITE_DUP,
         "枪属于唯一桩、桩属于唯一场站；保留 station_id 支撑 (pile_id, station_id)、(parking_space_id, station_id) 两组复合外键"),
        (("parking_space_id",), ("station_id",), SITE_DUP, "一枪绑定一个车位（唯一键 uk_gun_space），车位属于唯一场站"),
    ],
    "equipment_outage_plan": [
        (("gun_id",), ("station_id",), SITE_DUP, "枪所属场站唯一，保留用于 (gun_id, station_id) 复合外键"),
    ],
    "equipment_status_log": [
        (("gun_id",), ("pile_id",), SITE_DUP, "枪属于唯一桩，状态变更日志同时记录桩编号便于按桩查询"),
    ],
    # ② 充电订单与计费
    "charging_order": [
        (("vehicle_id",), ("user_id",), SITE_DUP, "车辆属于唯一车主，订单冗余车主编号用于权限过滤与计费归属"),
        (("state", "gun_id"), ("active_gun_id",), GENERATED, "STORED 生成列：state='ACTIVE' 时取 gun_id，否则 NULL，用于“一枪至多一个进行中订单”唯一索引"),
    ],
    "order_fee_detail": [
        (("kwh", "energy_price"), ("energy_amount",), DERIVED, "分段电费 = 电量 × 分时电价，由计费过程按快照单价写入"),
        (("service_units", "service_price"), ("service_amount",), DERIVED, "分段服务费 = 计量单位数 × 服务单价，由计费过程写入"),
    ],
    # ③ 设备监控与故障工单
    "alarm": [
        (("gun_id",), ("pile_id",), SITE_DUP, "枪属于唯一桩，告警同时记录桩编号用于按桩聚合"),
        (("source_telemetry_id",), ("pile_id", "gun_id"), SITE_DUP, "告警由遥测样本派生，设备编号取自该样本"),
    ],
    "device_telemetry": [
        (("gun_id",), ("pile_id",), SITE_DUP, "枪属于唯一桩，遥测样本同时记录桩编号用于分区与按桩聚合"),
    ],
    "device_telemetry_partitioned": [
        (("gun_id",), ("pile_id",), SITE_DUP, "同 device_telemetry：枪属于唯一桩"),
        (("telemetry_id",), ("gun_id", "collect_time", "voltage", "current", "power", "module_temp",
                             "offline_duration_sec", "fault_code", "quality_flag"), GENERATED + "/副本",
         "该表是 device_telemetry 的物理分区副本，telemetry_id 仍唯一标识一条样本（来源表主码），"
         "但 MySQL 分区要求每个唯一键都含分区列，声明主码为 (collect_time, pile_id, telemetry_id)"),
    ],
    # ④ 用户与会员运营
    "fleet_quota_record": [
        (("fleet_id",), ("enterprise_id",), SITE_DUP, "车队属于唯一企业，额度记录同时保存企业编号便于按企业统计"),
    ],
    "coupon": [
        (("locked_order_id",), ("user_id",), CONDITIONAL, "锁单后券的用户必须等于订单的车主（CHECK 与核销过程保证）；locked_order_id 为 NULL 时不构成依赖"),
    ],
    # ⑤ 结算与对账
    "settlement_statement": [
        (("station_id",), ("operator_id",), SITE_DUP, "场站属于唯一运营商；结算单同时保存运营商与场站用于唯一键 (operator_id, station_id, period_start, period_end)"),
        (("total_kwh", "total_electricity_fee", "total_service_fee", "total_discount_amount", "total_refund_amount",
          "total_adjustment_amount"), ("electricity_share_amount", "service_share_amount", "platform_service_fee",
                                       "payable_amount"), DERIVED,
         "分成率与汇总金额按期初配置快照与明细汇总写入，用于防止费率调整后重算历史账单"),
    ],
    "settlement_detail": [
        (("payment_id",), ("order_id",), CONDITIONAL, "支付属于唯一订单；仅 detail_type='PAYMENT' 的行成立"),
        (("refund_id",), ("payment_id", "order_id"), CONDITIONAL, "退款属于唯一支付、支付属于唯一订单；仅 detail_type='REFUND' 的行成立"),
        (("detail_type", "order_id"), ("base_order_id",), GENERATED, "STORED 生成列：仅基础订单行取 order_id，用于“同一订单只入账一次”唯一索引"),
    ],
    "reconciliation_difference": [
        (("adjustment_detail_id",), ("settlement_id", "order_id"), CONDITIONAL, "调整明细属于唯一结算单与订单；仅调整类差异成立"),
        (("actual_value", "expected_value"), ("difference_value",), GENERATED, "STORED 生成列：difference_value = actual_value - expected_value"),
    ],
    "invoice_record": [
        (("original_invoice_id",), ("settlement_id",), CONDITIONAL, "红冲发票必须回指同一结算单的原票（过程校验）；origf 为 NULL 时不构成依赖"),
    ],
    # ⑥ 预约排队与到站
    "charging_reservation": [
        (("gun_id",), ("station_id",), SITE_DUP, "枪所属场站唯一，保留用于 (gun_id, station_id) 复合外键"),
        (("vehicle_id",), ("user_id",), SITE_DUP, "车辆属于唯一车主，预约同时记录车主便于权限校验"),
    ],
    "queue_record": [
        (("gun_id",), ("station_id",), SITE_DUP, "枪所属场站唯一，排队号按 (station_id, queue_date, ticket_no) 唯一"),
        (("vehicle_id",), ("user_id",), SITE_DUP, "车辆属于唯一车主"),
        (("joined_at",), ("queue_date",), GENERATED, "STORED 生成列：queue_date = DATE(joined_at)"),
        (("status", "user_id"), ("active_user_id",), GENERATED, "STORED 生成列：等待/叫号/到场状态取 user_id，用于“同一用户同一时刻仅一个有效排队号”唯一索引"),
    ],
    "arrival_checkin": [
        (("gun_id",), ("station_id",), SITE_DUP, "枪所属场站唯一，保留用于 (gun_id, station_id) 复合外键"),
        (("vehicle_id",), ("user_id",), SITE_DUP, "车辆属于唯一车主"),
    ],
    "parking_occupancy": [
        (("gun_id",), ("station_id",), SITE_DUP, "枪所属场站唯一"),
        (("parking_space_id",), ("station_id",), SITE_DUP, "车位所属场站唯一，保留用于 (parking_space_id, station_id) 复合外键"),
        (("vehicle_id",), ("user_id",), SITE_DUP, "车辆属于唯一车主"),
        (("released_at", "parking_space_id"), ("active_space_id",), GENERATED, "STORED 生成列：未释放时取车位编号，用于“一个车位同时只被一次占用”唯一索引"),
        (("released_at", "vehicle_id"), ("active_vehicle_id",), GENERATED, "STORED 生成列：未释放时取车辆编号，用于“一辆车同时只占一个车位”唯一索引"),
    ],
    # ⑦ 备件库存与领用
    "equipment_offline_task": [
        (("closed_at", "pile_id"), ("active_pile_id",), GENERATED, "STORED 生成列：未关闭时取 pile_id，用于“每桩至多一条待办”唯一索引"),
    ],
    # ⑧ 公告通知
    "station_notice": [
        (("related_outage_plan_id",), ("station_id",), CONDITIONAL, "停运公告引用停运计划时，站点取自该计划；非停运公告不构成依赖"),
    ],
    "notice_recipient": [
        (("reservation_id",), ("user_id", "vehicle_id"), CONDITIONAL, "接收人来自预约时取其预约用户与车辆（接收人快照，后续改约不改写）"),
        (("queue_id",), ("user_id", "vehicle_id"), CONDITIONAL, "接收人来自排队记录时取其用户与车辆（接收人快照）"),
    ],
    # 公共 / dev 增量
    "customer_request": [
        (("kind", "status", "order_id"), ("invoice_order_id",), GENERATED, "STORED 生成列：非驳回的开票申请取 order_id，用于“同一订单仅一条有效开票申请”唯一索引"),
        (("kind", "order_id"), ("rated_order_id",), GENERATED, "STORED 生成列：评价申请取 order_id，用于“同一订单仅一条评价申请”唯一索引"),
    ],
    "fleet_application": [
        (("vehicle_id",), ("user_id",), SITE_DUP, "车辆属于唯一车主，入队申请同时记录用车人便于校验"),
        (("status", "vehicle_id"), ("pending_vehicle_id",), GENERATED, "STORED 生成列：待审申请取 vehicle_id，用于“同一车辆仅一条待审入队申请”唯一索引"),
    ],
    "service_application": [
        (("pile_id",), ("station_id",), CONDITIONAL, "移机申请同时填桩与站（CHECK 约束配对），桩所属场站唯一"),
        (("kind", "status", "station_id"), ("pending_station",), GENERATED, "STORED 生成列：待审调价申请取 station_id，保证同一场站仅一条待审调价"),
        (("kind", "status", "reconciliation_id"), ("corporate_bill",), GENERATED, "STORED 生成列：未驳回的对公申请取 reconciliation_id，保证同一月结仅一条有效申请"),
    ],
    "settlement_adjustment_request": [
        (("status", "difference_id"), ("pending_difference_id",), GENERATED, "STORED 生成列：待审申请取 difference_id，保证同一差异仅一笔待审调整"),
    ],
}

# 表 -> [(列组, 说明)]：时点快照 / 当前余额 / 版本副本，属“存储转储”，不产生表内 FD
SNAPSHOT_NOTES: dict[str, list[tuple[tuple[str, ...], str]]] = {
    "order_fee_detail": [(("energy_price", "service_price", "service_basis", "service_units"),
                          "费率与计量方式的时点快照：费率发布新版本后旧订单不重算")],
    "settlement_detail": [(("charging_kwh", "electricity_fee", "service_fee", "minimum_fee_adjustment",
                            "discount_amount", "refund_amount", "adjustment_amount", "electricity_share_amount",
                            "service_share_amount", "platform_service_fee", "payable_amount"),
                           "结算时点的费用与分成结果快照，来源为订单、支付、退款与结算单分成率")],
    "settlement_statement": [(("electricity_share_rate", "service_share_rate", "platform_fee_rate", "operator_discount_rate"),
                              "结算单生成时点的分成配置快照")],
    "charging_order": [(("total_kwh", "gross_amount", "discount_amount"), "订单完成时按计费过程写入的汇总值")],
    "inventory": [(("quantity", "locked_quantity", "version_no"), "当前库存余额与并发版本号，历史以 inventory_transaction 流水为准")],
    "user": [(("balance",), "当前账户余额，资金变动以 payment_record / refund_record 为准")],
    "vehicle": [(("battery_capacity_kwh", "max_charging_power_kw", "fast_charge_supported"), "车辆登记参数快照")],
    "notice_revision": [(("title", "content"), "公告每一版本的正文副本，与 station_notice 当前正文不必相同")],
    "promotion": [(("discount_type", "discount_value", "minimum_spend", "max_discount_amount", "applicability_scope",
                    "total_quantity", "per_user_limit"), "活动规则参数，发券与试算时按当时配置执行")],
    "settlement_evidence": [(("evidence_version",), "结算单凭证版本号的副本，凭证按版本追加")],
    "console_session": [(("auth_version",), "登录时账号 auth_version 的副本，用于口令或角色变更后使旧会话失效")],
    "service_application": [(("tariff_snapshot",), "调价申请提交时的费率快照（JSON）")],
    "reconciliation_difference": [(("expected_value", "actual_value"), "差异发现时点的系统预期值与实际值")],
    "customer_request": [(("invoice_no", "invoice_amount"), "开票处理结果快照")],
    "fleet_reconciliation": [(("order_count", "payable_amount", "paid_amount", "refund_amount", "summary_hash"),
                              "企业月结时点的汇总快照与摘要")],
}

# 表 -> 多态引用说明（写在“外码及参照关系”中）
POLYMORPHIC: dict[str, str] = {
    "charging_order": "`admission_id` 随 `channel` 变化（DIRECT 渠道无资格编号，RESERVATION/QUEUE 渠道引用对应资格），属多态逻辑引用，不建物理外键",
    "settlement_detail": "`order_id` / `payment_id` / `refund_id` 按 `detail_type` 取其一（订单、支付、退款、调整），三列均为可空物理外键",
    "console_security_event": "`object_id` 按 `object_type` 解释为账号、会话、订单等标识",
    "notice_recipient": "`reservation_id` / `queue_id` 按 `recipient_reason` 取其一，均可空",
    "service_application": "按 `kind` 分别引用场站、桩、订单、月结与费率规则，未命中的引用列为空（CHECK 约束配对）",
    "customer_request": "按 `kind` 引用 `order_id` 或 `fleet_id`（CHECK 约束配对）",
    "fleet_quota_record": "按 `quota_scope` 分别取企业、车队或车辆编号",
    "equipment_outage_plan": "`gun_id` 可空：空值表示整站停运，非空表示单枪停运",
}

# 1NF 仍需说明的非原子列（大文本 / JSON）
NON_ATOMIC_NOTES: dict[str, str] = {
    "console_security_event": "`details` 为 JSON：保存本次请求的补充上下文，不参与键、连接与筛选条件，按整体读写；如严格执行 1NF，应拆为事件明细表 `(event_id, key, value)`",
    "service_application": "`tariff_snapshot` 为 JSON：保存调价申请提交时的费率快照，只整体读取与留证；如严格执行 1NF，应拆为费率快照明细表，或改为引用 tariff_rule / tariff_band 的历史版本",
    "station_notice": "`content` 为 TEXT：公告正文是单个纯文本属性，作整体读写，不拆句，满足原子性",
    "notice_revision": "`content` 为 TEXT：版本正文副本，同 station_notice",
    "promotion": "`description` 为 TEXT：活动说明，作整体读写",
}

# 表的补充说明（写在“冗余与规范化说明”）
EXTRA_NOTES: dict[str, str] = {
    "charging_gun": "严格判定：`gun_id → pile_id → station_id` 构成传递依赖，同时 `station_id` 只依赖于候选码 `(pile_id, gun_no)` 的真子集 `pile_id`，"
                    "故该关系模式不满足 2NF、也不满足 3NF，属同站冗余的连带结果。规范化方案：去掉 `station_id`，只保留 `pile_id → charging_pile`，"
                    "同站性由 `charging_pile.station_id` 连接得到；另可取消 `parking_space_id` 的唯一约束，改用占位表维护车位占用。"
                    "保留原因：`(pile_id, station_id)` 与 `(parking_space_id, station_id)` 两组复合外键可在存储引擎层直接阻止"
                    "“枪与桩不同站、枪与车位不同站”，不必靠触发器逐次校验。",
    "meter_reading": "组合主码 `(order_id, read_at)`，非主属性只有 `cumulative_kwh`，由两者整体决定；不存在只依赖 `order_id` 或只依赖 `read_at` 的属性。",
    "promotion_station": "联系表，主码即两个外码的组合，属性 `created_at` 依赖整个主码，无部分依赖。",
    "device_telemetry_partitioned": "按关系理论判定：若承认 `telemetry_id` 唯一标识一条样本，则 `telemetry_id` 是候选码，声明主码 "
                                    "`(collect_time, pile_id, telemetry_id)` 是含多余属性的超码，且存在非主属性对 `telemetry_id` 的依赖——"
                                    "严格判定不满足 2NF。原因：MySQL 分区表要求每个唯一键都包含分区列 `collect_time`（必要时加 `pile_id`）。"
                                    "规范化方案：业务口径以 `device_telemetry`（主码 `telemetry_id`，满足 3NF）为准，分区副本表只做时间范围查询；"
                                    "如需在数据库内保留唯一性，可加触发器或由写入过程保证。",
    "fleet_vehicle": "`status` 与 `left_at` 由 CHECK 约束配对（未退队 ⇒ ACTIVE），属列间一致性约束而非函数依赖。",
    "console_account": "dev 增量新增 `owner_id`、`enterprise_id`，扩展 CHECK 使角色 OWNER / ENTERPRISE 必须绑定对应主体；两列各带唯一键，"
                       "均是候选码（含可空列，SQL 唯一键允许多个 NULL），并由触发器 `trg_account_subject` 禁止改写。",
    "settlement_detail": "`payable_amount` 等金额由计费结果、分成率与明细类型计算，属派生汇总；`base_order_id` 为生成列，兼作“同一订单只入账一次”的唯一索引。",
    "reconciliation_difference": "`difference_value` 为生成列，等价于冗余一列“实际值 − 预期值”，换取按差异金额排序与筛选的索引能力。",
    "charging_order": "`active_gun_id` 为生成列，用于唯一索引 `uq_one_active_order_per_gun`；订单汇总列（`total_kwh`、`gross_amount`、`discount_amount`）与明细 `order_fee_detail` 可能不一致时以明细为准，由计费过程同事务写入。",
    "user": "`balance` 为账户余额（当前值），资金流水在 `payment_record` / `refund_record`，属受控反规范化；若严格规范化可只保留流水并视图汇总。",
    "inventory": "`quantity`、`locked_quantity` 为余额（当前值），历史在 `inventory_transaction`；`version_no` 为乐观锁版本，"
                 "余额与流水一致性由存储过程在同事务内维护，未做纯推导视图以免并发写入时全表聚合。",
    "queue_record": "`queue_date`、`active_user_id` 为生成列，用于业务唯一索引；`ticket_no` 由过程按场站与日期顺序发号。",
    "parking_occupancy": "`active_space_id`、`active_vehicle_id` 为生成列，用于“一车位一次占用、一车一次占用”唯一索引。",
    "equipment_offline_task": "`active_pile_id` 为生成列，用于“每桩至多一条未关闭待办”唯一索引。",
    "equipment_change_request": "申请人与复核人为主码之外的普通属性，未建外键（早期脚本未关联运营账号表），由服务层校验；不影响键结构。",
    "arrival_checkin": "`created_at` 与预约、排队的创建时间同名不同义，不构成跨表函数依赖；来源信息（`reservation_id`、`queue_id`）为可空引用。",
    "notice_recipient": "重复出现的 `user_id`、`vehicle_id` 是发送时刻的接收人快照：公告发出后再改约、换车，不应改写历史接收人。",
    "alarm": "`source_telemetry_id` 为可空外键：人工补录的告警没有来源样本，此时 `pile_id`、`gun_id` 不再由样本推导。",
}

# dev 增量 7 张新表的列（与仓库脚本一致；快照尚未含这些表时用于独立成节）
DEV_TABLES: dict[str, dict[str, object]] = {
    "customer_request": {
        "source": "sql/web/03_customer_access.sql",
        "columns": ["request_id", "account_id", "kind", "order_id", "fleet_id", "rating", "content", "status",
                    "created_at", "handled_by", "handled_at", "reply", "invoice_no", "invoice_amount",
                    "invoice_order_id", "rated_order_id"],
        "pk": ["request_id"],
        "unique": [("invoice_no",), ("invoice_order_id",), ("rated_order_id",)],
        "fk": [(["account_id"], "console_account.account_id"), (["handled_by"], "console_account.account_id"),
               (["order_id"], "charging_order.order_id"), (["fleet_id"], "fleet.fleet_id")],
        "desc": "车主/企业服务申请（开票、投诉、评价、价格）",
    },
    "fleet_application": {
        "source": "sql/web/03_customer_access.sql",
        "columns": ["application_id", "fleet_id", "vehicle_id", "user_id", "applied_at", "status", "handled_at",
                    "handled_by", "pending_vehicle_id"],
        "pk": ["application_id"],
        "unique": [("pending_vehicle_id",)],
        "fk": [(["fleet_id"], "fleet.fleet_id"), (["vehicle_id"], "vehicle.vehicle_id"),
               (["user_id"], "user.user_id"), (["handled_by"], "console_account.account_id")],
        "desc": "车队入队申请",
    },
    "fleet_reconciliation": {
        "source": "sql/web/03_customer_access.sql",
        "columns": ["reconciliation_id", "fleet_id", "month_start", "account_id", "confirmed_at", "order_count",
                    "payable_amount", "paid_amount", "refund_amount", "summary_hash"],
        "pk": ["reconciliation_id"],
        "unique": [("fleet_id", "month_start", "summary_hash")],
        "fk": [(["fleet_id"], "fleet.fleet_id"), (["account_id"], "console_account.account_id")],
        "desc": "企业月结对账（车队—月份—摘要唯一）",
    },
    "service_application": {
        "source": "sql/web/04_service_applications.sql",
        "columns": ["application_id", "kind", "applicant_id", "created_at", "station_id", "pile_id", "order_id",
                    "reconciliation_id", "tariff_snapshot", "reason", "status", "reviewer_id", "reviewed_at",
                    "conclusion", "rule_id", "pending_station", "corporate_bill"],
        "pk": ["application_id"],
        "unique": [("rule_id",), ("pending_station",), ("corporate_bill",)],
        "fk": [(["applicant_id"], "console_account.account_id"), (["reviewer_id"], "console_account.account_id"),
               (["station_id"], "station.station_id"), (["pile_id"], "charging_pile.pile_id"),
               (["order_id"], "charging_order.order_id"),
               (["reconciliation_id"], "fleet_reconciliation.reconciliation_id"),
               (["rule_id"], "tariff_rule.rule_id")],
        "desc": "平台服务申请审批（调价、改造、移机、退役、退款、开票申诉、对公申请）",
    },
    "settlement_evidence": {
        "source": "sql/D/09_settlement_evidence.sql",
        "columns": ["evidence_id", "settlement_id", "evidence_version", "party", "signer", "evidence_reference",
                    "signed_at", "decision", "recorded_by", "recorded_at"],
        "pk": ["evidence_id"],
        "unique": [("settlement_id", "party", "evidence_reference")],
        "fk": [(["settlement_id"], "settlement_statement.settlement_id"),
               (["recorded_by"], "console_account.account_id")],
        "desc": "结算单双方签署凭证，保留历次结论",
    },
    "settlement_adjustment_request": {
        "source": "sql/D/10_settlement_review.sql",
        "columns": ["request_id", "difference_id", "target_settlement_id", "adjustment_amount", "description",
                    "effective_at", "submitted_by", "submitted_at", "status", "reviewed_by", "reviewed_at",
                    "review_note", "pending_difference_id"],
        "pk": ["request_id"],
        "unique": [("pending_difference_id",)],
        "fk": [(["difference_id"], "reconciliation_difference.difference_id"),
               (["target_settlement_id"], "settlement_statement.settlement_id"),
               (["submitted_by"], "console_account.account_id"),
               (["reviewed_by"], "console_account.account_id")],
        "desc": "结算调整申请与审批",
    },
    "settlement_comparison": {
        "source": "sql/D/10_settlement_review.sql",
        "columns": ["comparison_id", "settlement_detail_id", "source_reference", "metric", "segment_start",
                    "system_value", "external_value", "difference_id", "recorded_by", "recorded_at"],
        "pk": ["comparison_id"],
        "unique": [("settlement_detail_id", "source_reference", "metric"), ("difference_id",)],
        "fk": [(["settlement_detail_id"], "settlement_detail.settlement_detail_id"),
               (["difference_id"], "reconciliation_difference.difference_id"),
               (["recorded_by"], "console_account.account_id")],
        "desc": "外部账单逐笔比对（系统值 / 外部值 / 差异）",
    },
}

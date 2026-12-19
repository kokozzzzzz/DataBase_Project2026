# 01 数据字典（统一物理数据字典，2026-12-19）

## 内容

- `八条业务线统一物理数据字典_MySQL8.4.13_20261219.xlsx`：本目录主文件，工作簿含 说明/汇总/数据字典/实体清单/关系清单/约束与索引/dev增量说明 7 个工作表。
- `schema_snapshot_charging_platform_d_verify_20261219_88.json`：生成本字典所用的只读元数据快照（`tools/export_schema_snapshot.py` 导出，不含业务明细）。

## 当前口径（必须与其他材料保持一致）

| 项目 | 数量 |
|---|---|
| 基表 | 63 张 |
| 字段 | 648 个 |
| 视图 / 存储过程 / 触发器 | 29 / 39 / 37 |
| 索引对象 / 物理外键 / CHECK | 259 / 129 / 160 |
| 物理外键 | 129 组 |
| 逻辑引用（非物理外键） | 8 组 |
| 索引/主键对象 | 259 个；CHECK 约束 160 个 |
| 本版依据 | `schema_snapshot_charging_platform_d_verify_20261219_88.json`（最终演示库 charging_platform_d_verify_20261219_88，dev 增量已包含；工作库 charging_platform 未迁移） |

## dev 增量（已包含在最终演示库，工作库未迁移）

| 来源脚本 | 对象 | 动作 | 说明 |
|---|---|---|---|
| sql/web/03_customer_access.sql | console_account | ALTER TABLE 新增列 | owner_id, enterprise_id（角色约束扩展 OWNER/ENTERPRISE） |
| sql/web/03_customer_access.sql | fleet_vehicle | ALTER TABLE 新增列 | card_no, card_issued_at, card_disabled_at |
| sql/web/03_customer_access.sql | customer_request | CREATE TABLE | 车主/企业服务申请（申诉、开票、评价、价格）；16 个字段 |
| sql/web/03_customer_access.sql | fleet_application | CREATE TABLE | 车队入队申请；9 个字段 |
| sql/web/03_customer_access.sql | fleet_reconciliation | CREATE TABLE | 企业月结对账；10 个字段 |
| sql/web/03_customer_access.sql | trg_account_subject | CREATE TRIGGER | 禁止修改账号的 owner_id/enterprise_id |
| sql/web/04_service_applications.sql | service_application | CREATE TABLE | 平台服务申请审批（调价/改造/移机/退役/退款/开票申诉/对公申请）；17 个字段 |
| sql/web/04_service_applications.sql | v_station_capacity | CREATE VIEW | 场站容量：车位数/桩数/枪数 |
| sql/web/04_service_applications.sql | v_payment_refunds | CREATE VIEW | 支付与退款汇总及退款状态 |
| sql/web/04_service_applications.sql | v_charge_review | CREATE VIEW | 待复核订单与最后读数 |
| sql/D/08_promotion_review.sql | promotion | ALTER TABLE 新增列 | approval_status, submitted_by, reviewed_by, review_reason 及审核 CHECK |
| sql/D/09_settlement_evidence.sql | settlement_statement | ALTER TABLE 新增列 | evidence_version, evidence_from |
| sql/D/09_settlement_evidence.sql | settlement_evidence | CREATE TABLE | 结算双方签署凭证；10 个字段 |
| sql/D/10_settlement_review.sql | settlement_adjustment_request | CREATE TABLE | 结算调整申请与审批；13 个字段 |
| sql/D/10_settlement_review.sql | settlement_comparison | CREATE TABLE | 外部账单逐笔比对；10 个字段 |
| sql/D/10_settlement_review.sql | trg_settlement_review_once | CREATE TRIGGER | 禁止已审核申请再次改写（返回1644） |

> 最终演示库 charging_platform_d_verify_20261219_88 由 `sql/00_prepare_demo.sql` 全量安装（含 dev 增量），本字典按该库快照导出；工作库 charging_platform 仍为迁移前结构，迁移后按同样步骤重导即可。

## 如何重建

```powershell
# 1) 导出最终演示库元数据快照（只读；口令放在 .demo-local/db-admin.env 或用环境变量）
python tools/export_schema_snapshot_schema.py --schema charging_platform_d_verify_20261219_88 --output docs/materials/01_数据字典/schema_snapshot_charging_platform_d_verify_20261219_88.json
# 2) 生成统一物理数据字典（自动优先使用最终演示库快照）
python tools/build_unified_dictionary.py
```

## 说明

- 业务释义与中文名沿用各模块字典（B 第二天物理字典、A ⑥⑧、C ③⑦、D ④⑤）并补充支持表与认证表；结构字段（类型、NULL、默认值、主外键、唯一键、生成列）以实际 `information_schema` 为准。
- 单列“唯一”列只表示单列唯一键；组合唯一键在“约束与索引”表列明。
- C 设备编号与 `charging_order.admission_id` 等逻辑引用不建物理外键，在“关系清单”中单独标注。
- 敏感字段只标注字段名，不抽取真实业务值作示例。
- 本文件不包含视图/过程/触发器清单与测试数据明细，见 `docs/materials` 其他材料与 `sql/` 目录。
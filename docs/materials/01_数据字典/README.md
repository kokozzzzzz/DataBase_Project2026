# 01 数据字典（统一物理数据字典，2026-12-19）

## 内容

- `八条业务线统一物理数据字典_MySQL8.4.13_20261219.xlsx`：本目录主文件，工作簿含 说明/汇总/数据字典/实体清单/关系清单/约束与索引/dev增量说明 7 个工作表。
- `schema_snapshot_charging_platform_20261219.json`：生成本字典所用的只读元数据快照（`tools/export_schema_snapshot.py` 导出，不含业务明细）。

## 当前口径（必须与其他材料保持一致）

| 项目 | 数量 |
|---|---|
| 当前主库基表 | 56 张 |
| 当前主库基表字段 | 552 个 |
| 构成 | 51 张业务表（509 字段）+ 2 张 C 技术支持表（18 字段）+ 3 张运营认证表（25 字段） |
| 物理外键 | 99 组 |
| 逻辑引用（非物理外键） | 8 组 |
| 索引/主键对象 | 211 个；CHECK 约束 139 个 |
| 最终 dev 安装增量（未迁移） | +7 表 / +11 列（+96 字段）→ 63 表 / 648 字段（以迁移后实际元数据为准） |

## dev 增量（当前主库未包含）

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

> 08 结算对账实验记录中的隔离实测库为 59 张基表（当时已含 3 张结算新增表，未含 03/04 增量）；以 00_prepare_demo.sql 全量安装后为 63 表。对外口径建议：**“主库 56 表 552 字段；最终 dev 全量安装为 63 表 648 字段，最终迁移后按实际元数据重导”**。

## 如何重建

```powershell
# 1) 导出当前库元数据快照（只读）
python tools/export_schema_snapshot.py --output docs/materials/01_数据字典/schema_snapshot_charging_platform_20261219.json
# 2) 生成统一物理数据字典
python tools/build_unified_dictionary.py
```

## 说明

- 业务释义与中文名沿用各模块字典（B 第二天物理字典、A ⑥⑧、C ③⑦、D ④⑤）并补充支持表与认证表；结构字段（类型、NULL、默认值、主外键、唯一键、生成列）以实际 `information_schema` 为准。
- 单列“唯一”列只表示单列唯一键；组合唯一键在“约束与索引”表列明。
- C 设备编号与 `charging_order.admission_id` 等逻辑引用不建物理外键，在“关系清单”中单独标注。
- 敏感字段只标注字段名，不抽取真实业务值作示例。
- 本文件不包含视图/过程/触发器清单与测试数据明细，见 `docs/materials` 其他材料与 `sql/` 目录。
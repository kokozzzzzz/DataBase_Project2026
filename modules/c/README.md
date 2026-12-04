# C 同学：③设备监控与故障工单、⑦备件库存与领用

> 截至 2026-12-03，本轮 MySQL 8.4.13 验收中，C09–C11、C01–C10 及 ABCD 联合验收 8 个场景均通过；全仓 Python 单元测试 170 项通过。历史查询计划证据见 [C 实测目录](../../docs/verification/2026-12-01-mysql84/实测/C)。心跳扫描任务已在一台本机部署并验收；截至 17:36，告警升级周期任务已连续六次成功运行，但暂用非真实负责人占位 `supervisor_id=1290339696`。六条查询计划的原始输出 `实测/C/06_query_plans.txt` 按本机要求被 Git 忽略，可用 `sql/C/12_explain_queries.sql` 重现。

> 任务书第 2.1.1 节要求“系统按心跳判断在线状态，离线超过阈值自动置为离线并生成待办”。准确说法是“充电桩心跳超时离线判定”：依据最近心跳时间，超过阈值后将符合条件的已投运桩置为 `OFFLINE`，并幂等创建离线待办；不是扫描所谓的“离线心跳”。`app.run_c_heartbeat_scan` 与 `sp_c_scan_heartbeat_offline` 是该功能的内部入口名。`sql/C/10_c_gap_closure.sql` 还提供分区遥测副本、告警升级通知队列和维修后健康确认；`sql/C/13_security_roles.sql` 定义看板、维修、仓管和心跳检测四类角色。C 有 8 张业务表和 2 张技术支持表。实施边界和验证方式见[C实施说明](C_03_07_实施说明.md)。

> 2026-11-21 的 8.0.46 证据仍保留原日期和版本；本页后续步骤按 8.4.13 和当前仓库路径更新。

本目录保存 C 模块已有的概念设计和新增的后续实现材料。该模块是“新能源汽车充电桩运营服务平台”课程设计的一部分。

如需在其他实例安装或复验，按[C更新操作](C_更新操作_2026-11-21.md)执行；本机 8.4.13 结果已记录在上方证据目录。

## 目录结构

| 路径 | 用途 |
|---|---|
| `C_03_07_data_dictionary.xlsx` | 原始逻辑字段、表清单、关系、约束和待确认项。 |
| `37E-R图.png` | ③⑦联合局部 E-R 图初稿。 |
| `业务图/` | ③和⑦业务线的用例图、鲁棒图、局部 E-R 图；每张均提供 PNG 和 `.dot` 源文件。 |
| `C_03_07_实施说明.md` | 关系模型、执行顺序、DDL对象、Python接口、安全、备份和验收说明。 |
| `C_更新操作_2026-11-21.md` | 数据库增量更新、C 验收、角色安装和权限验证步骤。 |
| `../scripts/` | 本机 Windows 心跳扫描和告警升级计划任务部署脚本及运行包装器。 |
| `sql/C/` | 兼容转发入口；正式脚本维护于仓库根 `sql/C/`。 |
| `c_app/` | 兼容入口；正式代码在公共app的c_repository/c_service/run_c_demo。 |
| `tests/` | C 单元测试与只读真实数据库验收脚本。 |
| `tools/` | 从已部署数据库导出最终物理数据字典的工具。 |
| `C_03_07_physical_dictionary.csv` | 从已部署 MySQL 实例导出的物理字段快照；当前版本包含 C 的两张支持表。 |
| `summarize.md` | 仓库文件夹和文件概览。 |

## 八张实体表

**③设备监控与故障工单**

1. `device_telemetry`：按采集时刻存储桩/枪电压、电流、功率、温度、离线时长和故障码。
2. `alarm`：告警级别、发生/恢复时间、复核状态和来源采样。
3. `maintenance_work_order`：派单、接单、到场、维修和复核闭环；一条告警可关联多张历史工单。

**⑦备件库存与领用**

4. `spare_part`：备件档案。
5. `warehouse`：仓库档案。
6. `inventory`：仓库与备件组合的当前库存、锁定数量和版本号。
7. `inventory_transaction`：收货、领用、退料、盘点调整和冲正的不可变流水。
8. `work_order_part`：工单备件计划、领用、安装和退回数量明细。

**③技术支持表（物理统计计入，不计入51张业务表口径）**

- `device_telemetry_partitioned`：原遥测事实表的按月/按桩分区查询副本，由触发器同步。
- `c_alarm_escalation_notification`：告警升级审计及上级通知待投递队列。

当前全组统计为 51 张业务表 + 2 张 C 技术支持表 = 53 张物理基表；C 局部 ER 的 `.dot` 源已展示这两张支持表及其映射/外键关系。由于当前环境没有 Graphviz，配套 PNG 尚未重绘，需按更新后的 DOT 源重新生成后再作为最终图使用。

## 关键设计约定

- B维护桩枪资产及表结构，C通过统一服务维护运行故障、离线与维修复核状态、登记共享停运计划。C 不重复建表；桩/枪 ID 作为逻辑引用，运行在 B 表已创建的数据库中，并由触发器检查桩枪对应关系。
- 人员/操作人 ID 沿用外部编号，不另建重复人员表；需在组内接入统一账号表后再确定物理引用。
- 领用、退回、调整和冲正由过程在事务内同时修改库存及追加流水。库存行使用行锁和 `version_no` 条件更新保护并发。
- 工单备件不允许无记录损耗，关单要求 `issued_qty = installed_qty + returned_qty`。
- 离线阈值通过采集过程参数传入，不把临时阈值写死。`equipment_outage_plan` 由全组共享，登记由C负责，A通知、modules/a/B读取拦截。
- 维修复核通过后需通过至少3条健康样本、跨度不少于10分钟的自动确认；告警超时升级通过 `app.run_c_alarm_escalation` 扫描并写入上级通知队列。

## 建议执行顺序

确保 D、B 模块表已经安装，连接 `charging_platform` 后按顺序执行：

```sql
SOURCE sql/C/01_schema.sql;
SOURCE sql/C/02_triggers.sql;
SOURCE sql/C/10_c_gap_closure.sql;

-- 仅对空的 C 表执行；需要 B 已经准备桩和枪测试数据。
SOURCE sql/C/05_seed.sql;
-- 检查行数后人工 COMMIT；发现错误则 ROLLBACK。

SOURCE sql/C/07_verify.sql;
SOURCE sql/C/06_business_queries.sql;
SOURCE sql/C/08_constraint_tests.sql;
SOURCE sql/C/11_gap_closure_tests.sql;
SOURCE sql/C/12_explain_queries.sql;
```

完整说明见 [C_03_07_实施说明.md](C_03_07_实施说明.md)。DDL/过程不能在未验证的正式共享库上盲目重复执行；库存流水禁止篡改删除。

## Python 验证

从仓库根目录运行：

```powershell
python -m pytest -q
python -m app.run_c_demo
python tests/verify_c_module.py --output C_本机验收
python -m app.run_c_alarm_escalation --response-timeout-minutes 5 --supervisor-id 90001
```

演示脚本和验收脚本使用根目录 `.env` 与 `app.database.connection`。单元测试不需要连接 MySQL；真实数据库脚本需先按上述顺序部署和提交 C 测试数据。

充电桩心跳超时离线检测 CLI 为单次操作；先在隔离验收库确认阈值与检测结果，再按下文配置系统计划任务。不要直接对生产库运行验收样本。

## 数据库角色与权限边界

本轮看板、维修、仓管和心跳超时检测四类角色的 C01–C10 元数据检查已通过；仍需在实际部署环境将专用检测角色绑定到扫描账号，并验证该账号只能读取桩心跳、改桩状态和维护离线待办。

```powershell
python -m app.run_sql --file sql/C/14_security_roles_verify.sql --admin --mysql 'D:\APP\MySQL8.4.13\bin\mysql.exe'
```

四个角色只由 SQL 脚本创建，不创建登录用户或密码；管理员需按环境单独将角色授予账号并设置默认角色。`cp_c_dashboard_reader` 只读看板，`cp_c_maintenance_operator` 维护告警/工单并执行升级检测，`cp_c_warehouse_operator` 管理备件和库存流水，`cp_c_heartbeat_scanner` 只执行充电桩心跳超时离线检测。遥测采集仍需修改 B 的桩/枪状态及离线待办，属于不同的跨模块技术账号权限，须与 B 另行确认。

视图和过程使用 `SQL SECURITY INVOKER`，因此角色还需读取/写入其调用对象依赖的底层表/列。C 的表级/列级权限不是行级隔离；操作角色仍可直接改动明确授权的列，因此业务端应通过受控过程完成状态变更。当前 8.4 实例已完成临时账号正反向测试；在其他实例部署角色时，仍需绑定对应账号后复验权限。不要把测试账号、密码或真实账号映射提交到仓库。

告警升级的周期任务由 C 负责，部署脚本为 `scripts/deploy_c_alarm_escalation.ps1`；当前本机任务使用占位编号 `1290339696`，替换为实际 `supervisor_id` 后再用于真实路由。A 的⑧公告通知面向车主，不是 C 的上级告警发送器。当前 C 队列表只记录监督员编号，不保存联系方式，也没有 SMTP/SMS 发送器；队列入队不代表外部通知送达。服务商、联系人映射和重试策略待团队确认后再接入。关闭本机任务可执行 `Disable-ScheduledTask -TaskName 'ChargingPlatform-C-Alarm-Escalation'`；移除可用 `Unregister-ScheduledTask -TaskName 'ChargingPlatform-C-Alarm-Escalation' -Confirm:$false`。

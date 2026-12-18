# A 车主服务与信息发布

> 2026-12-01：最终参考环境已改为MySQL8.4.13；升级和全组验收见[最新说明](../../docs/verification/2026-12-01-mysql84/README.md)。下面保留模块历史记录。

> **2026-11-21更新**：最新全组进度、规则、升级步骤及分工见[集成修正与交接](../../docs/history/2026-11-21-integration/README.md)。下文保留本模块历史记录，以最新交接说明为准。
>
> **2026-11-30 更新**：补齐换枪、取消排队、核验后超时释放、公告修改、停运恢复通知和通知重试阻断；存储过程 14→19，真实验收 17→28 项，已有库执行 `sql/A/09_upgrade_procedures.sql` 升级。
>
> **2026-12-02 更新**：在独立 MySQL 8.4.13 实例完成 8.4 环境复验；新增 `tests/verify_a_boundaries.py`（35 项边界）和 `modules/a/工具/check_a_materials.py`（字典/ER/运行说明/个人报告核对）。8.0.46 历史证据保留原日期与版本，8.4 结果见 `modules/a/第四天材料/8.4复验_2026-12-02/`。

> **2026-12-18 更新**：补齐 A 模块运营工作台写接口与操作页面（`/api/a/commands`、`/api/a/options`、预约/排队/公告详情，`app/web/a_models.py`、`a_operations.py`、`app/services/a_operation_service.py`、`frontend/src/components/AOperations.vue`）；公告表新增 `recovery_of_notice_id` 唯一索引/自关联外键，`sp_publish_recovery_notice` 增加重复恢复保护（已有库执行 `sql/A/12_recovery_protection.sql`）；新增 `scripts/prepare_a_demo.py` 自动准备当前有效联调资格；新增 `tests/test_a_operations.py`、`tests/verify_a_operations.py` 与 `docs/verification/2026-12-18-a-operations/` 证据。字段数由 116 增至 117，外键由 34 增至 35，过程/视图仍为 19/8。

A同学负责模块：**⑥ 预约、排队与到站管理** + **⑧ 场站服务公告与通知**。

本目录放置 A 的模块说明、业务图、测试证据和可复现工具；SQL 在 `sql/A/`，Python 在 `app/` 与 `tests/`，数据字典在 `modules/a/design/`。

## 1. 交付物导航

| 类别 | 路径 | 说明 |
| --- | --- | --- |
| 模块总说明 | `modules/a/design/README.md` | 状态、交付物、验收结果、接口、运行方式、待确认 |
| ⑥ 详细设计 | `modules/a/design/06_reservation_queue.md` | 需求、E-R、关系模式、3NF、DDL、过程/触发器、视图、查询、测试、优化 |
| ⑧ 详细设计 | `modules/a/design/08_notice.md` | 公开公告/定向通知、状态机、版本、接收人、通知、测试 |
| 数据字典 | `modules/a/design/A_06_08_data_dictionary.xlsx` | 10 表 117 字段，含类型、键、外键、NULL、唯一、默认值、CHECK、索引、示例值 |
| 业务图 | `modules/a/业务图/*.png` + `*.dot` | ⑥⑧ 用例图、鲁棒图、局部 E-R 图，可用 Graphviz 重新渲染 |
| 安装检查 | `sql/A/00_preflight.sql` | 只读检查 D/B 依赖、编号类型与 A 当前对象数；定位 `07_verify` 全 0 |
| 补装脚本 | `sql/A/00_install_a.sql` | 已有 D/B、仅缺 A 时安装 01～04；带前置与重复建表守卫 |
| 过程升级 | `sql/A/09_upgrade_procedures.sql` | 已有旧版 A 库时只重建 19 个过程和 8 个视图，不动表/触发器/数据 |
| 恢复通知增量 | `sql/A/12_recovery_protection.sql` | 已有库增量：新增 recovery_of_notice_id 唯一索引/自关联外键，阻止同一原公告重复发布恢复通知，并重建过程/视图 |
| 工作台写接口 | `app/web/a_models.py`、`app/web/a_operations.py`、`app/services/a_operation_service.py` | `/api/a/commands` 19 个写动作、`/api/a/options` 与预约/排队/公告详情；复用公共登录、角色、CSRF、幂等、事务与审计 |
| 工作台页面 | `frontend/src/components/AOperations.vue`、`src/pages/ResourcePage.vue` | 预约排队、公告通知页面操作入口（按 STATION/NOTICE/ADMIN 角色显示，VIEWER 只读） |
| 联调资格准备 | `scripts/prepare_a_demo.py` | `python -m scripts.prepare_a_demo [--mode queue] [--output 文件]` 自动生成当前有效 CHECKED_IN 资格并输出对象编号/有效期/使用条件 |
| A 接口测试 | `tests/test_a_operations.py`、`tests/verify_a_operations.py` | 199 项单元/角色/模型测试 + 31 项真实库 HTTP 验收（含 B 开单消费资格、恢复通知防重） |
| DDL | `sql/A/01_schema.sql` | 10 张表、复合外键、生成列、唯一、CHECK、索引 |
| 触发器 | `sql/A/02_triggers.sql` | 13 个：冲突兜底、状态机、状态历史、核验占位、公告版本、通知状态机 |
| 存储过程 | `sql/A/03_procedures.sql` | 19 个：预约/改约/换枪/取消、核验、排队/叫号/取消、资格消费、超时释放、过期批处理、公告修改/发布/撤回/恢复通知 |
| 视图 | `sql/A/04_views.sql` | 8 个：预约/排队/占用看板、履约统计、公开公告、送达统计、受影响用户、版本历史 |
| 测试数据 | `sql/A/05_seed.sql` | 10 张 A 表每表 ≥20 条；触发器会生成更多历史行 |
| 业务查询 | `sql/A/06_business_queries.sql` | 7 条连接 3+ 关系的查询 |
| 执行计划 | `sql/A/10_explain.sql` | Q01/Q02/Q04/Q05/Q07 的 `EXPLAIN ANALYZE`，验证索引路径与相关子查询代价 |
| RBAC 角色 | `sql/A/11_security_roles.sql` | 车主/场站运维/公告运营/应用服务四个最小权限角色 |
| 结构验收 | `sql/A/07_verify.sql` | 只读检查：对象、行数、冲突、状态一致性 |
| 约束测试 | `sql/A/08_constraint_tests.sql` | 16 项，结束统一 ROLLBACK |
| 持久层 | `app/database/reservation_repository.py` / `notice_repository.py` | 分页、看板、统计、待发送通知 |
| 服务层 | `app/services/reservation_service.py` / `notice_service.py` | 事务服务，不自动提交 |
| 过程调用 | `app/database/procedure.py` | OUT 参数读取、MySQL 错误中文化 |
| 演示 | `app/run_*_demo.py` | 只读看板、预约工作流、公告工作流、同枪并发 |
| 单元测试 | `tests/test_reservation_*.py` / `test_notice_*.py` / `test_procedure.py` / `test_a_operations.py` | A 模块单元测试（含 199 项网页命令/角色/错误转换测试），以最新 pytest 输出为准 |
| 真实验收 | `tests/verify_a_module.py` | 28 项结构/数据/事务/并发/新增业务检查（并发 2 项） |
| 边界复验 | `tests/verify_a_boundaries.py` | 35 项：预约宽限、到站核验、车位释放、共享停运定向通知与预约处理 |
| 材料核对 | `modules/a/工具/check_a_materials.py` | 117 字段字典、ER 图、运行说明、个人报告与数据库元数据一致性 |
| 个人报告 | `modules/a/design/A_TEST_REPORT.md` | 8.0.46 历史结果与 8.4.13 复验结论、问题与限制 |
| 测试证据 | `modules/a/第三天材料/实测/` | 本机 MySQL 8.0.46 历史输出、JSON、业务查询结果、演示输出、10 张真实系统窗口截图（保留原日期与版本） |
| 8.4 证据 | `modules/a/第四天材料/8.4复验_2026-12-02/` | 独立 MySQL 8.4.13 实例的安装、验收、边界、材料核对输出与复现说明 |
| 字典生成器 | `modules/a/工具/generate_data_dictionary.py` | 从 `information_schema` 重新生成 Excel |

## 2. 本机验收结果

环境：MySQL 8.0.46 / InnoDB / `utf8mb4_0900_ai_ci` / Python 3.12 + PyMySQL。

| 检查 | 结果 |
| --- | --- |
| 10 张 A 表 | 创建成功，117 字段 |
| 35 个外键 / 40 个 CHECK | 全部创建成功 |
| 8 视图 / 19 过程 / 13 触发器 | 全部创建成功 |
| 测试数据 | 20/25/20/25/20/20/21/47/20/20 行，均 ≥20 |
| `sql/A/08_constraint_tests.sql` | 16 PASS / 0 FAIL |
| `sql/A/07_verify.sql` | 全部 PASS |
| `sql/A/06_business_queries.sql` | Q01～Q07 执行成功，冲突扫描 0 行 |
| `sql/A/10_explain.sql` | Q01/Q02/Q04/Q05/Q07 `EXPLAIN ANALYZE` 执行成功 |
| `sql/A/11_security_roles.sql` | 4 个 RBAC 角色创建并授权成功 |
| 截图 | 10 张真实系统窗口截图，覆盖结构、约束、28 项验收、流程、并发、执行计划、查询、RBAC |
| `pytest -q` | 全仓 159 passed；A 相关 48 passed |
| `tests/verify_a_module.py` | 28 PASS / 0 FAIL |
| 同枪并发 | 一个成功、一个 `RESERVATION_GUN_OVERLAP`，清理后 0 残留 |
| 事务回滚 | 预约→核验→占位、公告→发送→撤回均行数不变 |

### 2.1 MySQL 8.4.13 复验（2026-12-02）

在独立 8.4.13 实例（端口 3308、独立 data 目录）空库执行 `sql/00_install_all.sql` + `sql/00_seed_all.sql` 后：

| 检查 | 8.4.13 结果 |
| --- | --- |
| 结构安装 | A 10 表 / 8 视图 / 19 过程 / 13 触发器全部创建 |
| `sql/A/07_verify.sql` | A02～A17 PASS；A01 按 8.4 目标校验，8.4.13 PASS（8.0.46 历史环境显示 WARN） |
| `sql/A/08_constraint_tests.sql` | 16 PASS / 0 FAIL |
| `sql/A/06_business_queries.sql` | Q01～Q07 成功，Q07 冲突 0 行 |
| `sql/A/10_explain.sql` | 5 条 `EXPLAIN ANALYZE` 成功 |
| `sql/A/11_security_roles.sql` | 4 角色创建并授权成功 |
| `pytest -q` | 159 passed（A 相关 48） |
| `tests/verify_a_module.py` | 28 PASS / 0 FAIL |
| `tests/verify_a_boundaries.py` | 35 PASS / 0 FAIL |
| 材料核对 | 117/117 字段、10 表行数、35 外键/40 CHECK 覆盖、ER 图、运行说明全部 PASS（2026-12-18 更新） |

旧 8.0.46 证据仍在 `modules/a/第三天材料/实测/`；8.4 原始输出和复现命令见 `modules/a/第四天材料/8.4复验_2026-12-02/README.md`。

## 3. 快速复现

### 3.1 SQL

空库优先使用仓库根目录的一键安装脚本：

```sql
SOURCE sql/00_install_all.sql;   -- D 核心 → B 结构 → D 跨模块 → A 结构 → D 结算表
SOURCE sql/00_seed_all.sql;      -- 可选：D/A 本地种子
SOURCE sql/A/07_verify.sql;
```

已有 D/B、仅缺 A 时（例如 `07_verify.sql` 显示 A 对象全为 0）：

```sql
SOURCE sql/A/00_preflight.sql;   -- 只读检查 D/B 依赖与 A 对象数量
SOURCE sql/A/00_install_a.sql;   -- 仅补装 A 的 01～04，不重复安装 D/B
SOURCE sql/A/07_verify.sql;      -- 结构、对象应 PASS；未装 A 种子时 A07 行数项会 FAIL
```

需要理解依赖顺序时，等价的手工执行顺序如下（在仓库根目录登录 MySQL 后执行）：

```sql
USE charging_platform;
SET SESSION time_zone = '+08:00';

SOURCE sql/D/04_membership_core.sql;      -- D 用户/车辆
SOURCE sql/B/01_schema.sql;               -- B 场站/枪/车位/订单/停运
SOURCE sql/D/04_membership_integration.sql; -- 可选

SOURCE sql/A/01_schema.sql;
SOURCE sql/A/02_triggers.sql;
SOURCE sql/A/03_procedures.sql;
SOURCE sql/A/04_views.sql;

SOURCE sql/D/04_membership_seed_core.sql; -- 末尾检查后 COMMIT
SOURCE sql/A/00_local_shared_fixtures.sql; -- 仅本地联调，正式联调换 B 正式种子
SOURCE sql/A/05_seed.sql;                 -- 末尾检查后 COMMIT

SOURCE sql/A/07_verify.sql;
SOURCE sql/A/08_constraint_tests.sql;
SOURCE sql/A/06_business_queries.sql;
```

> `07_verify.sql` 只读，不会创建任何对象。若 A03～A06 为 0，先执行 `sql/A/00_preflight.sql` 查看是否缺少 D/B 前置表，再执行 `sql/A/00_install_a.sql`。
>
> 已有旧版 A 对象（14 个过程）的库，执行 `sql/A/09_upgrade_procedures.sql` 只重建过程/视图；表和触发器不动，数据保留。

### 3.2 Python

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env      # 填写本机 MySQL 密码

.\.venv\Scripts\python.exe -m app.run_reservation_demo
.\.venv\Scripts\python.exe -m app.run_notice_demo
.\.venv\Scripts\python.exe -m app.run_reservation_workflow_demo
.\.venv\Scripts\python.exe -m app.run_notice_workflow_demo
.\.venv\Scripts\python.exe -m app.run_reservation_concurrency_demo
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests/verify_a_module.py
.\.venv\Scripts\python.exe tests/verify_a_boundaries.py
.\.venv\Scripts\python.exe modules/a/工具/check_a_materials.py
```

并发演示会短暂提交一条预约以验证行锁，结束后自动清理；如不需要：

```powershell
.\.venv\Scripts\python.exe tests/verify_a_module.py --skip-concurrency
```

### 3.3 重新生成数据字典

```powershell
python -m pip install openpyxl   # 仅生成文档时需要
.\.venv\Scripts\python.exe modules/a/工具/generate_data_dictionary.py
```

### 3.4 重新渲染业务图

安装 Graphviz 后，在 `modules/a/业务图/` 下执行：

```powershell
dot -Tpng -Gdpi=150 "05_⑥预约排队_局部ER图.dot" -o "05_⑥预约排队_局部ER图.png"
```

## 4. 设计亮点

1. **同枪预约并发安全**：锁枪行 + 锁定读（当前读），解决 REPEATABLE READ 下普通一致性读看不到刚提交预约的问题；创建、改约、换枪、核验统一“枪 → 资格”锁顺序，取消/释放/超时释放统一“资格 → 占用”锁顺序，避免创建与核验、取消与释放并发死锁；并发演示已实测一个成功、一个被拒绝。
2. **资格只消费一次**：状态机 + 唯一 `consumed_order_id` + `sp_consume_admission` 行锁；B 开单事务可直接调用。
3. **核验即占位**：到站核验触发器自动写 `parking_occupancy`，避免“核验成功但没占位”。
4. **有效占用唯一**：生成列唯一约束保证同车位/同车辆最多一条未释放占用。
5. **充电结束不释放车位**：正常驶离检查无 `ACTIVE` 订单；视图区分 `CHARGING`、`CHARGING_ENDED_VEHICLE_PRESENT`、`ARRIVED_NOT_CHARGING`。
6. **公告版本留痕**：新建/修改/发布/撤回/过期全部追加 `notice_revision` 快照。
7. **定向通知闭环**：停运计划 → 受影响预约/排队 → 接收人快照 → 待发送通知 → 发送/失败/阅读，撤回时取消未发送通知。
8. **数据字典可再生成**：从 `information_schema` 直接生成，DDL 变更后不会出现文档与数据库不一致。
9. **换枪/取消排队/超时释放**：`sp_change_reservation_gun`、`sp_cancel_queue`、`sp_release_stale_checkins` 覆盖用户换枪、离站取消和核验后未开单占位；均保留状态历史。
10. **恢复通知与重试阻断**：停运恢复时复制原公告接收人快照再次通知；撤回/过期通知标记 `NOTICE_WITHDRAWN/NOTICE_EXPIRED` 并禁止重发，送达统计单列取消数。
11. **RBAC 最小权限**：`sql/A/11_security_roles.sql` 提供车主、场站运维、公告运营、应用服务四个角色；视图/过程为 INVOKER，角色只授予必要的表列与过程 EXECUTE 权限。

## 5. 与其他成员的交接

- **B**：A 引用 `station`、`charging_gun`、`parking_space`、`equipment_outage_plan`、`charging_order`；B 开单后用 `sp_consume_admission` 消费资格；A 提供预约/排队/占用视图供 B 核对。
- **C**：停运计划唯一共享表 `equipment_outage_plan`；A 的预约、核验、公告筛选读取同一份记录。
- **D**：A 引用 `user`、`vehicle`，校验用户/车辆有效性与归属；不复制手机号/车牌。
- 详细接口见 `modules/a/design/README.md` 第 8 节。

## 6. 待确认事项

1. 预约迟到保留时长（默认 15 分钟）。
2. 叫号保留时长（默认 10 分钟）。
3. 现场排队与即将开始预约的优先级（当前 `RESERVATION_LATE=100`、`WALK_IN=0`）。
4. 排队等待过期时长（默认 240 分钟）。
5. 预约提前核验窗口（默认最多提前 30 分钟）。
6. 核验后未开单占用的超时释放时长（默认 30 分钟）。
7. 停运恢复通知的操作角色与触发时机。
8. 停运计划唯一登记责任人（modules/a/B/C）。
9. 枪位映射调整时 A 的核验/占位同步方式。
10. 新增⑥⑧业务线的视图/过程数量考核口径。
11. 公开公告是否需要主动推送。
12. 通知渠道优先级与重试策略。

以上事项已在 `modules/a/design/A_06_08_data_dictionary.xlsx` 的“待确认事项”工作表和 `modules/a/design/README.md` 中列出，答辩前由组会确认并回填。

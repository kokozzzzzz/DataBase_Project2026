# A 模块测试报告（⑥ 预约排队与到站管理 / ⑧ 场站公告与通知）

## 1. 测试范围

本报告覆盖 A 负责的两条业务线：

- ⑥ 预约、排队与到站管理：预约创建/取消/改约/换枪、到站核验、车位占用与释放、现场排队与叫号、资格消费、超时释放；
- ⑧ 场站服务公告与通知：公开公告、定向停运通知、公告修改/发布/撤回/过期、通知发送状态机、停运恢复通知；
- A 相关 SQL 结构、约束、触发器、视图、业务查询、执行计划、RBAC 和 Python 持久层/服务层；
- 数据字典、局部 ER 图、运行说明和个人报告的材料一致性。

## 2. 测试环境

| 项目 | 8.0.46 历史环境 | 8.4.13 复验环境（2026-12-02） |
| --- | --- | --- |
| 数据库 | MySQL 8.0.46 | MySQL 8.4.13 |
| 实例 | 本机 3307 | 独立临时实例 3308，独立 data 目录 |
| 数据库名 | `charging_platform` | `charging_platform` |
| 存储引擎 | InnoDB | InnoDB |
| 字符集/排序规则 | `utf8mb4` / `utf8mb4_0900_ai_ci` | `utf8mb4` / `utf8mb4_0900_ai_ci` |
| 会话时区 | `+08:00` | `+08:00` |
| Python / 驱动 | Python 3.12 / PyMySQL | Python 3.12 / PyMySQL |
| 数据来源 | D 核心种子 + A 本地共享夹具 + A 种子 | 同左，空库重新安装 |

8.4 复验使用仓库正式安装顺序 `sql/00_install_all.sql` + `sql/00_seed_all.sql`，未复用 8.0.46 数据；8.0.46 历史输出保留在 `modules/a/第三天材料/实测/`，未覆盖。

## 3. 测试方法

1. 在空库执行 `sql/00_install_all.sql` 安装 D/B/A/C 结构、触发器、过程、视图；执行 `sql/00_seed_all.sql` 写入 D/A 本地种子。
2. 执行 `sql/A/07_verify.sql` 做只读结构/数据/不变量验收。
3. 执行 `sql/A/08_constraint_tests.sql` 的 T01～T16 约束/状态机/过程测试（结束统一 ROLLBACK）。
4. 执行 `sql/A/06_business_queries.sql` 和 `sql/A/10_explain.sql` 验证业务查询与执行计划。
5. 执行 `sql/A/11_security_roles.sql` 创建 4 个最小权限角色，并用 `SHOW GRANTS` 核对。
6. 执行 `pytest -q` 验证 Python 持久层/服务层。
7. 执行 `tests/verify_a_module.py` 验证 28 项真实数据库结构/事务/并发/新增业务。
8. 执行 `tests/verify_a_boundaries.py` 验证 35 项重点边界（本报告第 6 节）。
9. 执行 `modules/a/工具/check_a_materials.py` 核对数据字典、ER 图、运行说明和个人报告。

## 4. 8.4.13 结构与数据验收

| 检查项 | 实测值 | 结果 |
| --- | ---: | --- |
| A 表 | 10 | PASS |
| A 字段 | 116 | PASS |
| A 视图 | 8 | PASS |
| A 存储过程 | 19 | PASS |
| A 触发器 | 13 | PASS |
| 外键 | 34 | PASS |
| CHECK 约束 | 40 | PASS |
| 每张 A 表行数 | 20/25/20/25/20/20/21/47/20/20 | PASS |
| 表引擎/排序规则 | InnoDB / `utf8mb4_0900_ai_ci` | PASS |
| 同枪有效预约冲突 | 0 | PASS |
| 同车位/同车辆重复有效占用 | 0 | PASS |
| 同用户重复有效排队 | 0 | PASS |
| 通知状态与时间字段不一致 | 0 | PASS |
| 预约/排队消费状态不一致 | 0 | PASS |

`sql/A/07_verify.sql` 的 A02～A17 全部 PASS。A01 按 8.4 目标校验，8.4.13 判定 PASS；8.0.46 历史环境显示 WARN，旧证据仍保留。

`sql/A/08_constraint_tests.sql`：T01～T16 全部 PASS（16 PASS / 0 FAIL），覆盖同枪/同用户冲突、重复排队、重复核验、重复消费、公告/通知状态机、CHECK、充电中释放拦截、定向公告发布/撤回、过期批处理和通知 PENDING→SENT→READ。

## 5. 查询、执行计划与权限

- `sql/A/06_business_queries.sql`：Q01～Q07 全部执行成功；Q07 同枪冲突扫描 0 行。
- `sql/A/10_explain.sql`：Q01/Q02/Q04/Q05/Q07 的 `EXPLAIN ANALYZE` 全部执行成功；Q04 相关子查询走 `ix_order_gun_time`，Q07 走 `ix_reservation_gun_status_time` 自连接扫描。小数据量下 Q01/Q02 优化器选择基表扫描，属于成本选择，不是索引失效。
- `sql/A/11_security_roles.sql`：`cp_a_driver`、`cp_a_station_operator`、`cp_a_notice_operator`、`cp_a_service` 四个角色创建并授权成功；`SHOW GRANTS` 确认只有 SELECT/INSERT/UPDATE/EXECUTE，无 DELETE/DROP/GRANT。

## 6. 重点边界复验（35 项全部 PASS）

### 6.1 预约宽限边界

| 用例 | 结果 |
| --- | --- |
| 开始前 30 分钟整允许核验 | PASS |
| 开始前 30 分 1 秒拒绝（`RESERVATION_TOO_EARLY`） | PASS |
| 迟到截止前 1 秒允许核验 | PASS |
| 迟到截止时刻整拒绝（`RESERVATION_EXPIRED`） | PASS |
| 迟到截止后 1 秒拒绝 | PASS |
| 自定义 `late_grace_minutes=5` 时按快照生效：4 分 59 秒允许、5 分钟整拒绝 | PASS |
| 预约看板 `latest_checkin_at = ends_at + late_grace_minutes` | PASS |
| 批量过期：截止前 1 秒保留 BOOKED，截止时刻转 NO_SHOW | PASS |

结论：预约宽限采用左闭右开窗口 `[starts_at - 30 分钟, ends_at + late_grace_minutes)`；到站核验和批量过期使用同一口径。

### 6.2 到站核验

| 用例 | 结果 |
| --- | --- |
| 核验成功同时生成 1 条 `arrival_checkin` 和 1 条 `parking_occupancy`，`occupied_at = checked_in_at` | PASS |
| 重复核验拒绝（`RESERVATION_NOT_BOOKED`） | PASS |
| 直接写入核验时用户不一致拒绝（`CHECKIN_RESERVATION_MISMATCH`） | PASS |
| 直接写入核验时车位非该枪绑定车位拒绝（`CHECKIN_SPACE_GUN_MISMATCH`） | PASS |
| 目标车位已被占用拒绝（`CHECKIN_SPACE_OCCUPIED`） | PASS |
| 车辆已有未释放占用拒绝（`CHECKIN_VEHICLE_OCCUPIED`） | PASS |
| 充电枪非 READY 拒绝（`CHECKIN_GUN_NOT_READY`） | PASS |
| 充电枪已有进行中订单拒绝（`CHECKIN_GUN_HAS_ACTIVE_ORDER`） | PASS |

### 6.3 车位释放

| 用例 | 结果 |
| --- | --- |
| 充电进行中按 `VEHICLE_LEFT` 释放拒绝（`OCCUPANCY_VEHICLE_STILL_CHARGING`） | PASS |
| 释放失败后占用与 CHECKED_IN 资格保持有效 | PASS |
| 订单转 BILLED 后车位仍占用，视图标记 `CHARGING_ENDED_VEHICLE_PRESENT` | PASS |
| 充电结束后 `VEHICLE_LEFT` 释放成功，原因 `VEHICLE_LEFT`，资格转 CANCELLED / `LEFT_WITHOUT_CHARGING` | PASS |
| 重复释放拒绝（`OCCUPANCY_ALREADY_RELEASED`） | PASS |
| 异常场景 `STAFF` 人工释放允许并保留原因 | PASS |
| 核验后超时释放：29 分 59 秒保留，30 分钟整释放，原因 `OTHER`，资格 CANCELLED / `CHECKIN_TIMEOUT` | PASS |

说明：`STAFF/OTHER/CHECKIN_CANCELLED` 属于人工异常处理入口，允许在仍有进行中订单时释放并留痕；正常驶离 `VEHICLE_LEFT` 严格拦截。该口径已写入设计说明，答辩前需组会确认是否保留。

### 6.4 共享停运计划的定向通知与预约处理

| 用例 | 结果 |
| --- | --- |
| 先预约/排队、后登记停运计划：按计划场站、枪范围、时间重叠筛选 | PASS |
| 计划开始前结束、计划结束后开始的预约不接收通知 | PASS |
| 计划开始时开始的预约、计划结束时结束的预约均接收通知 | PASS |
| 同一用户多条受影响预约只保留一条接收记录 | PASS |
| 同一用户同时有受影响预约和排队时接收原因保持 `AFFECTED_RESERVATION` | PASS |
| 排队仅在停运当前生效时进入接收人快照 | PASS |
| 接收原因与 `reservation_id/queue_id` 快照正确 | PASS |
| `v_a_outage_affected_users` 与接收人快照一致 | PASS |
| 停运生效期间创建重叠预约拒绝（`RESERVATION_GUN_OUTAGE`） | PASS |
| 停运生效期间新增排队拒绝（`QUEUE_GUN_OUTAGE`） | PASS |
| 停运生效期间受影响预约到站核验拒绝（`CHECKIN_GUN_OUTAGE`） | PASS |
| 受影响预约可取消，处理视图呈现 CANCELLED | PASS |
| 停运计划 COMPLETED 后允许到站核验（提前 30 分钟边界） | PASS |
| 恢复通知复制原接收人快照并生成 4 条待发送通知 | PASS |
| 枪级停运只通知该枪预约，不影响同场站其他枪 | PASS |

## 7. Python 自动化与真实数据库验收

- `pytest -q`：159 passed（A 相关 48），无失败。
- `tests/verify_a_module.py`：28 PASS / 0 FAIL，含同枪并发预约（一个成功、一个 `RESERVATION_GUN_OVERLAP`、清理后 0 残留）。
- `tests/verify_a_boundaries.py`：35 PASS / 0 FAIL。
- 所有边界用例在事务内执行并回滚，运行后 A 表行数不变；并发用例短暂提交后自动清理。

## 8. 材料核对

| 材料 | 核对结果 |
| --- | --- |
| 数据字典 `modules/a/design/A_06_08_data_dictionary.xlsx` | 116/116 字段的名称、MySQL 类型、NULL、主键与 8.4 元数据一致；10 表行数一致；数据库 34 外键/40 CHECK/唯一约束全部被字典“关系与约束”覆盖 |
| 局部 ER 图 `05_⑥预约排队_局部ER图.dot`、`06_⑧公告通知_局部ER图.dot` | 10 张 A 表及主键/外键/业务键字段全部出现；对应 PNG 存在且非空 |
| 运行说明 `modules/a/design/README.md`、`modules/a/README.md`、`sql/A/README.md` | 引用的 SQL/Python/文档路径全部存在；已补充 8.4 复验命令与结果 |
| 个人报告 | 本文件；原先缺失，本次补齐 |
| 设计说明 | 修正 `modules/a/design/06_reservation_queue.md` 状态图中“迟到超保留期 → EXPIRED”为 `NO_SHOW`，与过程实现和测试一致 |

## 9. 发现并修正的问题

1. `sql/A/07_verify.sql` 的 A01 按 8.4 目标校验；8.0.46 历史环境显示 WARN，旧证据仍保留。
2. `modules/a/design/06_reservation_queue.md` 状态图把迟到超保留期写成 `EXPIRED`，与 `sp_expire_overdue_admissions` 实际写入的 `NO_SHOW` 不一致；已修正。
3. A 模块此前没有个人测试报告；本次新增本文件，并保留 8.0.46 历史结果与 8.4.13 新增结果两条时间线。
4. 根目录 `README.md` 和部分全组说明仍写 MySQL 8.0.46；A 模块文档已注明 8.4 目标与 8.0 历史证据，全组汇总时需由 B 统一更新全局环境口径。

## 10. 需要补充或组会确认的事项

1. 数据字典文件本身仍带“MySQL 8.0.46”生成标识。本次已用 `modules/a/工具/check_a_materials.py` 证明其 116 字段与 8.4.13 元数据完全一致；若最终材料要求字典封面也标注 8.4，需在 8.4 实例上重新生成或并入 B 的统一物理字典。
2. `STAFF/OTHER/CHECKIN_CANCELLED` 人工释放允许绕过“无 ACTIVE 订单”检查，是否保留为异常运维入口需组会确认；当前设计说明和测试均按“允许并留痕”记录。
3. 停运恢复通知目前由运营在计划结束/取消后手动调用 `sp_publish_recovery_notice`，不自动触发；操作角色与触发时机仍待确认。
4. 8.4 复验使用端口 3308 的独立临时实例；正式演示如统一到 8.4，需要把全组 `.env`、安装脚本和证据环境一起切换，不能只改 A 模块。
5. 旧 8.0.46 证据和截图保留原日期与版本，未覆盖；8.4 结果为新增记录。

## 11. 证据路径

- `modules/a/第四天材料/8.4复验_2026-12-02/README.md`：8.4 复验环境、命令与结果索引。
- `modules/a/第四天材料/8.4复验_2026-12-02/原始输出/`：安装、种子、A07、A08、业务查询、执行计划、RBAC、pytest、28 项验收、35 项边界、材料核对原始输出。
- `modules/a/第三天材料/实测/`：8.0.46 历史输出与截图，保持原日期和版本。
- `tests/verify_a_boundaries.py`、`modules/a/工具/check_a_materials.py`：可复现的边界与材料核对入口。

## 9. 2026-12-18 补充验收（工作台接口、恢复防重与联调资格准备）

- 环境：MySQL 8.0.46（本机 3307）/ `charging_platform` / Python 3.12 / 基线 dev `eddb3bc` + A 功能改动。
- 数据库增量：本机备份后执行 `sql/A/12_recovery_protection.sql`（新增 `station_notice.recovery_of_notice_id` 唯一索引/自关联外键并重建 19 过程/8 视图）；A 表字段 117、外键 35。
- 单元测试：`pytest -q tests/test_a_operations.py` 199 passed；全仓 `pytest -q` 570 passed。
- 真实库回归：`verify_a_module.py` 28 PASS、`verify_a_boundaries.py` 35 PASS、`sql/A/08_constraint_tests.sql` 16 PASS、`check_a_materials.py` 25 PASS。
- 真实库 HTTP：`tests/verify_a_operations.py` 31 PASS（预约、改约、换枪、取消、核验占位、与 B 开单连接及资格消费、充电中禁止正常释放、排队、叫号、核验、释放、取消、超时释放、过期批处理、公告全流程、定向通知去重、通知状态机与失败记录、撤回/过期阻断重试、恢复通知防重、角色越权与未登录）。
- 前端：`vue-tsc -b && vite build` 通过。
- 联调资格准备：`python -m scripts.prepare_a_demo` 与 `--mode queue` 均成功输出当前有效资格；证据见 `docs/verification/2026-12-18-a-operations/`。

# A 模块收尾验收：预约排队/到站核验/公告通知工作台接口、页面与恢复通知防重（2026-12-18）

负责人：A 同学；基线：`dev` `eddb3bc`（已包含 B/C/D 最新成果）+ 本轮 A 模块改动（待提交）。
环境：本机 Windows 11 / MySQL 8.0.46 / `charging_platform`（127.0.0.1:3307）/ Python 3.12 + PyMySQL + FastAPI TestClient / Node 22 + pnpm 11.25（前端构建通过，参考环境 Node 24）。

## 1. 本次完成范围

对照《课设收尾阶段进行》第二阶段“补齐 A 模块”：

| 要求 | 实现与入口 |
| --- | --- |
| ⑥ 创建预约、改约、换枪、取消预约 | `POST /api/a/commands`：`reservation.create`、`reservation.reschedule`、`reservation.change-gun`、`reservation.cancel`；`app/web/a_models.py`、`app/services/a_operation_service.py`、`app/web/a_operations.py` |
| ⑥ 现场排队、叫号、取消排队 | `queue.join`、`queue.call-next`、`queue.cancel` |
| ⑥ 到站核验、车位占用及释放 | `reservation.check-in`、`queue.check-in`、`occupancy.release` |
| ⑥ 预约过期、排队超时处理、核验后超时释放 | `admission.expire-overdue`、`occupancy.release-stale` |
| ⑥ 充电过程中禁止违规释放车位 | `sp_release_parking_space` 对 `VEHICLE_LEFT` 且存在 ACTIVE 订单返回 `OCCUPANCY_VEHICLE_STILL_CHARGING`；页面提示人工异常原因 `STAFF/CHECKIN_CANCELLED/OTHER` 需核对订单状态并写操作审计 |
| ⑥ 自动准备当前有效联调资格 | `scripts/prepare_a_demo.py`（预约/排队两种模式；只调用 A 正式服务与存储过程） |
| ⑥ 与 B 模块开单功能连接 | 核验生成 `CHECKED_IN` 资格，B `/api/transactions/commands` 的 `order.open` 读取资格有效窗并调用 `sp_consume_admission` 一次性消费；`tests/verify_a_operations.py` 实测通过 |
| ⑧ 公告创建、修改、发布、撤回、过期 | `notice.create`、`notice.update`、`notice.publish`、`notice.withdraw`、`notice.expire` |
| ⑧ 停运定向通知 | `notice.create`（`OUTAGE_TARGETED` + `related_outage_plan_id`）→ `publish_notice` 按共享停运计划筛选受影响预约/排队，生成接收人快照与 PENDING 通知；同用户去重 |
| ⑧ 恢复运营通知及重复发送保护 | `notice.publish-recovery`；`station_notice.recovery_of_notice_id` 唯一索引+自关联外键；`sp_publish_recovery_notice` 重复检查与 `NOTICE_RECOVERY_ALREADY_PUBLISHED`；同键重放幂等、不同键重复拒绝 |
| ⑧ 接收人筛选与去重、通知状态及失败记录 | `notice.publish` 接收人筛选/唯一键去重；`notice.update-notification` 状态机 PENDING→SENT/FAILED、FAILED→PENDING/SENT、SENT→READ，FAILED 必须填写 failure_reason；撤回/过期后禁止重试 |
| ⑧ 权限、审计及异常处理 | `app/web/auth.py` ACTION_ROLES（STATION/ADMIN 管⑥；NOTICE/ADMIN 管⑧；VIEWER 及其他角色 403；未登录 401；CSRF/来源/幂等/成功与失败审计沿用公共框架）；`a_operations.py` 将过程 SIGNAL/CHECK/唯一/外键/锁冲突映射为 409/404/422 中文提示 |
| 操作页面 | `frontend/src/components/AOperations.vue` 接入 `ResourcePage.vue` 的“预约排队”（预约记录/现场排队）与“公告通知”页面；行内“办理”按钮与顶部操作按钮按角色显示；`TransactionManager.vue` 空资格提示已同步更新 |

### 数据库增量（已有库需部署）

- 新增 `sql/A/12_recovery_protection.sql`：为 `station_notice` 增加 `recovery_of_notice_id BIGINT UNSIGNED NULL`、唯一索引 `uk_notice_recovery_of`、自关联外键 `fk_notice_recovery_source`（→ `station_notice.notice_id`），并重建 A 的 19 个存储过程和 8 个视图。空库直接使用更新后的 `sql/A/01_schema.sql` 与 `sql/A/03_procedures.sql`。
- 执行前备份：`D:/Database2026/backups/2026-12-18_a_recovery_migration/charging_platform_before_a_recovery.sql`（513,927 字节，SHA-256 `86e20d0824ffec5dea55ca490399b15da70e7928f5e93ec7ea0e3d90c0d26582`）。未重建业务表、未删除数据。**本机已部署；其他机器需按上述脚本增量部署，不重建已有库。**
- A 数据字典同步重新生成：`modules/a/design/A_06_08_data_dictionary.xlsx` 现有 117 字段、35 外键、40 CHECK（`check_a_materials.py` 25 项 PASS）。

## 2. 验收命令与实际结果

| 验收项 | 命令 | 结果 | 原始输出 |
| --- | --- | --- | --- |
| A 接口单元测试 | `python -m pytest -q tests/test_a_operations.py` | 199 passed | [pytest_a_operations.txt](pytest_a_operations.txt) |
| 全仓单元测试 | `python -m pytest -q` | 570 passed（原 371 + 新 199；1 条 TestClient 弃用提示） | [pytest_all.txt](pytest_all.txt) |
| 真实库 HTTP 验收 | `python tests/verify_a_operations.py <输出.json>` | 31 PASS / 0 FAIL | [a-operations-http.json](a-operations-http.json) |
| A 模块真实库回归 | `python tests/verify_a_module.py --output ...` | 28 PASS / 0 FAIL | [verify_a_module.txt](verify_a_module.txt)、[a_module/verify_a_module.json](a_module/verify_a_module.json) |
| A 边界回归 | `python tests/verify_a_boundaries.py --output ...` | 35 PASS / 0 FAIL | [verify_a_boundaries.txt](verify_a_boundaries.txt)、[a_boundaries/verify_a_boundaries.json](a_boundaries/verify_a_boundaries.json) |
| SQL 约束/状态机/过程测试 | `python -m app.run_sql --file sql/A/08_constraint_tests.sql` | 16 PASS / 0 FAIL | [a08_constraint_tests.txt](a08_constraint_tests.txt) |
| A 只读结构/数据验收 | `python -m app.run_sql --file sql/A/07_verify.sql` | A02–A17 PASS；A01 在 8.0.46 为 WARN（历史说明一致） | [a07_verify.txt](a07_verify.txt) |
| 材料一致性核对 | `python modules/a/工具/check_a_materials.py` | 25 PASS / 0 FAIL（117 字段与数据库一致） | [material_check.txt](material_check.txt)、[material_check.json](material_check.json) |
| 前端类型检查与生产构建 | `pnpm --dir frontend run build` | vue-tsc + Vite 构建通过（仅有既有大 chunk 提示） | [frontend_build.txt](frontend_build.txt) |
| 联调资格自动准备 | `python -m scripts.prepare_a_demo --user-id 10016 --vehicle-id 20016 --gun-id 9416` | 成功生成当前有效资格：RESERVATION #2060，用户 10016 / 车辆 20016 / 枪 9416 / 场站 9104，有效期 2026-12-18 21:07:11 ~ 22:22:11 | [prepare_admission_sample.json](prepare_admission_sample.json) |
| 数据字典重新生成 | `python modules/a/工具/generate_data_dictionary.py` | 10 张表 117 字段，与数据库一致 | [dictionary_regenerate.txt](dictionary_regenerate.txt) |

补充说明：

- `tests/verify_a_operations.py` 通过 FastAPI TestClient 调用真实路由与真实 MySQL，仅将业务写连接设为历史测试时钟（认证连接保持真实时间）。测得的 31 项依次覆盖：预约创建与同键重放、重叠拒绝、改约、换枪、取消、到站核验占位与重复核验拒绝、A 资格被 B `order.open` 消费与同键重放、充电中正常驶离释放被拒、现场排队/叫号/核验/释放/取消、核验后超时释放、过期批处理转为未到、公告创建/修改版本/发布/撤回/过期、定向通知接收人快照与同用户去重、通知 PENDING→SENT→READ 状态机、非法 PENDING→READ 拒绝、失败原因与 retry_count、撤回后禁止重试、恢复通知未结束拒绝/成功/同键重放/不同键重复拒绝/恢复通知不能作为再次恢复源、选项与详情接口、VIEWER 越权 403、未登录 401。
- 由于 `admission.expire-overdue` 是全局批处理，在该次验收提交后会按历史时钟把库中旧测试夹具置为过期；为保证后续 `verify_a_module.py` / `verify_a_boundaries.py` 在原始种子上复跑通过，验收后已从迁移前备份恢复本地库并重新部署 `sql/A/12_recovery_protection.sql`，再跑 28/35/16/25 项回归全部通过。因此 `a-operations-http.json` 中记录的夹具编号属于该次验收快照，不在当前库中保留；当前库保留了由 `prepare_a_demo` 生成的 1 条当前有效联调资格（#2060，约 1 小时后过期；过期后可重新运行脚本）。**在共享演示库上运行该脚本前请注意它会批处理过期数据。**

## 3. 课内知识对应（按课程课件术语）

| 课内知识点 | 本模块的落实 |
| --- | --- |
| 关系模型与关系的码（候选码、主码、外码、主属性/非主属性） | 每张表以 `BIGINT UNSIGNED` 代理主码或业务组合主码（如 `meter_reading(order_id, read_at)`、`promotion_station`）；`charging_reservation`/`queue_record` 以 `station_id`、`gun_id` 等外码引用主数据；`recovery_of_notice_id` 为参照 `station_notice.notice_id` 的自参照外码。 |
| 实体完整性 | 主码非空且唯一（PRIMARY KEY），各表主码自动递增或由业务键确定；`arrival_checkin` 的 `reservation_id`/`queue_id` 二选一并各建唯一约束，保证一条核验只对应一种资格。 |
| 参照完整性 | 34 个原外键 + 新增 `fk_notice_recovery_source` 共 35 个物理外键；删除/更新采用 `ON DELETE RESTRICT ON UPDATE RESTRICT`，防止删除仍被引用的场站、公告或原停运公告；跨模块逻辑引用（如 C 桩枪）由触发器/服务校验并单独说明。 |
| 用户定义完整性（值约束、结构约束、静态/动态约束） | 值约束：类型、长度、精度、取值范围（如 `late_grace_minutes` 1–120、`hold_minutes` 1–60、`effective_to > effective_from`）；结构/静态约束：CHECK（40 个）、唯一索引（如 `uk_notice_recovery_of`、`uk_notice_recipient_user`）和生成列唯一；动态约束：触发器校验状态机迁移、状态历史、核验占位、公告版本与通知状态时间一致性；接口层 Pydantic 校验属于“立即执行”的前置用户定义完整性检查，不能替代数据库约束。 |
| 完整性违约响应 | 过程用 `SIGNAL SQLSTATE '45000'` 返回业务错误（如 `RESERVATION_GUN_OVERLAP`、`NOTICE_RECOVERY_ALREADY_PUBLISHED`），即课内“违约时拒绝执行请求”；数据库错误码 1644/3819/1062/1452/1205/1213 经 `procedure.py` 翻译为中文提示，接口映射 409/404/422。 |
| E-R 概念结构设计（实体型、属性、1:1/1:n/m:n 联系、局部 E-R→全局 E-R） | A 模块 6 张用例/鲁棒/局部 E-R 图；实体 `charging_reservation`、`queue_record`、`arrival_checkin`、`parking_occupancy`、`station_notice`、`notice_revision`、`notice_recipient`、`notification_record`；1:n（用户-预约、公告-接收人/版本）、1:1（核验-占用、订单-核销）、m:n（活动-场站等，跨模块）在全局 ER/关系模式中体现。 |
| 逻辑结构设计（E-R 转换规则、函数依赖、1NF/2NF/3NF） | 实体→关系；1:n 在 n 端加外码；1:1 加唯一外码；m:n 转换独立关联关系；`queue_record` 候选码（station_id, queue_date, ticket_no）；消除传递依赖（`notification_record` 不重复保存 notice_id/user_id/vehicle_id），受控冗余（station_id 用于复合外码、公告接收快照、价格/分成快照）在关系模式与范式说明中逐项说明；核心关系满足 3NF。 |
| 物理结构设计（存取方法、索引、聚集/非聚集、唯一索引、维护成本） | 主键/唯一索引/业务复合索引（如 `ix_reservation_gun_status_time`、`ix_notice_station_status_effective`、`ix_order_gun_time`、分区遥测索引）；在查询条件、连接条件、最大值/范围筛选列上建索引；避免无选择性重复索引，并在执行计划/索引设计中说明适用范围与维护成本。 |
| 视图 | 8 个 A 视图（`v_a_reservation_board`、`v_a_queue_board`、`v_a_parking_occupancy_live`、`v_a_reservation_fulfillment`、`v_a_public_notice_active`、`v_a_notice_delivery_stats`、`v_a_outage_affected_users`、`v_a_notice_revision_history`）是虚表，查询时由基本表动态生成；使用 `SQL SECURITY INVOKER`，简化多表查询并限制敏感字段暴露。 |
| 存储过程（模块化、一次编译、减少网络流量、安全机制） | 19 个 A 存储过程封装预约/改约/换枪/核验/排队/叫号/释放/资格消费/过期/公告/通知规则；只通过参数/OUT 返回值与调用方交互，过程内部不 `COMMIT`/`START TRANSACTION`，与调用方事务组成完整工作单位；应用账号只获 EXECUTE 与必要表权限（最小权限）。 |
| 触发器（事件自动激活、复杂完整性、前后状态、防止错误 DML） | 13 个 A 触发器：预约重叠兜底、预约/排队状态机、状态历史留痕、核验资格二选一、核验自动占位、公告状态机与版本快照、通知状态机；在 INSERT/UPDATE 时基于新旧行自动维护，防止绕过过程或接口的非法 DML。 |
| 事务及其特性（ACID） | 每个写命令在公共 `transaction(connection)` 中执行：原子性（成功提交/异常回滚）、一致性（完整性约束始终满足）、隔离性（并发操作不互相干扰）、持久性（提交后持久保存）；过程、触发器与审计记录（`console_security_event`）处于同一事务。 |
| 并发控制：丢失更新、污读、不可重读；封锁（X 锁/S 锁、封锁粒度、三级封锁协议、两段锁协议、死锁预防） | 预约/核验/取消按固定顺序对充电枪、预约/排队、占用行加排它锁（`SELECT ... FOR UPDATE`，X 锁）直到事务结束，实现两段锁协议；只读汇总/读取使用 `FOR SHARE` 共享锁（S 锁）或只读事务；统一锁顺序（预约/核验“枪→资格”、取消/释放“资格→占用”、退款“订单→原支付”）预防死锁；当前读而非旧快照避免丢失更新/不可重读，并发超卖、重复核验、超退由行锁+唯一约束兜底（已实测同枪并发预约仅一个成功、充电中不允许违规释放）。 |
| 数据库安全性（身份认证、存取控制、视图/授权、审计、加密） | 运营工作台独立 `console_account/console_session/console_security_event`；scrypt 随机盐口令哈希、失败次数锁定与会话超时、HttpOnly/SameSite Cookie、CSRF/来源校验；服务端角色授权（STATION/NOTICE/ADMIN/VIEWER 等）+ 数据库最小权限角色；A 不保存手机号/车牌，只引用用户/车辆编号；操作成功/失败写入安全审计，支持请求键幂等与追溯。 |
| 数据库恢复（转储/备份、日志、事务故障/系统故障/介质故障） | 本模块增量部署前先做 `mysqldump` 全量转储并记录 SHA-256；恢复/升级先进入备份或隔离库，不直接覆盖原库；事务故障由 `ROLLBACK` 撤销未提交事务，系统/介质故障依赖全量备份 + binlog 日志重做已提交事务（D 模块完成隔离恢复与 binlog 预检，A 模块遵守同一备份与增量原则）；A 状态历史、公告版本、通知记录为只追加审计痕迹。 |
| 数据库设计阶段（需求分析→概念结构→逻辑结构→物理结构→数据库实施→运行维护） | 需求分析：用例/鲁棒图、数据项清单；概念结构：局部 ER/全局 ER/UML 类图；逻辑结构：关系模式、码、函数依赖、3NF；物理结构：DDL、索引、视图、存储引擎/字符集；数据库实施：SQL 脚本、种子数据、联调资格准备、约束测试与 HTTP 验收；运行维护：增量迁移 `sql/A/12_recovery_protection.sql`、备份恢复、权限与审计维护。 |

## 4. 变更文件清单

- `sql/A/01_schema.sql`、`sql/A/03_procedures.sql`、新增 `sql/A/12_recovery_protection.sql`
- `app/database/procedure.py`（新增 `NOTICE_RECOVERY_ALREADY_PUBLISHED` 等中文消息）
- `app/web/a_models.py`、`app/web/a_operations.py`、`app/services/a_operation_service.py`、`app/web/auth.py`、`app/web/main.py`
- `frontend/src/components/AOperations.vue`、`frontend/src/pages/ResourcePage.vue`、`frontend/src/components/TransactionManager.vue`
- `scripts/prepare_a_demo.py`
- `tests/test_a_operations.py`、`tests/verify_a_operations.py`
- `modules/a/design/A_06_08_data_dictionary.xlsx`（按数据库重新生成，117 字段）
- `modules/a/README.md`、`modules/a/design/README.md`、`modules/a/design/06_reservation_queue.md`、`modules/a/design/08_notice.md`、`modules/a/design/A_TEST_REPORT.md`、`sql/A/README.md`、`frontend/README.md`、`modules/a/工具/check_a_materials.py`、`modules/a/工具/generate_data_dictionary.py`
- 本证据目录：`docs/verification/2026-12-18-a-operations/`

## 5. 剩余问题与交接

1. **待提交/合并**：本轮改动尚在本机工作区，需按团队流程提交到个人分支并 PR 到 `dev`；提交号/PR 号由提交后补填。
2. **其他机器部署**：已有库先备份，再执行 `sql/A/12_recovery_protection.sql`；新空库使用更新后的 `01_schema.sql`/`03_procedures.sql`。前端需重新 `pnpm --dir frontend run build` 并重启/刷新工作台。
3. **未做人工浏览器截图**：本轮通过真实库 TestClient HTTP + 前端类型检查/生产构建验证；人工浏览器逐项点击和截图仍待按《浏览器验收与分工》补做（STATION 预约/排队/核验/释放、NOTICE 公告/定向通知/恢复、VIEWER 拒绝）。
4. **联调演示注意**：在共享库运行 `tests/verify_a_operations.py` 中的过期批处理会按测试时钟处理库中旧的过期预约/排队；建议在隔离库验证，或在演示前用 `scripts/prepare_a_demo.py` 重新准备当前有效资格。当前有效资格约 1 小时后过期或核验后 30 分钟未开单会被超时释放，过期后重新运行脚本即可。
5. **待组会确认**：A 的操作角色是否允许 STATION 管理公告、NOTICE 处理预约（当前按分工：STATION 管⑥、NOTICE 管⑧、ADMIN 全量）；ACTIVE 订单异常释放的人工原因是否保留（当前保留并审计提示）；恢复通知由谁在 C 健康恢复/B 停运恢复后触发。

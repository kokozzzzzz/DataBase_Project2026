# C 工单流转、领退料与健康恢复证明（2026-12-18）

- 快速总览：[已做与未做汇总](已做与未做汇总_2026-12-18.md)

业务线/任务编号：③设备监控与故障工单、⑦备件库存与领用管理；C 本轮清单第 1–5 项。  
负责人/协作者：C；未替 A/B/D 创建业务页面，不替代组长机部署。  
需求来源和完成标准：任务书 ③⑦ 与 `docs/project/浏览器验收与分工.md`；要求有接口和页面、稳定演示数据/健康证明、区分已部署与脚本、完整复现步骤、同步设计/SQL/权限/测试材料。  
基线提交/分支/工作区状态：`yx-c-upload-20261202`，`c953318` + 本轮未提交工作区改动；本地 MySQL 8.4.13、会话时区 +08:00、端口 3360；Python 3.12.7；Node 26.14.0、pnpm 11.25.0。  
本次改动文件和服务入口：
- `app/services/c_service.py`：补充工单流转、备件计划/安装、入库/领用/退料/盘点/冲正、备件/仓库建档服务封装。
- `app/services/c_operation_service.py`、`app/web/c_models.py`、`app/web/c_operations.py`、`app/web/main.py`、`app/web/auth.py`：C 网页命令与只读详情接口、角色矩阵、错误转换。
- `frontend/src/components/COperations.vue`、`frontend/src/pages/ResourcePage.vue`、`frontend/src/status.ts`：设备运维/备件库存写操作页面、工单详情和库存流水抽屉。
- `app/prepare_c_demo.py`、`app/run_c_workflow_demo.py`：稳定演示夹具、故障/健康样本入口与可重复回滚证明。
- `sql/C/15_work_order_flow_tests.sql`：C12 回滚 SQL 验收。
- `tests/test_c_operations.py`、`tests/verify_c_operations.py`：单元与真实 HTTP 验收。
- `modules/c/design/工单流转与备件库存操作设计与实现.md`、`modules/c/design/C_组长机部署与演示清单_2026-12-18.md`、`modules/c/design/C_权限与账号授予指南_2026-12-18.md`、模块说明/部署文档同步。
- `scripts/deploy_c_heartbeat_scan.ps1`：增加已有凭据目录 ACL 幂等检查，避免重复部署时非提升终端在 `Set-Acl` 处报 `SeSecurityPrivilege`。
数据库增量及适用环境：本次 C 功能**无表/字段/过程新增**。核对本机库时发现原有 53 张基表、无运营认证表；在仓库外备份后执行了 `sql/web/00_install_console.sql`，现为 56 张基表/552 字段；备份摘要见 `backup.json`（备份文件在仓库外）。组长机若已有 56 表/认证表，不要重跑 `01`；只按缺失对象增量部署。  
接口/角色/错误/幂等/事务：`POST /api/c/commands` 复用公共 CSRF/来源、服务端角色、`run_operation` 幂等与审计；`MAINTENANCE` 做工单/计划/安装，`WAREHOUSE` 做备件/仓库档案和库存动作，`VIEWER` 只读，`ADMIN` 整合。同键同内容返回原结果、不同内容 409；无编号时服务端生成 `CWO-`/`CTX-`；失败回滚并记失败审计；库存过程均在调用方事务内完成，库存流水不可改删。  
用例/鲁棒图/ER/字典/关系模式对应位置：沿用 `modules/c/业务图/`、`modules/c/C_03_07_data_dictionary.xlsx`、`modules/c/C_03_07_physical_dictionary.csv`；本次操作与状态机说明见 [操作设计与实现](../../../modules/c/design/工单流转与备件库存操作设计与实现.md)。  
SQL双实现与执行计划位置：原有 `sql/C/06_business_queries.sql`、`sql/C/12_explain_queries.sql` 保留；2026-12-18 另新增 `sql/C/16_query_alternatives.sql`、`scripts/verify_c_queries.py` 及 [6组双实现/12份计划证据](../2026-12-18-c-query-alternatives/README.md)；本次新增 `sql/C/15_work_order_flow_tests.sql`。  
验收命令、环境和实际结果：见下表与原始输出文件。  
原始日志/截图/结构化报告位置：本目录 `pytest.txt`、`c-module.txt`、`c-module/verify_c_module.json`、`c-operations-http.txt`、`c-operations-http.json`、`c-workflow-demo.txt`、`c-workflow-demo.json`、`c11-gap-closure.txt`、`c12-work-order-flow.txt`、`frontend-build.txt`、`c-demo-fixture.json`、`ui-browser-verification.txt`、`local-tasks-verification.txt` 及 `ui-*.png` 截图。  
测试数据副作用及审计编号：本机保留 `C-DEMO-*` 演示夹具（当前编号见 `c-demo-fixture.json`）；真实 HTTP 验收保留 `COPS-<token>` 虚构设备/用户/车辆/备件/仓库/库存流水、闭环工单、告警和审计；浏览器验收临时账号 `ui_*_f15b8b24` 已全部禁用、`auth_version+1` 并删除会话；本机计划任务会按 180 秒心跳阈值把超时桩置 `OFFLINE` 并幂等创建离线待办，告警任务当前无 `OPEN` 告警故入队 0；调试期间不通过检查的随机前缀夹具同样保留且不删除不可变流水；2026-12-03 的 `abcd-first/second.json` 历史证据未改写。  
已完成/未完成/阻塞/需其他成员处理：见下方。  
本人可以解释的设计与协作内容：工单状态机由数据库触发器/过程保证；库存行锁与 `version_no` 控制并发生死；`verify` 通过只关闭工单不恢复设备；健康窗口以复核后/最近异常后连续 NORMAL 样本计算；网页角色和数据库角色是两层独立边界；演示证明脚本使用历史会话时钟且全事务回滚，不向业务表写未来遥测。  
提交号/PR：本轮未提交/未推送，等待用户审阅。

## 实测结果

| 检查 | 实际结果 | 证据 |
| --- | --- | --- |
| 全仓单元测试 | **371 passed** | [pytest.txt](pytest.txt) |
| C 模块只读验收 | 全部项目 PASS（8 表/2 支持表、6 视图、16 过程、11 触发器、分区同步、库存/备件/引用不变量） | [c-module.txt](c-module.txt)、[verify_c_module.json](c-module/verify_c_module.json) |
| C09–C11 回滚 SQL | C09、C10、C11 全部 PASS | [c11-gap-closure.txt](c11-gap-closure.txt) |
| C12 工单+领退料回滚 SQL | PASS | [c12-work-order-flow.txt](c12-work-order-flow.txt) |
| 真实 MySQL + FastAPI HTTP 验收 | **16 项 PASS**；含角色拒绝、非法流转、重放/冲突、库存流水、工单详情、备件对账、复核后健康门槛 | [c-operations-http.txt](c-operations-http.txt)、[c-operations-http.json](c-operations-http.json) |
| 故障→工单→备件→修复→恢复证明 | **4 项 PASS**；回滚后 alarm/work_order/pile/order 残留均为 0 | [c-workflow-demo.txt](c-workflow-demo.txt)、[c-workflow-demo.json](c-workflow-demo.json) |
| 前端类型检查与构建 | `vue-tsc -b && vite build` 成功，2235 模块；保留已有大包提示 | [frontend-build.txt](frontend-build.txt) |
| 浏览器角色/页面验收 | 真实浏览器检查通过：MAINTENANCE 6 项工单动作、WAREHOUSE 7 项库存动作、VIEWER 无操作按钮、ADMIN 两类按钮均有；工单/库存详情抽屉可打开；修复抽屉状态/时间显示后重新构建复核 | [ui-browser-verification.txt](ui-browser-verification.txt)、`ui-*.png` |
| 本机计划任务 | 两个 C 任务已注册并运行成功：`LastTaskResult=0`；心跳检测 27–28 台、告警 `Queued 0`；使用项目账号 + 占位 `1290339696` | [local-tasks-verification.txt](local-tasks-verification.txt) |
| 演示夹具状态 | `C-DEMO-PILE-01`/1号枪 READY，库存 20，无活动告警/工单（演示前重跑 `setup` 刷新心跳） | [c-demo-fixture.json](c-demo-fixture.json) |

真实 HTTP 验收（[verify_c_operations.py](../../../tests/verify_c_operations.py)）使用临时 `MAINTENANCE/WAREHOUSE/VIEWER` 账号和独立隔离设备，业务写入连接冻结在历史测试时钟 `2026-12-17 08:00:00`（不改全局/认证时钟）。16 项通过包括：仓库登记/入库、同键重放、流水编号重复拒绝、盘点调整与冲正、故障后 B 开单拒绝、派单/重放/告警已受理、领用2/安装1/退库1闭合、复核通过后工单关闭但告警保持 ACKNOWLEDGED/枪保持 FAULT、未接单工单取消、选项/工单详情/库存详情接口、只读角色与未登录拒绝、维修复核后未达标拒绝、2条样本跨度不足拒绝、3条且跨度≥10分钟后恢复并允许开单。

证明脚本（[run_c_workflow_demo.py](../../../app/run_c_workflow_demo.py)）在回滚事务中复用正式 C 服务、B `open_order` 与 A 预约/核验，不等待 10 分钟、不改全局时钟、不写未来遥测。其测试设备是隔离临时设备，因此不依赖稳定演示夹具当前最新心跳；稳定夹具用于页面人工演示。

## 已完成

- 工单流转、备件计划/安装、领退料、库存调整/冲正接口与操作页面已接入；角色按 `ADMIN/MAINTENANCE/WAREHOUSE/VIEWER` 控制。
- 稳定演示夹具准备、故障注入、逐条健康样本命令和快速回滚证明脚本已提供并实测。
- 组长机扫描任务/增量/专用账号/配置/复现步骤已写入 [C_组长机部署与演示清单](../../../modules/c/design/C_组长机部署与演示清单_2026-12-18.md)，权限授予步骤写入 [C_权限与账号授予指南](../../../modules/c/design/C_权限与账号授予指南_2026-12-18.md)。
- ③⑦设计、SQL、权限与测试材料已同步到 `modules/c/design/`、`modules/c/C_*`、`sql/C/15_work_order_flow_tests.sql` 及本目录。
- 2026-12-18 本机重新注册并验证两个 C 计划任务（项目账号 + 占位 `supervisor_id=1290339696`）；完成真实浏览器角色/操作/详情检查并保存截图；修复详情抽屉的原始英文状态、ISO 时间和 0/1 显示。

## 未完成/边界/需他人处理

- **本机任务不是正式最小权限部署**：心跳/告警任务复用 `.env` 的 `MySQL84`（库级 ALL），告警暂用占位 `supervisor_id=1290339696`。**组长机尚未部署计划任务**，须由管理员创建专用账号、确认真实 `supervisor_id` 后按清单重新注册并至少观察两次成功运行。
- 告警升级任务需团队确认真实 `supervisor_id`，并准备具升级/通知权限的专用账号（可用现有 `cp_c_maintenance_operator` 角色按指南配置）；`cp_c_heartbeat_scanner` 不能直接用于告警升级。
- 数据库角色元数据复验需要 MySQL 管理员；当前 `.env` 的 `MySQL84` 不能查询 `mysql.user`，本轮没有冒称完成管理员角色复验。管理员需执行 `14_security_roles_verify.sql` 并按 `C_更新操作` / 权限指南做实际低权限账号正反向测试。
- 本次是真实 MySQL+TestClient+构建验收，并已用真实浏览器自动化完成角色/操作/详情检查；**未冒称人工手工逐项点击**，人工手工验收复核步骤见部署与演示清单。
- 短信/邮件外部投递未实现；告警升级只写通知队列。外部服务商和联系人映射仍需团队决定。
- 本机心跳任务会持续按 180 秒阈值扫描；演示桩超过 180 秒未刷新心跳会被置 `OFFLINE`，页面演示前需运行 `python -m app.prepare_c_demo setup` 或临时停用心跳任务，演示后按需恢复。

## 文件与数据环境说明

- 本地数据库当前 56 张基表/552 字段（其中 3 张认证表为本轮核对后补装）；C 业务 8 表 + 2 支持表及 16 过程/11 触发器/6 视图均存在。
- 本轮用例使用的 `C_DEMO`/`COPS` 测试数据是课程虚构夹具；不要把编号当作真实设备或直接清理库存/工单审计。
- `c-demo-fixture.json` 由 PowerShell 捕获时保留了 UTF-16 编码；内容已按最终运行重写为 UTF-8；原始测试输出文件未改写。

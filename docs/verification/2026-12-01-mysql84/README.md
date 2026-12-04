# MySQL 8.4.13升级与全组最终联调

日期：2026-12-01。代码基线：dev/ning_1+2的d6f448d。本次按组长决定将最终参考环境统一为MySQL **8.4.13 LTS**，Python参考3.12.9，InnoDB、utf8mb4_0900_ai_ci、会话时区+08:00。端口、账号、密码和CA路径由各成员自行配置，不能照抄组长凭据。

## 本次已完成

- 备份组长旧8.0.46库，旧程序及原数据目录保留；旧备份已在8.4独立库 `charging_platform_archive_80` 恢复，51表行数与迁移前一致。该归档不是当前应用工作库。
- 在D盘独立建立8.4.13、独立数据目录/端口、TLS应用连接和项目Python环境，不覆盖旧库，不共用数据文件。
- 从当前正式脚本创建完整53张物理基表（51张业务表 + 2张C技术支持表），导入D/A基础数据、B-FORMAL-v1、C数据及D结算数据。当前工作库是可复现的虚构集成数据；旧库独有测试记录保存在备份及archive_80中，没有自动混入新种子。
- D成员反馈159项单元测试及各模块真实验收通过；本工作区当前全仓Python单元测试为170 passed。本轮 C 充电桩心跳超时离线判定、维修后健康恢复的 SQL 验收、扫描器角色元数据检查及 8 个 ABCD 联合场景已在 8.4 实例通过；新增 Windows 部署脚本，但目标机器上的账号创建、任务注册和实际扫描仍需本机管理员运行并验收。
- 通过D角色元数据验收及实际低权限账号测试：允许读结算汇总视图，禁止读用户手机号密文，禁止写结算表。此项只证明列明角色和测试路径，不等于全组所有角色均已验证。
- 新8.4工作库全量备份及隔离恢复通过，51表逐行内容指纹及视图/过程/触发器数量一致；D恢复不变量通过。binlog配置ROW、同步落盘、保留7天。没有将“配置通过”当成“时间点恢复已经演练”。
- modules/a/D版本验收识别改为8.4系列，避免成功运行仍提示旧版本警告；SQL入口支持本机.env里的DB_MYSQL_CLIENT，避免误调用PATH中的旧MySQL5.1客户端。

本次没有为业务表新增字段或改主外键。当前空库DDL已经包含D的负净结算额规则、视图和过程，因此新库不用再执行D的一次性旧约束升级脚本。

## 组长本机怎么用

所有新环境配置集中在 `D:/ChargingPlatform_MySQL_8.4.13`。应用连接127.0.0.1:13384、charging_platform；凭据在本机受限private目录，项目.env不入Git。启动、停止、客户端和状态脚本见该目录README。

在项目根目录运行命令时，推荐先在VS Code选择解释器 `D:/ChargingPlatform_MySQL_8.4.13/python/Scripts/python.exe`。终端也可用完整路径代替python。不要使用旧8.0环境脚本控制新实例。

## 队友升级步骤

1. 保存自己的工作，更新dev并合入个人分支；先备份本机原数据库，保留原版本及数据目录。
2. 安装8.4.13到独立位置，使用独立数据目录和可用端口。参考官方下载页：https://dev.mysql.com/downloads/mysql/8.4.html 。本机复用了已有官方8.4.13发行程序并核对复制前后的mysqld文件SHA256，没有声称重新下载或校验过ZIP。
3. 配置本机.env的DB_HOST、DB_PORT、DB_USER、DB_PASSWORD、DB_NAME；可选DB_SSL_CA和DB_MYSQL_CLIENT。数据库名统一charging_platform；新实例必须用8.4客户端连接，数据库服务与客户端版本分别确认。
4. 使用独立的空开发库按下面顺序安装。只用于空库/对应模块空表，不能向已有数据重复导入：

```powershell
python -m app.run_sql --file sql/00_install_all.sql
python -m app.run_sql --file sql/00_seed_all.sql
python -m app.seed_b_integration --commit
python -m app.run_sql --file sql/C/05_seed.sql --commit
python -m app.run_sql --file sql/D/05_settlement_seed.sql --commit
```

空库安装会由 `00_install_all.sql` 一并创建两张 C 辅助表（遥测分区查询副本、告警通知队列），不改变原51张业务表的主外键。已有库单独备份后执行 `python -m app.run_sql --file sql/C/10_c_gap_closure.sql`。安装需具备DDL和创建过程/触发器权限；若应用账号权限不足，维护操作使用 `--admin` 并交互输入本机root密码。角色安装、权限验收需管理员，过程运行使用公共事务。保留数据迁移时先恢复到隔离库核对，再按对象状态规划增量，不直接套用这组空库命令。

历史验收证据中的“51表”按原业务表口径统计；当前全新安装的物理基表总数为53（51张业务表、2张C技术支持表），支持表不纳入业务表每表20行门槛。

5. 完成验证，发现FAIL必须定位，不能只看命令返回0：

```powershell
python -m pytest -q
python -m app.run_sql --file sql/00_verify_all.sql
python -m app.run_sql --file sql/D/00_verify_d_all.sql
python tests/verify_a_module.py
python tests/verify_b_workflow.py
python tests/verify_c_module.py
python -m app.run_sql --file sql/C/11_gap_closure_tests.sql
python tests/verify_abcd_integration.py
```

`11_gap_closure_tests.sql` 回滚所有测试告警、工单、采样及通知记录，覆盖超时升级、幂等、恢复门槛和达标解除。ABCD并发库存用例每次会新建独立的测试桩、枪和车位，并保留已闭环的虚构工单、测试设备及库存流水；重复运行不会复用旧设备的遥测记录，但会累积这些验收审计数据，不应直接删除。并发用例使用统一的历史测试时间轴，健康样本依次递增，且不晚于实际当前时间。D事务演示入口及完整指令见 `modules/d/design/FINAL_ACCEPTANCE.md`；其中旧8.0环境说明属历史，版本以本目录为准。

C成员此前的 C 结构/数据验收、分区 EXPLAIN、查询计划及三类角色实测为历史证据。本轮已重新执行 `sql/C/11_gap_closure_tests.sql` 和更新后的 `sql/C/14_security_roles_verify.sql`，C09–C11、C01–C10 及 ABCD 联合场景通过。六条计划的 `实测/C/06_query_plans.txt` 按本机要求被 Git 忽略，不随提交上传，可用 `sql/C/12_explain_queries.sql` 重现。

## 本次结算数据与证据

工作库每张表≥20行。D结算为40结算单、60明细、20差异、40确认、40发票；B40笔足额支付订单、80条费用分段、80条SUCCESS和20条FAILED支付、20笔次月退款。结算收入不能把失败支付算进去。

[实测目录](实测)保存测试输出、JSON与备份摘要。SQL备份、真实密码、TLS私钥、数据目录和Python环境只保留本机，不提交仓库。

## 后续与交接

- A：在自己的8.4环境复验预约、释放车位、停运通知，校对个人材料；本次组长验收不替代本人操作说明。
- C：本轮充电桩心跳超时离线检测入口、SQL测试和第四角色元数据已验收；心跳任务已在本机部署。截至 2026-12-03 17:36，告警升级任务已连续六次成功运行，但暂用占位 `supervisor_id=1290339696`；须替换为真实负责人编号后才可用于实际路由。短信/邮件服务商及收件人配置仍缺，队列入队不代表外部送达。
- D：核对8.4结算、权限和恢复结果，将本人的运行说明更新到新参考环境；已有8.0证据保留日期及版本，不改写成8.4实测。
- modules/b/组长：汇总全局ER、统一物理字典、业务用例、关系模式与范式说明，汇总全组权限/性能证据，完成最终报告及提交清单。
- 全组：补齐PPT、5分钟全员发言录像、各人按个人模板提交的PDF、成员姓名命名的小组ZIP和会议/贡献记录。资料齐全并核对任务书后，才能宣布全部交付完成。

本次代码与README由组长审核提交PR到dev；本轮没有自动提交、推送或合并GitHub。

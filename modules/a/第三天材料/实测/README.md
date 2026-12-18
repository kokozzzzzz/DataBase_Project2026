# A 模块本机实测记录

> 本目录是 **MySQL 8.0.46 历史证据**，保留原日期、版本和截图。MySQL 8.4.13 新增复验见 [`modules/a/第四天材料/8.4复验_2026-12-02/`](../../第四天材料/8.4复验_2026-12-02/README.md)。

- 时间：2026-11-20（本机原始实测）；2026-11-21 在独立 MySQL 8.0.46 临时实例完成空库一键安装与“仅补装 A”复验；2026-11-30 在独立 MySQL 8.0.46（端口 3307）重置空库后重新生成下列证据
- 环境：MySQL 8.0.46 / InnoDB / `utf8mb4_0900_ai_ci`；Python 3.12 + PyMySQL
- 数据库：`charging_platform`
- 数据来源：D 核心种子（20 用户/20 车辆）+ A 本地共享夹具（4 场站/20 枪/20 车位/20 停运计划）+ A 种子（10 表 ≥20 行）
- 说明：`sql/A/00_local_shared_fixtures.sql` 仅用于本地联调；B 正式场站种子到位后应替换，不影响 A 表结构和业务规则。
- 复验记录：[跨模块安装与 D 结算数据链复验](../../../../docs/history/2026-11-21-installation.md)。空库/补装 A 后 A01～A17 均 PASS；B 固定交易集与 D 结算预检 DP03=40、DP06=20 均 PASS。
- 2026-11-30 复验结论：在干净种子上 `07_verify.sql` 全 PASS、`08_constraint_tests.sql` 16 PASS、`verify_a_module.py` 28 PASS（含并发 2 项）、全仓 `pytest` 159 passed（A 相关 48）；换枪、取消排队、超时释放、公告修改/恢复/过期均通过真实库验收。

## 文件说明

| 文件 | 内容 | 结果 |
| --- | --- | --- |
| `verify_a_module.txt` | `tests/verify_a_module.py` 结构/数据/事务/并发/新增业务验收 | 28 PASS / 0 FAIL |
| `verify_a_module.json` | 上述验收的机器可读结果、行数、环境 | 28 PASS |
| `ABCD_A_本机联调.json` | A/B/C/D 跨模块联调（A 预约/核验/公告 + B 开单 + C 停运 + D 用户） | 7 组场景全部 PASS |
| `upgrade_a_procedures.txt` | `sql/A/09_upgrade_procedures.sql` 旧库升级（DROP/重建 19 过程 + 刷新视图） | 执行成功；表/触发器/数据不变 |
| `schema_verify.txt` | `sql/A/07_verify.sql` 只读结构与数据检查 | 全部 PASS（19 过程） |
| `constraint_tests.txt` | `sql/A/08_constraint_tests.sql` 16 项约束/触发器/过程测试 | 16 PASS / 0 FAIL |
| `business_queries.txt` | `sql/A/06_business_queries.sql` Q01～Q07 输出 | 执行成功；Q07 冲突 0 行 |
| `explain_queries.txt` | `sql/A/10_explain.sql` 的 Q01/Q02/Q04/Q05/Q07 `EXPLAIN ANALYZE` | 执行成功；Q04 走 `ix_order_gun_time` |
| `rbac_roles.txt` | `sql/A/11_security_roles.sql` 四角色创建与授权 | 执行成功；不授予 DELETE/DROP/GRANT |
| `rbac_grants.txt` | `SHOW GRANTS FOR 'cp_a_notice_operator'@'%'` | 授权明细，仅 SELECT/INSERT/UPDATE/EXECUTE |
| `截图/` | 10 张真实系统窗口截图（conhost 控制台 + PrintWindow） | 见 `截图/README.md` |
| `unit_tests.txt` | `pytest -q` | 全仓 159 passed（A 相关 48） |
| `demo_reservation.txt` | ⑥ 预约/排队/车位只读看板 | 正常输出 |
| `demo_notice.txt` | ⑧ 公开公告/送达统计/受影响用户只读看板 | 正常输出 |
| `demo_reservation_workflow.txt` | 预约→核验→占位事务回滚 | PASS，行数不变 |
| `demo_notice_workflow.txt` | 定向停运公告→发送→撤回事务回滚 | PASS，行数不变 |
| `demo_concurrency.txt` | 两个连接同枪同时段预约 | A 成功、B `RESERVATION_GUN_OVERLAP`、清理 0 残留 |

## 关键数字

| 项目 | 数量 |
| --- | --- |
| A 表 | 10 |
| 字段 | 116 |
| 外键 | 34 |
| CHECK | 40 |
| 视图 | 8 |
| 存储过程 | 19 |
| 触发器 | 13 |
| 业务查询 | 7 |
| 执行计划 | 5 条 EXPLAIN ANALYZE |
| RBAC 角色 | 4 |
| 约束测试 | 16 |
| Python 单元测试 | 48（A 相关；全仓 159） |
| 真实数据库验收 | 28（含并发 2 项） |

## 复现

```powershell
Copy-Item .env.example .env   # 填写本机 MySQL 密码
.\.venv\Scripts\python.exe tests/verify_a_module.py --output modules/a/第三天材料/实测
.\.venv\Scripts\python.exe -m pytest -q
```

SQL 脚本在仓库根目录按 `modules/a/design/README.md` 第 9 节顺序执行。并发演示会短暂提交一条预约用于验证行锁，脚本结束自动清理。

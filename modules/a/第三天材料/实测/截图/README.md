# A 模块实测截图

这些 PNG 是 **Windows 真实控制台窗口截图**：使用 `conhost.exe cmd.exe` 打开独立控制台窗口，
在真实 MySQL 8.0.46 / Python 3.12 环境中执行下列命令，然后通过 Windows `PrintWindow`
截取整个控制台窗口（含标题栏）。不是终端样式渲染图。

| 文件 | 内容 |
| --- | --- |
| `01_数据库对象检查_上.png` | `SOURCE sql/A/07_verify.sql`：A01～A07，表/视图/过程/触发器数量与行数 |
| `01_数据库对象检查_下.png` | 同一窗口下半部分：A07～A13 冲突与状态一致性检查 |
| `02_约束测试_16项.png` | `SOURCE sql/A/08_constraint_tests.sql`：T01～T16 全部 PASS |
| `03_真实验收_28项.png` | `python tests/verify_a_module.py`：28 PASS / 0 FAIL |
| `04_预约流程_事务回滚.png` | `python -m app.run_reservation_workflow_demo`：预约→核验→占位 |
| `05_公告流程_事务回滚.png` | `python -m app.run_notice_workflow_demo`：定向公告→发送→撤回 |
| `06_同枪并发预约.png` | `python -m app.run_reservation_concurrency_demo`：一个成功、一个被拒绝 |
| `07_执行计划_Q04.png` | `EXPLAIN FORMAT=TREE` Q04，相关子查询走 `ix_order_gun_time` |
| `08_业务查询_Q01_Q07.png` | Q01 预约压力 + Q07 冲突扫描 0 行 |
| `09_RBAC角色.png` | `sql/A/11_security_roles.sql` + `SHOW GRANTS` 授权明细 |

> 截图内容来自本机真实执行；如果重新执行 SQL/Python 后数据变化，重新运行对应命令并截屏即可。

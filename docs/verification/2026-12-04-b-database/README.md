# B数据库要求补齐验收（2026-12-04）

基线origin/dev合并提交9c5f2b9；工作分支feature/b-database-20261204。本轮无表/字段增量，仍56表552字段。新增②退款存储过程并接回正式服务，建立三个B数据库角色，补6组12条SQL和实际计划。

## 实测结果

- 数据库对象、实际低权限账号及SQL等价性：38项PASS；[原始输出](database-checks.txt)、[完整结果和授权/索引/计划计时](results.json)。
- 全仓单元测试：287 passed；[原始输出](pytest.txt)，原有TestClient依赖弃用提示1条。
- 新过程正式接入后的真实交易HTTP回归：25项PASS；[输出](transaction-regression.txt)、[JSON及业务编号](transaction-regression.json)，包括券、收付、事务回滚和并发超退。
- 每线3条关键查询，每条A/B两个实现，结果均非空且逐字段相等。12份EXPLAIN ANALYZE原文与3轮交替实际SELECT/取数耗时保留；小型测试库结果不外推普遍速度。
- 部署前私有全库备份已完成；[摘要和指纹](backup.json)，实际备份及凭据不提交。

[对象/角色/升级设计](../../../modules/b/design/数据库对象与权限实测.md)；[SQL双实现及比较](../../../modules/b/design/SQL双实现与执行计划比较.md)。①②各3视图、1过程与触发器有对应，不将Python函数当数据库过程。

## 复现

从仓库根目录运行python tests/verify_b_database.py --help；已有部署不加--deploy。需通过--admin-password-file指向本机私有管理员密码文件，--output指定新证据目录；密码值不进入命令。第一次部署加--deploy、--mysqldump和--backup-dir，先备份再部署；同名过程或DEFINER存在时拒绝重复部署，需核对实际安装状态。不要在已有库运行空库安装。

SQL原文为sql/B/09_refund_procedure.sql、10_security_roles.sql、11_query_alternatives.sql。角色按实例安装，本机已部署；其他成员更新本轮服务前须先安装09及授予运行账号EXECUTE。SQL财务角色只能执行退款过程，不能直接写退款；全组API运行账号还需A/C/D权限，不宣称这三个角色覆盖整套应用。

## 数据及证据边界

临时数据库登录账号已清理，角色和锁定DEFINER保留；没有把密码/密码校验值写进证据。正向审批/退款探针回滚；RBAC专用未审测试申请保留并明确标注，含调试迭代夹具。交易回归使用独立TX标记数据和历史业务连接时钟，保留审计，未改全局或认证时钟。TestClient是真实数据库接口验收，未冒称人工浏览器点击。

本轮调试先修正验证脚本的文本转义及查询参数处理，再按实际拒绝补齐锁定DEFINER的本过程EXECUTE及加锁所需主键列权限；最终38项结果为修正后实测，不用早期部分通过输出当作最终结果。

复现依赖本机TX交易测试夹具，不能照搬别人报告中的自动编号。管理员安装09/10后，先在本机运行verify_transaction_commands.py生成新的本机报告，再给verify_b_database.py传--transaction-fixture-report该报告路径；脚本会同时核对订单编号和TX场站前缀，拒绝误用其他业务数据。--deploy为已有本机夹具环境提供先备份再安装的一次性便捷入口，不是重复升级入口。

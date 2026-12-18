# B设施维护与公共写框架验收（2026-12-04）

## 范围与环境

本轮完成运营商、场站、车位、桩、枪登记，场站资料维护、投运验收、禁用枪启用、型号变更申请和另一账号审批；提供公共权限、CSRF、事务、幂等与操作审计范例。不是全部B业务或全组最终验收。

本机MySQL 8.4.13、charging_platform、会话时区+08:00；接口测试通过FastAPI TestClient调用实际路由并访问真实MySQL，不等同于浏览器人工逐项验收。数据库56表552字段，新增审计4字段，业务表结构未重建。变更前已全量备份，私有备份不进仓库；[备份摘要](backup.json)只存大小和指纹。

## 实测结果

| 检查 | 结果与证据 |
|---|---|
| 全仓单元测试 | 233 passed；[原始输出](pytest.txt)。有一条现有TestClient依赖弃用提示 |
| 真实数据库HTTP | 14项全部PASS；[最终输出](real-http-final.txt)、[报告及测试对象编号](real-http-final.json) |
| 登录与权限回归 | 13项PASS；[报告](auth-regression.json) |
| 全组SQL检查 | 无FAIL/WARN；[原始输出](all-sql.txt) |
| 前端类型检查与生产构建 | pnpm build成功；保留已有Element Plus大包提示，不是构建失败 |
| 数据库结构 | [实际元数据快照](schema_snapshot.json)；56表552字段 |

真实HTTP覆盖：只读角色拒绝、重放、请求键冲突、唯一冲突、旧资料覆盖、无效关联、功率约束、投运保持离线、C健康恢复后启用、禁止自审、审批状态机、两连接并发、失败审计、业务与成功审计共同回滚。失败不保留占用请求键，允许更正后重新操作。

测试登记设施、健康遥测、型号变更和审计保留，有意不删业务审计；对象编号见JSON。临时账号均已禁用、会话已删除；回滚夹具无残留。不得把这些设备当真实运营设备或直接删除审计数据。

## 安装与复现

已有库：先备份，执行sql/web/02_operation_audit.sql与sql/B/08_facility_protection.sql各一次；本机已执行，不再重复。全新业务安装入口sql/00_install_all.sql已包含B08；运营账号表单独使用sql/web/00_install_console.sql，不能在已有账号库执行01重建。

```powershell
python -m pytest -q
python tests/verify_facilities.py --help
python tests/verify_console_auth.py auth-regression.json
pnpm --dir frontend run build
```

真实验收应在可写测试库运行，会留下注明用途的夹具。密码只在本机配置，不写进命令、报告或截图。审计升级和设施保护的SQL客户端均退出0且无标准输出，因此保留的两个迁移txt为空，不能将空日志当作单独验收证明；上述元数据和行为测试提供部署后的证明。

## 设计与边界

[设计与实现](../../../modules/b/design/设施维护设计与实现.md)、[公共写接口规范](../../project/公共业务写接口规范.md)包含接口、角色、类型、事务和图。用例、鲁棒、实体关系图提供DOT/SVG/PNG；图来自当前结构，不代替全局ER和完整3NF分析。

当前选择项上限500、申请100；待补分页搜索。正式最小权限数据库账号、全部生命周期场景、费率发布、订单网页闭环、B两线SQL双实现与完整设计资料仍在后续台账。当前API角色检查不等同于B数据库角色已经实测完成。成员机器计划任务不代表本机已部署。

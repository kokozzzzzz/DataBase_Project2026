# B费率发布验收（2026-12-04）

## 本轮实现

沿用设施公共框架实现未来费率版本发布、全天时段校验、显式接续、旧日期变化拒绝、同站串行锁、重复请求保护和审计；可从场站页面的“费率发布”查看并操作。数据库结构不变：MySQL8.4.13、charging_platform、+08:00、56表552字段；无需再次迁移。

## 验收结果

- 全仓250 passed；[原始输出](pytest.txt)。保留现有TestClient依赖弃用提示。
- 真实数据库HTTP验收11项PASS；[最终原始输出](real-http-final.txt)、[最终JSON及测试对象编号](real-http-final.json)。TestClient调用实际路由访问真实库，不等同于浏览器逐项操作验收。
- 发布/重放、权限、禁止追溯、日期重叠、过期接续、明确接续、相邻日期、两账号并发、接续及审计共同回滚、版本查询全部通过。
- 既有order_fee_detail金额/价格、charging_order金额/确认时间验收前后SHA256一致，指纹见报告；未给既有场站改费率。
- 前端vue-tsc类型检查与Vite生产构建通过，2227模块；保留既有Element Plus大包提示。

首次及最终验收各使用独立虚构测试场站并保留费率/审计，对象编号分别见[首次报告](real-http.json)与最终报告。首次控制台输出中文编码有损，real-http.txt仅保留原始诊断；最终输出已设置UTF-8，结果以最终报告为准。临时运营账号全部禁用、会话清理。没有部署新的计划任务或改动真实外部支付/通知。

## 复现

```powershell
python -m pytest -q
python tests/verify_tariff_publication.py --help
python tests/verify_tariff_publication.py tariff-result.json
pnpm --dir frontend run build
```

真实验收只在可写测试库执行，会留下有用途标识的夹具；配置和备份不进Git。[设计与图](../../../modules/b/design/费率发布设计与实现.md)及[公共规范](../../project/公共业务写接口规范.md)同步保存。

## 边界

API站点锁保护经本服务的发布，不能替代数据库最小权限；B②的数据库过程/触发器及权限实测仍须补核。只支持未来版本，不回改历史价格、不删除旧版。查询最近100版，场站选择上限500，后续扩容需分页搜索。本轮不代表开单至退款网页闭环已完成。

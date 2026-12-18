# B设计资料

> 规范汇报版业务图（2026-12-18）：①设施管理、②充电交易各 3 张黑白规范图（用例图、鲁棒图、Chen 局部 E-R 图）见 [B 模块业务图](../业务图/README.md)。`diagrams/` 下原图作为历史设计与过程资料保留。

当前维护①设施与②交易的局部设计。图的DOT源和PNG成对保存，编号一致。此次只规范路径和命名，没有重新绘制或改变实体关系。

| 编号 | 设计内容 | 源文件 | 图 |
|---|---|---|---|
| 01 | 设施用例 | [DOT](diagrams/01_facilities_use_cases.dot) | [PNG](diagrams/01_facilities_use_cases.png) |
| 02 | 设施鲁棒 | [DOT](diagrams/02_facilities_robustness.dot) | [PNG](diagrams/02_facilities_robustness.png) |
| 03 | 设施局部ER | [DOT](diagrams/03_facilities_er.dot) | [PNG](diagrams/03_facilities_er.png) |
| 04 | 交易用例 | [DOT](diagrams/04_charging_use_cases.dot) | [PNG](diagrams/04_charging_use_cases.png) |
| 05 | 交易鲁棒 | [DOT](diagrams/05_charging_robustness.dot) | [PNG](diagrams/05_charging_robustness.png) |
| 06 | 交易局部ER | [DOT](diagrams/06_charging_er.dot) | [PNG](diagrams/06_charging_er.png) |

历史关系模式和物理字典在[day-02](../history/day-02)，原第一阶段字典在[day-01](../history/day-01)。最新全库元数据以[集成结构快照](../../../docs/verification/2026-12-04-b-facilities/schema_snapshot.json)为准。后续设施维护/费率管理/写接口开发必须同步补对应需求、状态、字段约束和验收位置。

## 2026-12-04新增设施维护

[设施维护设计与实现](设施维护设计与实现.md)记录本轮需求、数据项、状态、实体关系及数据库保护。07/08/09分别为新用例图、鲁棒图和本轮涉及实体图，均含DOT/SVG/PNG；01—06原图保持历史基础，不覆盖。

- 12月4日第二部分：[费率发布设计与实现](费率发布设计与实现.md)，含用例/鲁棒/局部关系图及真实库验收。

- 12月4日第三部分：[交易操作设计与实现](交易操作设计与实现.md)，含7动作角色、事务与当前用例/鲁棒/物理关系图及25项真实库HTTP。

- 数据库收尾：[对象与角色实测](数据库对象与权限实测.md)、[SQL双实现比较](SQL双实现与执行计划比较.md)，①②各3查询×2实现、38项数据库检查及25项交易回归通过。

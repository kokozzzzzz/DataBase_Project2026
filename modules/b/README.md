# B 场站设施与充电交易

> 2026-12-04：设施登记/资料更新/投运/型号审批的后端及操作表单已接入，见[设计与实现](design/设施维护设计与实现.md)。公共写框架见[接入规范](../../docs/project/公共业务写接口规范.md)。费率管理及订单写页面继续推进。

这里就是当前项目的B模块资料目录，负责①场站与充电设施、②充电订单与计费。正式运行代码不在历史材料中，使用下表入口。

## 当前从哪里看

| 内容 | 位置 |
|---|---|
| 全组当前状态及任务 | [项目总控](../../docs/project/README.md) |
| B逐项需求与缺口 | [B任务书覆盖表](../../docs/verification/2026-12-02-team/B任务书覆盖与缺口.md)，其中登录等旧状态以最新集成记录更新 |
| 最近完整库验收 | [C与登录集成](../../docs/verification/2026-12-03-c-auth/README.md) |
| B计费与订单正式服务 | [charging_service.py](../../app/services/charging_service.py)、[charging_billing.py](../../app/services/charging_billing.py) |
| B正式数据库对象 | [sql/B](../../sql/B) |
| B查询持久层 | [charging_repository.py](../../app/database/charging_repository.py) |
| B实际测试 | [结构验收](../../tests/verify_b_structure.py)、[业务验收](../../tests/verify_b_workflow.py)、[查询核对](../../tests/verify_b_queries.py) |
| 现有设计图 | [design](design/README.md) |
| 过程记录要求 | [成员开发与留证规范](../../docs/project/成员开发与留证规范.md) |

## 本目录结构

```text
modules/b/
├─ README.md              当前入口
├─ design/
│  ├─ README.md           设计资料索引与版本说明
│  └─ diagrams/           六组编号统一的用例、鲁棒和局部ER图
└─ history/
   ├─ day-01/             原第一阶段字典
   ├─ day-02/             原物理设计与建表验收
   ├─ day-03/             原交易接入与实测
   ├─ README_before_2026-12-04.md
   └─ directory-migration-2026-12-04.json
```

## 当前开发重点

已有订单、计费、支付退款服务和真实验收；下一步是设施登记维护、投运/变更审批、费率管理和受保护的业务写接口及页面。这些尚未因为本次整理而实现。新增设计写入design；验收记录按全组规范写入docs/verification，不另起一套B工程。

history里的版本、测试数字和环境均保留原阶段含义，不直接代表现在。已有图是设计基础，功能或字段变更后同步修订并记录，不能仅因文件名规范就视为最终定稿。

- 12月4日第二部分：[费率发布设计与实现](design/费率发布设计与实现.md)，含用例/鲁棒/局部关系图及真实库验收。

- 12月4日第三部分：[交易操作设计与实现](design/交易操作设计与实现.md)，含7动作角色、事务与当前用例/鲁棒/物理关系图及25项真实库HTTP。

- 数据库收尾：[对象与角色实测](design/数据库对象与权限实测.md)、[SQL双实现比较](design/SQL双实现与执行计划比较.md)，①②各3查询×2实现、38项数据库检查及25项交易回归通过。

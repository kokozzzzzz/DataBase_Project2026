# C ③⑦ 关键 SQL 双实现与执行计划证据（2026-12-18）

## 范围与结果

- SQL 文件：`sql/C/16_query_alternatives.sql`；比较脚本：`scripts/verify_c_queries.py`。
- 在只读一致性快照中逐行比较 A/B 两种写法，同时要求列名顺序一致；六组均 PASS。
- 每组同时保存 `EXPLAIN ANALYZE` 文本（`C1A.txt` 等）和传统 `EXPLAIN` JSON（`C1A.explain.json` 等）；结构化结果见 [results.json](results.json)。

| 组 | 业务线 | 查询内容 | 返回行数 | A/B 结果 |
|---|---|---|---:|---|
| C1 | ③ | 场站告警压力、已关闭工单数、最新样本 | 6 | PASS |
| C2 | ③ | 工单派单→接单→到场→维修耗时 | 34 | PASS |
| C3 | ③ | 24 小时异常遥测、活动告警、活动工单 | 36 | PASS |
| C4 | ⑦ | 活动维修工单未闭合备件与可用库存 | 10 | PASS |
| C5 | ⑦ | 30 天库存流水与高等级告警消耗 | 30 | PASS |
| C6 | ⑦ | 场站/告警等级/备件维保消耗 | 27 | PASS |

## 复现命令与环境

```powershell
python -m scripts.verify_c_queries --output docs/verification/2026-12-18-c-query-alternatives
```

本次环境：MySQL 8.4.13，数据库 `charging_platform`，会话时区 `+08:00`，测试时间 `2026-12-18 21:04:56`（见 `results.json`）。脚本使用 `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY`，不写业务数据。

## 计划文件

| 组 | A 写法 | B 写法 |
|---|---|---|
| C1 | [C1A.txt](C1A.txt) / [explain](C1A.explain.json) | [C1B.txt](C1B.txt) / [explain](C1B.explain.json) |
| C2 | [C2A.txt](C2A.txt) / [explain](C2A.explain.json) | [C2B.txt](C2B.txt) / [explain](C2B.explain.json) |
| C3 | [C3A.txt](C3A.txt) / [explain](C3A.explain.json) | [C3B.txt](C3B.txt) / [explain](C3B.explain.json) |
| C4 | [C4A.txt](C4A.txt) / [explain](C4A.explain.json) | [C4B.txt](C4B.txt) / [explain](C4B.explain.json) |
| C5 | [C5A.txt](C5A.txt) / [explain](C5A.explain.json) | [C5B.txt](C5B.txt) / [explain](C5B.explain.json) |
| C6 | [C6A.txt](C6A.txt) / [explain](C6A.explain.json) | [C6B.txt](C6B.txt) / [explain](C6B.explain.json) |

## 说明与边界

- 比较使用当前课程样例数据；计划用于说明访问路径和索引作用，不代表大数据量下的绝对耗时基准。
- 原业务查询仍保留在 `sql/C/06_business_queries.sql`，原计划脚本仍为 `sql/C/12_explain_queries.sql`；本目录是新增的双实现对照证据，不替换原有文件和历史证据。
- 计划分析见 [C ③⑦ SQL 双实现与执行计划比较](../../../modules/c/design/C_03_07_SQL双实现与执行计划比较_2026-12-18.md)。

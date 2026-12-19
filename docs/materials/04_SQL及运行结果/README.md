# 04 SQL 及运行结果（2026-12-19）

本目录是课设“代表性 SQL 查询、运行结果及查询优化分析”的汇总材料，全部由 `tools/build_sql_results.py` 从主库
`charging_platform`（MySQL 8.4.13，只读一致性快照）实跑生成，未手工改写任何结果数字。

## 文件

| 文件 | 内容 |
|---|---|
| `代表性SQL及运行结果.md` | 覆盖矩阵、逐条 SQL + 结果（前 6 行）+ 访问路径 + `EXPLAIN ANALYZE` 摘要、等价双实现对比、优化分析、⑤ 结算说明、复现命令 |
| `SQL运行结果汇总.xlsx` | 说明 / SQL清单 / 执行计划摘要 / 等价双实现 四张表，便于检索与二次引用 |
| `raw/` | 每条查询的完整结果（TSV）、`EXPLAIN ANALYZE` 计划、`EXPLAIN` 访问路径 |

## 覆盖情况

- 实跑查询：A 线 7 条（⑥⑧）、B 线 5 条（①②）、C 线 6 条（③⑦）、D 线 ④ 17 条 + ⑤ 7 条（其中 ⑤ Q01～Q06 主库无结算种子，返回 0 行）。
- 等价双实现：A 线 6 组（A1–A6，`sql/A/12_query_alternatives.sql`）、B 线 6 组（F1–F3、T1–T3）、C 线 6 组（C1–C6）、D 线 6 组（Q1–Q6，含 ⑤ 的 Q4–Q6）；共 24 组，按八条业务线每条 3 组。
- ⑤ 结算对账：主库无结算数据，结果与计划以 08 记录与 `docs/verification/2026-12-18-d-closeout/` 为准。

## 复现

```powershell
python tools/build_sql_results.py
python scripts/verify_a_queries.py --output docs/verification/2026-12-19-sql-materials/a-alternatives
```

# 2026-12-19 SQL 材料采集证据（A 线双实现补齐 + 全业务线实跑）

环境：`charging_platform`（MySQL 8.4.13，127.0.0.1:3360，会话时区 `+08:00`），只读一致性快照
（`START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY`），不修改任何业务数据。

## 1 A 线关键 SQL 双实现（本次新增，A1–A6）

- 脚本：`sql/A/12_query_alternatives.sql`（A1 预约压力与履约率、A2 停运公告送达与阅读、A3 排队等待与到站/开单转化、
  A4 预约→到站→占位→开单转化漏斗、A5 停运公告受影响预约处理结果、A6 公告版本次数与最新版本，各两种等价写法）。
- 校验脚本：`scripts/verify_a_queries.py`（逐组比对列与行、保存 `EXPLAIN ANALYZE`）。

```powershell
python scripts/verify_a_queries.py --output docs/verification/2026-12-19-sql-materials/a-alternatives
```

结果（`a-alternatives/results.json`）：

| 组 | 业务线 | 主题 | 返回行数 | 结果 | 计划文件 |
|---|---|---|---|---|---|
| A1 | ⑥ | 预约压力与履约率 | 8 | PASS | A1A.txt / A1B.txt |
| A2 | ⑧ | 停运公告送达与阅读 | 10 | PASS | A2A.txt / A2B.txt |
| A3 | ⑥ | 排队等待与到站、开单转化 | 8 | PASS | A3A.txt / A3B.txt |
| A4 | ⑥ | 预约→到站→占位→开单转化漏斗 | 4 | PASS | A4A.txt / A4B.txt |
| A5 | ⑧ | 停运公告受影响预约处理结果 | 10 | PASS | A5A.txt / A5B.txt |
| A6 | ⑧ | 公告版本次数与最新版本 | 21 | PASS | A6A.txt / A6B.txt |

至此八条业务线的等价双实现覆盖（每条业务线 3 组，共 24 组）：A 线 6 组（本次）、B 线 6 组（`docs/verification/2026-12-04-b-database/`）、
C 线 6 组（`docs/verification/2026-12-18-c-query-alternatives/`）、D 线 6 组（`docs/verification/2026-12-18-d-closeout/sql/`，含 ⑤ 的 3 组）。

## 2 全业务线代表性 SQL 实跑

`tools/build_sql_results.py` 实跑 42 条查询（A 7、B 5、C 6、D④ 17、D⑤ 7），全部成功，结果为 29 条有数据、13 条 0 行
（其中 ⑤ 的 6 条因主库无结算种子，另有 2 条“预期 0 行”的数据质量校验与 5 条参数/时间过滤无命中）。
汇总产物在 `docs/materials/04_SQL及运行结果/`（`代表性SQL及运行结果.md`、`SQL运行结果汇总.xlsx`、`raw/`）。

## 3 未覆盖与说明

- ⑤ 结算对账的查询结果与执行计划以隔离验证库 `charging_platform_d_verify_20261205_2` 的记录为准，
  见 `docs/ppt/08_结算对账实验记录_72b22f7.md` 与 `docs/verification/2026-12-18-d-closeout/`。
- 本轮未改动任何业务表、存储过程、触发器或视图，只新增 A 线查询脚本与校验脚本。

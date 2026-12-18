# A 模块 MySQL 8.4.13 环境复验（2026-12-02）

本目录是 A ⑥⑧ 在 MySQL 8.4 环境下的新增复验记录。8.0.46 历史证据仍保留在 `modules/a/第三天材料/实测/`，原日期、版本和截图未改写。

## 1. 环境

| 项目 | 值 |
| --- | --- |
| 复验日期 | 2026-12-02 |
| 数据库 | MySQL Community Server 8.4.13（Windows x86_64 zip 免安装实例） |
| 端口 | 3308（与现有 8.0.46/3307 实例隔离） |
| 安装目录 | `D:\tools_mysql\mysql-8.4.13-winx64`（本机路径，不进入仓库） |
| 数据目录 | `D:\tools_mysql\data84_2026-12-02`（独立初始化，未复用 8.0.46 数据） |
| 数据库名 | `charging_platform` |
| 引擎/排序规则 | InnoDB / `utf8mb4_0900_ai_ci` |
| 会话时区 | `+08:00` |
| 客户端 | 同版本 `mysql.exe` 8.4.13 |
| Python | 3.12 + PyMySQL |

> 临时实例的 root 密码只在本机环境变量/命令中使用，不写入仓库。若需重新启动，使用同版本 `mysqld.exe` 指向上述 basedir/data 目录和 3308 端口即可。

## 2. 复验步骤（仓库根目录）

```powershell
# 1) 空库安装 D/B/A/C 结构和 A 种子
$env:DB_HOST='127.0.0.1'; $env:DB_PORT='3308'
$env:DB_USER='root'; $env:DB_NAME='charging_platform'
# $env:DB_PASSWORD 在本地设置，不写入仓库
python -m app.run_sql --file sql/00_install_all.sql --mysql "D:\tools_mysql\mysql-8.4.13-winx64\bin\mysql.exe"
python -m app.run_sql --file sql/00_seed_all.sql --mysql "D:\tools_mysql\mysql-8.4.13-winx64\bin\mysql.exe" --commit

# 2) A 结构/约束/查询/执行计划/RBAC
python -m app.run_sql --file sql/A/07_verify.sql --mysql "D:\tools_mysql\mysql-8.4.13-winx64\bin\mysql.exe"
python -m app.run_sql --file sql/A/08_constraint_tests.sql --mysql "D:\tools_mysql\mysql-8.4.13-winx64\bin\mysql.exe"
python -m app.run_sql --file sql/A/06_business_queries.sql --mysql "D:\tools_mysql\mysql-8.4.13-winx64\bin\mysql.exe"
python -m app.run_sql --file sql/A/10_explain.sql --mysql "D:\tools_mysql\mysql-8.4.13-winx64\bin\mysql.exe"
python -m app.run_sql --file sql/A/11_security_roles.sql --mysql "D:\tools_mysql\mysql-8.4.13-winx64\bin\mysql.exe"

# 3) Python 与真实库验收
python -m pytest -q
python tests/verify_a_module.py --output "modules/a/第四天材料/8.4复验_2026-12-02/原始输出"
python tests/verify_a_boundaries.py --output "modules/a/第四天材料/8.4复验_2026-12-02/原始输出"

# 4) 字典/ER/运行说明/个人报告核对
python modules/a/工具/check_a_materials.py --output "modules/a/第四天材料/8.4复验_2026-12-02/原始输出/material_check.json"
```

## 3. 原始输出索引

| 文件 | 内容 | 结果 |
| --- | --- | --- |
| `原始输出/01_install_all.txt` | 空库全量结构安装 | 成功 |
| `原始输出/02_seed_all.txt` | D/A 种子提交 | 10 张 A 表均 ≥20 行 |
| `原始输出/03_A07_verify.txt` | `sql/A/07_verify.sql` | A02～A17 PASS；A01 8.4.13 PASS |
| `原始输出/04_A08_constraint_tests.txt` | `sql/A/08_constraint_tests.sql` | 16 PASS / 0 FAIL |
| `原始输出/05_A06_business_queries.txt` | Q01～Q07 | 执行成功，Q07 冲突 0 行 |
| `原始输出/06_A10_explain.txt` | 5 条 `EXPLAIN ANALYZE` | 执行成功 |
| `原始输出/07_A11_security_roles.txt` | 4 个 RBAC 角色 | 创建并授权成功 |
| `原始输出/08_A11_grants.txt` | `SHOW GRANTS` | 仅 SELECT/INSERT/UPDATE/EXECUTE |
| `原始输出/09_pytest.txt` | `pytest -q` | 159 passed（A 相关 48） |
| `原始输出/10_verify_a_module.txt` / `.json` | `tests/verify_a_module.py` | 28 PASS / 0 FAIL |
| `原始输出/11_verify_a_boundaries.txt` / `.json` | `tests/verify_a_boundaries.py` | 35 PASS / 0 FAIL |
| `原始输出/12_material_check.txt` / `material_check.json` | `modules/a/工具/check_a_materials.py` | 25 PASS / 0 FAIL：字典/ER/运行说明/报告核对 |

## 4. 重点边界结论

1. **预约宽限**：提前核验窗口为 `[starts_at-30min, ...)`，迟到保留为 `[..., ends_at+late_grace_minutes)`；开始前 30 分钟整、迟到截止前 1 秒允许，越界即拒绝；批量过期与核验同口径。
2. **到站核验**：核验成功原子生成 1 条核验和 1 条车位占用；重复核验、身份不一致、非绑定车位、车位/车辆已占用、枪非 READY、枪有 ACTIVE 订单均被拒绝。
3. **车位释放**：充电中 `VEHICLE_LEFT` 被拒绝；充电结束后正常释放并取消未消费资格；充电结束未驶离时视图保持 `CHARGING_ENDED_VEHICLE_PRESENT`；核验后 30 分钟整释放，29 分 59 秒保留。
4. **共享停运计划**：定向通知按场站、枪范围、时间重叠筛选预约，按计划当前生效筛选排队；计划边界（开始/结束时刻）验证通过；同用户只保留一条接收记录；停运期间预约创建、排队、到站核验均被拒绝；恢复后可核验，恢复通知复制原接收人快照。

## 5. 与 8.0.46 历史证据的关系

- 旧证据位置：`modules/a/第三天材料/实测/`，保留 2026-11-20/2026-11-30 的 8.0.46 输出和 10 张截图。
- 本次只新增 8.4 结果，不覆盖旧文件；`modules/a/design/A_TEST_REPORT.md` 同时记录两条时间线。
- `sql/A/07_verify.sql` 的 A01 按 8.4 目标校验，8.4.13 PASS；8.0.46 历史环境显示 WARN，旧证据仍保留。

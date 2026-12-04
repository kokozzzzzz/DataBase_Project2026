# 跨模块安装与 D 结算数据链复验（2026-11-21）

## 1. 结论

1. `sql/A/07_verify.sql` 执行后 A 的表、视图、过程、触发器全为 0，**不是 A 的 SQL 缺陷**。该文件是只读验收脚本，本身不创建任何对象；出现 0 说明 A 的 01～04 尚未执行，或执行时缺少 D/B 前置表而失败。
2. 在 **MySQL 8.0.46** 空库上按 `sql/00_install_all.sql` 安装，D/B/A/D 结算对象全部创建成功：43 张表、17 个视图、15 个存储过程、23 个触发器。
3. 仅补装 A（D/B 已有、A 为 0）的场景也已验证：`sql/A/00_preflight.sql` 能定位缺项，`sql/A/00_install_a.sql` 只安装 A 的 01～04，不重复建 D/B。
4. A 结构可用后，B 的固定交易数据生成器 `python -m app.seed_b_integration --commit` 在 8.0.46 成功提交：40 笔已出账且足额支付订单、100 条支付、20 条次月退款。
5. D 的 `sql/D/05_settlement_seed_preflight.sql` 在该数据上得到：
   - `DP03 eligible_settlement_order_count = 40`，PASS；
   - `DP06 available_refund_count = 20`，PASS。
   D 的结算测试数据阻塞已解除。

## 2. 复验环境

| 项目 | 值 |
| --- | --- |
| MySQL | 8.0.46 Community Server（独立临时实例，端口 3307） |
| 数据库 | `charging_platform`，`utf8mb4_0900_ai_ci` |
| 引擎 | InnoDB |
| 会话时区 | `+08:00` |
| 安装脚本 | `sql/00_install_all.sql`、`sql/00_seed_all.sql` |
| 数据生成 | `python -m app.seed_b_integration --commit` |

## 3. 空库完整安装结果

```sql
SOURCE sql/00_install_all.sql;
SOURCE sql/00_seed_all.sql;
SOURCE sql/00_verify_all.sql;
```

- `sql/A/07_verify.sql`：A01～A17 全部 PASS（A 表 10、视图 8、过程 14、触发器 13；10 张表行数均 ≥20）。
- `sql/D/05_settlement_verify.sql`：S01～S10 全部 PASS（5 表、5 主键、13 外键、7 唯一、20 CHECK、2 生成列）。
- `sql/D/04_membership_integration_verify.sql`：I01～I06 全部 PASS。
- `sql/B/04_verify_structure.sql`：B 的 16 张表、7 个设施触发器、6 个视图均存在。

## 4. D 结算数据链（8.0.46）

### 4.1 仅补装 A 的路径

模拟 D 的实际环境：先安装 D 核心、B 结构/触发器/视图/保护触发器、D 跨模块表，不安装 A：

```sql
SOURCE sql/D/04_membership_core.sql;
SOURCE sql/B/01_schema.sql;
SOURCE sql/B/02_structure_triggers.sql;
SOURCE sql/B/03_views.sql;
SOURCE sql/B/05_transaction_guards.sql;
SOURCE sql/D/04_membership_integration.sql;

-- 此时 A 对象为 0，先诊断再补装
SOURCE sql/A/00_preflight.sql;      -- A03～A06 = 0；A07 给出“07_verify 只读，请执行 00_install_a”的提示
SOURCE sql/A/00_install_a.sql;      -- 10 表 / 13 触发器 / 14 过程 / 8 视图
SOURCE sql/A/07_verify.sql;         -- A03～A06 PASS；未装 A 种子时 A07 行数项 FAIL
```

### 4.2 生成 B 固定交易集并检查 D 结算数据

```powershell
python -m app.seed_b_integration --commit --output ..\B_本机实测\固定测试集.json
```

实际结果：

| 指标 | 结果 |
| --- | --- |
| 已出账且足额支付订单 | 40 |
| 支付记录总数 | 100（其中80 SUCCESS、20 FAILED） |
| 退款 | 20 |
| 费用分段 | 80 |
| D `DP03` | 40（PASS，要求 ≥20） |
| D `DP06` | 20（PASS，要求 ≥1） |

随后再补齐 D/A 本地种子（`sql/00_seed_all.sql`），`modules/a/07_verify.sql` 仍全部 PASS，`DP03`/`DP06` 保持 40/20。

## 5. 注意事项

1. `sql/D/04_membership_final_verify.sql` 按“仅 D 核心种子”校准了 `user`/`vehicle`/`promotion` 行数。执行 B 固定测试集后行数会超过 20，该脚本会按设计报 FAIL；全模块联调请使用 `sql/00_verify_all.sql`。
2. A 的 `00_local_shared_fixtures.sql` 是本地联调夹具（9101/9301/9401/9501 段），B 固定测试集使用 7200000 段，二者可并存；正式提交材料时应说明替换关系。
3. `sql/00_install_all.sql` 只用于空库；已有 D/B 的库不要重复执行，只跑 `sql/A/00_install_a.sql` 补装 A。

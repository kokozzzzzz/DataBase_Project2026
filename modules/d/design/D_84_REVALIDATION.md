# D 模块 MySQL 8.4.13 本人复验与交接

日期：2026-12-01。范围：④用户与会员运营、⑤结算与对账。代码基线为 `115ca96`（复验前 `koko` 与已拉取的 `origin/dev` 相同）；本页记录 D 本机结果。组长的验收另见[全组 8.4 联调记录](../../../docs/verification/2026-12-01-mysql84/README.md)。

## 本机环境

| 项目 | 实测结果 |
| --- | --- |
| 新实例 | MySQL 8.4.13，`127.0.0.1:13384`，独立数据目录 `D:/ChargingPlatform_MySQL_8.4.13/data` |
| 项目连接 | `.env` 指向新实例的 `charging_platform`；8.4 客户端、CA 路径和密码均为本机配置，`.env` 不入 Git |
| 连接加密 | TLS，`TLS_AES_256_GCM_SHA384` |
| Python | 3.12.5；本机命令使用 `D:/python/python.exe` 和项目 `.venv/Lib/site-packages` |
| 旧环境 | MySQL 8.0.46 仍可通过 3306 连接；原 `.env` 已备份到新实例的仓库外受限目录 |
| 旧备份 | 2026-11-23 的 8.0 全量备份仍保留在 `D:/Desktop`；旧版测试报告日期和版本不变 |

 `mysqld.exe --version` 为 8.4.13。新实例只监听本机。项目通过统一安装脚本建立 51 张表，依次导入 D/A 基础数据、B-FORMAL-v1、C 数据和 D 正式结算数据；51 张表均不少于 20 行。

## ④⑤复验结果

| 验收项 | 本机结果 | 证据 |
| --- | --- | --- |
| 全仓单元测试 | 159 passed；另有 1 条 `anyio` 对未来 pytest 10 兼容性的提示 | [pytest](evidence/20261201_mysql84/pytest.txt) |
| 全组统一 SQL | 106 行 PASS，0 行 FAIL/CHECK | [全组 SQL](evidence/20261201_mysql84/00_verify_all.txt) |
| D 统一 SQL | 94 行 PASS，0 行 FAIL/CHECK；`DF01～DF10` 全部 PASS | [D SQL](evidence/20261201_mysql84/D_00_verify_d_all.txt) |
| D 结算执行计划 | 5 条 `EXPLAIN ANALYZE` 成功，账期、明细、确认和发票查询可见预期索引路径 | [执行计划](evidence/20261201_mysql84/05_settlement_explain.txt) |
| D 七个真实事务演示 | 会员等级、车队调车、车队月结、用户发券、优惠券、差异调整、发票红冲均显示 PASS，演示数据回滚 | [演示记录目录](evidence/20261201_mysql84) |
| D 最小权限角色 | `R01～R07` 全部 PASS；实际低权限账号可读结算汇总视图，读取手机号密文及写结算表均被拒绝，测试账号随后锁定 | [角色元数据](evidence/20261201_mysql84/06_security_roles_verify.txt)、[实际账号](evidence/20261201_mysql84/06_security_live_account.txt) |
| 增量恢复前置条件 | `BI01～BI05` 全部 PASS：binlog 开启、ROW、server_id=84、sync_binlog=1、保留 30 天；GTID=OFF 为信息项 | [binlog 预检](evidence/20261201_mysql84/06_backup_incremental_preflight.txt) |
| 数据字典 | 17 张表、191 个字段；名称、类型、主键和可空性与 8.4 正式库差异均为 0 | [字典对照](evidence/20261201_mysql84/D_dictionary_compare.txt) |

七个演示的单独输出保存在上述证据目录，文件名均为对应 `run_*_demo.txt`。结算种子包含 40 张结算单、60 条明细、20 条差异、40 条确认和 40 张发票；[B 种子记录](evidence/20261201_mysql84/b_seed.json)保留实际订单编号。

## 备份与隔离恢复

- 使用 8.4.13 的 `mysqldump` 对正式 8.4 工作库执行 `--single-transaction --routines --triggers --events --hex-blob --no-tablespaces --set-gtid-purged=OFF` 全量备份。文件存放于仓库外 `D:/ChargingPlatform_MySQL_8.4.13/private/charging_platform_full_20261201_192150.sql`，大小 **616,858 字节**，SHA-256 为 `EC07BBCF050B70DB581FEC731F466221B8F1C49CEE3B5F2CE641AE99DEC74882`。
- 因默认 dump 含 `DROP TABLE IF EXISTS`，另生成不含 `DROP TABLE` 的恢复用文件，原始备份不变。恢复用文件大小 **610,000 字节**，SHA-256 为 `12F3B0EA9A38501521D624744004E05D1A8A91EA91210230834A5D5FE7CDB506`。
- 2026-12-01 19:24:55～19:25:02 将恢复用文件导入全新隔离库 `charging_platform_restore_d_20261201`，未覆盖正式库。D 的 `B01～B05` 全部 PASS，见[恢复验收](evidence/20261201_mysql84/06_restore_verify.txt)。
- 正式库与恢复库的 **51 张表、1,873 行**逐行内容指纹一致；26 个视图、33 个过程、31 个触发器数量一致，见[完整对照](evidence/20261201_mysql84/06_restore_full_compare.txt)。隔离库保留，未自动删除。

`BI` 配置预检不等于已完成时间点恢复；本次完成的是全量备份和隔离恢复。数据库账号与角色不包含在业务库 dump 中，重新部署时需单独执行角色脚本。

## 设计材料和交接边界

[D 关系模式与 3NF 说明](D_DATABASE_DESIGN.md)、[局部 E-R 图](D_ER_DIAGRAM.md)和[Excel 数据字典](D_04_05_data_dictionary.xlsx)覆盖 17 张 D 表及 B 的跨模块依赖。Excel 首页与 2026-11-27 的[D 旧版测试报告](D_TEST_REPORT.md)保留 8.0.46 历史标注；本页单独记录 8.4.13 的实测，不把旧证据改写成新结果。仓库尚无 D 的个人报告文件；依此前安排，本轮未编写个人报告，最终提交前仍需本人完成。

本机 8.4 是手动启动的独立进程，不是 Windows 自启动服务。重启 Windows 后，先确认 13384 未被占用，再在 PowerShell 中执行：

```powershell
$server = 'D:\ChargingPlatform_MySQL_8.4.13\mysql-8.4.13-winx64\bin\mysqld.exe'
Start-Process -FilePath $server `
  -ArgumentList '--defaults-file=D:\ChargingPlatform_MySQL_8.4.13\my.ini' `
  -WindowStyle Hidden

$mysql = 'D:\ChargingPlatform_MySQL_8.4.13\mysql-8.4.13-winx64\bin\mysql.exe'
& $mysql --no-defaults --protocol=TCP -h127.0.0.1 -P13384 -uroot -p `
  --ssl-mode=VERIFY_CA `
  --ssl-ca=D:/ChargingPlatform_MySQL_8.4.13/data/ca.pem `
  --execute='SELECT VERSION(), @@port;'
```

密码由客户端交互输入，不写在命令里。切回旧 8.0 时，先保存新 `.env`，再从仓库外受限目录恢复旧配置；切换配置不会搬迁数据库数据。

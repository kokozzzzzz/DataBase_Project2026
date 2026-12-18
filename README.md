# 新能源汽车充电桩运营服务平台

数据库系统课程设计，四名成员、八条业务线。MySQL8.4.13＋Python/FastAPI＋Vue3。唯一正式源码位于本仓库。

## 从这里开始

1. [项目总控：当前状态、任务顺序与验收台账](docs/project/README.md)
2. [成员开发、留证和交付规范](docs/project/成员开发与留证规范.md)
3. [前端启动与构建](frontend/README.md)
4. [最近C工单与备件操作证据](docs/verification/2026-12-18-c-operations/README.md)
5. [教师任务书与模板索引](references/README.md)

## 当前状态

12月4日已补齐B设施登记、投运验收、型号变更双人审批及公共业务写入框架：[本轮验收](docs/verification/2026-12-04-b-facilities/README.md)。随后完成[费率发布与接续](docs/verification/2026-12-04-b-tariffs/README.md)。随后接入[交易与账单收付操作](docs/verification/2026-12-04-b-transactions/README.md)。2026-12-18 接入 C 工单流转、维修复核与备件领退料的受保护接口和运营页面，并提供稳定演示夹具与回滚证明：[本轮C证据](docs/verification/2026-12-18-c-operations/README.md)。当前56张表、552字段、371项单元测试通过；C16项真实库HTTP、4项完整证明、C11/C12 SQL通过，交易25项真实库HTTP及设施14项回归通过；设施14项真实库HTTP、费率11项真实库HTTP通过，登录13项及全组SQL检查见对应基线证据。前端类型检查及生产构建通过；已用真实浏览器完成 C 页面角色/操作/详情检查并保存截图（见本轮证据）。工作台“场站与设备”提供设施管理与费率发布入口，“设备运维/备件库存”提供C工单与库存操作入口；前者需ADMIN或STATION账号，C动作按维修/仓管角色限制。

此前统一集成基线29dae76为56表548字段、208项测试，属于上次记录。当前仍需人工手工验收复核、A/D其余业务写页面、三链联验和最终设计材料，详见总控；本机变更尚未推送远端。

2026-12-18 本机已重新注册并运行验证两个 C 计划任务：心跳离线扫描使用 `.env` 的项目账号 `MySQL84`（`-UseProjectDatabaseAccount`，权限较宽），告警升级使用随机占位 `supervisor_id=1290339696`。这些只证明本机调度；**组长机仍需部署专用最小权限账号、真实 `supervisor_id` 及周期任务**，权限授予步骤见[C权限与账号授予指南](modules/c/design/C_权限与账号授予指南_2026-12-18.md)和[C部署与演示清单](modules/c/design/C_组长机部署与演示清单_2026-12-18.md)。旧170/185/197/287等测试数字及旧51/53表资料属于对应日期，不与当前数字混用。

## 目录职责

| 目录 | 职责 |
|---|---|
| app/ | 正式接口、业务服务和数据库访问 |
| frontend/ | 正式网页，复用公共身份和操作规范 |
| sql/ | 正式安装、升级、查询、视图、过程、触发器；A/B/C/D子目录是数据库模块 |
| tests/ | 统一测试及真实库验收入口 |
| scripts/、tools/ | 启动、计划任务、验收与元数据工具 |
| modules/a/、b/、c/、d/ | 成员设计、阶段材料及兼容工具，不维护第二套正式业务服务 |
| references/ | 教师原始要求、原模板、课堂记录和工作模板 |
| docs/project/ | 当前总控、规则和成员交付入口 |
| docs/design/ | 全局设计、图和字段快照，按日期维护 |
| docs/verification/ | 分版本实测证据；原始日志不改写 |
| docs/history/ | 早期规划、旧说明和历史汇总 |

目录映射及完整性校验见[目录迁移记录](docs/project/directory-migration-2026-12-04.json)。更详细的旧说明见[整理前根README](docs/history/2026-12-04-readme-before-cleanup.md)。

## 常用验证

```powershell
python -m pytest -q
pnpm --dir frontend run build
```

真实库检查使用scripts/verify_team_baseline.py，按其--help配置本机mysql与运营验收账号。已有数据库不重复执行空库安装/种子。密码、证书、数据库备份及前端依赖/构建产物不提交，个人机器配置不打包给队友。

## B数据库增量（12月4日后续）

[数据库要求工作包](docs/verification/2026-12-04-b-database/README.md)完成退款存储过程正式接入、B角色实测和6组SQL双实现/12份计划，38项检查通过。队友更新此轮代码前，管理员先安装sql/B/09_refund_procedure.sql并授予运行账号EXECUTE，角色另执行10_security_roles.sql；本机已部署，已有库不要重复安装。仍56表552字段。

# 新能源汽车充电桩运营服务平台

数据库系统课程设计，四名成员、八条业务线。MySQL8.4.13＋Python/FastAPI＋Vue3。唯一正式源码位于本仓库。

## 从这里开始

- 演示请先看[三端演示启动说明](三端演示启动说明.md)。Windows 用户双击「启动演示.cmd」，在本机用「查看演示账号.cmd」查看账号。首次启动需要本机 MySQL 8.4 建库和授权权限。
- [八条业务线、数据库设计和联调结果](docs/project/系统联调与目录.md)列出各业务的局部 E-R 图、表结构与查询入口。
- [全局 E-R 图和答辩总览](docs/design/2026-12-19-er-63/README.md) · [课设材料](docs/materials/README.md) · [教师任务书与模板](references/README.md)
- [前端构建](frontend/README.md) · [开发与验收记录](docs/project/README.md) · [成员协作规范](docs/project/成员开发与留证规范.md)

## 2026-12-19 联调版本

以独立演示库的 63 张基表、648 个字段为准。三端共用一个登录页。模拟到站、充电和支付仅在演示模式开放。截图、报告和答辩材料继续汇总。早期工作库的 56 表统计只用于历史对照。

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

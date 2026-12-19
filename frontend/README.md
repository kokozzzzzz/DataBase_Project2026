# 充衡充电服务平台

Vue 3、TypeScript、Element Plus 和 ECharts 构建的分角色运营工作台。查询和写入均通过 app/web 下的 HTTP 接口完成。覆盖运营概览、场站设施、充电订单、设备运维、备件库存、用户会员、结算对账、预约排队和公告通知。

## 本轮联调

先看[前端联调交接](前端联调交接.md)。带“预览”的入口只做本地格式检查，不会创建预约、发送公告或保存会员及财务数据。请不要使用真实手机号、车牌或税号。其他业务操作会提交到启动服务时指定的数据库。

当前以 dev `df04380` 为基线，包含三端登录和 `623f0fc` 业务增量。车主进入个人服务，企业进入车队管理，内部八个岗位沿用各自工作台。结算增量按 `72b22f7` 接口接入。新增车主申诉与公告、企业对公结算、平台业务申请审核、停运计划及调价审批。只更新页面无法启用新账号和新业务，部署前请按交接说明核对测试库增量及密钥。已装 web/03 的测试库请先备份并核对 web/04，禁止重复初始化。

## 环境

Node.js24.x、pnpm11.x（锁定11.25.0），Python3.12参考环境，MySQL8.4.13。仅使用数据库功能的同学可以继续安装requirements.txt；运行网页及其测试需要requirements-web.txt。密码、CA和端口在本机.env，不写进前端。前端只能调用HTTP接口。

## 常规服务首次准备（在仓库根目录）

```powershell
python -m pip install -r requirements-web.txt
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend run build
python -m uvicorn app.web.main:app --host 127.0.0.1 --port 18080
```

浏览器打开 http://127.0.0.1:18080 。构建后的页面和API由同一个Python进程提供；Ctrl+C正常停止服务。先启动数据库，并确认.env指向正确8.4实例。若python未选到项目环境，用自己的虚拟环境python完整路径替代。

组长本机解释器：D:/ChargingPlatform_MySQL_8.4.13/python/Scripts/python.exe。VS Code新开终端，防止旧DB环境变量覆盖新的.env。无需把Node加入数据库服务器进程。

也可执行 scripts/start_console.ps1 -Python "你的项目python路径"。启动脚本不自动创建/清空数据库，也不自动下载依赖。

## 前端开发

保留API在18080运行，另开终端：

```powershell
pnpm --dir frontend dev
```

打开 http://127.0.0.1:15173 ，Vite 将 /api 代理到 18080。代理保留浏览器请求的 Host，供服务端核对同源请求。改Vue文件可热更新；仅运行构建后模式时，修改前端需要重新build。前端hash路由允许刷新任意页面，不依赖额外网关配置。

## 结构

- src/pages：概览、场站、共用业务列表；src/components：图表、状态、订单抽屉及`COperations.vue`（设备运维/备件库存操作与详情抽屉）。
- src/api.ts：请求、金额/时间展示、本页CSV导出；src/router.ts：业务菜单和路由。
- app/web/repository.py：只读参数化SQL；app/web/main.py：HTTP边界、分页校验、异常处理和静态页挂载。
- requirements-web.lock.txt：本次验证过的完整Python依赖快照；pnpm-lock.yaml锁定前端依赖。

## 验证与边界

```powershell
python -m pytest -q
pnpm --dir frontend run build
```

2026-12-18 合入 C 模块时 371 项单元测试通过；C操作真实数据库HTTP16项、完整流程回滚证明4项及真实浏览器角色/操作/详情检查通过，前端构建通过，证据见docs/verification/2026-12-18-c-operations/README.md。交易25项真实库HTTP及设施14项公共框架回归通过，证据见docs/verification/2026-12-04-b-transactions/README.md。旧164/149/287项是早期阶段统计。人工手工验收复核仍按docs/project/浏览器验收与分工.md另外执行，不把API或浏览器自动化检查写成人工手工点击通过。

平台内部使用独立运营账号；无默认密码。由本机管理员通过`python -m app.manage_console_account 用户名 --role STATION`等创建，密码交互输入；已有账号执行该命令会重设密码和角色、使旧会话失效，操作前确认目标账号。请勿共享ADMIN给全组作为唯一权限验收。车主和企业账号由管理员登录后在「客户服务」中绑定和创建。

构建模式下在“场站设施”进入设施管理/费率发布，在“充电订单”列表或详情进入交易操作，在“设备运维/备件库存”进入C工单办理与领退料，在“预约排队”与“公告通知”页面进入A模块预约/排队/核验/释放/公告操作（STATION负责⑥预约排队与到站，NOTICE负责⑧公告通知，ADMIN整合，VIEWER只读）。STATION负责站务和确认，FINANCE负责收退款凭证，MAINTENANCE/WAREHOUSE分别负责C工单与库存，ADMIN整合，VIEWER只读。仍只绑定本机，不宣称公网部署完成；查询连接保持只读，写操作有独立事务。手机、车牌密文和凭据不通过列表接口输出。C工单详情、库存详情和命令入口见`app/web/c_operations.py`；A预约排队与公告操作入口见`app/web/a_operations.py`与`frontend/src/components/AOperations.vue`。

node_modules、dist、.env.local均不进Git。队友拉取后需要安装依赖和构建；界面框架与具体业务操作的分工见总设计README。

预约排队和公告详情见 `ArrivalActions.vue`。会员详情、活动和车队见 `MemberDetails.vue`、`CampaignPanel.vue`、`FleetPanel.vue`。表单规则见 `previewCatalog.ts`，在线办理使用 `LiveForm.vue`，仅预览时使用 `PlannedForms.vue`。右上角点击岗位名可查看当前账号职责。

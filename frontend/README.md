# 充衡运营工作台

第一阶段：真实数据只读界面。Vue3 + TypeScript + Element Plus + ECharts；API由现有Python项目中的app/web提供。没有修改modules/a/C/D业务服务或数据库结构。

## 环境

Node.js24.x、pnpm11.x（锁定11.25.0），Python3.12参考环境，MySQL8.4.13。仅使用数据库功能的同学可以继续安装requirements.txt；运行网页及其测试需要requirements-web.txt。密码、CA和端口在本机.env，不写进前端。前端只能调用HTTP接口。

## 首次准备（在仓库根目录）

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

打开 http://127.0.0.1:15173 ，Vite将/api代理到18080。改Vue文件可热更新；仅运行构建后模式时，修改前端需要重新build。前端hash路由允许刷新任意页面，不依赖额外网关配置。

## 结构

- src/pages：概览、场站、共用业务列表；src/components：图表、状态、订单抽屉。
- src/api.ts：请求、金额/时间展示、本页CSV导出；src/router.ts：业务菜单和路由。
- app/web/repository.py：只读参数化SQL；app/web/main.py：HTTP边界、分页校验、异常处理和静态页挂载。
- requirements-web.lock.txt：本次验证过的完整Python依赖快照；pnpm-lock.yaml锁定前端依赖。

## 验证与边界

```powershell
python -m pytest -q
pnpm --dir frontend run build
```

本轮安装网页依赖后164项单元测试通过；不装网页依赖时该测试模块明确跳过，原149项可继续运行。真实接口和浏览器交互证据见docs/design/2026-12-01-global-design/实测。

当前没有HTTP登录、角色鉴权或写接口，只绑定本机，不用于公网发布。后续先做登录/授权，再将操作表单接到原业务事务；不要直接把只读连接改成全局可写。用户手机号、车牌等密文不通过这些接口输出。

node_modules、dist、.env.local均不进Git。队友拉取后需要安装依赖和构建；界面框架与具体业务操作的分工见总设计README。

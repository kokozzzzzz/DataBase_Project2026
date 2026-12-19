# 预约、排队、到站和公告接口联调

2026-12-18，组长机，基于 dev eddb3bc，分支 feature/admissions-notices-20261218。Python FastAPI TestClient 与本机 MySQL 8.4.13 独立还原库，东八区。验证了真实数据库事务和路由，未做浏览器人工复测。所有编号仅属于隔离库，不能直接拿到其他机器开单。通过测试渠道登记支付退款凭证，不发生真实扣款。

## 使用与增量

- 先保存自己的修改，同步此分支。沿用现有登录和操作审计，已有库不重复运行全量安装和种子。先备份并核对 SELECT DATABASE(), @@port。
- 空库的 sql/A/03_procedures.sql 已含新的释放保护。旧库在确认连接的目标数据库后，由管理员在维护时段执行 sql/A/12_release_guard.sql 一次，仅替换 sp_release_parking_space。该脚本需要能识别 DELIMITER 的 MySQL 客户端。DROP 和 CREATE 会隐式提交。执行前保存 SHOW CREATE PROCEDURE 和原授权，执行后核对调用账号的 EXECUTE 及所需表权限。失败时用保存的定义和授权恢复。工作台写接口还会单独检查进行中订单。
- 本次仅在隔离库应用 SQL。原库保留原过程。恢复单库备份不会自动带上实例级账号授权，尤其检查 sql/B/09_refund_procedure.sql 的锁定 DEFINER 在目标库的指定列权限与过程执行权限。不要直接在隔离库执行写死原库名称的安装脚本。
- 后端重启后查看 /api/docs。现有交易页面的“尚未提供核验操作入口”要等前端核验页面完成后再替换。授权测试账号需由本机管理员另建，测试脚本账号已禁用。

## D 页面接入

- POST /api/a/commands 通过 frontend/src/api.ts 的 operate('/a/commands', body, key) 提交。沿用同源 Cookie、CSRF 和请求编号。成功返回 object_type、object_id、replayed 及业务字段；提交中禁用按钮，超时重试保留原内容和请求编号。401 重新登录，403 无权，409 读取 detail.message，422 按 detail 数组定位字段。
- GET /api/a/options?station_id=…&user_id=… 返回 stations。STATION 还可查 users、vehicles、guns、occupancies，NOTICE 还可查 outage_plans，ADMIN 可查全部。未选用户时车辆为空，未选站时枪、占用、停运计划为空。每组选项最多 500 条。车辆显示编号和车型，当前未提供脱敏车牌。枪显示 station_name、serial_no、gun_no、status、pile_status 和 parking_space_id。可选不保证最后办理一定成功。
- GET /api/a/notices/{notice_id} 对 ADMIN、NOTICE、VIEWER 返回 notice、revisions、notifications 和 delivery_counts。列表只取最近 100 个版本和最近 100 条通知，按状态计数覆盖全部。待发送与已送达分开显示。
- STATION 或 ADMIN 办理 12 个预约排队相关动作。NOTICE 或 ADMIN 办理 7 个公告通知相关动作。VIEWER 无写入权限。操作账号由服务端取得。时间填写北京时间，例 2026-12-18T10:00:00。编号保持字符串，分钟为整数。
- 预约创建返回 reservation_id，改约和换枪用 new_reservation_id 继续。排队加入返回 queue_id、ticket_no。叫号传 station_id，先判断 has_waiting_queue；无等待人员时不要使用零编号。预约核验传 reservation_id，排队核验传 queue_id，默认方式 STAFF。均返回 checkin_id、occupancy_id、channel、admission_id、valid_from、valid_until。提前核验未到开单时间时不要强行开单。
- 核验成功刷新 GET /api/transactions/admissions，取同一条记录的 channel、admission_id、user_id、vehicle_id、gun_id，再填 initial_kwh，提交原有 order.open。已使用的资格从列表消失。同资格重复请求实验返回原订单。订单结束后由 parking.release 使用 occupancy_id 释放。批量操作返回 affected_count，执行前提示影响范围。
- 公告创建返回 notice_id、status。定向公告需 related_outage_plan_id。修订返回 updated。发布和恢复返回 recipient_count、notification_count；恢复另返回 original_notice_id。撤回返回 cancelled_notifications。恢复防重复依赖工作台成功审计记录，只覆盖经过此入口且保留记录的请求，历史绕过工作台的直接过程调用未纳入。通知失败填写 failure_reason。

## 验证与复现

1. 将脱敏测试备份还原到独立本机库 charging_platform_a_check_加日期数字。此测试会新增数据、消费资格并运行全库过期处理，只在可丢弃的独立还原库运行。请勿将工作库用于测试。核对过程和授权后，准备两个可用枪、有效费率、两个实名且余额足够的用户及其车辆，另有已结束停运计划并有接收人的定向公告。
2. 临时连接账号只授予独立库的 SELECT、INSERT、UPDATE、DELETE、EXECUTE。设置进程环境 A_TEST_SCHEMA、A_TEST_USER、A_TEST_PASSWORD，连接主机、端口和 TLS 取本机课设设置。在仓库根目录执行 python -m tests.verify_a_console（如 tests 被同名包遮蔽，使用 python -c "import runpy;runpy.run_path('tests/verify_a_console.py',run_name='__main__')"）。完成后撤销临时连接账号。脚本自动禁用本次创建的运营测试账号、清除其会话。每次重跑编号都会变化。
3. 最新一轮预约 7200308 和排队 2921 经核验产生订单 8976、8977，各 0.02 元。支付 160、161 各 0.02 元，退款 57、58 各 0.01 元。重试退款没有新增记录，超过可退金额拒绝。进行中订单的四种释放原因均拒绝，直接调用新版过程的 STAFF 也被拒绝。结束后正常释放。另验改约、换枪、取消、空队列、批量过期和释放命令。批量接口成功不代表所有时间边界已覆盖。
4. 公告 3934 完成草稿、修改、发布、撤回。使用库内既有停运公告生成恢复公告 3935，跨账号重复发起拒绝，通知 93 经状态登记变为已读。未实际发送短信或邮件。八种运营角色登录，检查权限及错误请求，测试账号启用数与活动会话数事后均为 0。完整输出见同目录。
5. 备份恢复后、写入测试前核对 56 张表的各自行数一致，26 视图、39 过程、35 触发器数量一致。未做全字段校验和增量日志恢复。早期调试中断产生的记录仅在独立库，最终结果以本轮编号和输出为准。全仓 pytest 394 项通过，另有 Starlette 依赖弃用提示。

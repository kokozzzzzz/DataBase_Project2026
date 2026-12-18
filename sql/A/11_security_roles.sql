-- A ⑥⑧ 最小权限角色（RBAC）
-- 目标环境：MySQL 8.0.46 / 8.4.13 / charging_platform；需先用管理员账号执行。
-- 说明：
--   1. 只创建角色并授权，不创建具体用户、不保存密码；角色到账号的映射由部署环境管理员完成。
--   2. 不授予 DELETE、DROP、ALTER、CREATE、TRIGGER、FILE 或 GRANT OPTION。
--   3. A 的视图/过程使用 SQL SECURITY INVOKER，因此视图调用方还需要基础表的 SELECT；
--      过程调用方还需要过程所读写表的 SELECT/INSERT/UPDATE。
--   4. 车主角色只授予公开公告视图及该视图所需的基础表 SELECT；INVOKER 视图本身不做行级隔离，
--      若要求车主绝对不能直接读非公开公告，应改为 DEFINER 视图或在应用层强制过滤。

USE charging_platform;
SET NAMES utf8mb4;

CREATE ROLE IF NOT EXISTS
    'cp_a_driver'@'%',
    'cp_a_station_operator'@'%',
    'cp_a_notice_operator'@'%',
    'cp_a_service'@'%';

-- ---------------------------------------------------------------------------
-- 车主：公开公告只读
-- ---------------------------------------------------------------------------
GRANT SELECT ON charging_platform.v_a_public_notice_active TO 'cp_a_driver'@'%';
GRANT SELECT ON charging_platform.station_notice TO 'cp_a_driver'@'%';
GRANT SELECT ON charging_platform.station TO 'cp_a_driver'@'%';

-- ---------------------------------------------------------------------------
-- 场站运维：预约/排队/占用看板 + 到站核验、叫号、释放
-- ---------------------------------------------------------------------------
GRANT SELECT ON charging_platform.v_a_reservation_board TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.v_a_queue_board TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.v_a_parking_occupancy_live TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.v_a_reservation_fulfillment TO 'cp_a_station_operator'@'%';

GRANT SELECT, INSERT, UPDATE ON charging_platform.charging_reservation TO 'cp_a_station_operator'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.queue_record TO 'cp_a_station_operator'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.arrival_checkin TO 'cp_a_station_operator'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.parking_occupancy TO 'cp_a_station_operator'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.reservation_status_log TO 'cp_a_station_operator'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.queue_status_log TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.station TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.charging_gun TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.parking_space TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.`user` TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.vehicle TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.equipment_outage_plan TO 'cp_a_station_operator'@'%';
GRANT SELECT ON charging_platform.charging_order TO 'cp_a_station_operator'@'%';

GRANT EXECUTE ON PROCEDURE charging_platform.sp_check_in_reservation TO 'cp_a_station_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_check_in_queue TO 'cp_a_station_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_call_next_queue TO 'cp_a_station_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_cancel_queue TO 'cp_a_station_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_release_parking_space TO 'cp_a_station_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_release_stale_checkins TO 'cp_a_station_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_expire_overdue_admissions TO 'cp_a_station_operator'@'%';

-- ---------------------------------------------------------------------------
-- 公告运营：公告/接收人/通知读写 + 发布/修改/撤回/恢复/过期
-- ---------------------------------------------------------------------------
GRANT SELECT ON charging_platform.v_a_public_notice_active TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.v_a_notice_delivery_stats TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.v_a_outage_affected_users TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.v_a_notice_revision_history TO 'cp_a_notice_operator'@'%';

GRANT SELECT, INSERT, UPDATE ON charging_platform.station_notice TO 'cp_a_notice_operator'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.notice_revision TO 'cp_a_notice_operator'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.notice_recipient TO 'cp_a_notice_operator'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.notification_record TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.station TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.equipment_outage_plan TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.charging_reservation TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.queue_record TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.`user` TO 'cp_a_notice_operator'@'%';
GRANT SELECT ON charging_platform.vehicle TO 'cp_a_notice_operator'@'%';

GRANT EXECUTE ON PROCEDURE charging_platform.sp_publish_notice TO 'cp_a_notice_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_update_notice TO 'cp_a_notice_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_withdraw_notice TO 'cp_a_notice_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_publish_recovery_notice TO 'cp_a_notice_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_update_notification_status TO 'cp_a_notice_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_expire_notices TO 'cp_a_notice_operator'@'%';

-- ---------------------------------------------------------------------------
-- 应用服务：车主预约/排队/核验/资格消费（通过过程写入）
-- ---------------------------------------------------------------------------
GRANT SELECT ON charging_platform.v_a_reservation_board TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.v_a_queue_board TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.v_a_parking_occupancy_live TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.v_a_reservation_fulfillment TO 'cp_a_service'@'%';

GRANT SELECT, INSERT, UPDATE ON charging_platform.charging_reservation TO 'cp_a_service'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.queue_record TO 'cp_a_service'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.arrival_checkin TO 'cp_a_service'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.parking_occupancy TO 'cp_a_service'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.reservation_status_log TO 'cp_a_service'@'%';
GRANT SELECT, INSERT, UPDATE ON charging_platform.queue_status_log TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.station TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.charging_gun TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.parking_space TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.`user` TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.vehicle TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.equipment_outage_plan TO 'cp_a_service'@'%';
GRANT SELECT ON charging_platform.charging_order TO 'cp_a_service'@'%';

GRANT EXECUTE ON PROCEDURE charging_platform.sp_create_reservation TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_cancel_reservation TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_reschedule_reservation TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_change_reservation_gun TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_check_in_reservation TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_join_queue TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_cancel_queue TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_check_in_queue TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_consume_admission TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_release_stale_checkins TO 'cp_a_service'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_expire_overdue_admissions TO 'cp_a_service'@'%';

SELECT 'A RBAC roles' AS stage,
       'cp_a_driver / cp_a_station_operator / cp_a_notice_operator / cp_a_service created' AS result;

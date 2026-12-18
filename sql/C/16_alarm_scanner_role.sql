-- 依赖 console_account 和 C 模块存储过程。在 13、14 完成后安装。
-- 只创建锁定角色，独立任务账号由部署者管理，禁止授予工单、库存或账号密码权限。
USE charging_platform;
CREATE ROLE IF NOT EXISTS 'cp_c_alarm_scanner'@'%';
GRANT SELECT (account_id,role,enabled) ON charging_platform.console_account TO 'cp_c_alarm_scanner'@'%';
GRANT SELECT (alarm_id,alarm_status,alarm_level,occur_time), UPDATE (alarm_level)
    ON charging_platform.alarm TO 'cp_c_alarm_scanner'@'%';
GRANT SELECT (alarm_id,escalated_at), INSERT (alarm_id,previous_level,new_level,supervisor_id,escalated_at,delivery_status)
    ON charging_platform.c_alarm_escalation_notification TO 'cp_c_alarm_scanner'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_scan_alarm_escalations TO 'cp_c_alarm_scanner'@'%';

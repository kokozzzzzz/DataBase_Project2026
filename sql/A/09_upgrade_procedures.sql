-- A ⑥⑧ 已有库升级：只重建存储过程和视图，不改表结构与触发器
-- 目标环境：MySQL 8.0.46 / 8.4.13。
-- 适用：已安装旧版 A 对象（14 个过程/旧送达统计视图）的库。
-- 不适用：空库；空库请执行 sql/A/00_install_a.sql 或 sql/00_install_all.sql。
--
-- 运行（仓库根目录）：
--   python -m app.run_sql --file sql/A/09_upgrade_procedures.sql
--
-- 说明：DROP/CREATE PROCEDURE 会隐式提交，升级过程不是单事务；
-- 若中途失败，按错误位置重跑本脚本即可。表、触发器和数据不受影响。

USE charging_platform;
SET NAMES utf8mb4;
SET SESSION time_zone = '+08:00';

DROP PROCEDURE IF EXISTS sp_create_reservation;
DROP PROCEDURE IF EXISTS sp_cancel_reservation;
DROP PROCEDURE IF EXISTS sp_reschedule_reservation;
DROP PROCEDURE IF EXISTS sp_change_reservation_gun;
DROP PROCEDURE IF EXISTS sp_check_in_reservation;
DROP PROCEDURE IF EXISTS sp_join_queue;
DROP PROCEDURE IF EXISTS sp_cancel_queue;
DROP PROCEDURE IF EXISTS sp_call_next_queue;
DROP PROCEDURE IF EXISTS sp_check_in_queue;
DROP PROCEDURE IF EXISTS sp_release_parking_space;
DROP PROCEDURE IF EXISTS sp_consume_admission;
DROP PROCEDURE IF EXISTS sp_release_stale_checkins;
DROP PROCEDURE IF EXISTS sp_expire_overdue_admissions;
DROP PROCEDURE IF EXISTS sp_publish_notice;
DROP PROCEDURE IF EXISTS sp_update_notice;
DROP PROCEDURE IF EXISTS sp_withdraw_notice;
DROP PROCEDURE IF EXISTS sp_publish_recovery_notice;
DROP PROCEDURE IF EXISTS sp_update_notification_status;
DROP PROCEDURE IF EXISTS sp_expire_notices;

SOURCE sql/A/03_procedures.sql;
SOURCE sql/A/04_views.sql;

SELECT 'upgrade_a_procedures' AS stage,
       '19 procedures and 8 views rebuilt; tables/triggers/data unchanged' AS result;

-- A ⑧ 已有库增量：恢复通知重复发送保护（2026-12-18）
-- 适用：已安装 A 模块 10 张表与旧版过程的 MySQL 8.0.46 / 8.4.13 库。
-- 作用：station_notice 增加 recovery_of_notice_id 及唯一索引/自关联外键，
--       保证同一停运公告最多生成一条恢复通知；随后重建 A 的 19 个过程与 8 个视图。
-- 课内对应：station_notice.recovery_of_notice_id 是参照自身主码 notice_id 的自参照外码
--       （参照完整性），唯一索引 uk_notice_recovery_of 是用户定义完整性中的结构/静态约束，
--       存储过程 sp_publish_recovery_notice 中的重复检查与 SIGNAL 是立即执行的用户定义
--       完整性违约响应（拒绝执行）。DDL 会隐式提交，属于数据库实施阶段的模式更新，
--       因此要求先做转储（备份）再执行。
-- 说明：不重建业务表、不删除数据；DDL 会隐式提交，执行前请先备份。
-- 运行（仓库根目录）：
--   python -m app.run_sql --file sql/A/12_recovery_protection.sql --mysql "<mysql.exe路径>"

USE charging_platform;
SET NAMES utf8mb4;
SET SESSION time_zone = '+08:00';

DROP PROCEDURE IF EXISTS tmp_a_recovery_upgrade_guard;
DELIMITER $$
CREATE PROCEDURE tmp_a_recovery_upgrade_guard()
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE()
           AND TABLE_NAME = 'station_notice'
           AND COLUMN_NAME = 'recovery_of_notice_id'
    ) THEN
        ALTER TABLE station_notice
            ADD COLUMN recovery_of_notice_id BIGINT UNSIGNED NULL
                COMMENT '恢复通知对应的原停运公告编号（仅恢复通知非空）'
                AFTER related_outage_plan_id,
            ADD UNIQUE KEY uk_notice_recovery_of (recovery_of_notice_id),
            ADD CONSTRAINT fk_notice_recovery_source
                FOREIGN KEY (recovery_of_notice_id)
                REFERENCES station_notice (notice_id)
                ON DELETE RESTRICT ON UPDATE RESTRICT;
    END IF;
END$$
DELIMITER ;
CALL tmp_a_recovery_upgrade_guard();
DROP PROCEDURE tmp_a_recovery_upgrade_guard;

SOURCE sql/A/09_upgrade_procedures.sql;

SELECT 'upgrade_a_recovery_protection' AS stage,
       'station_notice.recovery_of_notice_id and duplicate-recovery guard applied; 19 procedures and 8 views rebuilt' AS result;

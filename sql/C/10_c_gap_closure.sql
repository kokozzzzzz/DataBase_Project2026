-- Additive C gap-closure migration for an existing MySQL 8.4 charging_platform.
-- Pause C telemetry writes while applying; this script does not alter shared tables
-- or remove any existing key/constraint. Run once after the C base schema exists.
USE charging_platform;
SET NAMES utf8mb4;
SET SESSION time_zone = '+08:00';

CREATE TABLE IF NOT EXISTS device_telemetry_partitioned (
    collect_time DATETIME(6) NOT NULL,
    pile_id BIGINT UNSIGNED NOT NULL,
    telemetry_id BIGINT UNSIGNED NOT NULL,
    gun_id BIGINT UNSIGNED NULL,
    voltage DECIMAL(8,2) NULL,
    current DECIMAL(8,2) NULL,
    power DECIMAL(10,2) NULL,
    module_temp DECIMAL(6,2) NULL,
    offline_duration_sec INT UNSIGNED NOT NULL,
    fault_code VARCHAR(50) NULL,
    quality_flag VARCHAR(20) NOT NULL,
    PRIMARY KEY (collect_time, pile_id, telemetry_id),
    KEY ix_c_partitioned_pile_time (pile_id, collect_time, telemetry_id),
    KEY ix_c_partitioned_gun_time (gun_id, collect_time, telemetry_id),
    KEY ix_c_partitioned_fault_time (fault_code, collect_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='按采集月分区、按桩哈希子分区的遥测查询副本；原表保留外键与主键'
PARTITION BY RANGE COLUMNS (collect_time)
SUBPARTITION BY HASH (pile_id)
SUBPARTITIONS 8 (
    PARTITION p_before_2026_12 VALUES LESS THAN ('2026-12-01'),
    PARTITION p2026_12 VALUES LESS THAN ('2027-01-01'),
    PARTITION p2027_01 VALUES LESS THAN ('2027-02-01'),
    PARTITION p2027_02 VALUES LESS THAN ('2027-03-01'),
    PARTITION p2027_03 VALUES LESS THAN ('2027-04-01'),
    PARTITION p2027_04 VALUES LESS THAN ('2027-05-01'),
    PARTITION p2027_05 VALUES LESS THAN ('2027-06-01'),
    PARTITION p2027_06 VALUES LESS THAN ('2027-07-01'),
    PARTITION p2027_07 VALUES LESS THAN ('2027-08-01'),
    PARTITION p2027_08 VALUES LESS THAN ('2027-09-01'),
    PARTITION p2027_09 VALUES LESS THAN ('2027-10-01'),
    PARTITION p2027_10 VALUES LESS THAN ('2027-11-01'),
    PARTITION p2027_11 VALUES LESS THAN ('2027-12-01'),
    PARTITION p2027_12 VALUES LESS THAN ('2028-01-01'),
    PARTITION p_future VALUES LESS THAN (MAXVALUE)
);

CREATE TABLE IF NOT EXISTS c_alarm_escalation_notification (
    notification_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    alarm_id BIGINT UNSIGNED NOT NULL,
    previous_level VARCHAR(20) NOT NULL,
    new_level VARCHAR(20) NOT NULL,
    supervisor_id BIGINT UNSIGNED NOT NULL,
    escalated_at DATETIME(6) NOT NULL,
    delivery_status VARCHAR(20) NOT NULL DEFAULT 'QUEUED',
    PRIMARY KEY (notification_id),
    UNIQUE KEY uq_c_alarm_escalation_level (alarm_id, new_level),
    KEY ix_c_alarm_notification_queue (delivery_status, escalated_at),
    CONSTRAINT fk_c_alarm_notification_alarm
        FOREIGN KEY (alarm_id) REFERENCES alarm (alarm_id),
    CONSTRAINT ck_c_alarm_notification_level CHECK (
        previous_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')
        AND new_level IN ('MEDIUM', 'HIGH', 'CRITICAL')
    ),
    CONSTRAINT ck_c_alarm_notification_delivery CHECK (
        delivery_status IN ('QUEUED', 'DELIVERED', 'FAILED')
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='告警升级审计及上级通知待投递队列';

DROP TRIGGER IF EXISTS c_telemetry_partition_ai;
DROP TRIGGER IF EXISTS c_telemetry_partition_au;
DROP TRIGGER IF EXISTS c_telemetry_partition_ad;

DELIMITER $$
CREATE TRIGGER c_telemetry_partition_ai
AFTER INSERT ON device_telemetry
FOR EACH ROW
BEGIN
    INSERT INTO device_telemetry_partitioned (
        collect_time, pile_id, telemetry_id, gun_id, voltage, current,
        power, module_temp, offline_duration_sec, fault_code, quality_flag
    ) VALUES (
        NEW.collect_time, NEW.pile_id, NEW.telemetry_id, NEW.gun_id,
        NEW.voltage, NEW.current, NEW.power, NEW.module_temp,
        NEW.offline_duration_sec, NEW.fault_code, NEW.quality_flag
    );
END$$

CREATE TRIGGER c_telemetry_partition_au
AFTER UPDATE ON device_telemetry
FOR EACH ROW
BEGIN
    UPDATE device_telemetry_partitioned
    SET collect_time = NEW.collect_time,
        pile_id = NEW.pile_id,
        gun_id = NEW.gun_id,
        voltage = NEW.voltage,
        current = NEW.current,
        power = NEW.power,
        module_temp = NEW.module_temp,
        offline_duration_sec = NEW.offline_duration_sec,
        fault_code = NEW.fault_code,
        quality_flag = NEW.quality_flag
    WHERE collect_time = OLD.collect_time
      AND pile_id = OLD.pile_id
      AND telemetry_id = OLD.telemetry_id;
END$$

CREATE TRIGGER c_telemetry_partition_ad
AFTER DELETE ON device_telemetry
FOR EACH ROW
BEGIN
    DELETE FROM device_telemetry_partitioned
    WHERE collect_time = OLD.collect_time
      AND pile_id = OLD.pile_id
      AND telemetry_id = OLD.telemetry_id;
END$$
DELIMITER ;

INSERT IGNORE INTO device_telemetry_partitioned (
    collect_time, pile_id, telemetry_id, gun_id, voltage, current,
    power, module_temp, offline_duration_sec, fault_code, quality_flag
)
SELECT collect_time, pile_id, telemetry_id, gun_id, voltage, current,
       power, module_temp, offline_duration_sec, fault_code, quality_flag
FROM device_telemetry;

SOURCE sql/C/09_upgrade_routines.sql;
SOURCE sql/C/04_views.sql;

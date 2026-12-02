-- Rollback-only checks for C's partition mirror, escalation and recovery gates.
USE charging_platform;
SET SESSION time_zone = '+08:00';
DROP PROCEDURE IF EXISTS sp_c_run_gap_closure_tests;
CREATE TEMPORARY TABLE c_gap_closure_results (
    test_id VARCHAR(8) NOT NULL PRIMARY KEY,
    test_name VARCHAR(100) NOT NULL,
    result VARCHAR(8) NOT NULL
) ENGINE=MEMORY;

DELIMITER $$
CREATE PROCEDURE sp_c_run_gap_closure_tests()
SQL SECURITY INVOKER
MODIFIES SQL DATA
BEGIN
    DECLARE v_pile_id BIGINT UNSIGNED;
    DECLARE v_gun_id BIGINT UNSIGNED;
    DECLARE v_telemetry_id BIGINT UNSIGNED;
    DECLARE v_escalation_alarm_id BIGINT UNSIGNED;
    DECLARE v_critical_alarm_id BIGINT UNSIGNED;
    DECLARE v_recovery_alarm_id BIGINT UNSIGNED;
    DECLARE v_work_order_id BIGINT UNSIGNED;
    DECLARE v_now DATETIME(6);
    DECLARE v_escalated_count INT UNSIGNED;
    DECLARE v_actual_level VARCHAR(20);
    DECLARE v_notification_count INT UNSIGNED;
    DECLARE v_actual_status VARCHAR(20);
    DECLARE v_recover_status VARCHAR(20);
    DECLARE v_recovered BOOLEAN;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET v_pile_id = (
        SELECT p.pile_id
    FROM charging_pile AS p
    JOIN charging_gun AS g ON g.pile_id = p.pile_id
    ORDER BY p.pile_id, g.gun_id
    LIMIT 1
    );
    SET v_gun_id = (
        SELECT g.gun_id
        FROM charging_gun AS g
        WHERE g.pile_id = v_pile_id
        ORDER BY g.gun_id
        LIMIT 1
    );
    IF v_pile_id IS NULL OR v_gun_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_GAP_TEST_DEVICE_REQUIRED';
    END IF;

    SET v_now = CURRENT_TIMESTAMP(6);
    START TRANSACTION;

    INSERT INTO device_telemetry (
        pile_id, gun_id, collect_time, voltage, quality_flag
    ) VALUES (
        v_pile_id, v_gun_id, v_now, 400, 'NORMAL'
    );
    SET v_telemetry_id = LAST_INSERT_ID();

    INSERT INTO alarm (
        pile_id, gun_id, alarm_code, alarm_level, alarm_desc,
        occur_time, alarm_status, recover_verify_status, source_telemetry_id
    ) VALUES (
        v_pile_id, v_gun_id, CONCAT('C-GAP-ESC-', CONNECTION_ID()),
        'MEDIUM', 'rollback-only escalation test',
        TIMESTAMPADD(MINUTE, -30, v_now), 'OPEN', 'PENDING', v_telemetry_id
    );
    SET v_escalation_alarm_id = LAST_INSERT_ID();

    CALL sp_c_scan_alarm_escalations(
        v_now, 5, 900001, v_escalated_count
    );
    SELECT alarm_level INTO v_actual_level
    FROM alarm WHERE alarm_id = v_escalation_alarm_id;
    SELECT COUNT(*) INTO v_notification_count
    FROM c_alarm_escalation_notification
    WHERE alarm_id = v_escalation_alarm_id
      AND supervisor_id = 900001
      AND delivery_status = 'QUEUED';
    IF v_escalated_count <> 1
       OR v_actual_level <> 'HIGH'
       OR v_notification_count <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_ESCALATION_FIRST_STEP_FAILED';
    END IF;
    INSERT INTO c_gap_closure_results VALUES (
        'C09', 'overdue alarm escalation and supervisor queue', 'PASS'
    );

    CALL sp_c_scan_alarm_escalations(
        TIMESTAMPADD(MINUTE, 1, v_now), 5, 900001, v_escalated_count
    );
    IF v_escalated_count <> 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_ESCALATION_IDEMPOTENCY_FAILED';
    END IF;

    CALL sp_c_scan_alarm_escalations(
        TIMESTAMPADD(MINUTE, 6, v_now), 5, 900001, v_escalated_count
    );
    SELECT alarm_level INTO v_actual_level
    FROM alarm WHERE alarm_id = v_escalation_alarm_id;
    SELECT COUNT(*) INTO v_notification_count
    FROM c_alarm_escalation_notification
    WHERE alarm_id = v_escalation_alarm_id;
    IF v_escalated_count <> 1
       OR v_actual_level <> 'CRITICAL'
       OR v_notification_count <> 2 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_ESCALATION_REPEAT_STEP_FAILED';
    END IF;

    INSERT INTO alarm (
        pile_id, gun_id, alarm_code, alarm_level, alarm_desc,
        occur_time, alarm_status, recover_verify_status, source_telemetry_id
    ) VALUES (
        v_pile_id, v_gun_id, CONCAT('C-GAP-CRIT-', CONNECTION_ID()),
        'CRITICAL', 'rollback-only initial critical notification test',
        TIMESTAMPADD(MINUTE, -30, v_now), 'OPEN', 'PENDING', v_telemetry_id
    );
    SET v_critical_alarm_id = LAST_INSERT_ID();
    CALL sp_c_scan_alarm_escalations(
        v_now, 5, 900001, v_escalated_count
    );
    SELECT COUNT(*) INTO v_notification_count
    FROM c_alarm_escalation_notification
    WHERE alarm_id = v_critical_alarm_id
      AND previous_level = 'CRITICAL'
      AND new_level = 'CRITICAL';
    IF v_escalated_count <> 1 OR v_notification_count <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_CRITICAL_NOTIFICATION_FAILED';
    END IF;

    INSERT INTO device_telemetry (
        pile_id, gun_id, collect_time, voltage, quality_flag
    ) VALUES (
        v_pile_id, v_gun_id, v_now, 400, 'NORMAL'
    );
    SET v_telemetry_id = LAST_INSERT_ID();
    INSERT INTO alarm (
        pile_id, gun_id, alarm_code, alarm_level, alarm_desc,
        occur_time, alarm_status, recover_verify_status, source_telemetry_id
    ) VALUES (
        v_pile_id, v_gun_id, CONCAT('C-GAP-REC-', CONNECTION_ID()),
        'MEDIUM', 'rollback-only recovery test',
        v_now, 'ACKNOWLEDGED', 'PENDING', v_telemetry_id
    );
    SET v_recovery_alarm_id = LAST_INSERT_ID();
    INSERT INTO maintenance_work_order (
        work_order_no, alarm_id, work_order_type
    ) VALUES (
        CONCAT('C-GAP-WO-', CONNECTION_ID()), v_recovery_alarm_id, 'REPAIR'
    );
    SET v_work_order_id = LAST_INSERT_ID();

    CALL sp_c_advance_work_order(v_work_order_id, 'ACCEPT', 900001, NULL);
    CALL sp_c_advance_work_order(v_work_order_id, 'ARRIVE', 900001, NULL);
    CALL sp_c_advance_work_order(v_work_order_id, 'REPAIR', 900001, 'rollback test repair');
    CALL sp_c_verify_work_order(v_work_order_id, TRUE, 'rollback test inspection');

    SELECT alarm_status INTO v_actual_status
    FROM alarm WHERE alarm_id = v_recovery_alarm_id;
    IF v_actual_status <> 'ACKNOWLEDGED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_RECOVERY_RELEASED_BEFORE_SAMPLES';
    END IF;

    INSERT INTO device_telemetry (
        pile_id, gun_id, collect_time, voltage, quality_flag, fault_code,
        offline_duration_sec
    ) VALUES
        (v_pile_id, v_gun_id, TIMESTAMPADD(MINUTE, 1, v_now), 400, 'NORMAL', NULL, 0),
        (v_pile_id, v_gun_id, TIMESTAMPADD(MINUTE, 6, v_now), 400, 'NORMAL', NULL, 0);
    CALL sp_c_evaluate_alarm_recovery(
        v_recovery_alarm_id, TIMESTAMPADD(MINUTE, 6, v_now), v_recovered
    );
    SELECT alarm_status INTO v_actual_status
    FROM alarm WHERE alarm_id = v_recovery_alarm_id;
    IF v_recovered OR v_actual_status <> 'ACKNOWLEDGED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_RECOVERY_RELEASED_BEFORE_THRESHOLD';
    END IF;

    INSERT INTO device_telemetry (
        pile_id, gun_id, collect_time, voltage, quality_flag, fault_code,
        offline_duration_sec
    ) VALUES (
        v_pile_id, v_gun_id, TIMESTAMPADD(MINUTE, 9, v_now),
        400, 'ABNORMAL', NULL, 0
    );
    CALL sp_c_evaluate_alarm_recovery(
        v_recovery_alarm_id, TIMESTAMPADD(MINUTE, 9, v_now), v_recovered
    );
    IF v_recovered THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_RECOVERY_IGNORED_ABNORMAL_SAMPLE';
    END IF;

    INSERT INTO device_telemetry (
        pile_id, gun_id, collect_time, voltage, quality_flag, fault_code,
        offline_duration_sec
    ) VALUES (
        v_pile_id, v_gun_id, TIMESTAMPADD(MINUTE, 12, v_now),
        400, 'NORMAL', NULL, 0
    ), (
        v_pile_id, v_gun_id, TIMESTAMPADD(MINUTE, 17, v_now),
        400, 'NORMAL', NULL, 0
    ), (
        v_pile_id, v_gun_id, TIMESTAMPADD(MINUTE, 23, v_now),
        400, 'NORMAL', NULL, 0
    );
    CALL sp_c_evaluate_alarm_recovery(
        v_recovery_alarm_id, TIMESTAMPADD(MINUTE, 23, v_now), v_recovered
    );
    SELECT alarm_status, recover_verify_status
      INTO v_actual_status, v_recover_status
    FROM alarm WHERE alarm_id = v_recovery_alarm_id;
    IF NOT v_recovered
       OR v_actual_status <> 'RESOLVED'
       OR v_recover_status <> 'PASSED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_RECOVERY_HEALTH_WINDOW_FAILED';
    END IF;
    INSERT INTO c_gap_closure_results VALUES (
        'C10', 'three healthy samples spanning ten minutes', 'PASS'
    );

    ROLLBACK;
    SELECT test_id, test_name, result
    FROM c_gap_closure_results
    ORDER BY test_id;
END$$
DELIMITER ;

CALL sp_c_run_gap_closure_tests();
DROP PROCEDURE sp_c_run_gap_closure_tests;
DROP TEMPORARY TABLE c_gap_closure_results;

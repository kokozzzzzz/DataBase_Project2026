-- Rollback-only SQL verification for C work-order + spare-part flow (C12).
-- Verifies state transitions, part reconciliation, ledger balance and that
-- repair verification alone does not resolve the alarm or restore the gun.
USE charging_platform;
SET SESSION time_zone = '+08:00';
DROP PROCEDURE IF EXISTS sp_c_run_work_order_flow_tests;
DELIMITER $$
CREATE PROCEDURE sp_c_run_work_order_flow_tests()
SQL SECURITY INVOKER
MODIFIES SQL DATA
BEGIN
    DECLARE v_pile_id BIGINT UNSIGNED;
    DECLARE v_gun_id BIGINT UNSIGNED;
    DECLARE v_part_id BIGINT UNSIGNED;
    DECLARE v_warehouse_id BIGINT UNSIGNED;
    DECLARE v_alarm_id BIGINT UNSIGNED;
    DECLARE v_telemetry_id BIGINT UNSIGNED;
    DECLARE v_work_order_id BIGINT UNSIGNED;
    DECLARE v_work_order_part_id BIGINT UNSIGNED;
    DECLARE v_now DATETIME(6);
    DECLARE v_token VARCHAR(30);
    DECLARE v_work_order_status VARCHAR(20);
    DECLARE v_alarm_status VARCHAR(20);
    DECLARE v_gun_status VARCHAR(20);
    DECLARE v_part_status VARCHAR(20);
    DECLARE v_inventory_qty INT UNSIGNED DEFAULT 0;
    DECLARE v_ledger_sum BIGINT DEFAULT 0;
    DECLARE v_unresolved_qty INT DEFAULT 0;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SELECT p.pile_id, g.gun_id
      INTO v_pile_id, v_gun_id
    FROM charging_pile AS p
    JOIN charging_gun AS g ON g.pile_id = p.pile_id
    WHERE p.commissioned_on IS NOT NULL
      AND g.status = 'READY'
      AND NOT EXISTS (
          SELECT 1 FROM alarm AS a
          WHERE a.pile_id = p.pile_id
            AND (a.gun_id IS NULL OR a.gun_id = g.gun_id)
            AND a.alarm_status IN ('OPEN', 'ACKNOWLEDGED')
      )
      AND NOT EXISTS (
          SELECT 1 FROM charging_order AS o
          WHERE o.active_gun_id = g.gun_id
      )
    ORDER BY p.pile_id, g.gun_id
    LIMIT 1;
    IF v_pile_id IS NULL OR v_gun_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'C_FLOW_TEST_READY_DEVICE_REQUIRED';
    END IF;

    SET v_now = CURRENT_TIMESTAMP(6);
    SET v_token = CONCAT('CF', UUID_SHORT());
    START TRANSACTION;

    INSERT INTO spare_part (part_code, part_name, model, spec, unit)
    VALUES (CONCAT('C-FLOW-P-', v_token), 'C流程回滚测试备件', 'TEST', 'rollback', '件');
    SET v_part_id = LAST_INSERT_ID();
    INSERT INTO warehouse (warehouse_code, warehouse_name, location)
    VALUES (CONCAT('C-FLOW-W-', v_token), 'C流程回滚测试仓库', 'rollback-only');
    SET v_warehouse_id = LAST_INSERT_ID();

    CALL sp_c_receive_stock(
        v_warehouse_id, v_part_id, 2, 1, CONCAT('C-FLOW-IN-', v_token), @c_flow_tx
    );
    CALL sp_c_ingest_telemetry(
        v_pile_id, v_gun_id, v_now,
        0.00, 0.00, 0.00, 85.00, 0,
        CONCAT('C_FLOW_', v_token), 'ABNORMAL', 180,
        v_telemetry_id, v_alarm_id
    );
    IF v_alarm_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_FLOW_TEST_ALARM_NOT_CREATED';
    END IF;
    SELECT status INTO v_gun_status FROM charging_gun WHERE gun_id = v_gun_id;
    IF v_gun_status <> 'FAULT' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'C_FLOW_TEST_GUN_NOT_FAULT';
    END IF;

    CALL sp_c_dispatch_work_order(
        v_alarm_id, CONCAT('C-FLOW-WO-', v_token), 'REPAIR', 1, v_work_order_id
    );
    CALL sp_c_advance_work_order(v_work_order_id, 'ACCEPT', 1, NULL);
    CALL sp_c_advance_work_order(v_work_order_id, 'ARRIVE', 1, NULL);
    CALL sp_c_plan_work_order_part(
        v_work_order_id, v_part_id, v_warehouse_id, 2, 'SQL回滚测试', v_work_order_part_id
    );
    CALL sp_c_issue_work_order_part(
        v_work_order_id, v_part_id, v_warehouse_id, 2, 1,
        CONCAT('C-FLOW-OUT-', v_token), @c_flow_tx
    );
    CALL sp_c_record_part_installation(v_work_order_id, v_part_id, v_warehouse_id, 1);
    CALL sp_c_return_work_order_part(
        v_work_order_id, v_part_id, v_warehouse_id, 1, 1,
        CONCAT('C-FLOW-RET-', v_token), @c_flow_tx
    );
    CALL sp_c_advance_work_order(v_work_order_id, 'REPAIR', 1, '更换测试模块，领2装1退1');
    CALL sp_c_verify_work_order(v_work_order_id, TRUE, '数量闭合并复核通过');

    SELECT work_order_status INTO v_work_order_status
    FROM maintenance_work_order WHERE work_order_id = v_work_order_id;
    SELECT alarm_status INTO v_alarm_status
    FROM alarm WHERE alarm_id = v_alarm_id;
    SELECT status INTO v_gun_status
    FROM charging_gun WHERE gun_id = v_gun_id;
    SELECT part_usage_status, issued_qty - installed_qty - returned_qty
      INTO v_part_status, v_unresolved_qty
    FROM work_order_part WHERE work_order_part_id = v_work_order_part_id;
    SELECT quantity INTO v_inventory_qty
    FROM inventory WHERE warehouse_id = v_warehouse_id AND spare_part_id = v_part_id;
    SELECT COALESCE(SUM(quantity_change), 0) INTO v_ledger_sum
    FROM inventory_transaction WHERE warehouse_id = v_warehouse_id AND spare_part_id = v_part_id;

    IF v_work_order_status <> 'CLOSED'
       OR v_alarm_status <> 'ACKNOWLEDGED'
       OR v_gun_status <> 'FAULT'
       OR v_part_status <> 'COMPLETED'
       OR v_unresolved_qty <> 0
       OR v_inventory_qty <> 1
       OR v_ledger_sum <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'C_FLOW_TEST_STATE_OR_LEDGER_MISMATCH';
    END IF;

    ROLLBACK;
    SELECT 'C12' AS test_id,
           'work-order flow, issue/install/return reconciliation and health gate' AS test_name,
           'PASS' AS result;
END$$
DELIMITER ;
CALL sp_c_run_work_order_flow_tests();
DROP PROCEDURE sp_c_run_work_order_flow_tests;

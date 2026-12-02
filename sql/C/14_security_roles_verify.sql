-- Read-only metadata checks for C minimum-privilege roles.
-- Run as an administrator after sql/C/13_security_roles.sql.
USE charging_platform;
SET NAMES utf8mb4;

SET @dashboard_role = '''cp_c_dashboard_reader''@''%''';
SET @maintenance_role = '''cp_c_maintenance_operator''@''%''';
SET @warehouse_role = '''cp_c_warehouse_operator''@''%''';
SET @heartbeat_scanner_role = '''cp_c_heartbeat_scanner''@''%''';

-- C01: all roles exist as locked roles, not login accounts.
SELECT
    'C01 locked_role_accounts' AS check_item,
    COUNT(*) AS actual_value,
    4 AS expected_value,
    IF(COUNT(*) = 4, 'PASS', 'FAIL') AS result
FROM mysql.user
WHERE User IN (
    'cp_c_dashboard_reader',
    'cp_c_maintenance_operator',
    'cp_c_warehouse_operator',
    'cp_c_heartbeat_scanner'
)
  AND Host = '%'
  AND account_locked = 'Y';

-- C02: no C role receives destructive, administrative, or grant-option privileges.
WITH all_role_privileges AS (
    SELECT GRANTEE, PRIVILEGE_TYPE, IS_GRANTABLE
    FROM information_schema.USER_PRIVILEGES
    UNION ALL
    SELECT GRANTEE, PRIVILEGE_TYPE, IS_GRANTABLE
    FROM information_schema.SCHEMA_PRIVILEGES
    WHERE TABLE_SCHEMA = 'charging_platform'
    UNION ALL
    SELECT GRANTEE, PRIVILEGE_TYPE, IS_GRANTABLE
    FROM information_schema.TABLE_PRIVILEGES
    WHERE TABLE_SCHEMA = 'charging_platform'
    UNION ALL
    SELECT GRANTEE, PRIVILEGE_TYPE, IS_GRANTABLE
    FROM information_schema.COLUMN_PRIVILEGES
    WHERE TABLE_SCHEMA = 'charging_platform'
    UNION ALL
    SELECT
        CONCAT('''', User, '''@''', Host, '''') AS GRANTEE,
        'EXECUTE' AS PRIVILEGE_TYPE,
        IF(FIND_IN_SET('Grant', Proc_priv) > 0, 'YES', 'NO') AS IS_GRANTABLE
    FROM mysql.procs_priv
    WHERE Db = 'charging_platform'
      AND FIND_IN_SET('Execute', Proc_priv) > 0
    UNION ALL
    SELECT
        CONCAT('''', User, '''@''', Host, '''') AS GRANTEE,
        'ALTER ROUTINE' AS PRIVILEGE_TYPE,
        IF(FIND_IN_SET('Grant', Proc_priv) > 0, 'YES', 'NO') AS IS_GRANTABLE
    FROM mysql.procs_priv
    WHERE Db = 'charging_platform'
      AND FIND_IN_SET('Alter Routine', Proc_priv) > 0
)
SELECT
    'C02 forbidden_or_grantable_privileges' AS check_item,
    COUNT(*) AS actual_value,
    0 AS expected_value,
    IF(COUNT(*) = 0, 'PASS', 'FAIL') AS result
FROM all_role_privileges
WHERE GRANTEE IN (
    @dashboard_role, @maintenance_role, @warehouse_role, @heartbeat_scanner_role
)
  AND (
      PRIVILEGE_TYPE IN (
          'DELETE', 'DROP', 'ALTER', 'ALTER ROUTINE', 'CREATE', 'INDEX',
          'TRIGGER', 'REFERENCES', 'FILE', 'PROCESS', 'SUPER'
      )
      OR IS_GRANTABLE = 'YES'
  );

-- C03: dashboard remains read-only and has no stored-procedure execution grants.
WITH dashboard_write_privileges AS (
    SELECT PRIVILEGE_TYPE
    FROM information_schema.SCHEMA_PRIVILEGES
    WHERE GRANTEE = @dashboard_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE', 'DELETE')
    UNION ALL
    SELECT PRIVILEGE_TYPE
    FROM information_schema.TABLE_PRIVILEGES
    WHERE GRANTEE = @dashboard_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE', 'DELETE')
    UNION ALL
    SELECT PRIVILEGE_TYPE
    FROM information_schema.COLUMN_PRIVILEGES
    WHERE GRANTEE = @dashboard_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE')
    UNION ALL
    SELECT 'EXECUTE' AS PRIVILEGE_TYPE
    FROM mysql.procs_priv
    WHERE User = 'cp_c_dashboard_reader'
      AND Host = '%'
      AND Db = 'charging_platform'
      AND FIND_IN_SET('Execute', Proc_priv) > 0
)
SELECT
    'C03 dashboard_write_or_execute' AS check_item,
    COUNT(*) AS actual_value,
    0 AS expected_value,
    IF(COUNT(*) = 0, 'PASS', 'FAIL') AS result
FROM dashboard_write_privileges;

-- C04: dashboard can read all six C views.
SELECT
    'C04 dashboard_view_select' AS check_item,
    COUNT(*) AS actual_value,
    6 AS expected_value,
    IF(COUNT(*) = 6, 'PASS', 'FAIL') AS result
FROM information_schema.TABLE_PRIVILEGES
WHERE GRANTEE = @dashboard_role
  AND TABLE_SCHEMA = 'charging_platform'
  AND TABLE_NAME IN (
      'v_c_alarm_board',
      'v_c_work_order_queue',
      'v_c_device_health_24h',
      'v_c_inventory_available',
      'v_c_work_order_part_reconciliation',
      'v_c_inventory_turnover_30d'
  )
  AND PRIVILEGE_TYPE = 'SELECT';

-- C05: maintenance cannot write stock or the immutable inventory ledger.
WITH maintenance_stock_write AS (
    SELECT '%' AS TABLE_NAME, PRIVILEGE_TYPE
    FROM information_schema.SCHEMA_PRIVILEGES
    WHERE GRANTEE = @maintenance_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE', 'DELETE')
    UNION ALL
    SELECT TABLE_NAME, PRIVILEGE_TYPE
    FROM information_schema.TABLE_PRIVILEGES
    WHERE GRANTEE = @maintenance_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND TABLE_NAME IN ('inventory', 'inventory_transaction', 'spare_part', 'warehouse')
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE', 'DELETE')
    UNION ALL
    SELECT TABLE_NAME, PRIVILEGE_TYPE
    FROM information_schema.COLUMN_PRIVILEGES
    WHERE GRANTEE = @maintenance_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND TABLE_NAME IN ('inventory', 'inventory_transaction', 'spare_part', 'warehouse')
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE')
)
SELECT
    'C05 maintenance_stock_write' AS check_item,
    COUNT(*) AS actual_value,
    0 AS expected_value,
    IF(COUNT(*) = 0, 'PASS', 'FAIL') AS result
FROM maintenance_stock_write;

-- C06: warehouse cannot write alarm/work-order/telemetry lifecycle tables.
WITH warehouse_maintenance_write AS (
    SELECT '%' AS TABLE_NAME, PRIVILEGE_TYPE
    FROM information_schema.SCHEMA_PRIVILEGES
    WHERE GRANTEE = @warehouse_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE', 'DELETE')
    UNION ALL
    SELECT TABLE_NAME, PRIVILEGE_TYPE
    FROM information_schema.TABLE_PRIVILEGES
    WHERE GRANTEE = @warehouse_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND TABLE_NAME IN (
          'alarm', 'maintenance_work_order', 'device_telemetry',
          'device_telemetry_partitioned', 'c_alarm_escalation_notification'
      )
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE', 'DELETE')
    UNION ALL
    SELECT TABLE_NAME, PRIVILEGE_TYPE
    FROM information_schema.COLUMN_PRIVILEGES
    WHERE GRANTEE = @warehouse_role
      AND TABLE_SCHEMA = 'charging_platform'
      AND TABLE_NAME IN (
          'alarm', 'maintenance_work_order', 'device_telemetry',
          'device_telemetry_partitioned', 'c_alarm_escalation_notification'
      )
      AND PRIVILEGE_TYPE IN ('INSERT', 'UPDATE')
)
SELECT
    'C06 warehouse_maintenance_write' AS check_item,
    COUNT(*) AS actual_value,
    0 AS expected_value,
    IF(COUNT(*) = 0, 'PASS', 'FAIL') AS result
FROM warehouse_maintenance_write;

-- C07: only the designated operator roles can execute C write routines.
WITH expected_routines AS (
    SELECT @maintenance_role AS GRANTEE, 'sp_c_dispatch_work_order' AS ROUTINE_NAME
    UNION ALL SELECT @maintenance_role, 'sp_c_advance_work_order'
    UNION ALL SELECT @maintenance_role, 'sp_c_verify_work_order'
    UNION ALL SELECT @maintenance_role, 'sp_c_cancel_work_order'
    UNION ALL SELECT @maintenance_role, 'sp_c_plan_work_order_part'
    UNION ALL SELECT @maintenance_role, 'sp_c_record_part_installation'
    UNION ALL SELECT @maintenance_role, 'sp_c_scan_alarm_escalations'
    UNION ALL SELECT @warehouse_role, 'sp_c_receive_stock'
    UNION ALL SELECT @warehouse_role, 'sp_c_issue_work_order_part'
    UNION ALL SELECT @warehouse_role, 'sp_c_return_work_order_part'
    UNION ALL SELECT @warehouse_role, 'sp_c_adjust_stock'
    UNION ALL SELECT @warehouse_role, 'sp_c_reverse_inventory_transaction'
    UNION ALL SELECT @heartbeat_scanner_role, 'sp_c_scan_heartbeat_offline'
),
actual_routines AS (
    SELECT
        CONCAT('''', User, '''@''', Host, '''') AS GRANTEE,
        Routine_name AS ROUTINE_NAME
    FROM mysql.procs_priv
    WHERE Db = 'charging_platform'
      AND Routine_type = 'PROCEDURE'
      AND FIND_IN_SET('Execute', Proc_priv) > 0
      AND (
          (User = 'cp_c_dashboard_reader' AND Host = '%')
          OR (User = 'cp_c_maintenance_operator' AND Host = '%')
          OR (User = 'cp_c_warehouse_operator' AND Host = '%')
          OR (User = 'cp_c_heartbeat_scanner' AND Host = '%')
      )
)
SELECT
    'C07 expected_routine_grants' AS check_item,
    (SELECT COUNT(*) FROM actual_routines) AS actual_value,
    13 AS expected_value,
    IF(
        (SELECT COUNT(*) FROM actual_routines) = 13
        AND (SELECT COUNT(*) FROM expected_routines e
             JOIN actual_routines a USING (GRANTEE, ROUTINE_NAME)) = 13,
        'PASS',
        'FAIL'
    ) AS result;

-- C08: maintenance and warehouse each receive only their operational views.
WITH expected_views AS (
    SELECT @maintenance_role AS GRANTEE, 'v_c_alarm_board' AS TABLE_NAME
    UNION ALL SELECT @maintenance_role, 'v_c_work_order_queue'
    UNION ALL SELECT @maintenance_role, 'v_c_device_health_24h'
    UNION ALL SELECT @warehouse_role, 'v_c_inventory_available'
    UNION ALL SELECT @warehouse_role, 'v_c_work_order_part_reconciliation'
    UNION ALL SELECT @warehouse_role, 'v_c_inventory_turnover_30d'
),
actual_views AS (
    SELECT GRANTEE, TABLE_NAME
    FROM information_schema.TABLE_PRIVILEGES
    WHERE TABLE_SCHEMA = 'charging_platform'
      AND PRIVILEGE_TYPE = 'SELECT'
      AND GRANTEE IN (@maintenance_role, @warehouse_role)
      AND TABLE_NAME LIKE 'v_c_%'
)
SELECT
    'C08 operator_view_grants' AS check_item,
    (SELECT COUNT(*) FROM actual_views) AS actual_value,
    6 AS expected_value,
    IF(
        (SELECT COUNT(*) FROM actual_views) = 6
        AND (SELECT COUNT(*) FROM expected_views e
             JOIN actual_views a USING (GRANTEE, TABLE_NAME)) = 6,
        'PASS',
        'FAIL'
    ) AS result;

-- C09: no C role can update or delete the immutable stock ledger.
SELECT
    'C09 immutable_ledger_write' AS check_item,
    COUNT(*) AS actual_value,
    0 AS expected_value,
    IF(COUNT(*) = 0, 'PASS', 'FAIL') AS result
FROM information_schema.TABLE_PRIVILEGES
WHERE GRANTEE IN (
    @dashboard_role, @maintenance_role, @warehouse_role, @heartbeat_scanner_role
)
  AND TABLE_SCHEMA = 'charging_platform'
  AND TABLE_NAME = 'inventory_transaction'
  AND PRIVILEGE_TYPE IN ('UPDATE', 'DELETE')
UNION ALL
SELECT
    'C09 immutable_ledger_column_write' AS check_item,
    COUNT(*) AS actual_value,
    0 AS expected_value,
    IF(COUNT(*) = 0, 'PASS', 'FAIL') AS result
FROM information_schema.COLUMN_PRIVILEGES
WHERE GRANTEE IN (
    @dashboard_role, @maintenance_role, @warehouse_role, @heartbeat_scanner_role
)
  AND TABLE_SCHEMA = 'charging_platform'
  AND TABLE_NAME = 'inventory_transaction'
  AND PRIVILEGE_TYPE IN ('UPDATE', 'DELETE');

-- C10: the scanner has exactly the four table/column grants needed by its
-- INVOKER procedure, with no global or schema-wide privileges.
WITH expected_scanner_grants AS (
    SELECT 'TABLE' AS OBJECT_TYPE, 'charging_pile' AS OBJECT_NAME,
           '' AS COLUMN_NAME, 'SELECT' AS PRIVILEGE_TYPE
    UNION ALL SELECT 'TABLE', 'equipment_offline_task', '', 'SELECT'
    UNION ALL SELECT 'TABLE', 'equipment_offline_task', '', 'INSERT'
    UNION ALL SELECT 'COLUMN', 'charging_pile', 'status', 'UPDATE'
),
actual_scanner_grants AS (
    SELECT 'TABLE' AS OBJECT_TYPE, TABLE_NAME AS OBJECT_NAME,
           '' AS COLUMN_NAME, PRIVILEGE_TYPE
    FROM information_schema.TABLE_PRIVILEGES
    WHERE GRANTEE = @heartbeat_scanner_role
      AND TABLE_SCHEMA = 'charging_platform'
    UNION ALL
    SELECT 'COLUMN', TABLE_NAME, COLUMN_NAME, PRIVILEGE_TYPE
    FROM information_schema.COLUMN_PRIVILEGES
    WHERE GRANTEE = @heartbeat_scanner_role
      AND TABLE_SCHEMA = 'charging_platform'
)
SELECT
    'C10 heartbeat_scanner_minimum_grants' AS check_item,
    (SELECT COUNT(*) FROM actual_scanner_grants) AS actual_value,
    4 AS expected_value,
    IF(
        (SELECT COUNT(*) FROM actual_scanner_grants) = 4
        AND (SELECT COUNT(*) FROM expected_scanner_grants e
             JOIN actual_scanner_grants a
               USING (OBJECT_TYPE, OBJECT_NAME, COLUMN_NAME, PRIVILEGE_TYPE)) = 4
        AND NOT EXISTS (
            SELECT 1
            FROM information_schema.USER_PRIVILEGES
            WHERE GRANTEE = @heartbeat_scanner_role
              AND PRIVILEGE_TYPE <> 'USAGE'
        )
        AND NOT EXISTS (
            SELECT 1
            FROM information_schema.SCHEMA_PRIVILEGES
            WHERE GRANTEE = @heartbeat_scanner_role
              AND TABLE_SCHEMA = 'charging_platform'
        ),
        'PASS',
        'FAIL'
    ) AS result;

SHOW GRANTS FOR 'cp_c_dashboard_reader'@'%';
SHOW GRANTS FOR 'cp_c_maintenance_operator'@'%';
SHOW GRANTS FOR 'cp_c_warehouse_operator'@'%';
SHOW GRANTS FOR 'cp_c_heartbeat_scanner'@'%';

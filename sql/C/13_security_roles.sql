-- C-module minimum-privilege roles for MySQL 8.0.46+.
-- Run as a database administrator after sql/C/01_schema.sql,
-- sql/C/03_procedures.sql, sql/C/04_views.sql and sql/C/10_c_gap_closure.sql.
-- This creates locked roles only; it does not create users or set passwords.
-- Assign roles to environment-managed accounts separately.
-- Telemetry ingestion is not included: it writes B-owned device/offline state
-- and needs a separately agreed technical-account role across modules.
--
-- C routines and views use SQL SECURITY INVOKER. Callers therefore need the
-- underlying table privileges as well as EXECUTE/SELECT on the routines/views.
-- The operator roles are module-scoped, not row-level security boundaries.

USE charging_platform;
SET NAMES utf8mb4;

CREATE ROLE IF NOT EXISTS
    'cp_c_dashboard_reader'@'%',
    'cp_c_maintenance_operator'@'%',
    'cp_c_warehouse_operator'@'%',
    'cp_c_heartbeat_scanner'@'%';

-- Dashboard: view access plus the base-table reads required by INVOKER views.
-- C data contains operational IDs but no driver phone, plate, or tax fields.
GRANT SELECT ON charging_platform.v_c_alarm_board
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.v_c_work_order_queue
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.v_c_device_health_24h
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.v_c_inventory_available
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.v_c_work_order_part_reconciliation
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.v_c_inventory_turnover_30d
    TO 'cp_c_dashboard_reader'@'%';

GRANT SELECT ON charging_platform.alarm
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.maintenance_work_order
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.device_telemetry_partitioned
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.work_order_part
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.spare_part
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.warehouse
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.inventory
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.inventory_transaction
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.charging_pile
    TO 'cp_c_dashboard_reader'@'%';
GRANT SELECT ON charging_platform.station
    TO 'cp_c_dashboard_reader'@'%';

-- Maintenance: alarm/work-order lifecycle, part planning/installation,
-- and the overdue-alarm scan. No inventory or immutable-ledger writes.
GRANT SELECT ON charging_platform.alarm
    TO 'cp_c_maintenance_operator'@'%';
GRANT UPDATE (alarm_status, alarm_level, recover_time, recover_verify_status)
    ON charging_platform.alarm TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT, INSERT ON charging_platform.maintenance_work_order
    TO 'cp_c_maintenance_operator'@'%';
GRANT UPDATE (
    work_order_status, maintainer_id, accept_time, arrive_time,
    repair_finish_time, verify_time, repair_result, verify_result, verify_remark
)
    ON charging_platform.maintenance_work_order
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT, INSERT ON charging_platform.work_order_part
    TO 'cp_c_maintenance_operator'@'%';
GRANT UPDATE (installed_qty, part_usage_status)
    ON charging_platform.work_order_part
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT ON charging_platform.device_telemetry
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT ON charging_platform.device_telemetry_partitioned
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT ON charging_platform.spare_part
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT ON charging_platform.warehouse
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT ON charging_platform.charging_pile
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT ON charging_platform.station
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT, INSERT ON charging_platform.c_alarm_escalation_notification
    TO 'cp_c_maintenance_operator'@'%';

GRANT SELECT ON charging_platform.v_c_alarm_board
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT ON charging_platform.v_c_work_order_queue
    TO 'cp_c_maintenance_operator'@'%';
GRANT SELECT ON charging_platform.v_c_device_health_24h
    TO 'cp_c_maintenance_operator'@'%';

GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_dispatch_work_order
    TO 'cp_c_maintenance_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_advance_work_order
    TO 'cp_c_maintenance_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_verify_work_order
    TO 'cp_c_maintenance_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_cancel_work_order
    TO 'cp_c_maintenance_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_plan_work_order_part
    TO 'cp_c_maintenance_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_record_part_installation
    TO 'cp_c_maintenance_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_scan_alarm_escalations
    TO 'cp_c_maintenance_operator'@'%';

-- Scheduled heartbeat scans only need to read pile heartbeat state, change
-- pile status, and create the B-owned offline task through the C procedure.
GRANT SELECT ON charging_platform.charging_pile
    TO 'cp_c_heartbeat_scanner'@'%';
GRANT UPDATE (status) ON charging_platform.charging_pile
    TO 'cp_c_heartbeat_scanner'@'%';
GRANT SELECT, INSERT ON charging_platform.equipment_offline_task
    TO 'cp_c_heartbeat_scanner'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_scan_heartbeat_offline
    TO 'cp_c_heartbeat_scanner'@'%';

-- Warehouse: spare-part/warehouse catalog and inventory movements.
-- The ledger is append-only; UPDATE and DELETE are deliberately not granted.
GRANT SELECT, INSERT ON charging_platform.spare_part
    TO 'cp_c_warehouse_operator'@'%';
GRANT UPDATE (part_name, model, spec, unit, part_status)
    ON charging_platform.spare_part
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT, INSERT ON charging_platform.warehouse
    TO 'cp_c_warehouse_operator'@'%';
GRANT UPDATE (warehouse_name, location, warehouse_status)
    ON charging_platform.warehouse
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT, INSERT ON charging_platform.inventory
    TO 'cp_c_warehouse_operator'@'%';
GRANT UPDATE (inventory_id, quantity, version_no)
    ON charging_platform.inventory
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT, INSERT ON charging_platform.inventory_transaction
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT ON charging_platform.work_order_part
    TO 'cp_c_warehouse_operator'@'%';
GRANT UPDATE (issued_qty, returned_qty, part_usage_status)
    ON charging_platform.work_order_part
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT ON charging_platform.maintenance_work_order
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT ON charging_platform.alarm
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT ON charging_platform.charging_pile
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT ON charging_platform.station
    TO 'cp_c_warehouse_operator'@'%';

GRANT SELECT ON charging_platform.v_c_inventory_available
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT ON charging_platform.v_c_work_order_part_reconciliation
    TO 'cp_c_warehouse_operator'@'%';
GRANT SELECT ON charging_platform.v_c_inventory_turnover_30d
    TO 'cp_c_warehouse_operator'@'%';

GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_receive_stock
    TO 'cp_c_warehouse_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_issue_work_order_part
    TO 'cp_c_warehouse_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_return_work_order_part
    TO 'cp_c_warehouse_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_adjust_stock
    TO 'cp_c_warehouse_operator'@'%';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_c_reverse_inventory_transaction
    TO 'cp_c_warehouse_operator'@'%';

SELECT 'C RBAC roles' AS stage,
       'dashboard_reader / maintenance_operator / warehouse_operator / heartbeat_scanner created' AS result;

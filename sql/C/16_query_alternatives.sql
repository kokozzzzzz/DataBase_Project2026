-- C③⑦ 关键 SQL 双实现。等价比较与实际计划由 scripts/verify_c_queries.py 执行。
-- A/B 两组写法均只读；SQL 末尾附确定性排序，便于逐行比较。
USE charging_platform;
SET SESSION time_zone = '+08:00';

-- C1A 场站告警压力、工单关闭数与最新样本（直接连接）
SELECT
    s.station_id,
    s.name AS station_name,
    a.alarm_level,
    COUNT(DISTINCT a.alarm_id) AS alarm_count,
    COUNT(DISTINCT CASE WHEN wo.work_order_status = 'CLOSED' THEN wo.work_order_id END)
        AS closed_work_order_count,
    MAX(t.collect_time) AS latest_sample_at
FROM alarm AS a
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
LEFT JOIN maintenance_work_order AS wo ON wo.alarm_id = a.alarm_id
LEFT JOIN device_telemetry AS t ON t.telemetry_id = a.source_telemetry_id
WHERE a.occur_time >= CURRENT_TIMESTAMP - INTERVAL 30 DAY
GROUP BY s.station_id, s.name, a.alarm_level
ORDER BY alarm_count DESC, s.station_id, a.alarm_level;

-- C1B 场站告警压力、工单关闭数与最新样本（CTE 预聚合）
WITH alarm_stats AS (
    SELECT
        a.alarm_id,
        a.pile_id,
        a.alarm_level,
        a.source_telemetry_id,
        COUNT(DISTINCT CASE WHEN wo.work_order_status = 'CLOSED' THEN wo.work_order_id END)
            AS closed_work_order_count
    FROM alarm AS a
    LEFT JOIN maintenance_work_order AS wo ON wo.alarm_id = a.alarm_id
    WHERE a.occur_time >= CURRENT_TIMESTAMP - INTERVAL 30 DAY
    GROUP BY a.alarm_id, a.pile_id, a.alarm_level, a.source_telemetry_id
)
SELECT
    s.station_id,
    s.name AS station_name,
    ast.alarm_level,
    COUNT(DISTINCT ast.alarm_id) AS alarm_count,
    CAST(SUM(ast.closed_work_order_count) AS UNSIGNED) AS closed_work_order_count,
    MAX(t.collect_time) AS latest_sample_at
FROM alarm_stats AS ast
JOIN charging_pile AS p ON p.pile_id = ast.pile_id
JOIN station AS s ON s.station_id = p.station_id
LEFT JOIN device_telemetry AS t ON t.telemetry_id = ast.source_telemetry_id
GROUP BY s.station_id, s.name, ast.alarm_level
ORDER BY alarm_count DESC, s.station_id, ast.alarm_level;

-- C2A 维修工单响应/到场/维修时长（多表直接连接）
SELECT
    wo.work_order_id,
    wo.work_order_no,
    a.alarm_code,
    a.alarm_level,
    p.pile_id,
    s.name AS station_name,
    TIMESTAMPDIFF(MINUTE, wo.dispatch_time, wo.accept_time) AS dispatch_to_accept_min,
    TIMESTAMPDIFF(MINUTE, wo.accept_time, wo.arrive_time) AS accept_to_arrive_min,
    TIMESTAMPDIFF(MINUTE, wo.arrive_time, wo.repair_finish_time) AS repair_min,
    wo.work_order_status,
    wo.verify_result
FROM maintenance_work_order AS wo
JOIN alarm AS a ON a.alarm_id = wo.alarm_id
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
WHERE wo.dispatch_time >= CURRENT_TIMESTAMP - INTERVAL 90 DAY
ORDER BY wo.dispatch_time DESC, wo.work_order_id DESC;

-- C2B 维修工单响应/到场/维修时长（派生表连接）
SELECT
    wo.work_order_id,
    wo.work_order_no,
    x.alarm_code,
    x.alarm_level,
    x.pile_id,
    x.station_name,
    TIMESTAMPDIFF(MINUTE, wo.dispatch_time, wo.accept_time) AS dispatch_to_accept_min,
    TIMESTAMPDIFF(MINUTE, wo.accept_time, wo.arrive_time) AS accept_to_arrive_min,
    TIMESTAMPDIFF(MINUTE, wo.arrive_time, wo.repair_finish_time) AS repair_min,
    wo.work_order_status,
    wo.verify_result
FROM maintenance_work_order AS wo
JOIN (
    SELECT
        a.alarm_id,
        a.alarm_code,
        a.alarm_level,
        p.pile_id,
        s.name AS station_name
    FROM alarm AS a
    JOIN charging_pile AS p ON p.pile_id = a.pile_id
    JOIN station AS s ON s.station_id = p.station_id
) AS x ON x.alarm_id = wo.alarm_id
WHERE wo.dispatch_time >= CURRENT_TIMESTAMP - INTERVAL 90 DAY
ORDER BY wo.dispatch_time DESC, wo.work_order_id DESC;

-- C3A 设备异常遥测、活动告警与活动工单关联（直接连接）
SELECT
    p.pile_id,
    s.name AS station_name,
    COUNT(DISTINCT CASE WHEN t.quality_flag = 'ABNORMAL' THEN t.telemetry_id END)
        AS abnormal_samples_24h,
    COUNT(DISTINCT CASE WHEN a.alarm_status IN ('OPEN', 'ACKNOWLEDGED') THEN a.alarm_id END)
        AS active_alarms,
    COUNT(DISTINCT CASE
        WHEN wo.work_order_status NOT IN ('CLOSED', 'CANCELLED') THEN wo.work_order_id
    END) AS active_work_orders,
    MAX(t.module_temp) AS max_module_temp
FROM charging_pile AS p
JOIN station AS s ON s.station_id = p.station_id
LEFT JOIN device_telemetry_partitioned AS t
    ON t.pile_id = p.pile_id
   AND t.collect_time >= CURRENT_TIMESTAMP - INTERVAL 1 DAY
LEFT JOIN alarm AS a ON a.pile_id = p.pile_id
LEFT JOIN maintenance_work_order AS wo ON wo.alarm_id = a.alarm_id
GROUP BY p.pile_id, s.name
ORDER BY active_alarms DESC, abnormal_samples_24h DESC, p.pile_id;

-- C3B 设备异常遥测、活动告警与活动工单关联（先按设备预聚合）
WITH telemetry_24h AS (
    SELECT
        pile_id,
        COUNT(DISTINCT CASE WHEN quality_flag = 'ABNORMAL' THEN telemetry_id END)
            AS abnormal_samples,
        MAX(module_temp) AS max_module_temp
    FROM device_telemetry_partitioned
    WHERE collect_time >= CURRENT_TIMESTAMP - INTERVAL 1 DAY
    GROUP BY pile_id
),
alarm_stats AS (
    SELECT
        pile_id,
        COUNT(DISTINCT CASE WHEN alarm_status IN ('OPEN', 'ACKNOWLEDGED') THEN alarm_id END)
            AS active_alarms
    FROM alarm
    GROUP BY pile_id
),
work_order_stats AS (
    SELECT
        a.pile_id,
        COUNT(DISTINCT wo.work_order_id) AS active_work_orders
    FROM alarm AS a
    JOIN maintenance_work_order AS wo ON wo.alarm_id = a.alarm_id
    WHERE wo.work_order_status NOT IN ('CLOSED', 'CANCELLED')
    GROUP BY a.pile_id
)
SELECT
    p.pile_id,
    s.name AS station_name,
    COALESCE(t.abnormal_samples, 0) AS abnormal_samples_24h,
    COALESCE(a.active_alarms, 0) AS active_alarms,
    COALESCE(w.active_work_orders, 0) AS active_work_orders,
    t.max_module_temp
FROM charging_pile AS p
JOIN station AS s ON s.station_id = p.station_id
LEFT JOIN telemetry_24h AS t ON t.pile_id = p.pile_id
LEFT JOIN alarm_stats AS a ON a.pile_id = p.pile_id
LEFT JOIN work_order_stats AS w ON w.pile_id = p.pile_id
ORDER BY active_alarms DESC, abnormal_samples_24h DESC, p.pile_id;

-- C4A 活动维修工单未闭合备件与可用库存（多表直接连接）
SELECT
    wo.work_order_id,
    wo.work_order_no,
    a.alarm_code,
    s.name AS station_name,
    sp.part_code,
    sp.part_name,
    w.warehouse_name,
    wop.planned_qty,
    wop.issued_qty,
    wop.installed_qty,
    wop.returned_qty,
    wop.issued_qty - wop.installed_qty - wop.returned_qty AS unresolved_qty,
    i.quantity - i.locked_quantity AS available_qty
FROM work_order_part AS wop
JOIN maintenance_work_order AS wo ON wo.work_order_id = wop.work_order_id
JOIN alarm AS a ON a.alarm_id = wo.alarm_id
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
JOIN spare_part AS sp ON sp.spare_part_id = wop.spare_part_id
JOIN warehouse AS w ON w.warehouse_id = wop.warehouse_id
JOIN inventory AS i
    ON i.warehouse_id = wop.warehouse_id
   AND i.spare_part_id = wop.spare_part_id
WHERE wo.work_order_status NOT IN ('CLOSED', 'CANCELLED')
ORDER BY wo.dispatch_time, wo.work_order_id, sp.part_code, wop.warehouse_id;

-- C4B 活动维修工单未闭合备件与可用库存（复用对账视图）
SELECT
    r.work_order_id,
    r.work_order_no,
    r.alarm_code,
    s.name AS station_name,
    r.part_code,
    r.part_name,
    r.warehouse_name,
    r.planned_qty,
    r.issued_qty,
    r.installed_qty,
    r.returned_qty,
    r.unresolved_quantity AS unresolved_qty,
    i.quantity - i.locked_quantity AS available_qty
FROM v_c_work_order_part_reconciliation AS r
JOIN maintenance_work_order AS wo ON wo.work_order_id = r.work_order_id
JOIN charging_pile AS p ON p.pile_id = r.pile_id
JOIN station AS s ON s.station_id = p.station_id
JOIN inventory AS i
    ON i.warehouse_id = r.warehouse_id
   AND i.spare_part_id = r.spare_part_id
WHERE r.work_order_status NOT IN ('CLOSED', 'CANCELLED')
ORDER BY wo.dispatch_time, r.work_order_id, r.part_code, r.warehouse_id;

-- C5A 30 天库存流水审计与高等级告警消耗（直接连接）
SELECT
    w.warehouse_code,
    w.warehouse_name,
    sp.part_code,
    sp.part_name,
    i.quantity AS current_quantity,
    SUM(CASE WHEN it.transaction_type = 'RECEIPT' THEN it.quantity_change ELSE 0 END)
        AS received_30d,
    SUM(CASE WHEN it.transaction_type = 'ISSUE' THEN -it.quantity_change ELSE 0 END)
        AS issued_30d,
    SUM(CASE WHEN it.transaction_type = 'RETURN' THEN it.quantity_change ELSE 0 END)
        AS returned_30d,
    COUNT(DISTINCT wo.work_order_id) AS work_orders_using_part,
    SUM(CASE WHEN a.alarm_level IN ('HIGH', 'CRITICAL') THEN 1 ELSE 0 END)
        AS high_severity_movement_count
FROM inventory AS i
JOIN warehouse AS w ON w.warehouse_id = i.warehouse_id
JOIN spare_part AS sp ON sp.spare_part_id = i.spare_part_id
LEFT JOIN inventory_transaction AS it
    ON it.warehouse_id = i.warehouse_id
   AND it.spare_part_id = i.spare_part_id
   AND it.occurred_at >= CURRENT_TIMESTAMP - INTERVAL 30 DAY
LEFT JOIN maintenance_work_order AS wo ON wo.work_order_id = it.work_order_id
LEFT JOIN alarm AS a ON a.alarm_id = wo.alarm_id
GROUP BY
    w.warehouse_code, w.warehouse_name, sp.part_code, sp.part_name, i.quantity
ORDER BY issued_30d DESC, w.warehouse_code, sp.part_code;

-- C5B 30 天库存流水审计与高等级告警消耗（CTE 先汇总流水）
WITH movement AS (
    SELECT
        it.warehouse_id,
        it.spare_part_id,
        SUM(CASE WHEN it.transaction_type = 'RECEIPT' THEN it.quantity_change ELSE 0 END)
            AS received_30d,
        SUM(CASE WHEN it.transaction_type = 'ISSUE' THEN -it.quantity_change ELSE 0 END)
            AS issued_30d,
        SUM(CASE WHEN it.transaction_type = 'RETURN' THEN it.quantity_change ELSE 0 END)
            AS returned_30d,
        COUNT(DISTINCT wo.work_order_id) AS work_orders_using_part,
        SUM(CASE WHEN a.alarm_level IN ('HIGH', 'CRITICAL') THEN 1 ELSE 0 END)
            AS high_severity_movement_count
    FROM inventory_transaction AS it
    LEFT JOIN maintenance_work_order AS wo ON wo.work_order_id = it.work_order_id
    LEFT JOIN alarm AS a ON a.alarm_id = wo.alarm_id
    WHERE it.occurred_at >= CURRENT_TIMESTAMP - INTERVAL 30 DAY
    GROUP BY it.warehouse_id, it.spare_part_id
)
SELECT
    w.warehouse_code,
    w.warehouse_name,
    sp.part_code,
    sp.part_name,
    i.quantity AS current_quantity,
    COALESCE(m.received_30d, 0) AS received_30d,
    COALESCE(m.issued_30d, 0) AS issued_30d,
    COALESCE(m.returned_30d, 0) AS returned_30d,
    COALESCE(m.work_orders_using_part, 0) AS work_orders_using_part,
    COALESCE(m.high_severity_movement_count, 0) AS high_severity_movement_count
FROM inventory AS i
JOIN warehouse AS w ON w.warehouse_id = i.warehouse_id
JOIN spare_part AS sp ON sp.spare_part_id = i.spare_part_id
LEFT JOIN movement AS m
    ON m.warehouse_id = i.warehouse_id
   AND m.spare_part_id = i.spare_part_id
ORDER BY issued_30d DESC, w.warehouse_code, sp.part_code;

-- C6A 场站/告警等级/备件维修消耗（直接连接）
SELECT
    s.station_id,
    s.name AS station_name,
    a.alarm_level,
    sp.part_code,
    sp.part_name,
    SUM(wop.issued_qty) AS issued_quantity,
    SUM(wop.installed_qty) AS installed_quantity,
    SUM(wop.returned_qty) AS returned_quantity,
    SUM(wop.issued_qty - wop.installed_qty - wop.returned_qty) AS unresolved_quantity,
    COUNT(DISTINCT wo.work_order_id) AS work_order_count
FROM work_order_part AS wop
JOIN maintenance_work_order AS wo ON wo.work_order_id = wop.work_order_id
JOIN alarm AS a ON a.alarm_id = wo.alarm_id
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
JOIN spare_part AS sp ON sp.spare_part_id = wop.spare_part_id
GROUP BY s.station_id, s.name, a.alarm_level, sp.part_code, sp.part_name
ORDER BY issued_quantity DESC, s.station_id, sp.part_code, a.alarm_level;

-- C6B 场站/告警等级/备件维修消耗（先按工单和备件预聚合）
WITH part_by_work_order AS (
    SELECT
        work_order_id,
        spare_part_id,
        SUM(issued_qty) AS issued_quantity,
        SUM(installed_qty) AS installed_quantity,
        SUM(returned_qty) AS returned_quantity,
        SUM(issued_qty - installed_qty - returned_qty) AS unresolved_quantity
    FROM work_order_part
    GROUP BY work_order_id, spare_part_id
)
SELECT
    s.station_id,
    s.name AS station_name,
    a.alarm_level,
    sp.part_code,
    sp.part_name,
    SUM(pwo.issued_quantity) AS issued_quantity,
    SUM(pwo.installed_quantity) AS installed_quantity,
    SUM(pwo.returned_quantity) AS returned_quantity,
    SUM(pwo.unresolved_quantity) AS unresolved_quantity,
    COUNT(DISTINCT wo.work_order_id) AS work_order_count
FROM part_by_work_order AS pwo
JOIN maintenance_work_order AS wo ON wo.work_order_id = pwo.work_order_id
JOIN alarm AS a ON a.alarm_id = wo.alarm_id
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
JOIN spare_part AS sp ON sp.spare_part_id = pwo.spare_part_id
GROUP BY s.station_id, s.name, a.alarm_level, sp.part_code, sp.part_name
ORDER BY issued_quantity DESC, s.station_id, sp.part_code, a.alarm_level;

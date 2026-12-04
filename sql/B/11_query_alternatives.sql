-- B① F1-F3、B② T1-T3；每项A/B等价实现。参数仅用于演示，可按验收区间修改。

USE charging_platform;

SET @b_start='2026-11-01', @b_end='2026-12-01', @b_cutoff='2030-01-01';

-- QUERY F1A 指定截止日前的质保设备

SELECT p.pile_id,p.station_id,s.name AS station_name,p.serial_no,p.warranty_until
FROM charging_pile p JOIN station s ON s.station_id=p.station_id
WHERE p.warranty_until<=@b_cutoff ORDER BY p.pile_id;

-- QUERY F1B 指定截止日前的质保设备

SELECT p.pile_id,p.station_id,(SELECT s.name FROM station s WHERE s.station_id=p.station_id) AS station_name,p.serial_no,p.warranty_until
FROM charging_pile p WHERE p.warranty_until<=@b_cutoff AND EXISTS(SELECT 1 FROM station s WHERE s.station_id=p.station_id)
ORDER BY p.pile_id;

-- QUERY F2A 场站设施数量

SELECT s.station_id,COUNT(DISTINCT p.pile_id) AS pile_count,COUNT(g.gun_id) AS gun_count
FROM station s LEFT JOIN charging_pile p ON p.station_id=s.station_id LEFT JOIN charging_gun g ON g.pile_id=p.pile_id
GROUP BY s.station_id ORDER BY s.station_id;

-- QUERY F2B 场站设施数量

SELECT s.station_id,(SELECT COUNT(*) FROM charging_pile p WHERE p.station_id=s.station_id) AS pile_count,
(SELECT COUNT(*) FROM charging_gun g JOIN charging_pile p ON p.pile_id=g.pile_id WHERE p.station_id=s.station_id) AS gun_count
FROM station s ORDER BY s.station_id;

-- QUERY F3A 设施状态变更历史
SELECT l.log_id,COALESCE(p.station_id,g.station_id) AS station_id,l.pile_id,l.gun_id,l.old_status,l.new_status,l.changed_at
FROM equipment_status_log l LEFT JOIN charging_pile p ON p.pile_id=l.pile_id LEFT JOIN charging_gun g ON g.gun_id=l.gun_id
ORDER BY l.log_id;

-- QUERY F3B 设施状态变更历史
SELECT l.log_id,p.station_id,l.pile_id,l.gun_id,l.old_status,l.new_status,l.changed_at
FROM equipment_status_log l JOIN charging_pile p ON p.pile_id=l.pile_id WHERE l.gun_id IS NULL
UNION ALL
SELECT l.log_id,g.station_id,l.pile_id,l.gun_id,l.old_status,l.new_status,l.changed_at
FROM equipment_status_log l JOIN charging_gun g ON g.gun_id=l.gun_id WHERE l.pile_id IS NULL
ORDER BY log_id;

-- QUERY T1A 场站峰平谷电量与费用快照

SELECT g.station_id,b.label,COUNT(DISTINCT o.order_id) AS order_count,SUM(f.kwh) AS kwh,SUM(f.energy_amount) AS energy_amount,SUM(f.service_amount) AS service_amount
FROM charging_order o JOIN charging_gun g ON g.gun_id=o.gun_id JOIN order_fee_detail f ON f.order_id=o.order_id JOIN tariff_band b ON b.band_id=f.band_id
WHERE o.state='BILLED' AND o.starts_at>=@b_start AND o.starts_at<@b_end
GROUP BY g.station_id,b.label ORDER BY g.station_id,b.label;

-- QUERY T1B 场站峰平谷电量与费用快照

WITH per_order AS (SELECT o.order_id,g.station_id,b.label,SUM(f.kwh) AS kwh,SUM(f.energy_amount) AS energy_amount,SUM(f.service_amount) AS service_amount
FROM charging_order o JOIN charging_gun g ON g.gun_id=o.gun_id JOIN order_fee_detail f ON f.order_id=o.order_id JOIN tariff_band b ON b.band_id=f.band_id
WHERE o.state='BILLED' AND o.starts_at>=@b_start AND o.starts_at<@b_end GROUP BY o.order_id,g.station_id,b.label)
SELECT station_id,label,COUNT(*) AS order_count,SUM(kwh) AS kwh,SUM(energy_amount) AS energy_amount,SUM(service_amount) AS service_amount
FROM per_order GROUP BY station_id,label ORDER BY station_id,label;

-- QUERY T2A 订单支付退款净额，避免多流水连接放大

SELECT order_id,payable,paid,refunded,net_received FROM v_b_order_funds
WHERE state='BILLED' AND starts_at>=@b_start AND starts_at<@b_end ORDER BY order_id;

-- QUERY T2B 订单支付退款净额，避免多流水连接放大

WITH paid AS (SELECT order_id,SUM(amount) AS paid FROM payment_record WHERE status='SUCCESS' GROUP BY order_id),
refunded AS (SELECT p.order_id,SUM(r.amount) AS refunded FROM payment_record p JOIN refund_record r ON r.payment_id=p.payment_id GROUP BY p.order_id)
SELECT o.order_id,o.gross_amount-o.discount_amount AS payable,COALESCE(p.paid,0) AS paid,COALESCE(r.refunded,0) AS refunded,COALESCE(p.paid,0)-COALESCE(r.refunded,0) AS net_received
FROM charging_order o LEFT JOIN paid p ON p.order_id=o.order_id LEFT JOIN refunded r ON r.order_id=o.order_id
WHERE o.state='BILLED' AND o.starts_at>=@b_start AND o.starts_at<@b_end ORDER BY o.order_id;

-- QUERY T3A 订单最后可信读数，包含无读数订单

SELECT o.order_id,m.read_at,m.cumulative_kwh FROM charging_order o LEFT JOIN meter_reading m
ON m.order_id=o.order_id AND m.read_at=(SELECT MAX(x.read_at) FROM meter_reading x WHERE x.order_id=o.order_id AND x.read_at<=COALESCE(o.ends_at,CURRENT_TIMESTAMP)) ORDER BY o.order_id;

-- QUERY T3B 订单最后可信读数，包含无读数订单

WITH ranked AS (SELECT m.order_id,m.read_at,m.cumulative_kwh,ROW_NUMBER() OVER(PARTITION BY m.order_id ORDER BY m.read_at DESC) AS n
FROM meter_reading m JOIN charging_order o ON o.order_id=m.order_id WHERE m.read_at<=COALESCE(o.ends_at,CURRENT_TIMESTAMP))
SELECT o.order_id,m.read_at,m.cumulative_kwh FROM charging_order o LEFT JOIN ranked m ON m.order_id=o.order_id AND m.n=1 ORDER BY o.order_id;

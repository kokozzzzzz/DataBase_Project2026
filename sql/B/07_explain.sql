-- B 设施与交易代表查询；只读，北京时间，金额保留 DECIMAL。
-- Q01/Q02 按订单开始时间归属月份；历史费用使用快照，不按当前费率重算。
USE charging_platform;
SET SESSION time_zone = '+08:00';
SET @period_start = '2026-11-01 00:00:00';
SET @period_end = '2026-12-01 00:00:00';

SELECT 'Q01 场站分时电量与费用快照' AS query_name;
EXPLAIN ANALYZE
SELECT s.station_id,s.name,b.label,COUNT(DISTINCT o.order_id) AS order_count,
 SUM(f.kwh) AS kwh,SUM(f.energy_amount) AS energy_amount,SUM(f.service_amount) AS service_amount
FROM station s JOIN charging_gun g ON g.station_id=s.station_id
JOIN charging_order o ON o.gun_id=g.gun_id JOIN order_fee_detail f ON f.order_id=o.order_id
JOIN tariff_band b ON b.band_id=f.band_id
WHERE o.starts_at>=@period_start AND o.starts_at<@period_end AND o.state='BILLED'
GROUP BY s.station_id,s.name,b.label ORDER BY s.station_id,b.label;


SELECT 'Q02 运营商与场站订单资金汇总' AS query_name;
EXPLAIN ANALYZE
SELECT op.operator_id,op.name AS operator_name,s.station_id,s.name AS station_name,
 COUNT(*) AS order_count,SUM(f.gross_amount) AS gross_amount,SUM(f.discount_amount) AS discount_amount,
 SUM(f.payable) AS payable,SUM(f.paid) AS paid,SUM(f.refunded) AS refunded,SUM(f.net_received) AS net_received
FROM v_b_order_funds f JOIN station s ON s.station_id=f.station_id
JOIN `operator` op ON op.operator_id=s.operator_id
WHERE f.starts_at>=@period_start AND f.starts_at<@period_end AND f.state='BILLED'
GROUP BY op.operator_id,op.name,s.station_id,s.name ORDER BY op.operator_id,s.station_id;


SELECT 'Q03 当前停运计划覆盖设备' AS query_name;
EXPLAIN ANALYZE
SELECT x.outage_plan_id,s.station_id,s.name AS station_name,p.pile_id,g.gun_id,x.starts_at,x.ends_at
FROM equipment_outage_plan x JOIN station s ON s.station_id=x.station_id
JOIN charging_gun g ON g.station_id=x.station_id AND (x.gun_id IS NULL OR x.gun_id=g.gun_id)
JOIN charging_pile p ON p.pile_id=g.pile_id
WHERE x.status='SCHEDULED' AND x.starts_at<=CURRENT_TIMESTAMP AND x.ends_at>CURRENT_TIMESTAMP
ORDER BY s.station_id,x.outage_plan_id,g.gun_id;


SELECT 'Q04 场站费率版本与日内时段' AS query_name;
EXPLAIN ANALYZE
SELECT s.station_id,s.name,r.rule_id,r.valid_from,r.valid_until,r.free_minutes,r.minimum_fee,
 b.band_id,b.starts_minute,b.ends_minute,b.label,b.energy_price,b.service_price,b.service_basis
FROM station s JOIN tariff_rule r ON r.station_id=s.station_id
JOIN tariff_band b ON b.rule_id=r.rule_id
WHERE r.valid_from<DATE(@period_end) AND r.valid_until>DATE(@period_start)
ORDER BY s.station_id,r.valid_from,b.starts_minute;


SELECT 'Q05 异常复核订单与最后可信读数' AS query_name;
EXPLAIN ANALYZE
SELECT o.order_id,s.station_id,s.name AS station_name,g.gun_id,o.starts_at,o.ends_at,o.review_reason,
 m.read_at AS last_read_at,m.cumulative_kwh AS last_cumulative_kwh
FROM charging_order o JOIN charging_gun g ON g.gun_id=o.gun_id
JOIN station s ON s.station_id=g.station_id
LEFT JOIN meter_reading m ON m.order_id=o.order_id AND m.read_at=(
 SELECT MAX(m2.read_at) FROM meter_reading m2 WHERE m2.order_id=o.order_id AND m2.read_at<=o.ends_at)
WHERE o.state='REVIEW' ORDER BY s.station_id,o.order_id;

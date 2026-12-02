-- A ⑥⑧ 查询执行计划（只读）
-- 目标环境：MySQL 8.0.46 / 8.4.13，已安装 A 结构/种子。
-- 用途：验证 Q01/Q02/Q04/Q05/Q07 的索引路径，识别相关子查询和聚合的代价。
-- 运行：SOURCE sql/A/10_explain.sql; 或
--   mysql ... charging_platform < sql/A/10_explain.sql

USE charging_platform;
SET NAMES utf8mb4;
SET SESSION time_zone = '+08:00';

-- E01 场站预约压力与履约率（Q01）
EXPLAIN ANALYZE
SELECT
    s.station_id,
    s.name AS station_name,
    DATE(r.starts_at) AS reservation_date,
    COUNT(*) AS total_reservations,
    SUM(r.status IN ('BOOKED', 'CHECKED_IN')) AS active_reservations,
    SUM(r.status = 'CONSUMED') AS consumed_reservations,
    SUM(r.status = 'CANCELLED') AS cancelled_reservations,
    SUM(r.status = 'EXPIRED') AS expired_reservations,
    SUM(r.status = 'NO_SHOW') AS no_show_reservations,
    ROUND(SUM(r.status = 'CONSUMED') / NULLIF(COUNT(*), 0) * 100, 2)
        AS fulfillment_rate_pct,
    COUNT(DISTINCT r.user_id) AS unique_users,
    COUNT(DISTINCT r.vehicle_id) AS unique_vehicles
FROM charging_reservation AS r
JOIN station AS s ON s.station_id = r.station_id
JOIN charging_gun AS g
  ON g.gun_id = r.gun_id AND g.station_id = r.station_id
JOIN `user` AS u ON u.user_id = r.user_id
JOIN vehicle AS v ON v.vehicle_id = r.vehicle_id
WHERE r.starts_at >= '2026-11-18 00:00:00'
  AND r.starts_at < '2026-11-27 00:00:00'
GROUP BY s.station_id, s.name, DATE(r.starts_at)
ORDER BY reservation_date, s.station_id;

-- E02 预约→到站→占位→开单转化漏斗（Q02）
EXPLAIN ANALYZE
SELECT
    s.station_id,
    s.name AS station_name,
    COUNT(*) AS reservations,
    SUM(ac.checkin_id IS NOT NULL) AS arrived_checkins,
    SUM(po.occupancy_id IS NOT NULL) AS parking_occupancies,
    SUM(o.order_id IS NOT NULL) AS created_orders
FROM charging_reservation AS r
JOIN station AS s ON s.station_id = r.station_id
JOIN charging_gun AS g
  ON g.gun_id = r.gun_id AND g.station_id = r.station_id
LEFT JOIN arrival_checkin AS ac ON ac.reservation_id = r.reservation_id
LEFT JOIN parking_occupancy AS po ON po.checkin_id = ac.checkin_id
LEFT JOIN charging_order AS o ON o.order_id = r.consumed_order_id
WHERE r.starts_at >= '2026-11-18 00:00:00'
  AND r.starts_at < '2026-11-27 00:00:00'
GROUP BY s.station_id, s.name
ORDER BY s.station_id;

-- E03 当前占用车位“充电结束但车辆未驶离”（Q04）
-- 关注 charging_order 的相关子查询；数据量增大后可与 B 协商
-- (gun_id,user_id,vehicle_id,starts_at) 复合索引或改写为窗口函数。
EXPLAIN ANALYZE
SELECT
    po.occupancy_id,
    po.station_id,
    ps.code AS space_code,
    po.gun_id,
    po.vehicle_id,
    po.occupied_at,
    o.order_id,
    o.state,
    o.ends_at
FROM parking_occupancy AS po
JOIN parking_space AS ps
  ON ps.parking_space_id = po.parking_space_id
 AND ps.station_id = po.station_id
JOIN charging_gun AS g
  ON g.gun_id = po.gun_id AND g.station_id = po.station_id
JOIN station AS s ON s.station_id = po.station_id
JOIN `user` AS u ON u.user_id = po.user_id
JOIN vehicle AS v ON v.vehicle_id = po.vehicle_id
LEFT JOIN charging_order AS o
  ON o.order_id = (
      SELECT o2.order_id
        FROM charging_order AS o2
       WHERE o2.gun_id = po.gun_id
         AND o2.user_id = po.user_id
         AND o2.vehicle_id = po.vehicle_id
         AND o2.starts_at >= po.occupied_at
       ORDER BY o2.starts_at DESC, o2.order_id DESC
       LIMIT 1
  )
WHERE po.released_at IS NULL
  AND o.state = 'BILLED'
ORDER BY o.ends_at ASC;

-- E04 停运公告触达与受影响预约处理结果（Q05）
EXPLAIN ANALYZE
SELECT
    n.notice_id,
    n.title,
    s.station_id,
    COUNT(DISTINCT nr.recipient_id) AS recipient_count,
    SUM(nf.status IN ('SENT', 'READ')) AS delivered_count,
    SUM(nf.status = 'READ') AS read_count,
    SUM(nf.status = 'FAILED'
        AND nf.failure_reason NOT IN ('NOTICE_WITHDRAWN', 'NOTICE_EXPIRED'))
        AS failed_count,
    SUM(nf.status = 'FAILED'
        AND nf.failure_reason IN ('NOTICE_WITHDRAWN', 'NOTICE_EXPIRED'))
        AS cancelled_count,
    COUNT(DISTINCT r.reservation_id) AS affected_reservations
FROM station_notice AS n
JOIN station AS s ON s.station_id = n.station_id
JOIN equipment_outage_plan AS op ON op.outage_plan_id = n.related_outage_plan_id
LEFT JOIN notice_recipient AS nr ON nr.notice_id = n.notice_id
LEFT JOIN notification_record AS nf ON nf.recipient_id = nr.recipient_id
LEFT JOIN charging_reservation AS r ON r.reservation_id = nr.reservation_id
WHERE n.notice_type = 'OUTAGE_TARGETED'
GROUP BY n.notice_id, n.title, s.station_id
ORDER BY n.notice_id;

-- E05 同枪有效预约冲突扫描（Q07，预期 0 行）
EXPLAIN ANALYZE
SELECT
    a.reservation_id AS first_reservation_id,
    b.reservation_id AS second_reservation_id,
    a.gun_id,
    g.gun_no,
    s.name AS station_name
FROM charging_reservation AS a
JOIN charging_reservation AS b
  ON b.gun_id = a.gun_id
 AND b.reservation_id > a.reservation_id
 AND a.status IN ('BOOKED', 'CHECKED_IN')
 AND b.status IN ('BOOKED', 'CHECKED_IN')
 AND a.starts_at < b.ends_at
 AND b.starts_at < a.ends_at
JOIN charging_gun AS g ON g.gun_id = a.gun_id
JOIN station AS s ON s.station_id = a.station_id
ORDER BY a.gun_id, a.starts_at;

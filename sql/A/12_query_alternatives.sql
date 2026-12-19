-- A ⑥⑧ 关键 SQL 双实现（只读）：每组 A/B 两种写法语义等价，结果必须一致。
-- 由 scripts/verify_a_queries.py 在只读一致性快照下执行并保存 EXPLAIN ANALYZE。
-- 时间过滤固定为字面量，避免两次执行之间 CURRENT_TIMESTAMP 造成结果漂移。

-- A1A 预约压力与履约率：多表内连接 + 条件聚合
SELECT
    s.station_id,
    s.name AS station_name,
    DATE(r.starts_at) AS reservation_date,
    COUNT(*) AS total_reservations,
    SUM(r.status = 'CONSUMED') AS consumed_reservations,
    SUM(r.status IN ('BOOKED', 'CHECKED_IN')) AS active_reservations,
    ROUND(SUM(r.status = 'CONSUMED') / NULLIF(COUNT(*), 0) * 100, 2) AS fulfillment_rate_pct
FROM charging_reservation AS r
JOIN station AS s
    ON s.station_id = r.station_id
JOIN charging_gun AS g
    ON g.gun_id = r.gun_id
   AND g.station_id = r.station_id
JOIN `user` AS u
    ON u.user_id = r.user_id
JOIN vehicle AS v
    ON v.vehicle_id = r.vehicle_id
WHERE r.starts_at >= '2026-11-18 00:00:00'
  AND r.starts_at < '2026-11-27 00:00:00'
GROUP BY s.station_id, s.name, DATE(r.starts_at)
ORDER BY reservation_date, s.station_id;

-- A1B 预约压力与履约率：先按单表聚合，再回连场站，存在性用 EXISTS 校验
WITH daily AS (
    SELECT
        r.station_id,
        DATE(r.starts_at) AS reservation_date,
        COUNT(*) AS total_reservations,
        SUM(CASE WHEN r.status = 'CONSUMED' THEN 1 ELSE 0 END) AS consumed_reservations,
        SUM(CASE WHEN r.status IN ('BOOKED', 'CHECKED_IN') THEN 1 ELSE 0 END) AS active_reservations
    FROM charging_reservation AS r
    WHERE r.starts_at >= '2026-11-18 00:00:00'
      AND r.starts_at < '2026-11-27 00:00:00'
      AND EXISTS (
          SELECT 1 FROM charging_gun AS g
           WHERE g.gun_id = r.gun_id AND g.station_id = r.station_id
      )
      AND EXISTS (SELECT 1 FROM `user` AS u WHERE u.user_id = r.user_id)
      AND EXISTS (SELECT 1 FROM vehicle AS v WHERE v.vehicle_id = r.vehicle_id)
    GROUP BY r.station_id, DATE(r.starts_at)
)
SELECT
    d.station_id,
    s.name AS station_name,
    d.reservation_date,
    d.total_reservations,
    d.consumed_reservations,
    d.active_reservations,
    ROUND(d.consumed_reservations / NULLIF(d.total_reservations, 0) * 100, 2) AS fulfillment_rate_pct
FROM daily AS d
JOIN station AS s
    ON s.station_id = d.station_id
ORDER BY d.reservation_date, d.station_id;

-- A2A 停运公告送达与阅读：多表左连接 + 分组聚合
SELECT
    n.notice_id,
    n.title,
    s.name AS station_name,
    n.notice_type,
    COUNT(DISTINCT nr.recipient_id) AS recipient_count,
    COUNT(nf.notification_id) AS notification_count,
    COALESCE(SUM(nf.status IN ('SENT', 'READ')), 0) AS delivered_count,
    COALESCE(SUM(nf.status = 'READ'), 0) AS read_count
FROM station_notice AS n
JOIN station AS s
    ON s.station_id = n.station_id
LEFT JOIN notice_recipient AS nr
    ON nr.notice_id = n.notice_id
LEFT JOIN notification_record AS nf
    ON nf.recipient_id = nr.recipient_id
WHERE n.notice_type = 'OUTAGE_TARGETED'
GROUP BY n.notice_id, n.title, s.name, n.notice_type
ORDER BY n.notice_id;

-- A2B 停运公告送达与阅读：按公告逐条相关子查询计数
SELECT
    n.notice_id,
    n.title,
    s.name AS station_name,
    n.notice_type,
    (SELECT COUNT(*) FROM notice_recipient AS nr WHERE nr.notice_id = n.notice_id) AS recipient_count,
    (SELECT COUNT(*)
       FROM notification_record AS nf
       JOIN notice_recipient AS nr ON nr.recipient_id = nf.recipient_id
      WHERE nr.notice_id = n.notice_id) AS notification_count,
    (SELECT COUNT(*)
       FROM notification_record AS nf
       JOIN notice_recipient AS nr ON nr.recipient_id = nf.recipient_id
      WHERE nr.notice_id = n.notice_id
        AND nf.status IN ('SENT', 'READ')) AS delivered_count,
    (SELECT COUNT(*)
       FROM notification_record AS nf
       JOIN notice_recipient AS nr ON nr.recipient_id = nf.recipient_id
      WHERE nr.notice_id = n.notice_id
        AND nf.status = 'READ') AS read_count
FROM station_notice AS n
JOIN station AS s
    ON s.station_id = n.station_id
WHERE n.notice_type = 'OUTAGE_TARGETED'
ORDER BY n.notice_id;

-- A3A 现场排队等待与到站、开单转化：左连接 + 分组聚合
SELECT
    s.station_id,
    s.name AS station_name,
    q.status,
    COUNT(*) AS ticket_count,
    ROUND(AVG(TIMESTAMPDIFF(MINUTE, q.joined_at, q.called_at)), 2) AS avg_wait_minutes,
    COALESCE(SUM(ac.checkin_id IS NOT NULL), 0) AS arrived_count,
    COALESCE(SUM(o.order_id IS NOT NULL), 0) AS ordered_count
FROM queue_record AS q
JOIN station AS s
    ON s.station_id = q.station_id
JOIN charging_gun AS g
    ON g.gun_id = q.gun_id
   AND g.station_id = q.station_id
LEFT JOIN arrival_checkin AS ac
    ON ac.queue_id = q.queue_id
LEFT JOIN charging_order AS o
    ON o.order_id = q.consumed_order_id
WHERE q.joined_at >= '2026-11-20 00:00:00'
  AND q.joined_at < '2026-11-21 00:00:00'
GROUP BY s.station_id, s.name, q.status
ORDER BY s.station_id, q.status;

-- A3B 现场排队等待与到站、开单转化：分组内 EXISTS 计数
SELECT
    s.station_id,
    s.name AS station_name,
    q.status,
    COUNT(*) AS ticket_count,
    ROUND(AVG(TIMESTAMPDIFF(MINUTE, q.joined_at, q.called_at)), 2) AS avg_wait_minutes,
    SUM(CASE WHEN EXISTS (
        SELECT 1 FROM arrival_checkin AS ac WHERE ac.queue_id = q.queue_id
    ) THEN 1 ELSE 0 END) AS arrived_count,
    SUM(CASE WHEN EXISTS (
        SELECT 1 FROM charging_order AS o WHERE o.order_id = q.consumed_order_id
    ) THEN 1 ELSE 0 END) AS ordered_count
FROM queue_record AS q
JOIN station AS s
    ON s.station_id = q.station_id
JOIN charging_gun AS g
    ON g.gun_id = q.gun_id
   AND g.station_id = q.station_id
WHERE q.joined_at >= '2026-11-20 00:00:00'
  AND q.joined_at < '2026-11-21 00:00:00'
GROUP BY s.station_id, s.name, q.status
ORDER BY s.station_id, q.status;

-- A4A 预约→到站→占位→开单转化漏斗：多表左连接 + 条件聚合
SELECT
    s.station_id,
    s.name AS station_name,
    COUNT(*) AS reservations,
    SUM(ac.checkin_id IS NOT NULL) AS arrived_checkins,
    SUM(po.occupancy_id IS NOT NULL) AS parking_occupancies,
    SUM(o.order_id IS NOT NULL) AS created_orders
FROM charging_reservation AS r
JOIN station AS s
    ON s.station_id = r.station_id
JOIN charging_gun AS g
    ON g.gun_id = r.gun_id
   AND g.station_id = r.station_id
LEFT JOIN arrival_checkin AS ac
    ON ac.reservation_id = r.reservation_id
LEFT JOIN parking_occupancy AS po
    ON po.checkin_id = ac.checkin_id
LEFT JOIN charging_order AS o
    ON o.order_id = r.consumed_order_id
WHERE r.starts_at >= '2026-11-18 00:00:00'
  AND r.starts_at < '2026-11-27 00:00:00'
GROUP BY s.station_id, s.name
ORDER BY s.station_id;

-- A4B 预约→到站→占位→开单转化漏斗：分组内 EXISTS 计数（不连接明细行）
SELECT
    s.station_id,
    s.name AS station_name,
    COUNT(*) AS reservations,
    SUM(CASE WHEN EXISTS (
        SELECT 1 FROM arrival_checkin AS ac WHERE ac.reservation_id = r.reservation_id
    ) THEN 1 ELSE 0 END) AS arrived_checkins,
    SUM(CASE WHEN EXISTS (
        SELECT 1
          FROM arrival_checkin AS ac
          JOIN parking_occupancy AS po ON po.checkin_id = ac.checkin_id
         WHERE ac.reservation_id = r.reservation_id
    ) THEN 1 ELSE 0 END) AS parking_occupancies,
    SUM(CASE WHEN EXISTS (
        SELECT 1 FROM charging_order AS o WHERE o.order_id = r.consumed_order_id
    ) THEN 1 ELSE 0 END) AS created_orders
FROM charging_reservation AS r
JOIN station AS s
    ON s.station_id = r.station_id
JOIN charging_gun AS g
    ON g.gun_id = r.gun_id
   AND g.station_id = r.station_id
WHERE r.starts_at >= '2026-11-18 00:00:00'
  AND r.starts_at < '2026-11-27 00:00:00'
GROUP BY s.station_id, s.name
ORDER BY s.station_id;

-- A5A 停运公告受影响预约处理结果：多表左连接 + 分组聚合
SELECT
    n.notice_id,
    n.title,
    s.name AS station_name,
    COUNT(DISTINCT nr.recipient_id) AS recipient_count,
    COUNT(DISTINCT r.reservation_id) AS affected_reservations,
    COUNT(DISTINCT CASE WHEN r.status = 'CANCELLED' THEN r.reservation_id END) AS affected_cancelled,
    COUNT(DISTINCT CASE WHEN nf.status = 'READ' THEN nf.notification_id END) AS read_count
FROM station_notice AS n
JOIN station AS s
    ON s.station_id = n.station_id
LEFT JOIN notice_recipient AS nr
    ON nr.notice_id = n.notice_id
LEFT JOIN notification_record AS nf
    ON nf.recipient_id = nr.recipient_id
LEFT JOIN charging_reservation AS r
    ON r.reservation_id = nr.reservation_id
WHERE n.notice_type = 'OUTAGE_TARGETED'
GROUP BY n.notice_id, n.title, s.name
ORDER BY n.notice_id;

-- A5B 停运公告受影响预约处理结果：按公告逐项相关子查询计数
SELECT
    n.notice_id,
    n.title,
    s.name AS station_name,
    (SELECT COUNT(*) FROM notice_recipient AS nr WHERE nr.notice_id = n.notice_id) AS recipient_count,
    (SELECT COUNT(*)
       FROM notice_recipient AS nr
      WHERE nr.notice_id = n.notice_id
        AND nr.reservation_id IS NOT NULL) AS affected_reservations,
    (SELECT COUNT(*)
       FROM notice_recipient AS nr
       JOIN charging_reservation AS r ON r.reservation_id = nr.reservation_id
      WHERE nr.notice_id = n.notice_id
        AND r.status = 'CANCELLED') AS affected_cancelled,
    (SELECT COUNT(*)
       FROM notice_recipient AS nr
       JOIN notification_record AS nf ON nf.recipient_id = nr.recipient_id
      WHERE nr.notice_id = n.notice_id
        AND nf.status = 'READ') AS read_count
FROM station_notice AS n
JOIN station AS s
    ON s.station_id = n.station_id
WHERE n.notice_type = 'OUTAGE_TARGETED'
ORDER BY n.notice_id;

-- A6A 公告版本次数与最新版本：窗口函数分组取最新
WITH rev AS (
    SELECT
        notice_id,
        revision_no,
        action,
        changed_at,
        ROW_NUMBER() OVER (PARTITION BY notice_id ORDER BY revision_no DESC) AS rn,
        COUNT(*) OVER (PARTITION BY notice_id) AS revision_count
    FROM notice_revision
)
SELECT
    notice_id,
    revision_no AS latest_revision_no,
    action AS latest_action,
    changed_at AS latest_changed_at,
    revision_count
FROM rev
WHERE rn = 1
ORDER BY notice_id;

-- A6B 公告版本次数与最新版本：分组聚合 + 子查询回连最新一条
SELECT
    x.notice_id,
    x.max_no AS latest_revision_no,
    r.action AS latest_action,
    r.changed_at AS latest_changed_at,
    x.revision_count
FROM (
    SELECT notice_id, MAX(revision_no) AS max_no, COUNT(*) AS revision_count
    FROM notice_revision
    GROUP BY notice_id
) AS x
JOIN notice_revision AS r
  ON r.notice_id = x.notice_id
 AND r.revision_no = x.max_no
ORDER BY x.notice_id;

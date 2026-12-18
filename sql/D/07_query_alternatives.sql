-- ④⑤ 关键 SQL 双实现。等价比较与实际计划由 scripts/verify_d_queries.py 执行。
-- Q1A
SELECT u.user_id, COUNT(v.vehicle_id) AS active_vehicle_count
FROM `user` u LEFT JOIN vehicle v ON v.user_id=u.user_id AND v.vehicle_status='ACTIVE'
GROUP BY u.user_id ORDER BY u.user_id;
-- Q1B
SELECT u.user_id, (SELECT COUNT(*) FROM vehicle v WHERE v.user_id=u.user_id AND v.vehicle_status='ACTIVE') AS active_vehicle_count
FROM `user` u ORDER BY u.user_id;
-- Q2A
SELECT f.fleet_id, COUNT(fv.fleet_vehicle_id) AS active_vehicle_count
FROM fleet f LEFT JOIN fleet_vehicle fv ON fv.fleet_id=f.fleet_id AND fv.status='ACTIVE'
GROUP BY f.fleet_id ORDER BY f.fleet_id;
-- Q2B
WITH active_relations AS (
  SELECT fleet_id, COUNT(*) AS active_vehicle_count FROM fleet_vehicle WHERE status='ACTIVE' GROUP BY fleet_id
)
SELECT f.fleet_id, COALESCE(r.active_vehicle_count,0) AS active_vehicle_count
FROM fleet f LEFT JOIN active_relations r ON r.fleet_id=f.fleet_id ORDER BY f.fleet_id;
-- Q3A
SELECT p.promotion_id, COUNT(c.coupon_id) AS issued_count, COUNT(r.redemption_id) AS redeemed_count
FROM promotion p LEFT JOIN coupon c ON c.promotion_id=p.promotion_id
LEFT JOIN coupon_redemption r ON r.coupon_id=c.coupon_id
GROUP BY p.promotion_id ORDER BY p.promotion_id;
-- Q3B
SELECT p.promotion_id,
  (SELECT COUNT(*) FROM coupon c WHERE c.promotion_id=p.promotion_id) AS issued_count,
  (SELECT COUNT(*) FROM coupon c WHERE c.promotion_id=p.promotion_id AND EXISTS (
    SELECT 1 FROM coupon_redemption r WHERE r.coupon_id=c.coupon_id
  )) AS redeemed_count
FROM promotion p ORDER BY p.promotion_id;
-- Q4A
SELECT s.settlement_id, COUNT(d.settlement_detail_id) AS detail_count,
       COALESCE(SUM(d.payable_amount),0.00) AS payable_from_details
FROM settlement_statement s LEFT JOIN settlement_detail d ON d.settlement_id=s.settlement_id
GROUP BY s.settlement_id ORDER BY s.settlement_id;
-- Q4B
WITH details AS (
  SELECT settlement_id, COUNT(*) AS detail_count, SUM(payable_amount) AS payable_from_details
  FROM settlement_detail GROUP BY settlement_id
)
SELECT s.settlement_id, COALESCE(d.detail_count,0) AS detail_count,
       COALESCE(d.payable_from_details,0.00) AS payable_from_details
FROM settlement_statement s LEFT JOIN details d ON d.settlement_id=s.settlement_id ORDER BY s.settlement_id;
-- Q5A
SELECT settlement_id, unresolved_difference_count
FROM v_settlement_statement_summary ORDER BY settlement_id;
-- Q5B
SELECT s.settlement_id,
       (SELECT COUNT(*) FROM reconciliation_difference d WHERE d.settlement_id=s.settlement_id AND d.status<>'RESOLVED')
       AS unresolved_difference_count
FROM settlement_statement s ORDER BY s.settlement_id;
-- Q6A
SELECT settlement_id, net_invoice_amount FROM v_settlement_statement_summary ORDER BY settlement_id;
-- Q6B
SELECT s.settlement_id,
       COALESCE((SELECT SUM(i.invoice_amount) FROM invoice_record i WHERE i.settlement_id=s.settlement_id
                 AND i.invoice_type='NORMAL' AND i.status IN ('ISSUED','RED_FLUSHED')),0.00)
       - COALESCE((SELECT SUM(i.invoice_amount) FROM invoice_record i WHERE i.settlement_id=s.settlement_id
                  AND i.invoice_type='RED_LETTER' AND i.status='ISSUED'),0.00) AS net_invoice_amount
FROM settlement_statement s ORDER BY s.settlement_id;

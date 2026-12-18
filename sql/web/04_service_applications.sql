-- 在已安装 web/03 和各业务表的目标库执行一次。审批记录保留原始申请。
CREATE TABLE service_application (
    application_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    kind ENUM('TARIFF','RETROFIT','MOVE','RETIRE','REFUND','INVOICE_APPEAL','CHARGE','CORPORATE') NOT NULL,
    applicant_id BIGINT UNSIGNED NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    station_id BIGINT UNSIGNED NULL,
    pile_id BIGINT UNSIGNED NULL,
    order_id BIGINT UNSIGNED NULL,
    reconciliation_id BIGINT UNSIGNED NULL,
    tariff_snapshot JSON NULL,
    reason VARCHAR(500) NOT NULL,
    status ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
    reviewer_id BIGINT UNSIGNED NULL,
    reviewed_at DATETIME NULL,
    conclusion VARCHAR(500) NULL,
    rule_id BIGINT UNSIGNED NULL UNIQUE,
    pending_station BIGINT UNSIGNED GENERATED ALWAYS AS
        (IF(kind='TARIFF' AND status='PENDING',station_id,NULL)) STORED UNIQUE,
    corporate_bill BIGINT UNSIGNED GENERATED ALWAYS AS
        (IF(kind='CORPORATE' AND status<>'REJECTED',reconciliation_id,NULL)) STORED UNIQUE,
    FOREIGN KEY (applicant_id) REFERENCES console_account(account_id),
    FOREIGN KEY (reviewer_id) REFERENCES console_account(account_id),
    FOREIGN KEY (station_id) REFERENCES station(station_id),
    FOREIGN KEY (pile_id) REFERENCES charging_pile(pile_id),
    FOREIGN KEY (order_id) REFERENCES charging_order(order_id),
    FOREIGN KEY (reconciliation_id) REFERENCES fleet_reconciliation(reconciliation_id),
    FOREIGN KEY (rule_id) REFERENCES tariff_rule(rule_id),
    INDEX ix_service_queue(kind,status,application_id),
    INDEX ix_service_person(applicant_id,application_id),
    CHECK ((kind='TARIFF')=(tariff_snapshot IS NOT NULL)),
    CHECK ((kind='TARIFF' AND status='APPROVED')=(rule_id IS NOT NULL)),
    CHECK ((kind IN ('TARIFF','MOVE'))=(station_id IS NOT NULL)),
    CHECK ((kind IN ('RETROFIT','RETIRE','MOVE'))=(pile_id IS NOT NULL)),
    CHECK ((kind IN ('REFUND','INVOICE_APPEAL','CHARGE'))=(order_id IS NOT NULL)),
    CHECK ((kind='CORPORATE')=(reconciliation_id IS NOT NULL)),
    CHECK ((status='PENDING' AND reviewer_id IS NULL AND reviewed_at IS NULL AND conclusion IS NULL)
        OR (status<>'PENDING' AND reviewer_id IS NOT NULL AND reviewer_id<>applicant_id
            AND reviewed_at IS NOT NULL AND conclusion IS NOT NULL AND CHAR_LENGTH(TRIM(conclusion))>0))
) ENGINE=InnoDB;

CREATE VIEW v_station_capacity AS
SELECT s.station_id,s.name,
 (SELECT COUNT(*) FROM parking_space ps WHERE ps.station_id=s.station_id) AS space_count,
 (SELECT COUNT(*) FROM charging_pile p WHERE p.station_id=s.station_id) AS pile_count,
 (SELECT COUNT(*) FROM charging_gun g WHERE g.station_id=s.station_id) AS gun_count
FROM station s;

CREATE VIEW v_payment_refunds AS
SELECT p.payment_id,p.order_id,p.amount,p.status,
 COALESCE(r.total,0) refunded,
 CASE WHEN p.status<>'SUCCESS' THEN 'NOT_PAID'
      WHEN COALESCE(r.total,0)=0 THEN 'NONE'
      WHEN r.total=p.amount THEN 'FULL' ELSE 'PARTIAL' END AS refund_status
FROM payment_record p LEFT JOIN
 (SELECT payment_id,SUM(amount) total FROM refund_record GROUP BY payment_id) r USING(payment_id);

CREATE VIEW v_charge_review AS
SELECT o.order_id,o.user_id,o.gun_id,o.starts_at,o.ends_at,o.review_reason,
 m.read_at AS last_read_at,m.cumulative_kwh AS last_reading
FROM charging_order o LEFT JOIN meter_reading m
 ON m.order_id=o.order_id AND m.read_at=(SELECT MAX(t.read_at) FROM meter_reading t
 WHERE t.order_id=o.order_id AND t.read_at<=o.ends_at)
WHERE o.state='REVIEW';

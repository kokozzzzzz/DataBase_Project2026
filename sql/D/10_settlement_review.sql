-- 在 09 之后安装。申请获批时才生成调整明细。
CREATE TABLE settlement_adjustment_request (
    request_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    difference_id BIGINT UNSIGNED NOT NULL,
    target_settlement_id BIGINT UNSIGNED NOT NULL,
    adjustment_amount DECIMAL(14,2) NOT NULL,
    description VARCHAR(200) NOT NULL,
    effective_at DATETIME NOT NULL,
    submitted_by BIGINT UNSIGNED NOT NULL,
    submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    status ENUM('PENDING','APPROVED','REJECTED') DEFAULT 'PENDING' NOT NULL,
    reviewed_by BIGINT UNSIGNED,
    reviewed_at DATETIME,
    review_note VARCHAR(255),
    pending_difference_id BIGINT UNSIGNED GENERATED ALWAYS AS
        (IF(status='PENDING',difference_id,NULL)) STORED,
    UNIQUE KEY uk_pending_difference(pending_difference_id),
    KEY idx_request_target(target_settlement_id,status),
    FOREIGN KEY (difference_id) REFERENCES reconciliation_difference(difference_id),
    FOREIGN KEY (target_settlement_id) REFERENCES settlement_statement(settlement_id),
    FOREIGN KEY (submitted_by) REFERENCES console_account(account_id),
    FOREIGN KEY (reviewed_by) REFERENCES console_account(account_id),
    CHECK (adjustment_amount<>0),
    CHECK ((status='PENDING' AND reviewed_by IS NULL AND reviewed_at IS NULL)
       OR (status IN ('APPROVED','REJECTED') AND reviewed_by IS NOT NULL AND submitted_by<>reviewed_by
           AND reviewed_at IS NOT NULL AND reviewed_at>=submitted_at AND review_note IS NOT NULL))
) ENGINE=InnoDB;

CREATE TABLE settlement_comparison (
    comparison_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    settlement_detail_id BIGINT UNSIGNED NOT NULL,
    source_reference VARCHAR(160) NOT NULL,
    metric ENUM('ENERGY','PRICE','PAYMENT','REFUND') NOT NULL,
    segment_start DATETIME NULL,
    system_value DECIMAL(14,4) NOT NULL,
    external_value DECIMAL(14,4) NOT NULL,
    difference_id BIGINT UNSIGNED NULL UNIQUE,
    recorded_by BIGINT UNSIGNED NOT NULL,
    recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_comparison_source(settlement_detail_id,source_reference,metric),
    FOREIGN KEY (settlement_detail_id) REFERENCES settlement_detail(settlement_detail_id),
    FOREIGN KEY (difference_id) REFERENCES reconciliation_difference(difference_id),
    FOREIGN KEY (recorded_by) REFERENCES console_account(account_id),
    CHECK ((system_value=external_value AND difference_id IS NULL)
        OR (system_value<>external_value AND difference_id IS NOT NULL)),
    CHECK ((metric='PRICE')=(segment_start IS NOT NULL))
) ENGINE=InnoDB;

-- 防止已审核申请再次被改写。
DELIMITER $$
CREATE TRIGGER trg_settlement_review_once BEFORE UPDATE ON settlement_adjustment_request
FOR EACH ROW
BEGIN
    IF OLD.status <> 'PENDING' OR NEW.status = 'PENDING'
       OR OLD.difference_id <> NEW.difference_id OR OLD.target_settlement_id <> NEW.target_settlement_id
       OR OLD.adjustment_amount <> NEW.adjustment_amount OR OLD.submitted_by <> NEW.submitted_by
       OR OLD.effective_at <> NEW.effective_at OR OLD.submitted_at <> NEW.submitted_at
       OR BINARY OLD.description <> BINARY NEW.description OR OLD.request_id <> NEW.request_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='SETTLEMENT_REVIEW_IMMUTABLE';
    END IF;
END$$
DELIMITER ;

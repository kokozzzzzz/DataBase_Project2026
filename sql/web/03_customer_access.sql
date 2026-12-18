-- 在 01_operator_auth 和会员、车队、订单表之后安装一次。沿用原账号和服务端会话。
ALTER TABLE console_account
    DROP CHECK console_account_chk_1,
    ADD owner_id BIGINT UNSIGNED NULL UNIQUE,
    ADD enterprise_id BIGINT UNSIGNED NULL,
    ADD CONSTRAINT fk_console_owner FOREIGN KEY (owner_id) REFERENCES `user`(user_id),
    ADD CONSTRAINT fk_console_enterprise FOREIGN KEY (enterprise_id) REFERENCES enterprise_customer(enterprise_id),
    ADD CONSTRAINT ck_console_principal CHECK (
        (role='OWNER' AND owner_id IS NOT NULL AND enterprise_id IS NULL)
        OR (role='ENTERPRISE' AND owner_id IS NULL AND enterprise_id IS NOT NULL)
        OR (role IN ('ADMIN','VIEWER','STATION','MAINTENANCE','WAREHOUSE','MEMBERSHIP','FINANCE','NOTICE')
            AND owner_id IS NULL AND enterprise_id IS NULL)
    );

ALTER TABLE fleet_vehicle
    ADD card_no VARCHAR(36) NULL UNIQUE,
    ADD card_issued_at DATETIME NULL,
    ADD card_disabled_at DATETIME NULL,
    ADD CONSTRAINT ck_card_dates CHECK (
        (card_no IS NULL AND card_issued_at IS NULL AND card_disabled_at IS NULL)
        OR (card_no IS NOT NULL AND card_issued_at IS NOT NULL
            AND (card_disabled_at IS NULL OR card_disabled_at>=card_issued_at))
    );

CREATE TABLE customer_request (
    request_id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
    account_id BIGINT UNSIGNED NOT NULL,
    kind ENUM('INVOICE','REPORT','RATING','PRICE') NOT NULL,
    order_id BIGINT UNSIGNED NULL,
    fleet_id BIGINT UNSIGNED NULL,
    rating TINYINT UNSIGNED NULL,
    content VARCHAR(500) NOT NULL,
    status ENUM('PENDING','DONE','REJECTED') NOT NULL DEFAULT 'PENDING',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    handled_by BIGINT UNSIGNED NULL,
    handled_at DATETIME NULL,
    reply VARCHAR(500) NULL,
    invoice_no VARCHAR(64) NULL UNIQUE,
    invoice_amount DECIMAL(14,2) NULL,
    invoice_order_id BIGINT UNSIGNED GENERATED ALWAYS AS
        (IF(kind='INVOICE' AND status<>'REJECTED',order_id,NULL)) STORED UNIQUE,
    rated_order_id BIGINT UNSIGNED GENERATED ALWAYS AS (IF(kind='RATING',order_id,NULL)) STORED UNIQUE,
    FOREIGN KEY (account_id) REFERENCES console_account(account_id),
    FOREIGN KEY (handled_by) REFERENCES console_account(account_id),
    FOREIGN KEY (order_id) REFERENCES charging_order(order_id),
    FOREIGN KEY (fleet_id) REFERENCES fleet(fleet_id),
    INDEX ix_customer_history (account_id,request_id),
    INDEX ix_requests_status (status,request_id),
    CHECK ((kind='PRICE' AND fleet_id IS NOT NULL AND order_id IS NULL)
        OR (kind<>'PRICE' AND order_id IS NOT NULL AND fleet_id IS NULL)),
    CHECK ((kind='RATING' AND rating IS NOT NULL AND rating BETWEEN 1 AND 5)
        OR (kind<>'RATING' AND rating IS NULL)),
    CHECK ((kind='INVOICE' AND status='DONE' AND invoice_no IS NOT NULL AND invoice_amount IS NOT NULL AND invoice_amount>0)
        OR ((kind<>'INVOICE' OR status<>'DONE') AND invoice_no IS NULL AND invoice_amount IS NULL)),
    CHECK ((status='PENDING' AND handled_by IS NULL AND handled_at IS NULL AND reply IS NULL)
        OR (status<>'PENDING' AND handled_by IS NOT NULL AND handled_at IS NOT NULL AND reply IS NOT NULL))
) ENGINE=InnoDB;

DELIMITER $$
CREATE TRIGGER trg_account_subject BEFORE UPDATE ON console_account FOR EACH ROW
BEGIN
    IF NOT (NEW.owner_id <=> OLD.owner_id) OR NOT (NEW.enterprise_id <=> OLD.enterprise_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='ACCOUNT_SUBJECT_IMMUTABLE';
    END IF;
END$$
DELIMITER ;

CREATE TABLE fleet_application (
    application_id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
    fleet_id BIGINT UNSIGNED NOT NULL,
    vehicle_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status ENUM('PENDING','APPROVED','REJECTED','CANCELLED') NOT NULL DEFAULT 'PENDING',
    handled_at DATETIME NULL,
    handled_by BIGINT UNSIGNED NULL,
    pending_vehicle_id BIGINT UNSIGNED GENERATED ALWAYS AS (IF(status='PENDING',vehicle_id,NULL)) STORED UNIQUE,
    FOREIGN KEY (fleet_id) REFERENCES fleet(fleet_id),
    FOREIGN KEY (vehicle_id) REFERENCES vehicle(vehicle_id),
    FOREIGN KEY (user_id) REFERENCES `user`(user_id),
    FOREIGN KEY (handled_by) REFERENCES console_account(account_id),
    INDEX ix_fleet_pending(fleet_id,status),
    CHECK ((status='PENDING' AND handled_at IS NULL AND handled_by IS NULL)
        OR (status<>'PENDING' AND handled_at IS NOT NULL AND handled_by IS NOT NULL))
) ENGINE=InnoDB;

CREATE TABLE fleet_reconciliation (
    reconciliation_id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
    fleet_id BIGINT UNSIGNED NOT NULL,
    month_start DATE NOT NULL,
    account_id BIGINT UNSIGNED NOT NULL,
    confirmed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    order_count INT UNSIGNED NOT NULL,
    payable_amount DECIMAL(18,2) NOT NULL,
    paid_amount DECIMAL(18,2) NOT NULL,
    refund_amount DECIMAL(18,2) NOT NULL,
    summary_hash CHAR(64) NOT NULL,
    FOREIGN KEY (fleet_id) REFERENCES fleet(fleet_id),
    FOREIGN KEY (account_id) REFERENCES console_account(account_id),
    UNIQUE(fleet_id,month_start,summary_hash),
    CHECK (DAYOFMONTH(month_start)=1 AND order_count>0)
) ENGINE=InnoDB;

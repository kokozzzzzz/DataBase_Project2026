-- 完成 05 结算表和控制台账号表安装后执行一次。旧单不补造认可记录。
ALTER TABLE settlement_statement
    ADD evidence_version INT UNSIGNED NOT NULL DEFAULT 1,
    ADD evidence_from DATETIME NULL;

CREATE TABLE settlement_evidence (
    evidence_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    settlement_id BIGINT UNSIGNED NOT NULL,
    evidence_version INT UNSIGNED NOT NULL,
    party ENUM('PLATFORM','OPERATOR') NOT NULL,
    signer VARCHAR(100) NOT NULL,
    evidence_reference VARCHAR(160) NOT NULL,
    signed_at DATETIME NOT NULL,
    decision ENUM('AGREE','REJECT') NOT NULL,
    recorded_by BIGINT UNSIGNED NOT NULL,
    recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (evidence_id),
    UNIQUE KEY uk_evidence_reference (settlement_id,party,evidence_reference),
    KEY idx_evidence_latest (settlement_id,evidence_version,party,evidence_id),
    CONSTRAINT fk_evidence_statement FOREIGN KEY (settlement_id) REFERENCES settlement_statement(settlement_id),
    CONSTRAINT fk_evidence_account FOREIGN KEY (recorded_by) REFERENCES console_account(account_id),
    CONSTRAINT ck_evidence_time CHECK (signed_at <= recorded_at),
    CONSTRAINT ck_evidence_text CHECK (CHAR_LENGTH(TRIM(signer))>0 AND CHAR_LENGTH(TRIM(evidence_reference))>0)
) ENGINE=InnoDB COMMENT='结算单双方签署凭证，保留历次结论';

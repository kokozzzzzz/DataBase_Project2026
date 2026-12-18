-- 在会员表、运营账号表安装完成后执行一次。保留已有活动的运行状态。
ALTER TABLE promotion
    ADD approval_status ENUM('DRAFT','PENDING','APPROVED','REJECTED','LEGACY') NOT NULL DEFAULT 'DRAFT',
    ADD submitted_by BIGINT UNSIGNED NULL,
    ADD reviewed_by BIGINT UNSIGNED NULL,
    ADD review_reason VARCHAR(255) NULL,
    ADD CONSTRAINT fk_promotion_submitter FOREIGN KEY (submitted_by) REFERENCES console_account(account_id),
    ADD CONSTRAINT fk_promotion_reviewer FOREIGN KEY (reviewed_by) REFERENCES console_account(account_id),
    ADD CONSTRAINT ck_promotion_review CHECK (
        (approval_status IN ('DRAFT','LEGACY') AND submitted_by IS NULL AND reviewed_by IS NULL)
        OR (approval_status='PENDING' AND submitted_by IS NOT NULL AND reviewed_by IS NULL)
        OR (approval_status IN ('REJECTED','APPROVED') AND submitted_by IS NOT NULL
            AND reviewed_by IS NOT NULL AND submitted_by <> reviewed_by AND review_reason IS NOT NULL)
    );
UPDATE promotion SET approval_status='LEGACY' WHERE status <> 'DRAFT' AND approval_status='DRAFT';

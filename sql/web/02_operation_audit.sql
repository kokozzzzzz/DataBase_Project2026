-- 已部署01_operator_auth.sql后执行一次；不改变业务表。
USE charging_platform;
ALTER TABLE console_security_event
 ADD COLUMN object_type VARCHAR(32) NULL,
 ADD COLUMN object_id BIGINT UNSIGNED NULL,
 ADD COLUMN request_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
 ADD COLUMN details JSON NULL,
 ADD UNIQUE KEY uq_console_operation_request(account_id,request_key);

-- 运营工作台认证增量；不修改D车主表。由管理员部署一次。
USE charging_platform;
CREATE TABLE console_account (
 account_id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
 username VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
 password_hash VARCHAR(200) CHARACTER SET ascii NOT NULL,
 role VARCHAR(24) NOT NULL,
 enabled BOOLEAN NOT NULL DEFAULT TRUE,
 auth_version INT UNSIGNED NOT NULL DEFAULT 1,
 failed_count INT UNSIGNED NOT NULL DEFAULT 0,
 failed_since DATETIME NULL,
 locked_until DATETIME NULL,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK(role IN ('ADMIN','VIEWER','STATION','MAINTENANCE','WAREHOUSE','MEMBERSHIP','FINANCE','NOTICE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE console_session (
 token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 account_id BIGINT UNSIGNED NOT NULL,
 auth_version INT UNSIGNED NOT NULL,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 last_seen_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 expires_at DATETIME NOT NULL,
 FOREIGN KEY(account_id) REFERENCES console_account(account_id),
 KEY ix_console_session_account(account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE console_security_event (
 event_id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
 account_id BIGINT UNSIGNED NULL,
 source_ip VARCHAR(64) NOT NULL,
 outcome VARCHAR(24) NOT NULL,
 occurred_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 KEY ix_console_login_source(source_ip,occurred_at),
 FOREIGN KEY(account_id) REFERENCES console_account(account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

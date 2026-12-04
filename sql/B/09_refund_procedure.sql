-- B②成功退款登记；管理员安装一次。事务由调用方提交/回滚，内部不COMMIT。
-- 专用DEFINER账户锁定登录，只持有以下B表和列权限；不复用root作为DEFINER。
USE charging_platform;
CREATE USER IF NOT EXISTS 'cp_b_refund_definer'@'localhost' ACCOUNT LOCK;
GRANT SELECT ON charging_platform.charging_order TO 'cp_b_refund_definer'@'localhost';
GRANT SELECT ON charging_platform.payment_record TO 'cp_b_refund_definer'@'localhost';
GRANT SELECT ON charging_platform.refund_record TO 'cp_b_refund_definer'@'localhost';
GRANT INSERT(payment_id,refund_ref,amount,reason,occurred_at) ON charging_platform.refund_record TO 'cp_b_refund_definer'@'localhost';
-- FOR UPDATE需要额外修改权限；只授予主键列权限，过程本身不更新事实。
GRANT UPDATE(order_id) ON charging_platform.charging_order TO 'cp_b_refund_definer'@'localhost';
GRANT UPDATE(payment_id) ON charging_platform.payment_record TO 'cp_b_refund_definer'@'localhost';
GRANT UPDATE(refund_id) ON charging_platform.refund_record TO 'cp_b_refund_definer'@'localhost';
DELIMITER $$
CREATE DEFINER='cp_b_refund_definer'@'localhost' PROCEDURE sp_b_record_refund(
 IN p_payment BIGINT UNSIGNED,IN p_ref VARCHAR(64),IN p_amount DECIMAL(16,4),
 IN p_reason VARCHAR(255),IN p_at DATETIME,OUT p_refund BIGINT UNSIGNED)
SQL SECURITY DEFINER MODIFIES SQL DATA
BEGIN
 DECLARE v_order BIGINT UNSIGNED;
 DECLARE v_locked BIGINT UNSIGNED;
 DECLARE v_payment BIGINT UNSIGNED;
 DECLARE v_prior BIGINT UNSIGNED;
 DECLARE v_status VARCHAR(20);
 DECLARE v_amount DECIMAL(12,2);
 DECLARE v_time DATETIME;
 DECLARE v_refunded DECIMAL(20,2);
 DECLARE v_prior_amount DECIMAL(12,2);
 DECLARE v_reason VARCHAR(255);
 DECLARE v_missing INT DEFAULT 0;
 DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_missing=1;
 SET p_refund=NULL;
 IF p_payment IS NULL OR p_payment=0 OR p_ref IS NULL OR CHAR_LENGTH(TRIM(p_ref))=0
  OR p_amount IS NULL OR p_amount<=0 OR p_amount>9999999999.99 OR p_amount<>TRUNCATE(p_amount,2)
  OR p_reason IS NULL OR CHAR_LENGTH(TRIM(p_reason))=0 THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_INVALID_REFUND_INPUT';
 END IF;
 SELECT order_id INTO v_order FROM payment_record WHERE payment_id=p_payment;
 IF v_order IS NULL THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_PAYMENT_NOT_FOUND'; END IF;
 SELECT order_id INTO v_locked FROM charging_order WHERE order_id=v_order FOR UPDATE;
 SELECT order_id,status,amount,occurred_at INTO v_payment,v_status,v_amount,v_time
  FROM payment_record WHERE payment_id=p_payment FOR UPDATE;
 IF v_payment IS NULL OR v_payment<>v_order THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_PAYMENT_CHANGED'; END IF;
 SELECT refund_id,payment_id,amount,reason INTO p_refund,v_prior,v_prior_amount,v_reason
  FROM refund_record WHERE refund_ref=p_ref FOR UPDATE;
 IF p_refund IS NOT NULL THEN
  IF v_prior<>p_payment OR v_prior_amount<>p_amount OR BINARY v_reason<>BINARY p_reason THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_REFUND_REFERENCE_CONFLICT';
  END IF;
 ELSE
  IF v_status<>'SUCCESS' OR COALESCE(p_at,CURRENT_TIMESTAMP)<v_time THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_REFUND_PAYMENT_STATE';
  END IF;
  SELECT COALESCE(SUM(amount),0) INTO v_refunded FROM refund_record WHERE payment_id=p_payment FOR UPDATE;
  IF v_refunded+p_amount>v_amount THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_REFUND_EXCEEDS_PAYMENT'; END IF;
  INSERT INTO refund_record(payment_id,refund_ref,amount,reason,occurred_at)
   VALUES(p_payment,p_ref,p_amount,p_reason,COALESCE(p_at,CURRENT_TIMESTAMP));
  SET p_refund=LAST_INSERT_ID();
 END IF;
END$$
DELIMITER ;
GRANT EXECUTE ON PROCEDURE charging_platform.sp_b_record_refund TO 'cp_b_refund_definer'@'localhost';

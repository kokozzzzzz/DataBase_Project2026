-- 仅在还原目标库的表和 sp_b_record_refund 后由管理员执行。
-- 还原到其他库时先将本文件中的 charging_platform 替换为目标库名。
-- 此账号仅用作退款过程定义者，不允许登录。不修改退款业务数据。
USE charging_platform;
CREATE USER IF NOT EXISTS 'cp_b_refund_definer'@'localhost' ACCOUNT LOCK;
ALTER USER 'cp_b_refund_definer'@'localhost' ACCOUNT LOCK;
GRANT SELECT ON charging_platform.charging_order TO 'cp_b_refund_definer'@'localhost';
GRANT SELECT ON charging_platform.payment_record TO 'cp_b_refund_definer'@'localhost';
GRANT SELECT ON charging_platform.refund_record TO 'cp_b_refund_definer'@'localhost';
GRANT INSERT(payment_id,refund_ref,amount,reason,occurred_at) ON charging_platform.refund_record TO 'cp_b_refund_definer'@'localhost';
GRANT UPDATE(order_id) ON charging_platform.charging_order TO 'cp_b_refund_definer'@'localhost';
GRANT UPDATE(payment_id) ON charging_platform.payment_record TO 'cp_b_refund_definer'@'localhost';
GRANT UPDATE(refund_id) ON charging_platform.refund_record TO 'cp_b_refund_definer'@'localhost';
GRANT EXECUTE ON PROCEDURE charging_platform.sp_b_record_refund TO 'cp_b_refund_definer'@'localhost';

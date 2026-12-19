-- 仅限空的运营认证模块；已有01的实例按序执行缺失的02、03、04，不重建账号。
SOURCE sql/web/01_operator_auth.sql;
SOURCE sql/web/02_operation_audit.sql;
SOURCE sql/web/03_customer_access.sql;
SOURCE sql/web/04_service_applications.sql;

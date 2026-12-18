-- 仅限全新空库。用 app.run_sql 或 scripts/d_demo.py 展开 SOURCE，遇错停止。
-- 含基础 D、A 数据。后续由 d_demo.init 继续生成 B 订单、C 运维和 D 结算数据。
-- 不对已有库重复执行。旧库仅按已安装对象补相应增量。
SOURCE sql/00_install_all.sql;
SOURCE sql/web/00_install_console.sql;
SOURCE sql/00_seed_all.sql;
-- 在基础活动数据之后执行，保留历史活动状态，审批记录关联控制台账号。
SOURCE sql/D/08_promotion_review.sql;
SOURCE sql/D/09_settlement_evidence.sql;
SOURCE sql/D/10_settlement_review.sql;

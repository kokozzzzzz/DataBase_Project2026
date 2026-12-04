# B①②关键SQL双实现与执行计划比较（2026-12-04）

每条业务3项，共6组12条SQL，源码[11_query_alternatives.sql](../../../sql/B/11_query_alternatives.sql)。同一只读事务快照逐字段比较，全部结果非空且完全一致；保留NULL、零数量、DECIMAL与确定排序。参数为2026-11月、质保截止2030-01-01；F1是指定截止筛选，不冒称当前30天即将到期。

|业务/编号|查询|结果行数|A往返中位数ms|B往返中位数ms|计划|
|---|---|---:|---:|---:|---|
|① F1|指定截止日前的质保设备|44|0.4570|0.4918|[A](../../../docs/verification/2026-12-04-b-database/F1A-explain.txt) / [B](../../../docs/verification/2026-12-04-b-database/F1B-explain.txt)|
|① F2|场站设施数量|40|0.3305|0.4627|[A](../../../docs/verification/2026-12-04-b-database/F2A-explain.txt) / [B](../../../docs/verification/2026-12-04-b-database/F2B-explain.txt)|
|① F3|设施状态变更历史|114|0.8551|1.2522|[A](../../../docs/verification/2026-12-04-b-database/F3A-explain.txt) / [B](../../../docs/verification/2026-12-04-b-database/F3B-explain.txt)|
|② T1|场站峰平谷电量与费用快照|40|0.7203|0.8305|[A](../../../docs/verification/2026-12-04-b-database/T1A-explain.txt) / [B](../../../docs/verification/2026-12-04-b-database/T1B-explain.txt)|
|② T2|订单支付退款净额，避免多流水连接放大|46|0.7917|0.6731|[A](../../../docs/verification/2026-12-04-b-database/T2A-explain.txt) / [B](../../../docs/verification/2026-12-04-b-database/T2B-explain.txt)|
|② T3|订单最后可信读数，包含无读数订单|57|0.7860|0.6788|[A](../../../docs/verification/2026-12-04-b-database/T3A-explain.txt) / [B](../../../docs/verification/2026-12-04-b-database/T3B-explain.txt)|

## 方法及可解释的差异

A/B交替各执行3次完整SELECT并取回全部结果，计时包含本机客户端往返和取数；另各保存EXPLAIN ANALYZE原文，并在results.json记录根迭代器样本。根节点耗时不是整条查询的通用总耗时，尤其SELECT列表子查询不能仅按根节点判断快慢。数据规模小、缓存和计时噪声影响明显，不给出普遍倍数或大规模性能承诺。

- F1：JOIN与相关标量子查询+EXISTS；station主键保证名称唯一，EXISTS保留内连接语义。已有桩索引(station_id,warranty_until)并非以质保日期开头，跨站日期过滤不能自动当作有效范围索引；数据扩大后再评估单独的日期索引。
- F2：一次LEFT JOIN聚合，桩数用DISTINCT防止一桩多枪放大；对照为按场站分别索引计数。两个写法均保留零设施场站。实际对照计划可见ix_pile_station_warranty与uq_pile_gun_no的覆盖查找；相关子查询成本随场站数量及每站规模变化。
- F3：设备历史的双LEFT JOIN+COALESCE与按桩/枪分别JOIN后UNION ALL。equipment_status_log的CHECK保证pile_id与gun_id恰有一个非空，两支互斥且外键保证对象存在，故UNION ALL不增不漏。设备定向历史可用(pile_id,changed_at)/(gun_id,changed_at)；全量历史对照没有过滤条件，不能将全表扫描判为索引失效。
- T1：直接分段聚合与先按订单/标签预聚合再汇总；COUNT(DISTINCT order_id)与预聚合后的COUNT(*)等价，避免一单多分段重复计数；采用出账快照，费率改价不重算历史费用。
- T2：资金视图与显式支付/退款两路CTE预汇总。成功支付过滤一致，退款先按payment_id关联回order_id；不将多个支付和多个退款直接交叉连接，否则会放大金额；无收付用0填充。
- T3：相关MAX查最后可信读数与ROW_NUMBER窗口排序。二者都先限制read_at<=结束时点（未结束为当前时间），再取最后一条；无读数订单用LEFT JOIN保留NULL。复合主键(order_id,read_at)支持单订单查找；窗口方案实际计划包含排序和CTE物化，批量量级变化时需重测。

## 结果与索引证据

[完整结果/摘要/往返及计划计时/索引清单](../../../docs/verification/2026-12-04-b-database/results.json)。F1-F3对应设施管理查询，T1-T3对应交易费用、资金及读数查询。此文件与12份计划可供小组和个人报告引用，不替代本人对SQL、索引和业务口径的解释。

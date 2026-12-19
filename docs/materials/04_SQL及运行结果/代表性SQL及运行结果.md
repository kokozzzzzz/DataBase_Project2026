# 04 代表性 SQL 查询、运行结果与执行计划

- 生成时间：2026-12-19 10:47:39
- 数据库实例：`charging_platform`（MySQL 8.4.13，127.0.0.1:3360）
- 采集时间：2026-12-19 10:47:39，会话时区 `+08:00`
- 采集方式：`START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY` 只读一致性快照下顺序执行，每条查询同时保存 `EXPLAIN ANALYZE` 文本计划与 `EXPLAIN` 访问路径；不修改任何业务数据。

> 口径说明：本材料在只读一致性快照下实跑；全组统一口径为最终演示库 63 张基表 / 648 字段、29 视图、39 存储过程、37 触发器、259 索引、129 物理外键、160 CHECK（工作库 `charging_platform` 迁移前为 56 表 / 552 字段）。dev 分支全量安装后为 63 表 / 648 字段，增量见 `docs/materials/01_数据字典`。⑤ 结算对账的业务种子数据只提交在隔离验证库 `charging_platform_d_verify_20261205_2`，主库无结算数据（实跑返回 0 行），其结果与计划见 §4 与 `docs/ppt/08_结算对账实验记录_72b22f7.md`。

## 1 覆盖矩阵

| 业务线 | 来源文件 | 查询 | 返回行数 | 涉及关系数* | 语句特征 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| ⑥ | `sql/A/06_business_queries.sql` | Q01 场站预约压力与履约率 | 8 | 5 | 分组、聚合、时间窗/时间计算、排序、筛选 | 成功 |
| ⑥ | `sql/A/06_business_queries.sql` | Q02 预约→到站→占位→开单转化漏斗 | 4 | 6 | 分组、聚合、外连接、排序、筛选 | 成功 |
| ⑥ | `sql/A/06_business_queries.sql` | Q03 现场排队等待、叫号超时与开单转化 | 8 | 5 | 分组、聚合、外连接、时间窗/时间计算、排序、筛选 | 成功 |
| ⑥ | `sql/A/06_business_queries.sql` | Q04 当前占用车位中“充电已结束但车辆未驶离”的明细 | 1 | 7 | 子查询、外连接、时间窗/时间计算、排序、筛选 | 成功 |
| ⑧ | `sql/A/06_business_queries.sql` | Q05 停运公告触达与受影响预约处理结果 | 10 | 6 | 分组、聚合、外连接、排序、筛选 | 成功 |
| ⑧ | `sql/A/06_business_queries.sql` | Q06 公告送达率与阅读率：按场站、公告类型、级别 | 14 | 4 | 分组、聚合、外连接、排序、筛选 | 成功 |
| ⑥ | `sql/A/06_business_queries.sql` | Q07 同枪有效预约冲突扫描（数据质量检查，预期 0 行） | 0 | 3 | 排序 | 成功（0 行） |
| ② | `sql/B/06_business_queries.sql` | Q01 场站分时电量与费用快照 | 40 | 5 | 分组、聚合、排序、筛选 | 成功 |
| ② | `sql/B/06_business_queries.sql` | Q02 运营商与场站订单资金汇总 | 23 | 3 | 分组、聚合、排序、筛选 | 成功 |
| ① | `sql/B/06_business_queries.sql` | Q03 当前停运计划覆盖设备 | 0 | 4 | 排序、筛选 | 成功（0 行） |
| ① | `sql/B/06_business_queries.sql` | Q04 场站费率版本与日内时段 | 60 | 3 | 时间窗/时间计算、排序、筛选 | 成功 |
| ② | `sql/B/06_business_queries.sql` | Q05 异常复核订单与最后可信读数 | 0 | 4 | 聚合、子查询、外连接、排序、筛选 | 成功（0 行） |
| ③ | `sql/C/06_business_queries.sql` | Q01 station alarm pressure, latest sample and maintenance closure rate. | 6 | 5 | 分组、聚合、外连接、时间窗/时间计算、排序、筛选 | 成功 |
| ③ | `sql/C/06_business_queries.sql` | Q02 maintenance response, repair and verification durations by work order. | 34 | 4 | 时间窗/时间计算、排序、筛选 | 成功 |
| ③ | `sql/C/06_business_queries.sql` | Q03 correlate abnormal telemetry, active alarms and open work orders per device. | 36 | 5 | 分组、聚合、外连接、时间窗/时间计算、排序 | 成功 |
| ⑦ | `sql/C/06_business_queries.sql` | Q04 unresolved parts and stock sufficiency for active repair work. | 10 | 8 | 排序、筛选 | 成功 |
| ⑦ | `sql/C/06_business_queries.sql` | Q05 inventory movement audit; positive values increase stock, negative values consume it. | 30 | 6 | 分组、聚合、外连接、时间窗/时间计算、排序 | 成功 |
| ⑦ | `sql/C/06_business_queries.sql` | Q06 maintenance consumption by station, alarm severity and spare part. | 27 | 6 | 分组、聚合、排序 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q01 用户会员档案 | 20 | 3 | 分组、聚合、外连接、排序 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q02 会员等级变更历史 | 20 | 3 | 排序 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q03 企业车队概览 | 20 | 3 | 分组、聚合、外连接、排序 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q04 当前车队车辆明细 | 20 | 4 | 排序、筛选 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q05 额度设置明细 | 20 | 4 | 外连接、排序 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q06 指定时点可用的全场通用活动 | 20 | 1 | 排序、筛选 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q15 用户充电、支付、退款和优惠券使用历史 | 0 | 10 | CTE、分组、聚合、子查询、外连接、排序、筛选 | 成功（0 行） |
| ④ | `sql/D/04_membership_business_queries.sql` | Q16 用户当前余额与累计资金概览 | 1 | 6 | CTE、分组、聚合、子查询、外连接、筛选 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q17 用户订单进入运营商结算和开票的追溯关系 | 0 | 4 | 外连接、排序、筛选 | 成功（0 行） |
| ④ | `sql/D/04_membership_business_queries.sql` | Q07 检查同一车辆是否同时属于多个有效车队 | 0 | 1 | 分组、分组后筛选、聚合、筛选 | 成功（0 行） |
| ④ | `sql/D/04_membership_business_queries.sql` | Q08 检查用户当前等级是否与最新一条会员历史一致 | 45 | 3 | CTE、子查询、外连接、排序 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q09 业务查询后的只读验收摘要 | 1 | 8 | 聚合、子查询、筛选 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q10 企业车队月度充电明细 | 0 | 12 | CTE、分组、聚合、子查询、外连接、排序、筛选 | 成功（0 行） |
| ④ | `sql/D/04_membership_business_queries.sql` | Q11 企业车队月度账单动态汇总 | 1 | 8 | CTE、分组、聚合、子查询、外连接、筛选 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q12 企业、车队或车辆额度使用情况 | 20 | 6 | CTE、分组、聚合、子查询、外连接、排序 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q13 按会员等级、实名状态和注册时段筛选定向发券人群 | 1 | 2 | 外连接、排序、筛选 | 成功 |
| ④ | `sql/D/04_membership_business_queries.sql` | Q14 优惠活动发放量、核销量、核销率和实际优惠金额 | 21 | 3 | 分组、聚合、外连接、排序 | 成功 |
| ⑤ | `sql/D/05_settlement_business_queries.sql` | Q01 运营商—场站—账期结算汇总 | 0 | 4 | 分组、聚合、外连接、排序 | 成功（0 行） |
| ⑤ | `sql/D/05_settlement_business_queries.sql` | Q02 基础订单逐单结算与用户车辆追溯 | 0 | 6 | 排序、筛选 | 成功（0 行） |
| ⑤ | `sql/D/05_settlement_business_queries.sql` | Q03 跨期退款调整的完整追溯链 | 0 | 5 | 排序、筛选 | 成功（0 行） |
| ⑤ | `sql/D/05_settlement_business_queries.sql` | Q04 待应用调整的双方确认差异 | 0 | 6 | CTE、子查询、排序、筛选 | 成功（0 行） |
| ⑤ | `sql/D/05_settlement_business_queries.sql` | Q05 普通票—红字票链路与净开票额 | 0 | 4 | 外连接、排序、筛选 | 成功（0 行） |
| ⑤ | `sql/D/05_settlement_business_queries.sql` | Q06 订单资金与结算金额复核 | 0 | 8 | CTE、分组、聚合、子查询、外连接、排序、筛选 | 成功（0 行） |
| ⑤ | `sql/D/05_settlement_business_queries.sql` | Q07 业务查询验收摘要。正式种子下所有结果均应 PASS | 1 | 4 | 聚合、子查询、筛选 | 成功 |

*涉及关系数按语句中 `FROM` / `JOIN` 出现的表名去重统计，用于快速核对“至少连接 3 个关系”的要求。

## 2 代表性 SQL 与运行结果

### A ⑥⑧ 业务查询（`sql/A/06_business_queries.sql`）

#### Q01 场站预约压力与履约率（业务线 ⑥）

- 涉及关系数：5；语句特征：分组、聚合、时间窗/时间计算、排序、筛选

```sql
SELECT
    s.station_id,
    s.name AS station_name,
    DATE(r.starts_at) AS reservation_date,
    COUNT(*) AS total_reservations,
    SUM(r.status IN ('BOOKED', 'CHECKED_IN')) AS active_reservations,
    SUM(r.status = 'CONSUMED') AS consumed_reservations,
    SUM(r.status = 'CANCELLED') AS cancelled_reservations,
    SUM(r.status = 'EXPIRED') AS expired_reservations,
    SUM(r.status = 'NO_SHOW') AS no_show_reservations,
    ROUND(
        SUM(r.status = 'CONSUMED') / NULLIF(COUNT(*), 0) * 100,
        2
    ) AS fulfillment_rate_pct,
    COUNT(DISTINCT r.user_id) AS unique_users,
    COUNT(DISTINCT r.vehicle_id) AS unique_vehicles
FROM charging_reservation AS r
JOIN station AS s
    ON s.station_id = r.station_id
JOIN charging_gun AS g
    ON g.gun_id = r.gun_id
   AND g.station_id = r.station_id
JOIN `user` AS u
    ON u.user_id = r.user_id
JOIN vehicle AS v
    ON v.vehicle_id = r.vehicle_id
WHERE r.starts_at >= '2026-11-18 00:00:00'
  AND r.starts_at < '2026-11-27 00:00:00'
GROUP BY
    s.station_id,
    s.name,
    DATE(r.starts_at)
ORDER BY
    reservation_date,
    s.station_id
```

- 运行结果：共 8 行。

| station_id | station_name | reservation_date | total_reservations | active_reservations | consumed_reservations | cancelled_reservations | expired_reservations | no_show_reservations | fulfillment_rate_pct | unique_users | unique_vehicles |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 9103 | 测试场站三 | 2026-11-18 | 4 | 0 | 4 | 0 | 0 | 0 | 100.00 | 4 | 4 |
| 9104 | 测试场站四 | 2026-11-18 | 1 | 0 | 1 | 0 | 0 | 0 | 100.00 | 1 | 1 |
| 9104 | 测试场站四 | 2026-11-19 | 1 | 0 | 0 | 0 | 1 | 0 | 0.00 | 1 | 1 |
| 9102 | 测试场站二 | 2026-11-20 | 4 | 4 | 0 | 0 | 0 | 0 | 0.00 | 4 | 4 |
| 9103 | 测试场站三 | 2026-11-20 | 1 | 1 | 0 | 0 | 0 | 0 | 0.00 | 1 | 1 |
| 9104 | 测试场站四 | 2026-11-21 | 3 | 0 | 0 | 3 | 0 | 0 | 0.00 | 3 | 3 |

（仅显示前 6 行，共 8 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：s: `PRIMARY`（type=eq_ref）；u: `PRIMARY`（type=eq_ref）；v: `PRIMARY`（type=eq_ref）；g: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: reservation_date, s.station_id  (actual time=0.162..0.163 rows=8 loops=1)`（完整计划见 `raw/`）。

#### Q02 预约→到站→占位→开单转化漏斗（业务线 ⑥）

- 涉及关系数：6；语句特征：分组、聚合、外连接、排序、筛选

```sql
SELECT
    s.station_id,
    s.name AS station_name,
    COUNT(*) AS reservations,
    SUM(ac.checkin_id IS NOT NULL) AS arrived_checkins,
    SUM(po.occupancy_id IS NOT NULL) AS parking_occupancies,
    SUM(o.order_id IS NOT NULL) AS created_orders,
    ROUND(
        SUM(ac.checkin_id IS NOT NULL) / NULLIF(COUNT(*), 0) * 100,
        2
    ) AS arrival_rate_pct,
    ROUND(
        SUM(o.order_id IS NOT NULL) / NULLIF(COUNT(*), 0) * 100,
        2
    ) AS order_rate_pct
FROM charging_reservation AS r
JOIN station AS s
    ON s.station_id = r.station_id
JOIN charging_gun AS g
    ON g.gun_id = r.gun_id
   AND g.station_id = r.station_id
LEFT JOIN arrival_checkin AS ac
    ON ac.reservation_id = r.reservation_id
LEFT JOIN parking_occupancy AS po
    ON po.checkin_id = ac.checkin_id
LEFT JOIN charging_order AS o
    ON o.order_id = r.consumed_order_id
WHERE r.starts_at >= '2026-11-18 00:00:00'
  AND r.starts_at < '2026-11-27 00:00:00'
GROUP BY
    s.station_id,
    s.name
ORDER BY s.station_id
```

- 运行结果：共 4 行。

| station_id | station_name | reservations | arrived_checkins | parking_occupancies | created_orders | arrival_rate_pct | order_rate_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 9101 | 测试场站一 | 5 | 0 | 0 | 0 | 0.00 | 0.00 |
| 9102 | 测试场站二 | 5 | 4 | 4 | 0 | 80.00 | 0.00 |
| 9103 | 测试场站三 | 5 | 5 | 5 | 4 | 100.00 | 80.00 |
| 9104 | 测试场站四 | 5 | 1 | 1 | 1 | 20.00 | 20.00 |

- 实际访问路径（`EXPLAIN`）：s: `PRIMARY`（type=eq_ref）；g: `PRIMARY`（type=eq_ref）；ac: `uk_checkin_reservation`（type=eq_ref）；po: `uk_occupancy_checkin`（type=eq_ref）；o: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: s.station_id, s.`name`  (actual time=0.227..0.228 rows=4 loops=1)`（完整计划见 `raw/`）。

#### Q03 现场排队等待、叫号超时与开单转化（业务线 ⑥）

- 涉及关系数：5；语句特征：分组、聚合、外连接、时间窗/时间计算、排序、筛选

```sql
SELECT
    s.station_id,
    s.name AS station_name,
    q.status,
    COUNT(*) AS ticket_count,
    ROUND(
        AVG(
            TIMESTAMPDIFF(
                MINUTE,
                q.joined_at,
                COALESCE(q.called_at, CURRENT_TIMESTAMP)
            )
        ),
        2
    ) AS avg_wait_minutes,
    SUM(q.status = 'EXPIRED') AS expired_count,
    SUM(q.status = 'NO_SHOW') AS no_show_count,
    SUM(ac.checkin_id IS NOT NULL) AS arrived_count,
    SUM(o.order_id IS NOT NULL) AS ordered_count,
    ROUND(
        SUM(o.order_id IS NOT NULL) / NULLIF(COUNT(*), 0) * 100,
        2
    ) AS conversion_rate_pct
FROM queue_record AS q
JOIN station AS s
    ON s.station_id = q.station_id
JOIN charging_gun AS g
    ON g.gun_id = q.gun_id
   AND g.station_id = q.station_id
LEFT JOIN arrival_checkin AS ac
    ON ac.queue_id = q.queue_id
LEFT JOIN charging_order AS o
    ON o.order_id = q.consumed_order_id
WHERE q.joined_at >= '2026-11-20 00:00:00'
  AND q.joined_at < '2026-11-21 00:00:00'
GROUP BY
    s.station_id,
    s.name,
    q.status
ORDER BY
    s.station_id,
    q.status
```

- 运行结果：共 8 行。

| station_id | station_name | status | ticket_count | avg_wait_minutes | expired_count | no_show_count | arrived_count | ordered_count | conversion_rate_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 9101 | 测试场站一 | WAITING | 4 | 41924.50 | 0 | 0 | 0 | 0 | 0.00 |
| 9101 | 测试场站一 | CALLED | 1 | 5.00 | 0 | 0 | 0 | 0 | 0.00 |
| 9101 | 测试场站一 | CHECKED_IN | 5 | 5.00 | 0 | 0 | 5 | 0 | 0.00 |
| 9101 | 测试场站一 | CANCELLED | 2 | 41908.50 | 0 | 0 | 0 | 0 | 0.00 |
| 9101 | 测试场站一 | EXPIRED | 1 | 41907.00 | 1 | 0 | 0 | 0 | 0.00 |
| 9102 | 测试场站二 | CALLED | 2 | 5.00 | 0 | 0 | 0 | 0 | 0.00 |

（仅显示前 6 行，共 8 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：s: `PRIMARY`（type=eq_ref）；g: `PRIMARY`（type=eq_ref）；ac: `uk_checkin_queue`（type=eq_ref）；o: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: s.station_id, q.`status`  (actual time=0.31..0.312 rows=8 loops=1)`（完整计划见 `raw/`）。

#### Q04 当前占用车位中“充电已结束但车辆未驶离”的明细（业务线 ⑥）

- 涉及关系数：7；语句特征：子查询、外连接、时间窗/时间计算、排序、筛选

```sql
SELECT
    s.station_id,
    s.name AS station_name,
    ps.code AS space_code,
    u.real_name AS user_name,
    v.model AS vehicle_model,
    g.gun_no,
    po.occupied_at,
    TIMESTAMPDIFF(MINUTE, po.occupied_at, CURRENT_TIMESTAMP) AS occupied_minutes,
    o.order_id,
    o.state AS order_state,
    o.ends_at AS charging_ended_at,
    TIMESTAMPDIFF(MINUTE, o.ends_at, CURRENT_TIMESTAMP) AS minutes_since_charge_end
FROM parking_occupancy AS po
JOIN parking_space AS ps
    ON ps.parking_space_id = po.parking_space_id
   AND ps.station_id = po.station_id
JOIN charging_gun AS g
    ON g.gun_id = po.gun_id
   AND g.station_id = po.station_id
JOIN station AS s
    ON s.station_id = po.station_id
JOIN `user` AS u
    ON u.user_id = po.user_id
JOIN vehicle AS v
    ON v.vehicle_id = po.vehicle_id
LEFT JOIN charging_order AS o
    ON o.order_id = (
        SELECT o2.order_id
          FROM charging_order AS o2
         WHERE o2.gun_id = po.gun_id
           AND o2.user_id = po.user_id
           AND o2.vehicle_id = po.vehicle_id
           AND o2.starts_at >= po.occupied_at
         ORDER BY o2.starts_at DESC, o2.order_id DESC
         LIMIT 1
    )
WHERE po.released_at IS NULL
  AND o.state = 'BILLED'
ORDER BY
    minutes_since_charge_end DESC,
    po.occupied_at ASC
```

- 运行结果：共 1 行。

| station_id | station_name | space_code | user_name | vehicle_model | gun_no | occupied_at | occupied_minutes | order_id | order_state | charging_ended_at | minutes_since_charge_end |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 9103 | 测试场站三 | TEST-SPACE-15 | 测试用户15 | 测试车型15 | 2 | 2026-11-18 11:05:00 | 44622 | 8004 | BILLED | 2026-11-18 12:05:00 | 44562 |

- 实际访问路径（`EXPLAIN`）：s: `PRIMARY`（type=eq_ref）；u: `PRIMARY`（type=eq_ref）；v: `PRIMARY`（type=eq_ref）；ps: `PRIMARY`（type=eq_ref）；g: `PRIMARY`（type=eq_ref）；o: `PRIMARY`（type=eq_ref）；o2: `ix_order_gun_time`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: minutes_since_charge_end DESC, po.occupied_at  (actual time=0.188..0.188 rows=1 loops=1)`（完整计划见 `raw/`）。

#### Q05 停运公告触达与受影响预约处理结果（业务线 ⑧）

- 涉及关系数：6；语句特征：分组、聚合、外连接、排序、筛选

```sql
SELECT
    n.notice_id,
    n.title,
    s.station_id,
    s.name AS station_name,
    op.starts_at AS outage_starts_at,
    op.ends_at AS outage_ends_at,
    COUNT(DISTINCT nr.recipient_id) AS recipient_count,
    SUM(nf.status IN ('SENT', 'READ')) AS delivered_count,
    SUM(nf.status = 'READ') AS read_count,
    SUM(
        nf.status = 'FAILED'
        AND nf.failure_reason NOT IN ('NOTICE_WITHDRAWN', 'NOTICE_EXPIRED')
    ) AS failed_count,
    SUM(
        nf.status = 'FAILED'
        AND nf.failure_reason IN ('NOTICE_WITHDRAWN', 'NOTICE_EXPIRED')
    ) AS cancelled_count,
    COUNT(DISTINCT r.reservation_id) AS affected_reservations,
    SUM(r.status = 'CANCELLED') AS affected_cancelled,
    SUM(r.status = 'EXPIRED') AS affected_expired,
    SUM(r.status = 'CONSUMED') AS affected_consumed
FROM station_notice AS n
JOIN station AS s
    ON s.station_id = n.station_id
JOIN equipment_outage_plan AS op
    ON op.outage_plan_id = n.related_outage_plan_id
LEFT JOIN notice_recipient AS nr
    ON nr.notice_id = n.notice_id
LEFT JOIN notification_record AS nf
    ON nf.recipient_id = nr.recipient_id
LEFT JOIN charging_reservation AS r
    ON r.reservation_id = nr.reservation_id
WHERE n.notice_type = 'OUTAGE_TARGETED'
GROUP BY
    n.notice_id,
    n.title,
    s.station_id,
    s.name,
    op.starts_at,
    op.ends_at
ORDER BY n.notice_id
```

- 运行结果：共 10 行。

| notice_id | title | station_id | station_name | outage_starts_at | outage_ends_at | recipient_count | delivered_count | read_count | failed_count | cancelled_count | affected_reservations | affected_cancelled | affected_expired | affected_consumed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3011 | 1号枪计划停运 | 9101 | 测试场站一 | 2026-12-01 08:00:00 | 2026-12-01 12:00:00 | 1 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 |
| 3012 | 2号枪计划停运 | 9102 | 测试场站二 | 2026-12-02 08:00:00 | 2026-12-02 12:00:00 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| 3013 | 3号枪紧急停运 | 9103 | 测试场站三 | 2026-12-03 08:00:00 | 2026-12-03 12:00:00 | 1 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| 3014 | 4号枪计划停运 | 9104 | 测试场站四 | 2026-12-04 08:00:00 | 2026-12-04 12:00:00 | 1 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 |
| 3015 | 5号枪计划停运 | 9101 | 测试场站一 | 2026-12-05 08:00:00 | 2026-12-05 12:00:00 | 1 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 |
| 3016 | 6号枪计划停运 | 9102 | 测试场站二 | 2026-12-06 08:00:00 | 2026-12-06 12:00:00 | 1 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 |

（仅显示前 6 行，共 10 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：n: `ix_notice_type_status`（type=ref）；nr: `uk_notice_recipient_user`（type=ref）；nf: `uk_notification_recipient_channel`（type=ref）；s: `PRIMARY`（type=eq_ref）；op: `PRIMARY`（type=eq_ref）；r: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Group aggregate: count(distinct notice_recipient.recipient_id), sum(tmp_field), sum(tmp_field), sum(tmp_field), sum(tmp_field), count(distinct charging_reservation.reservation_id), sum(tmp_field), `（完整计划见 `raw/`）。

#### Q06 公告送达率与阅读率：按场站、公告类型、级别（业务线 ⑧）

- 涉及关系数：4；语句特征：分组、聚合、外连接、排序、筛选

```sql
SELECT
    s.station_id,
    s.name AS station_name,
    n.notice_type,
    n.severity,
    COUNT(DISTINCT n.notice_id) AS notice_count,
    COUNT(DISTINCT nr.recipient_id) AS recipient_count,
    COUNT(nf.notification_id) AS notification_count,
    SUM(nf.status IN ('SENT', 'READ')) AS delivered_count,
    SUM(nf.status = 'READ') AS read_count,
    SUM(
        nf.status = 'FAILED'
        AND nf.failure_reason NOT IN ('NOTICE_WITHDRAWN', 'NOTICE_EXPIRED')
    ) AS failed_count,
    SUM(
        nf.status = 'FAILED'
        AND nf.failure_reason IN ('NOTICE_WITHDRAWN', 'NOTICE_EXPIRED')
    ) AS cancelled_count,
    ROUND(
        SUM(nf.status IN ('SENT', 'READ'))
        / NULLIF(COUNT(nf.notification_id), 0) * 100,
        2
    ) AS delivery_rate_pct,
    ROUND(
        SUM(nf.status = 'READ')
        / NULLIF(COUNT(nf.notification_id), 0) * 100,
        2
    ) AS read_rate_pct
FROM station_notice AS n
JOIN station AS s
    ON s.station_id = n.station_id
LEFT JOIN notice_recipient AS nr
    ON nr.notice_id = n.notice_id
LEFT JOIN notification_record AS nf
    ON nf.recipient_id = nr.recipient_id
WHERE n.status IN ('PUBLISHED', 'WITHDRAWN', 'EXPIRED')
GROUP BY
    s.station_id,
    s.name,
    n.notice_type,
    n.severity
ORDER BY
    s.station_id,
    n.notice_type,
    n.severity
```

- 运行结果：共 14 行。

| station_id | station_name | notice_type | severity | notice_count | recipient_count | notification_count | delivered_count | read_count | failed_count | cancelled_count | delivery_rate_pct | read_rate_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 9101 | 测试场站一 | PUBLIC | INFO | 2 | 2 | 2 | 2 | 0 | 0 | 0 | 100.00 | 0.00 |
| 9101 | 测试场站一 | PUBLIC | EMERGENCY | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 100.00 | 0.00 |
| 9101 | 测试场站一 | OUTAGE_TARGETED | INFO | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 100.00 | 100.00 |
| 9101 | 测试场站一 | OUTAGE_TARGETED | WARNING | 2 | 2 | 2 | 0 | 0 | 1 | 1 | 0.00 | 0.00 |
| 9102 | 测试场站二 | PUBLIC | INFO | 2 | 2 | 2 | 2 | 2 | 0 | 0 | 100.00 | 100.00 |
| 9102 | 测试场站二 | PUBLIC | WARNING | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 100.00 | 100.00 |

（仅显示前 6 行，共 14 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：nr: `uk_notice_recipient_user`（type=ref）；nf: `uk_notification_recipient_channel`（type=ref）；s: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: s.station_id, n.notice_type, n.severity  (actual time=0.48..0.482 rows=14 loops=1)`（完整计划见 `raw/`）。

#### Q07 同枪有效预约冲突扫描（数据质量检查，预期 0 行）（业务线 ⑥）

- 涉及关系数：3；语句特征：排序

```sql
SELECT
    a.reservation_id AS first_reservation_id,
    b.reservation_id AS second_reservation_id,
    a.gun_id,
    g.gun_no,
    s.name AS station_name,
    a.starts_at AS first_starts_at,
    a.ends_at AS first_ends_at,
    b.starts_at AS second_starts_at,
    b.ends_at AS second_ends_at
FROM charging_reservation AS a
JOIN charging_reservation AS b
    ON b.gun_id = a.gun_id
   AND b.reservation_id > a.reservation_id
   AND a.status IN ('BOOKED', 'CHECKED_IN')
   AND b.status IN ('BOOKED', 'CHECKED_IN')
   AND a.starts_at < b.ends_at
   AND b.starts_at < a.ends_at
JOIN charging_gun AS g
    ON g.gun_id = a.gun_id
JOIN station AS s
    ON s.station_id = a.station_id
ORDER BY
    a.gun_id,
    a.starts_at
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：b: `fk_reservation_gun_station`（type=ref）；s: `PRIMARY`（type=eq_ref）；g: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Nested loop inner join  (cost=25.2 rows=3.25) (actual time=0.0535..0.0535 rows=0 loops=1)`（完整计划见 `raw/`）。

### B ①② 业务查询（`sql/B/06_business_queries.sql`）

#### Q01 场站分时电量与费用快照（业务线 ②）

- 涉及关系数：5；语句特征：分组、聚合、排序、筛选

```sql
SELECT s.station_id,s.name,b.label,COUNT(DISTINCT o.order_id) AS order_count,
 SUM(f.kwh) AS kwh,SUM(f.energy_amount) AS energy_amount,SUM(f.service_amount) AS service_amount
FROM station s JOIN charging_gun g ON g.station_id=s.station_id
JOIN charging_order o ON o.gun_id=g.gun_id JOIN order_fee_detail f ON f.order_id=o.order_id
JOIN tariff_band b ON b.band_id=f.band_id
WHERE o.starts_at>=@period_start AND o.starts_at<@period_end AND o.state='BILLED'
GROUP BY s.station_id,s.name,b.label ORDER BY s.station_id,b.label
```

- 运行结果：共 40 行。

| station_id | name | label | order_count | kwh | energy_amount | service_amount |
| --- | --- | --- | --- | --- | --- | --- |
| 7200001 | B-FORMAL-v1-01 | VALLEY | 2 | 12.000 | 4.80 | 2.40 |
| 7200001 | B-FORMAL-v1-01 | FLAT | 2 | 20.000 | 14.00 | 4.00 |
| 7200002 | B-FORMAL-v1-02 | VALLEY | 2 | 12.000 | 4.80 | 2.40 |
| 7200002 | B-FORMAL-v1-02 | FLAT | 2 | 20.000 | 14.00 | 4.00 |
| 7200003 | B-FORMAL-v1-03 | VALLEY | 2 | 12.000 | 4.80 | 2.40 |
| 7200003 | B-FORMAL-v1-03 | FLAT | 2 | 20.000 | 14.00 | 4.00 |

（仅显示前 6 行，共 40 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：g: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）；f: `uq_order_segment`（type=ref）；b: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: s.station_id, b.label  (actual time=0.373..0.375 rows=40 loops=1)`（完整计划见 `raw/`）。

#### Q02 运营商与场站订单资金汇总（业务线 ②）

- 涉及关系数：3；语句特征：分组、聚合、排序、筛选

```sql
SELECT op.operator_id,op.name AS operator_name,s.station_id,s.name AS station_name,
 COUNT(*) AS order_count,SUM(f.gross_amount) AS gross_amount,SUM(f.discount_amount) AS discount_amount,
 SUM(f.payable) AS payable,SUM(f.paid) AS paid,SUM(f.refunded) AS refunded,SUM(f.net_received) AS net_received
FROM v_b_order_funds f JOIN station s ON s.station_id=f.station_id
JOIN `operator` op ON op.operator_id=s.operator_id
WHERE f.starts_at>=@period_start AND f.starts_at<@period_end AND f.state='BILLED'
GROUP BY op.operator_id,op.name,s.station_id,s.name ORDER BY op.operator_id,s.station_id
```

- 运行结果：共 23 行。

| operator_id | operator_name | station_id | station_name | order_count | gross_amount | discount_amount | payable | paid | refunded | net_received |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 9002 | 测试运营商乙 | 9102 | 测试场站二 | 1 | 50.00 | 0.00 | 50.00 | 0.00 | 0.00 | 0.00 |
| 9003 | 测试运营商丙 | 9103 | 测试场站三 | 1 | 65.00 | 0.00 | 65.00 | 0.00 | 0.00 | 0.00 |
| 9004 | 测试运营商丁 | 9104 | 测试场站四 | 4 | 196.00 | 0.00 | 196.00 | 0.00 | 0.00 | 0.00 |
| 7200001 | B-FORMAL-v1-01 | 7200001 | B-FORMAL-v1-01 | 2 | 25.20 | 2.00 | 23.20 | 23.20 | 3.00 | 20.20 |
| 7200002 | B-FORMAL-v1-02 | 7200002 | B-FORMAL-v1-02 | 2 | 25.20 | 2.00 | 23.20 | 23.20 | 3.00 | 20.20 |
| 7200003 | B-FORMAL-v1-03 | 7200003 | B-FORMAL-v1-03 | 2 | 25.20 | 2.00 | 23.20 | 23.20 | 3.00 | 20.20 |

（仅显示前 6 行，共 23 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：g: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）；op: `PRIMARY`（type=eq_ref）；<derived4>: `<auto_key0>`（type=ref）；<derived3>: `<auto_key0>`（type=ref）；p: `PRIMARY`（type=eq_ref）；payment_record: `ix_payment_order_status`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Sort: op.operator_id, s.station_id  (actual time=0.436..0.439 rows=23 loops=1)`（完整计划见 `raw/`）。

#### Q03 当前停运计划覆盖设备（业务线 ①）

- 涉及关系数：4；语句特征：排序、筛选

```sql
SELECT x.outage_plan_id,s.station_id,s.name AS station_name,p.pile_id,g.gun_id,x.starts_at,x.ends_at
FROM equipment_outage_plan x JOIN station s ON s.station_id=x.station_id
JOIN charging_gun g ON g.station_id=x.station_id AND (x.gun_id IS NULL OR x.gun_id=g.gun_id)
JOIN charging_pile p ON p.pile_id=g.pile_id
WHERE x.status='SCHEDULED' AND x.starts_at<=CURRENT_TIMESTAMP AND x.ends_at>CURRENT_TIMESTAMP
ORDER BY s.station_id,x.outage_plan_id,g.gun_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：s: `PRIMARY`（type=eq_ref）；p: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: s.station_id, x.outage_plan_id, g.gun_id  (actual time=0.0606..0.0606 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q04 场站费率版本与日内时段（业务线 ①）

- 涉及关系数：3；语句特征：时间窗/时间计算、排序、筛选

```sql
SELECT s.station_id,s.name,r.rule_id,r.valid_from,r.valid_until,r.free_minutes,r.minimum_fee,
 b.band_id,b.starts_minute,b.ends_minute,b.label,b.energy_price,b.service_price,b.service_basis
FROM station s JOIN tariff_rule r ON r.station_id=s.station_id
JOIN tariff_band b ON b.rule_id=r.rule_id
WHERE r.valid_from<DATE(@period_end) AND r.valid_until>DATE(@period_start)
ORDER BY s.station_id,r.valid_from,b.starts_minute
```

- 运行结果：共 60 行。

| station_id | name | rule_id | valid_from | valid_until | free_minutes | minimum_fee | band_id | starts_minute | ends_minute | label | energy_price | service_price | service_basis |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 7200001 | B-FORMAL-v1-01 | 7200001 | 2026-01-01 | 2027-01-01 | 0 | 0.00 | 1 | 0 | 480 | VALLEY | 0.4000 | 0.2000 | KWH |
| 7200001 | B-FORMAL-v1-01 | 7200001 | 2026-01-01 | 2027-01-01 | 0 | 0.00 | 2 | 480 | 960 | FLAT | 0.7000 | 0.2000 | KWH |
| 7200001 | B-FORMAL-v1-01 | 7200001 | 2026-01-01 | 2027-01-01 | 0 | 0.00 | 3 | 960 | 1440 | PEAK | 1.2000 | 0.2000 | KWH |
| 7200002 | B-FORMAL-v1-02 | 7200002 | 2026-01-01 | 2027-01-01 | 0 | 0.00 | 4 | 0 | 480 | VALLEY | 0.4000 | 0.2000 | KWH |
| 7200002 | B-FORMAL-v1-02 | 7200002 | 2026-01-01 | 2027-01-01 | 0 | 0.00 | 5 | 480 | 960 | FLAT | 0.7000 | 0.2000 | KWH |
| 7200002 | B-FORMAL-v1-02 | 7200002 | 2026-01-01 | 2027-01-01 | 0 | 0.00 | 6 | 960 | 1440 | PEAK | 1.2000 | 0.2000 | KWH |

（仅显示前 6 行，共 60 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：s: `PRIMARY`（type=eq_ref）；b: `uq_band_rule_start`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: s.station_id, r.valid_from, b.starts_minute  (actual time=0.372..0.379 rows=60 loops=1)`（完整计划见 `raw/`）。

#### Q05 异常复核订单与最后可信读数（业务线 ②）

- 涉及关系数：4；语句特征：聚合、子查询、外连接、排序、筛选

```sql
SELECT o.order_id,s.station_id,s.name AS station_name,g.gun_id,o.starts_at,o.ends_at,o.review_reason,
 m.read_at AS last_read_at,m.cumulative_kwh AS last_cumulative_kwh
FROM charging_order o JOIN charging_gun g ON g.gun_id=o.gun_id
JOIN station s ON s.station_id=g.station_id
LEFT JOIN meter_reading m ON m.order_id=o.order_id AND m.read_at=(
 SELECT MAX(m2.read_at) FROM meter_reading m2 WHERE m2.order_id=o.order_id AND m2.read_at<=o.ends_at)
WHERE o.state='REVIEW' ORDER BY s.station_id,o.order_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：g: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）；m: `PRIMARY`（type=eq_ref）；m2: `PRIMARY`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: s.station_id, o.order_id  (actual time=0.06..0.06 rows=0 loops=1)`（完整计划见 `raw/`）。

### C ③⑦ 业务查询（`sql/C/06_business_queries.sql`）

#### Q01 station alarm pressure, latest sample and maintenance closure rate.（业务线 ③）

- 涉及关系数：5；语句特征：分组、聚合、外连接、时间窗/时间计算、排序、筛选

```sql
SELECT
    s.station_id,
    s.name AS station_name,
    a.alarm_level,
    COUNT(DISTINCT a.alarm_id) AS alarm_count,
    COUNT(DISTINCT CASE WHEN wo.work_order_status = 'CLOSED' THEN wo.work_order_id END)
        AS closed_work_order_count,
    MAX(t.collect_time) AS latest_sample_at
FROM alarm AS a
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
LEFT JOIN maintenance_work_order AS wo ON wo.alarm_id = a.alarm_id
LEFT JOIN device_telemetry AS t ON t.telemetry_id = a.source_telemetry_id
WHERE a.occur_time >= CURRENT_TIMESTAMP - INTERVAL 30 DAY
GROUP BY s.station_id, s.name, a.alarm_level
ORDER BY alarm_count DESC, s.station_id
```

- 运行结果：共 6 行。

| station_id | station_name | alarm_level | alarm_count | closed_work_order_count | latest_sample_at |
| --- | --- | --- | --- | --- | --- |
| 9101 | 测试场站一 | MEDIUM | 15 | 10 | 2026-12-02 11:16:04.462941 |
| 9101 | 测试场站一 | HIGH | 5 | 0 | 2026-12-02 00:16:04.462941 |
| 7200002 | B-FORMAL-v1-02 | MEDIUM | 4 | 8 | 2026-12-03 15:34:52.887290 |
| 7200022 | C接口验收场站-7a1e156debd4 | MEDIUM | 1 | 1 | 2026-12-17 08:00:00 |
| 7200023 | C接口验收场站-4aa56b358ffd | MEDIUM | 1 | 1 | 2026-12-17 08:00:00 |
| 7200024 | C接口验收场站-5f9bd1cc1b69 | MEDIUM | 1 | 1 | 2026-12-17 08:00:00 |

- 实际访问路径（`EXPLAIN`）：p: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）；wo: `ix_work_order_alarm_status`（type=ref）；t: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: alarm_count DESC, s.station_id  (actual time=0.207..0.208 rows=6 loops=1)`（完整计划见 `raw/`）。

#### Q02 maintenance response, repair and verification durations by work order.（业务线 ③）

- 涉及关系数：4；语句特征：时间窗/时间计算、排序、筛选

```sql
SELECT
    wo.work_order_id,
    wo.work_order_no,
    a.alarm_code,
    a.alarm_level,
    p.pile_id,
    s.name AS station_name,
    TIMESTAMPDIFF(MINUTE, wo.dispatch_time, wo.accept_time) AS dispatch_to_accept_min,
    TIMESTAMPDIFF(MINUTE, wo.accept_time, wo.arrive_time) AS accept_to_arrive_min,
    TIMESTAMPDIFF(MINUTE, wo.arrive_time, wo.repair_finish_time) AS repair_min,
    wo.work_order_status,
    wo.verify_result
FROM maintenance_work_order AS wo
JOIN alarm AS a ON a.alarm_id = wo.alarm_id
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
WHERE wo.dispatch_time >= CURRENT_TIMESTAMP - INTERVAL 90 DAY
ORDER BY wo.dispatch_time DESC, wo.work_order_id DESC
```

- 运行结果：共 34 行。

| work_order_id | work_order_no | alarm_code | alarm_level | pile_id | station_name | dispatch_to_accept_min | accept_to_arrive_min | repair_min | work_order_status | verify_result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 63 | CWO-f513085967cc48f4 | C_OPS_5f9bd1cc1b69 | MEDIUM | 7200029 | C接口验收场站-5f9bd1cc1b69 |  |  |  | CANCELLED | PENDING |
| 62 | COPS-WO-5f9bd1cc1b69 | C_OPS_5f9bd1cc1b69 | MEDIUM | 7200029 | C接口验收场站-5f9bd1cc1b69 | 0 | 0 | 0 | CLOSED | PASS |
| 60 | CWO-509974c4c8234e14 | C_OPS_4aa56b358ffd | MEDIUM | 7200028 | C接口验收场站-4aa56b358ffd |  |  |  | CANCELLED | PENDING |
| 59 | COPS-WO-4aa56b358ffd | C_OPS_4aa56b358ffd | MEDIUM | 7200028 | C接口验收场站-4aa56b358ffd | 0 | 0 | 0 | CLOSED | PASS |
| 58 | CWO-3aa2269d44574ae4 | C_OPS_7a1e156debd4 | MEDIUM | 7200027 | C接口验收场站-7a1e156debd4 |  |  |  | CANCELLED | PENDING |
| 57 | COPS-WO-7a1e156debd4 | C_OPS_7a1e156debd4 | MEDIUM | 7200027 | C接口验收场站-7a1e156debd4 | 0 | 0 | 0 | CLOSED | PASS |

（仅显示前 6 行，共 34 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：a: `PRIMARY`（type=eq_ref）；p: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Nested loop inner join  (cost=20.7 rows=35) (actual time=0.11..0.179 rows=34 loops=1)`（完整计划见 `raw/`）。

#### Q03 correlate abnormal telemetry, active alarms and open work orders per device.（业务线 ③）

- 涉及关系数：5；语句特征：分组、聚合、外连接、时间窗/时间计算、排序

```sql
SELECT
    p.pile_id,
    s.name AS station_name,
    COUNT(DISTINCT CASE WHEN t.quality_flag = 'ABNORMAL' THEN t.telemetry_id END)
        AS abnormal_samples_24h,
    COUNT(DISTINCT CASE WHEN a.alarm_status IN ('OPEN', 'ACKNOWLEDGED') THEN a.alarm_id END)
        AS active_alarms,
    COUNT(DISTINCT CASE
        WHEN wo.work_order_status NOT IN ('CLOSED', 'CANCELLED') THEN wo.work_order_id
    END) AS active_work_orders,
    MAX(t.module_temp) AS max_module_temp
FROM charging_pile AS p
JOIN station AS s ON s.station_id = p.station_id
LEFT JOIN device_telemetry_partitioned AS t
    ON t.pile_id = p.pile_id
   AND t.collect_time >= CURRENT_TIMESTAMP - INTERVAL 1 DAY
LEFT JOIN alarm AS a ON a.pile_id = p.pile_id
LEFT JOIN maintenance_work_order AS wo ON wo.alarm_id = a.alarm_id
GROUP BY p.pile_id, s.name
ORDER BY active_alarms DESC, abnormal_samples_24h DESC
```

- 运行结果：共 36 行。

| pile_id | station_name | abnormal_samples_24h | active_alarms | active_work_orders | max_module_temp |
| --- | --- | --- | --- | --- | --- |
| 9201 | 测试场站一 | 0 | 10 | 10 |  |
| 7200027 | C接口验收场站-7a1e156debd4 | 0 | 1 | 0 |  |
| 9203 | 测试场站二 | 0 | 0 | 0 |  |
| 9204 | 测试场站二 | 0 | 0 | 0 |  |
| 9205 | 测试场站三 | 0 | 0 | 0 |  |
| 9206 | 测试场站三 | 0 | 0 | 0 |  |

（仅显示前 6 行，共 36 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：s: `uq_station_operator_name`（type=index）；p: `ix_pile_station_warranty`（type=ref）；t: `PRIMARY`（type=range）；a: `ix_alarm_pile_status_time`（type=ref）；wo: `ix_work_order_alarm_status`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: active_alarms DESC, abnormal_samples_24h DESC  (actual time=0.648..0.65 rows=36 loops=1)`（完整计划见 `raw/`）。

#### Q04 unresolved parts and stock sufficiency for active repair work.（业务线 ⑦）

- 涉及关系数：8；语句特征：排序、筛选

```sql
SELECT
    wo.work_order_id,
    wo.work_order_no,
    a.alarm_code,
    s.name AS station_name,
    sp.part_code,
    sp.part_name,
    w.warehouse_name,
    wop.planned_qty,
    wop.issued_qty,
    wop.installed_qty,
    wop.returned_qty,
    wop.issued_qty - wop.installed_qty - wop.returned_qty AS unresolved_qty,
    i.quantity - i.locked_quantity AS available_qty
FROM work_order_part AS wop
JOIN maintenance_work_order AS wo ON wo.work_order_id = wop.work_order_id
JOIN alarm AS a ON a.alarm_id = wo.alarm_id
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
JOIN spare_part AS sp ON sp.spare_part_id = wop.spare_part_id
JOIN warehouse AS w ON w.warehouse_id = wop.warehouse_id
JOIN inventory AS i
    ON i.warehouse_id = wop.warehouse_id
   AND i.spare_part_id = wop.spare_part_id
WHERE wo.work_order_status NOT IN ('CLOSED', 'CANCELLED')
ORDER BY wo.dispatch_time, wo.work_order_id, sp.part_code
```

- 运行结果：共 10 行。

| work_order_id | work_order_no | alarm_code | station_name | part_code | part_name | warehouse_name | planned_qty | issued_qty | installed_qty | returned_qty | unresolved_qty | available_qty |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 20 | C-SEED-WO-0020 | SEED-020 | 测试场站一 | C-SEED-PART-0020 | C模块测试备件20 | C模块测试仓库20 | 2 | 0 | 0 | 0 | 0 | 20 |
| 19 | C-SEED-WO-0019 | SEED-019 | 测试场站一 | C-SEED-PART-0019 | C模块测试备件19 | C模块测试仓库19 | 2 | 0 | 0 | 0 | 0 | 20 |
| 18 | C-SEED-WO-0018 | SEED-018 | 测试场站一 | C-SEED-PART-0018 | C模块测试备件18 | C模块测试仓库18 | 2 | 0 | 0 | 0 | 0 | 20 |
| 17 | C-SEED-WO-0017 | SEED-017 | 测试场站一 | C-SEED-PART-0017 | C模块测试备件17 | C模块测试仓库17 | 2 | 0 | 0 | 0 | 0 | 20 |
| 16 | C-SEED-WO-0016 | SEED-016 | 测试场站一 | C-SEED-PART-0016 | C模块测试备件16 | C模块测试仓库16 | 2 | 0 | 0 | 0 | 0 | 20 |
| 15 | C-SEED-WO-0015 | SEED-015 | 测试场站一 | C-SEED-PART-0015 | C模块测试备件15 | C模块测试仓库15 | 2 | 0 | 0 | 0 | 0 | 20 |

（仅显示前 6 行，共 10 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：wo: `ix_work_order_alarm_status`（type=ref）；wop: `uq_work_order_part_source`（type=ref）；sp: `PRIMARY`（type=eq_ref）；w: `PRIMARY`（type=eq_ref）；i: `uq_inventory_warehouse_part`（type=eq_ref）；p: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: wo.dispatch_time, wo.work_order_id, sp.part_code  (actual time=0.428..0.429 rows=10 loops=1)`（完整计划见 `raw/`）。

#### Q05 inventory movement audit; positive values increase stock, negative values consume it.（业务线 ⑦）

- 涉及关系数：6；语句特征：分组、聚合、外连接、时间窗/时间计算、排序

```sql
SELECT
    w.warehouse_code,
    w.warehouse_name,
    sp.part_code,
    sp.part_name,
    i.quantity AS current_quantity,
    SUM(CASE WHEN it.transaction_type = 'RECEIPT' THEN it.quantity_change ELSE 0 END)
        AS received_30d,
    SUM(CASE WHEN it.transaction_type = 'ISSUE' THEN -it.quantity_change ELSE 0 END)
        AS issued_30d,
    SUM(CASE WHEN it.transaction_type = 'RETURN' THEN it.quantity_change ELSE 0 END)
        AS returned_30d,
    COUNT(DISTINCT wo.work_order_id) AS work_orders_using_part,
    SUM(CASE WHEN a.alarm_level IN ('HIGH', 'CRITICAL') THEN 1 ELSE 0 END)
        AS high_severity_movement_count
FROM inventory AS i
JOIN warehouse AS w ON w.warehouse_id = i.warehouse_id
JOIN spare_part AS sp ON sp.spare_part_id = i.spare_part_id
LEFT JOIN inventory_transaction AS it
    ON it.warehouse_id = i.warehouse_id
   AND it.spare_part_id = i.spare_part_id
   AND it.occurred_at >= CURRENT_TIMESTAMP - INTERVAL 30 DAY
LEFT JOIN maintenance_work_order AS wo ON wo.work_order_id = it.work_order_id
LEFT JOIN alarm AS a ON a.alarm_id = wo.alarm_id
GROUP BY
    w.warehouse_code, w.warehouse_name, sp.part_code, sp.part_name, i.quantity
ORDER BY issued_30d DESC, w.warehouse_code, sp.part_code
```

- 运行结果：共 30 行。

| warehouse_code | warehouse_name | part_code | part_name | current_quantity | received_30d | issued_30d | returned_30d | work_orders_using_part | high_severity_movement_count |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| COPS-WH-4aa56b358ffd | C接口验收仓 | COPS-PART-4aa56b358ffd | C接口验收备件 | 5 | 6 | 2 | 1 | 1 | 0 |
| COPS-WH-5f9bd1cc1b69 | C接口验收仓 | COPS-PART-5f9bd1cc1b69 | C接口验收备件 | 5 | 6 | 2 | 1 | 1 | 0 |
| COPS-WH-7a1e156debd4 | C接口验收仓 | COPS-PART-7a1e156debd4 | C接口验收备件 | 5 | 6 | 2 | 1 | 1 | 0 |
| RACE-201aa09f0bb0425e9eabbdd410f0269c | 并发验证仓库 | RACE-201aa09f0bb0425e9eabbdd410f0269c | 并发验证备件 | 1 | 1 | 1 | 1 | 1 | 0 |
| RACE-62b1f5c2486945138573228894a9de15 | 并发验证仓库 | RACE-62b1f5c2486945138573228894a9de15 | 并发验证备件 | 1 | 1 | 1 | 1 | 1 | 0 |
| RACE-aacc73b657654d56bd14083661f49593 | 并发验证仓库 | RACE-aacc73b657654d56bd14083661f49593 | 并发验证备件 | 1 | 1 | 1 | 1 | 1 | 0 |

（仅显示前 6 行，共 30 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：i: `uq_inventory_warehouse_part`（type=ref）；sp: `PRIMARY`（type=eq_ref）；it: `ix_inventory_txn_warehouse_part_time`（type=ref）；wo: `PRIMARY`（type=eq_ref）；a: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: issued_30d DESC, w.warehouse_code, sp.part_code  (actual time=0.526..0.53 rows=30 loops=1)`（完整计划见 `raw/`）。

#### Q06 maintenance consumption by station, alarm severity and spare part.（业务线 ⑦）

- 涉及关系数：6；语句特征：分组、聚合、排序

```sql
SELECT
    s.station_id,
    s.name AS station_name,
    a.alarm_level,
    sp.part_code,
    sp.part_name,
    SUM(wop.issued_qty) AS issued_quantity,
    SUM(wop.installed_qty) AS installed_quantity,
    SUM(wop.returned_qty) AS returned_quantity,
    SUM(wop.issued_qty - wop.installed_qty - wop.returned_qty) AS unresolved_quantity,
    COUNT(DISTINCT wo.work_order_id) AS work_order_count
FROM work_order_part AS wop
JOIN maintenance_work_order AS wo ON wo.work_order_id = wop.work_order_id
JOIN alarm AS a ON a.alarm_id = wo.alarm_id
JOIN charging_pile AS p ON p.pile_id = a.pile_id
JOIN station AS s ON s.station_id = p.station_id
JOIN spare_part AS sp ON sp.spare_part_id = wop.spare_part_id
GROUP BY s.station_id, s.name, a.alarm_level, sp.part_code, sp.part_name
ORDER BY issued_quantity DESC, s.station_id, sp.part_code
```

- 运行结果：共 27 行。

| station_id | station_name | alarm_level | part_code | part_name | issued_quantity | installed_quantity | returned_quantity | unresolved_quantity | work_order_count |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 7200022 | C接口验收场站-7a1e156debd4 | MEDIUM | COPS-PART-7a1e156debd4 | C接口验收备件 | 2 | 1 | 1 | 0 | 1 |
| 7200023 | C接口验收场站-4aa56b358ffd | MEDIUM | COPS-PART-4aa56b358ffd | C接口验收备件 | 2 | 1 | 1 | 0 | 1 |
| 7200024 | C接口验收场站-5f9bd1cc1b69 | MEDIUM | COPS-PART-5f9bd1cc1b69 | C接口验收备件 | 2 | 1 | 1 | 0 | 1 |
| 7200002 | B-FORMAL-v1-02 | MEDIUM | RACE-201aa09f0bb0425e9eabbdd410f0269c | 并发验证备件 | 1 | 0 | 1 | 0 | 2 |
| 7200002 | B-FORMAL-v1-02 | MEDIUM | RACE-62b1f5c2486945138573228894a9de15 | 并发验证备件 | 1 | 0 | 1 | 0 | 2 |
| 7200002 | B-FORMAL-v1-02 | MEDIUM | RACE-aacc73b657654d56bd14083661f49593 | 并发验证备件 | 1 | 0 | 1 | 0 | 2 |

（仅显示前 6 行，共 27 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：p: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）；wo: `ix_work_order_alarm_status`（type=ref）；wop: `uq_work_order_part_source`（type=ref）；sp: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: issued_quantity DESC, s.station_id, sp.part_code  (actual time=0.428..0.43 rows=27 loops=1)`（完整计划见 `raw/`）。

### D ④ 会员运营业务查询（`sql/D/04_membership_business_queries.sql`）

#### Q01 用户会员档案（业务线 ④）

- 涉及关系数：3；语句特征：分组、聚合、外连接、排序

```sql
SELECT
    u.user_id,
    u.real_name,
    u.real_name_status,
    u.user_status,
    ml.level_code,
    ml.level_name,
    u.balance,
    COUNT(v.vehicle_id) AS active_vehicle_count
FROM `user` AS u
JOIN membership_level AS ml
    ON ml.level_id = u.level_id
LEFT JOIN vehicle AS v
    ON v.user_id = u.user_id
   AND v.vehicle_status = 'ACTIVE'
GROUP BY
    u.user_id,
    u.real_name,
    u.real_name_status,
    u.user_status,
    ml.level_code,
    ml.level_name,
    u.balance
ORDER BY u.user_id
```

- 运行结果：共 20 行。

| user_id | real_name | real_name_status | user_status | level_code | level_name | balance | active_vehicle_count |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 10001 | 测试用户01 | VERIFIED | ACTIVE | TEST_LEVEL_01 | 测试等级01 | 10.00 | 1 |
| 10002 | 测试用户02 | VERIFIED | ACTIVE | TEST_LEVEL_02 | 测试等级02 | 20.00 | 1 |
| 10003 | 测试用户03 | VERIFIED | ACTIVE | TEST_LEVEL_03 | 测试等级03 | 30.00 | 1 |
| 10004 | 测试用户04 | VERIFIED | ACTIVE | TEST_LEVEL_04 | 测试等级04 | 40.00 | 1 |
| 10005 | 测试用户05 | PENDING | ACTIVE | TEST_LEVEL_05 | 测试等级05 | 50.00 | 1 |
| 10006 | 测试用户06 | VERIFIED | ACTIVE | TEST_LEVEL_06 | 测试等级06 | 60.00 | 1 |

（仅显示前 6 行，共 20 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：u: `idx_user_level_id`（type=ref）；v: `idx_vehicle_user_status`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: u.user_id, u.real_name, u.real_name_status, u.user_status, ml.level_code, ml.level_name, u.balance  (actual time=0.175..0.176 rows=20 loops=1)`（完整计划见 `raw/`）。

#### Q02 会员等级变更历史（业务线 ④）

- 涉及关系数：3；语句特征：排序

```sql
SELECT
    mr.membership_record_id,
    mr.user_id,
    u.real_name,
    ml.level_code,
    ml.level_name,
    mr.change_type,
    mr.effective_at,
    mr.change_reason
FROM membership_record AS mr
JOIN `user` AS u
    ON u.user_id = mr.user_id
JOIN membership_level AS ml
    ON ml.level_id = mr.level_id
ORDER BY mr.user_id, mr.effective_at DESC, mr.membership_record_id DESC
```

- 运行结果：共 20 行。

| membership_record_id | user_id | real_name | level_code | level_name | change_type | effective_at | change_reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 30001 | 10001 | 测试用户01 | TEST_LEVEL_01 | 测试等级01 | INITIAL | 2026-11-02 10:00:00 | 测试用户初始会员等级 |
| 30002 | 10002 | 测试用户02 | TEST_LEVEL_02 | 测试等级02 | INITIAL | 2026-11-03 10:00:00 | 测试用户初始会员等级 |
| 30003 | 10003 | 测试用户03 | TEST_LEVEL_03 | 测试等级03 | INITIAL | 2026-11-04 10:00:00 | 测试用户初始会员等级 |
| 30004 | 10004 | 测试用户04 | TEST_LEVEL_04 | 测试等级04 | INITIAL | 2026-11-05 10:00:00 | 测试用户初始会员等级 |
| 30005 | 10005 | 测试用户05 | TEST_LEVEL_05 | 测试等级05 | INITIAL | 2026-11-06 10:00:00 | 测试用户初始会员等级 |
| 30006 | 10006 | 测试用户06 | TEST_LEVEL_06 | 测试等级06 | INITIAL | 2026-11-07 10:00:00 | 测试用户初始会员等级 |

（仅显示前 6 行，共 20 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：ml: `PRIMARY`（type=eq_ref）；u: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Nested loop inner join  (cost=16.2 rows=20) (actual time=0.0556..0.102 rows=20 loops=1)`（完整计划见 `raw/`）。

#### Q03 企业车队概览（业务线 ④）

- 涉及关系数：3；语句特征：分组、聚合、外连接、排序

```sql
SELECT
    ec.enterprise_id,
    ec.enterprise_name,
    f.fleet_id,
    f.fleet_name,
    f.status AS fleet_status,
    COUNT(fv.fleet_vehicle_id) AS active_vehicle_count
FROM enterprise_customer AS ec
JOIN fleet AS f
    ON f.enterprise_id = ec.enterprise_id
LEFT JOIN fleet_vehicle AS fv
    ON fv.fleet_id = f.fleet_id
   AND fv.status = 'ACTIVE'
GROUP BY
    ec.enterprise_id,
    ec.enterprise_name,
    f.fleet_id,
    f.fleet_name,
    f.status
ORDER BY ec.enterprise_id, f.fleet_id
```

- 运行结果：共 20 行。

| enterprise_id | enterprise_name | fleet_id | fleet_name | fleet_status | active_vehicle_count |
| --- | --- | --- | --- | --- | --- |
| 50001 | 测试企业01 | 60001 | 测试车队01 | ACTIVE | 1 |
| 50002 | 测试企业02 | 60002 | 测试车队02 | ACTIVE | 1 |
| 50003 | 测试企业03 | 60003 | 测试车队03 | ACTIVE | 1 |
| 50004 | 测试企业04 | 60004 | 测试车队04 | ACTIVE | 1 |
| 50005 | 测试企业05 | 60005 | 测试车队05 | ACTIVE | 1 |
| 50006 | 测试企业06 | 60006 | 测试车队06 | ACTIVE | 1 |

（仅显示前 6 行，共 20 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：f: `uk_fleet_enterprise_name`（type=ref）；fv: `uk_fleet_vehicle_joined`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: ec.enterprise_id, f.fleet_id  (actual time=0.196..0.197 rows=20 loops=1)`（完整计划见 `raw/`）。

#### Q04 当前车队车辆明细（业务线 ④）

- 涉及关系数：4；语句特征：排序、筛选

```sql
SELECT
    f.fleet_id,
    f.fleet_name,
    fv.fleet_vehicle_id,
    v.vehicle_id,
    v.model,
    u.user_id,
    u.real_name AS vehicle_owner,
    fv.joined_at
FROM fleet_vehicle AS fv
JOIN fleet AS f
    ON f.fleet_id = fv.fleet_id
JOIN vehicle AS v
    ON v.vehicle_id = fv.vehicle_id
JOIN `user` AS u
    ON u.user_id = v.user_id
WHERE fv.status = 'ACTIVE'
ORDER BY f.fleet_id, fv.joined_at, v.vehicle_id
```

- 运行结果：共 20 行。

| fleet_id | fleet_name | fleet_vehicle_id | vehicle_id | model | user_id | vehicle_owner | joined_at |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 60001 | 测试车队01 | 70001 | 20001 | 测试车型01 | 10001 | 测试用户01 | 2026-11-02 08:00:00 |
| 60002 | 测试车队02 | 70002 | 20002 | 测试车型02 | 10002 | 测试用户02 | 2026-11-03 08:00:00 |
| 60003 | 测试车队03 | 70003 | 20003 | 测试车型03 | 10003 | 测试用户03 | 2026-11-04 08:00:00 |
| 60004 | 测试车队04 | 70004 | 20004 | 测试车型04 | 10004 | 测试用户04 | 2026-11-05 08:00:00 |
| 60005 | 测试车队05 | 70005 | 20005 | 测试车型05 | 10005 | 测试用户05 | 2026-11-06 08:00:00 |
| 60006 | 测试车队06 | 70006 | 20006 | 测试车型06 | 10006 | 测试用户06 | 2026-11-07 08:00:00 |

（仅显示前 6 行，共 20 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：f: `PRIMARY`（type=eq_ref）；v: `PRIMARY`（type=eq_ref）；u: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: f.fleet_id, fv.joined_at, v.vehicle_id  (actual time=0.132..0.133 rows=20 loops=1)`（完整计划见 `raw/`）。

#### Q05 额度设置明细（业务线 ④）

- 涉及关系数：4；语句特征：外连接、排序

```sql
SELECT
    qr.quota_record_id,
    qr.quota_scope,
    CASE qr.quota_scope
        WHEN 'ENTERPRISE' THEN ec.enterprise_name
        WHEN 'FLEET' THEN f.fleet_name
        WHEN 'VEHICLE' THEN CONCAT('vehicle_id=', v.vehicle_id, ', ', COALESCE(v.model, '未填写车型'))
    END AS quota_target,
    qr.quota_type,
    qr.quota_limit,
    qr.period_start,
    qr.period_end,
    qr.change_reason
FROM fleet_quota_record AS qr
LEFT JOIN enterprise_customer AS ec
    ON ec.enterprise_id = qr.enterprise_id
LEFT JOIN fleet AS f
    ON f.fleet_id = qr.fleet_id
LEFT JOIN vehicle AS v
    ON v.vehicle_id = qr.vehicle_id
ORDER BY qr.period_start DESC, qr.quota_record_id
```

- 运行结果：共 20 行。

| quota_record_id | quota_scope | quota_target | quota_type | quota_limit | period_start | period_end | change_reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 80001 | ENTERPRISE | 测试企业01 | AMOUNT | 1010.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 课程设计测试额度 |
| 80002 | FLEET | 测试车队02 | ENERGY | 510.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 课程设计测试额度 |
| 80003 | VEHICLE | vehicle_id=20003, 测试车型03 | ORDER_COUNT | 13.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 课程设计测试额度 |
| 80004 | ENTERPRISE | 测试企业04 | AMOUNT | 1040.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 课程设计测试额度 |
| 80005 | FLEET | 测试车队05 | ENERGY | 525.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 课程设计测试额度 |
| 80006 | VEHICLE | vehicle_id=20006, 测试车型06 | ORDER_COUNT | 16.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 课程设计测试额度 |

（仅显示前 6 行，共 20 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：ec: `PRIMARY`（type=eq_ref）；f: `PRIMARY`（type=eq_ref）；v: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Nested loop left join  (cost=23.2 rows=20) (actual time=0.0647..0.135 rows=20 loops=1)`（完整计划见 `raw/`）。

#### Q06 指定时点可用的全场通用活动（业务线 ④）

- 涉及关系数：1；语句特征：排序、筛选

```sql
SELECT
    p.promotion_id,
    p.promotion_name,
    p.discount_type,
    p.discount_value,
    p.minimum_spend,
    p.max_discount_amount,
    p.per_user_limit,
    p.valid_from,
    p.valid_to
FROM promotion AS p
WHERE p.status = 'ACTIVE'
  AND p.applicability_scope = 'ALL'
  AND @query_time >= p.valid_from
  AND @query_time < p.valid_to
ORDER BY p.promotion_id
```

- 运行结果：共 20 行。

| promotion_id | promotion_name | discount_type | discount_value | minimum_spend | max_discount_amount | per_user_limit | valid_from | valid_to |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 40001 | 测试优惠活动01 | FIXED | 6.0000 | 21.00 |  | 2 | 2026-11-01 00:00:00 | 2026-12-31 23:59:59 |
| 40002 | 测试优惠活动02 | PERCENTAGE | 0.8020 | 22.00 | 32.00 | 3 | 2026-11-01 00:00:00 | 2026-12-31 23:59:59 |
| 40003 | 测试优惠活动03 | FIXED | 8.0000 | 23.00 |  | 1 | 2026-11-01 00:00:00 | 2026-12-31 23:59:59 |
| 40004 | 测试优惠活动04 | PERCENTAGE | 0.8040 | 24.00 | 34.00 | 2 | 2026-11-01 00:00:00 | 2026-12-31 23:59:59 |
| 40005 | 测试优惠活动05 | FIXED | 10.0000 | 25.00 |  | 3 | 2026-11-01 00:00:00 | 2026-12-31 23:59:59 |
| 40006 | 测试优惠活动06 | PERCENTAGE | 0.8060 | 26.00 | 36.00 | 1 | 2026-11-01 00:00:00 | 2026-12-31 23:59:59 |

（仅显示前 6 行，共 20 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：p: `PRIMARY`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Filter: ((p.applicability_scope = 'ALL') and (p.`status` = 'ACTIVE') and (<cache>((@query_time)) >= p.valid_from) and (<cache>((@query_time)) < p.valid_to))  (cost=2.15 rows=1) (actual time=0.018..`（完整计划见 `raw/`）。

#### Q15 用户充电、支付、退款和优惠券使用历史（业务线 ④）

- 涉及关系数：10；语句特征：CTE、分组、聚合、子查询、外连接、排序、筛选

```sql
WITH successful_payment AS (
    SELECT order_id, SUM(amount) AS paid_amount
    FROM payment_record
    WHERE status = 'SUCCESS'
    GROUP BY order_id
),
successful_refund AS (
    SELECT pr.order_id, SUM(rr.amount) AS refund_amount
    FROM refund_record AS rr
    JOIN payment_record AS pr
        ON pr.payment_id = rr.payment_id
       AND pr.status = 'SUCCESS'
    GROUP BY pr.order_id
)
SELECT
    o.order_id,
    o.vehicle_id,
    v.model AS vehicle_model,
    s.station_id,
    s.name AS station_name,
    o.starts_at,
    o.ends_at,
    o.state,
    o.total_kwh,
    o.gross_amount,
    o.discount_amount,
    o.gross_amount - o.discount_amount AS payable_amount,
    COALESCE(sp.paid_amount, 0.00) AS paid_amount,
    COALESCE(sr.refund_amount, 0.00) AS refund_amount,
    COALESCE(sp.paid_amount, 0.00)
        - COALESCE(sr.refund_amount, 0.00) AS net_paid_amount,
    c.coupon_code,
    cr.redeemed_at AS coupon_redeemed_at
FROM charging_order AS o
JOIN vehicle AS v
    ON v.vehicle_id = o.vehicle_id
   AND v.user_id = o.user_id
JOIN charging_gun AS cg
    ON cg.gun_id = o.gun_id
JOIN station AS s
    ON s.station_id = cg.station_id
LEFT JOIN successful_payment AS sp
    ON sp.order_id = o.order_id
LEFT JOIN successful_refund AS sr
    ON sr.order_id = o.order_id
LEFT JOIN coupon_redemption AS cr
    ON cr.order_id = o.order_id
LEFT JOIN coupon AS c
    ON c.coupon_id = cr.coupon_id
WHERE o.user_id = @history_user_id
  AND o.starts_at >= @history_start
  AND o.starts_at < @history_end
ORDER BY o.starts_at DESC, o.order_id DESC
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：v: `idx_vehicle_user_status`（type=ref）；o: `fk_b_order_vehicle`（type=ref）；cg: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）；<derived2>: `<auto_key0>`（type=ref）；<derived3>: `<auto_key0>`（type=ref）；cr: `uk_redemption_order`（type=eq_ref）；c: `PRIMARY`（type=eq_ref）；pr: `PRIMARY`（type=eq_ref）；payment_record: `ix_payment_order_status`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Sort: o.starts_at DESC, o.order_id DESC  (actual time=0.0303..0.0303 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q16 用户当前余额与累计资金概览（业务线 ④）

- 涉及关系数：6；语句特征：CTE、分组、聚合、子查询、外连接、筛选

```sql
WITH order_funds AS (
    SELECT
        o.order_id,
        o.user_id,
        o.total_kwh,
        o.gross_amount,
        o.discount_amount,
        COALESCE(SUM(
            CASE WHEN pr.status = 'SUCCESS' THEN pr.amount ELSE 0 END
        ), 0.00) AS paid_amount
    FROM charging_order AS o
    LEFT JOIN payment_record AS pr
        ON pr.order_id = o.order_id
    WHERE o.user_id = @history_user_id
      AND o.state = 'BILLED'
    GROUP BY
        o.order_id,
        o.user_id,
        o.total_kwh,
        o.gross_amount,
        o.discount_amount
),
order_refunds AS (
    SELECT pr.order_id, SUM(rr.amount) AS refund_amount
    FROM refund_record AS rr
    JOIN payment_record AS pr
        ON pr.payment_id = rr.payment_id
       AND pr.status = 'SUCCESS'
    JOIN charging_order AS o
        ON o.order_id = pr.order_id
    WHERE o.user_id = @history_user_id
    GROUP BY pr.order_id
)
SELECT
    u.user_id,
    u.real_name,
    u.user_status,
    u.balance AS current_balance,
    COUNT(ofu.order_id) AS billed_order_count,
    COALESCE(SUM(ofu.total_kwh), 0.000) AS total_kwh,
    COALESCE(SUM(ofu.gross_amount), 0.00) AS gross_amount,
    COALESCE(SUM(ofu.discount_amount), 0.00) AS discount_amount,
    COALESCE(SUM(ofu.paid_amount), 0.00) AS paid_amount,
    COALESCE(SUM(orf.refund_amount), 0.00) AS refund_amount,
    COALESCE(SUM(ofu.paid_amount), 0.00)
        - COALESCE(SUM(orf.refund_amount), 0.00) AS net_paid_amount
FROM `user` AS u
LEFT JOIN order_funds AS ofu
    ON ofu.user_id = u.user_id
LEFT JOIN order_refunds AS orf
    ON orf.order_id = ofu.order_id
WHERE u.user_id = @history_user_id
GROUP BY u.user_id, u.real_name, u.user_status, u.balance
```

- 运行结果：共 1 行。

| user_id | real_name | user_status | current_balance | billed_order_count | total_kwh | gross_amount | discount_amount | paid_amount | refund_amount | net_paid_amount |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10001 | 测试用户01 | ACTIVE | 10.00 | 0 | 0.000 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

- 实际访问路径（`EXPLAIN`）：u: `PRIMARY`（type=const）；<derived3>: `<auto_key0>`（type=ref）；o: `ix_order_user_time`（type=ref）；pr: `ix_payment_order_status`（type=ref）；rr: `payment_id`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Group aggregate: sum(orf.refund_amount), sum(ofu.paid_amount), sum(orf.refund_amount), sum(ofu.paid_amount), sum(ofu.discount_amount), sum(ofu.gross_amount), sum(ofu.total_kwh), count(ofu.order_id)`（完整计划见 `raw/`）。

#### Q17 用户订单进入运营商结算和开票的追溯关系（业务线 ④）

- 涉及关系数：4；语句特征：外连接、排序、筛选

```sql
SELECT
    o.order_id,
    o.starts_at,
    o.total_kwh,
    sd.settlement_detail_id,
    ss.statement_no,
    ss.period_start,
    ss.period_end,
    ss.status AS settlement_status,
    sd.payable_amount AS order_settlement_amount,
    ir.invoice_number,
    ir.invoice_type,
    ir.invoice_amount,
    ir.status AS invoice_status,
    ir.issued_at
FROM charging_order AS o
LEFT JOIN settlement_detail AS sd
    ON sd.order_id = o.order_id
   AND sd.detail_type = 'ORDER'
LEFT JOIN settlement_statement AS ss
    ON ss.settlement_id = sd.settlement_id
LEFT JOIN invoice_record AS ir
    ON ir.settlement_id = ss.settlement_id
WHERE o.user_id = @history_user_id
ORDER BY o.starts_at DESC, o.order_id DESC, ir.invoice_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：o: `ix_order_user_time`（type=ref）；sd: `idx_detail_order_event`（type=ref）；ss: `PRIMARY`（type=eq_ref）；ir: `idx_invoice_settlement_status_time`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: o.starts_at DESC, o.order_id DESC, ir.invoice_id  (actual time=0.0346..0.0346 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q07 检查同一车辆是否同时属于多个有效车队（业务线 ④）

- 涉及关系数：1；语句特征：分组、分组后筛选、聚合、筛选

```sql
SELECT
    fv.vehicle_id,
    COUNT(*) AS active_fleet_count
FROM fleet_vehicle AS fv
WHERE fv.status = 'ACTIVE'
GROUP BY fv.vehicle_id
HAVING COUNT(*) > 1
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：fv: `idx_fleet_vehicle_vehicle_time`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Filter: (count(0) > 1)  (cost=2.45 rows=1.41) (actual time=0.0731..0.0731 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q08 检查用户当前等级是否与最新一条会员历史一致（业务线 ④）

- 涉及关系数：3；语句特征：CTE、子查询、外连接、排序

```sql
WITH ranked_membership AS (
    SELECT
        mr.user_id,
        mr.level_id,
        ROW_NUMBER() OVER (
            PARTITION BY mr.user_id
            ORDER BY mr.effective_at DESC, mr.membership_record_id DESC
        ) AS row_num
    FROM membership_record AS mr
)
SELECT
    u.user_id,
    u.level_id AS current_level_id,
    rm.level_id AS latest_history_level_id,
    IF(u.level_id <=> rm.level_id, 'MATCH', 'MISMATCH') AS result
FROM `user` AS u
LEFT JOIN ranked_membership AS rm
    ON rm.user_id = u.user_id
   AND rm.row_num = 1
ORDER BY u.user_id
```

- 运行结果：共 45 行。

| user_id | current_level_id | latest_history_level_id | result |
| --- | --- | --- | --- |
| 10001 | 1 | 1 | MATCH |
| 10002 | 2 | 2 | MATCH |
| 10003 | 3 | 3 | MATCH |
| 10004 | 4 | 4 | MATCH |
| 10005 | 5 | 5 | MATCH |
| 10006 | 6 | 6 | MATCH |

（仅显示前 6 行，共 45 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：u: `PRIMARY`（type=index）；<derived2>: `<auto_key0>`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Nested loop left join  (cost=115 rows=880) (actual time=0.106..0.141 rows=45 loops=1)`（完整计划见 `raw/`）。

#### Q09 业务查询后的只读验收摘要（业务线 ④）

- 涉及关系数：8；语句特征：聚合、子查询、筛选

```sql
SELECT
    (SELECT COUNT(*) FROM `user`) AS user_count,
    (SELECT COUNT(*) FROM vehicle) AS vehicle_count,
    (SELECT COUNT(*) FROM membership_record) AS membership_record_count,
    (SELECT COUNT(*) FROM promotion) AS promotion_count,
    (SELECT COUNT(*) FROM enterprise_customer) AS enterprise_count,
    (SELECT COUNT(*) FROM fleet) AS fleet_count,
    (SELECT COUNT(*) FROM fleet_vehicle WHERE status = 'ACTIVE') AS active_fleet_vehicle_count,
    (SELECT COUNT(*) FROM fleet_quota_record) AS quota_record_count
```

- 运行结果：共 1 行。

| user_count | vehicle_count | membership_record_count | promotion_count | enterprise_count | fleet_count | active_fleet_vehicle_count | quota_record_count |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 45 | 45 | 20 | 21 | 20 | 20 | 20 | 20 |

- 实际访问路径（`EXPLAIN`）：fleet_quota_record: `idx_quota_enterprise_period`（type=index）；fleet_vehicle: `idx_fleet_vehicle_fleet_status`（type=index）；fleet: `idx_fleet_status`（type=index）；enterprise_customer: `uk_enterprise_credit_code_hash`（type=index）；promotion: `idx_promotion_status_time`（type=index）；membership_record: `idx_membership_record_level`（type=index）；vehicle: `uk_vehicle_plate_hash`（type=index）；user: `idx_user_level_id`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Rows fetched before execution  (cost=0..0 rows=1) (actual time=400e-6..400e-6 rows=1 loops=1)`（完整计划见 `raw/`）。

#### Q10 企业车队月度充电明细（业务线 ④）

- 涉及关系数：12；语句特征：CTE、分组、聚合、子查询、外连接、排序、筛选

```sql
WITH successful_payment AS (
    SELECT
        order_id,
        SUM(amount) AS paid_amount
    FROM payment_record
    WHERE status = 'SUCCESS'
    GROUP BY order_id
),
successful_refund AS (
    SELECT
        pr.order_id,
        SUM(rr.amount) AS refund_amount
    FROM refund_record AS rr
    JOIN payment_record AS pr
        ON pr.payment_id = rr.payment_id
       AND pr.status = 'SUCCESS'
    GROUP BY pr.order_id
)
SELECT
    ec.enterprise_id,
    ec.enterprise_name,
    f.fleet_id,
    f.fleet_name,
    o.order_id,
    o.vehicle_id,
    v.model AS vehicle_model,
    u.user_id,
    u.real_name AS vehicle_owner,
    s.station_id,
    s.name AS station_name,
    o.starts_at,
    o.ends_at,
    o.confirmed_at,
    o.total_kwh,
    o.gross_amount,
    o.discount_amount,
    o.gross_amount - o.discount_amount AS payable_amount,
    COALESCE(sp.paid_amount, 0.00) AS paid_amount,
    COALESCE(sr.refund_amount, 0.00) AS refund_amount,
    COALESCE(sp.paid_amount, 0.00)
        - COALESCE(sr.refund_amount, 0.00) AS net_paid_amount
FROM fleet AS f
JOIN enterprise_customer AS ec
    ON ec.enterprise_id = f.enterprise_id
JOIN fleet_vehicle AS fv
    ON fv.fleet_id = f.fleet_id
JOIN charging_order AS o
    ON o.vehicle_id = fv.vehicle_id
   AND o.starts_at >= fv.joined_at
   AND (fv.left_at IS NULL OR o.starts_at < fv.left_at)
JOIN vehicle AS v
    ON v.vehicle_id = o.vehicle_id
JOIN `user` AS u
    ON u.user_id = o.user_id
JOIN charging_gun AS cg
    ON cg.gun_id = o.gun_id
JOIN station AS s
    ON s.station_id = cg.station_id
LEFT JOIN successful_payment AS sp
    ON sp.order_id = o.order_id
LEFT JOIN successful_refund AS sr
    ON sr.order_id = o.order_id
WHERE f.fleet_id = @fleet_id
  AND o.state = 'BILLED'
  AND o.confirmed_at >= @fleet_period_start
  AND o.confirmed_at < @fleet_period_end
ORDER BY o.confirmed_at, o.order_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：f: `PRIMARY`（type=const）；ec: `PRIMARY`（type=const）；fv: `uk_fleet_vehicle_joined`（type=ref）；v: `PRIMARY`（type=eq_ref）；o: `fk_b_order_vehicle`（type=ref）；u: `PRIMARY`（type=eq_ref）；cg: `PRIMARY`（type=eq_ref）；s: `PRIMARY`（type=eq_ref）；<derived2>: `<auto_key0>`（type=ref）；<derived3>: `<auto_key0>`（type=ref）；pr: `PRIMARY`（type=eq_ref）；payment_record: `ix_payment_order_status`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Sort: o.confirmed_at, o.order_id  (actual time=0.0375..0.0375 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q11 企业车队月度账单动态汇总（业务线 ④）

- 涉及关系数：8；语句特征：CTE、分组、聚合、子查询、外连接、筛选

```sql
WITH successful_payment AS (
    SELECT
        order_id,
        SUM(amount) AS paid_amount
    FROM payment_record
    WHERE status = 'SUCCESS'
    GROUP BY order_id
),
successful_refund AS (
    SELECT
        pr.order_id,
        SUM(rr.amount) AS refund_amount
    FROM refund_record AS rr
    JOIN payment_record AS pr
        ON pr.payment_id = rr.payment_id
       AND pr.status = 'SUCCESS'
    GROUP BY pr.order_id
)
SELECT
    ec.enterprise_id,
    ec.enterprise_name,
    f.fleet_id,
    f.fleet_name,
    @fleet_period_start AS period_start,
    @fleet_period_end AS period_end,
    COUNT(o.order_id) AS order_count,
    COUNT(DISTINCT o.vehicle_id) AS vehicle_count,
    COALESCE(SUM(o.total_kwh), 0.000) AS total_kwh,
    COALESCE(SUM(o.gross_amount), 0.00) AS gross_amount,
    COALESCE(SUM(o.discount_amount), 0.00) AS discount_amount,
    COALESCE(SUM(o.gross_amount - o.discount_amount), 0.00) AS payable_amount,
    COALESCE(SUM(sp.paid_amount), 0.00) AS paid_amount,
    COALESCE(SUM(sr.refund_amount), 0.00) AS refund_amount,
    COALESCE(SUM(sp.paid_amount), 0.00)
        - COALESCE(SUM(sr.refund_amount), 0.00) AS net_paid_amount
FROM fleet AS f
JOIN enterprise_customer AS ec
    ON ec.enterprise_id = f.enterprise_id
LEFT JOIN fleet_vehicle AS fv
    ON fv.fleet_id = f.fleet_id
LEFT JOIN charging_order AS o
    ON o.vehicle_id = fv.vehicle_id
   AND o.starts_at >= fv.joined_at
   AND (fv.left_at IS NULL OR o.starts_at < fv.left_at)
   AND o.state = 'BILLED'
   AND o.confirmed_at >= @fleet_period_start
   AND o.confirmed_at < @fleet_period_end
LEFT JOIN successful_payment AS sp
    ON sp.order_id = o.order_id
LEFT JOIN successful_refund AS sr
    ON sr.order_id = o.order_id
WHERE f.fleet_id = @fleet_id
GROUP BY
    ec.enterprise_id,
    ec.enterprise_name,
    f.fleet_id,
    f.fleet_name
```

- 运行结果：共 1 行。

| enterprise_id | enterprise_name | fleet_id | fleet_name | period_start | period_end | order_count | vehicle_count | total_kwh | gross_amount | discount_amount | payable_amount | paid_amount | refund_amount | net_paid_amount |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 50001 | 测试企业01 | 60001 | 测试车队01 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 0 | 0 | 0.000 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

- 实际访问路径（`EXPLAIN`）：f: `PRIMARY`（type=const）；ec: `PRIMARY`（type=const）；fv: `uk_fleet_vehicle_joined`（type=ref）；o: `fk_b_order_vehicle`（type=ref）；<derived2>: `<auto_key0>`（type=ref）；<derived3>: `<auto_key0>`（type=ref）；pr: `PRIMARY`（type=eq_ref）；payment_record: `ix_payment_order_status`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Group aggregate: sum(sr.refund_amount), sum(sp.paid_amount), sum(sr.refund_amount), sum(sp.paid_amount), sum((o.gross_amount - o.discount_amount)), sum(o.discount_amount), sum(o.gross_amount), sum(`（完整计划见 `raw/`）。

#### Q12 企业、车队或车辆额度使用情况（业务线 ④）

- 涉及关系数：6；语句特征：CTE、分组、聚合、子查询、外连接、排序

```sql
WITH quota_orders AS (
    SELECT
        qr.quota_record_id,
        o.order_id,
        o.total_kwh,
        o.gross_amount - o.discount_amount AS payable_amount
    FROM fleet_quota_record AS qr
    JOIN charging_order AS o
        ON qr.quota_scope = 'VEHICLE'
       AND o.vehicle_id = qr.vehicle_id
       AND o.state = 'BILLED'
       AND o.confirmed_at >= qr.period_start
       AND o.confirmed_at < qr.period_end
    UNION ALL
    SELECT
        qr.quota_record_id,
        o.order_id,
        o.total_kwh,
        o.gross_amount - o.discount_amount AS payable_amount
    FROM fleet_quota_record AS qr
    JOIN fleet_vehicle AS fv
        ON qr.quota_scope = 'FLEET'
       AND fv.fleet_id = qr.fleet_id
    JOIN charging_order AS o
        ON o.vehicle_id = fv.vehicle_id
       AND o.starts_at >= fv.joined_at
       AND (fv.left_at IS NULL OR o.starts_at < fv.left_at)
       AND o.state = 'BILLED'
       AND o.confirmed_at >= qr.period_start
       AND o.confirmed_at < qr.period_end
    UNION ALL
    SELECT
        qr.quota_record_id,
        o.order_id,
        o.total_kwh,
        o.gross_amount - o.discount_amount AS payable_amount
    FROM fleet_quota_record AS qr
    JOIN fleet AS f
        ON qr.quota_scope = 'ENTERPRISE'
       AND f.enterprise_id = qr.enterprise_id
    JOIN fleet_vehicle AS fv
        ON fv.fleet_id = f.fleet_id
    JOIN charging_order AS o
        ON o.vehicle_id = fv.vehicle_id
       AND o.starts_at >= fv.joined_at
       AND (fv.left_at IS NULL OR o.starts_at < fv.left_at)
       AND o.state = 'BILLED'
       AND o.confirmed_at >= qr.period_start
       AND o.confirmed_at < qr.period_end
),
aggregated_usage AS (
    SELECT
        quota_record_id,
        COUNT(*) AS order_count,
        SUM(total_kwh) AS energy_used,
        SUM(payable_amount) AS amount_used
    FROM quota_orders
    GROUP BY quota_record_id
)
SELECT
    qr.quota_record_id,
    qr.quota_scope,
    qr.enterprise_id,
    qr.fleet_id,
    qr.vehicle_id,
    qr.quota_type,
    qr.quota_limit,
    qr.period_start,
    qr.period_end,
    CASE qr.quota_type
        WHEN 'AMOUNT' THEN COALESCE(au.amount_used, 0.00)
        WHEN 'ENERGY' THEN COALESCE(au.energy_used, 0.000)
        WHEN 'ORDER_COUNT' THEN COALESCE(au.order_count, 0)
    END AS used_value,
    GREATEST(
        qr.quota_limit - CASE qr.quota_type
            WHEN 'AMOUNT' THEN COALESCE(au.amount_used, 0.00)
            WHEN 'ENERGY' THEN COALESCE(au.energy_used, 0.000)
            WHEN 'ORDER_COUNT' THEN COALESCE(au.order_count, 0)
        END,
        0
    ) AS remaining_value,
    CASE
        WHEN CASE qr.quota_type
            WHEN 'AMOUNT' THEN COALESCE(au.amount_used, 0.00)
            WHEN 'ENERGY' THEN COALESCE(au.energy_used, 0.000)
            WHEN 'ORDER_COUNT' THEN COALESCE(au.order_count, 0)
        END > qr.quota_limit
        THEN 'EXCEEDED'
        ELSE 'WITHIN_LIMIT'
    END AS quota_status
FROM fleet_quota_record AS qr
LEFT JOIN aggregated_usage AS au
    ON au.quota_record_id = qr.quota_record_id
ORDER BY qr.period_start DESC, qr.quota_record_id
```

- 运行结果：共 20 行。

| quota_record_id | quota_scope | enterprise_id | fleet_id | vehicle_id | quota_type | quota_limit | period_start | period_end | used_value | remaining_value | quota_status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 80001 | ENTERPRISE | 50001 |  |  | AMOUNT | 1010.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 0.00 | 1010.000 | WITHIN_LIMIT |
| 80002 | FLEET |  | 60002 |  | ENERGY | 510.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 0.000 | 510.000 | WITHIN_LIMIT |
| 80003 | VEHICLE |  |  | 20003 | ORDER_COUNT | 13.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 0 | 13.000 | WITHIN_LIMIT |
| 80004 | ENTERPRISE | 50004 |  |  | AMOUNT | 1040.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 0.00 | 1040.000 | WITHIN_LIMIT |
| 80005 | FLEET |  | 60005 |  | ENERGY | 525.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 0.000 | 525.000 | WITHIN_LIMIT |
| 80006 | VEHICLE |  |  | 20006 | ORDER_COUNT | 16.00 | 2026-11-01 00:00:00 | 2026-12-01 00:00:00 | 0 | 16.000 | WITHIN_LIMIT |

（仅显示前 6 行，共 20 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：<derived2>: `<auto_key0>`（type=ref）；o: `fk_b_order_vehicle`（type=ref）；fv: `uk_fleet_vehicle_joined`（type=ref）；f: `uk_fleet_enterprise_name`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Nested loop left join  (cost=12.2 rows=0) (actual time=0.276..0.29 rows=20 loops=1)`（完整计划见 `raw/`）。

#### Q13 按会员等级、实名状态和注册时段筛选定向发券人群（业务线 ④）

- 涉及关系数：2；语句特征：外连接、排序、筛选

```sql
SELECT
    u.user_id,
    u.real_name,
    u.real_name_status,
    u.registered_at,
    ml.level_code,
    ml.level_name
FROM `user` AS u
LEFT JOIN membership_level AS ml
    ON ml.level_id = u.level_id
WHERE u.user_status = 'ACTIVE'
  AND u.real_name_status = 'VERIFIED'
  AND u.level_id = @target_level_id
  AND u.registered_at >= @registered_start
  AND u.registered_at < @registered_end
ORDER BY u.registered_at, u.user_id
```

- 运行结果：共 1 行。

| user_id | real_name | real_name_status | registered_at | level_code | level_name |
| --- | --- | --- | --- | --- | --- |
| 10001 | 测试用户01 | VERIFIED | 2026-11-02 09:00:00 | TEST_LEVEL_01 | 测试等级01 |

- 实际访问路径（`EXPLAIN`）：u: `idx_user_level_id`（type=ref）；ml: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Nested loop left join  (cost=0.368 rows=1) (actual time=0.0224..0.0226 rows=1 loops=1)`（完整计划见 `raw/`）。

#### Q14 优惠活动发放量、核销量、核销率和实际优惠金额（业务线 ④）

- 涉及关系数：3；语句特征：分组、聚合、外连接、排序

```sql
SELECT
    p.promotion_id,
    p.promotion_name,
    COUNT(DISTINCT c.coupon_id) AS issued_count,
    COUNT(DISTINCT cr.redemption_id) AS redeemed_count,
    CASE
        WHEN COUNT(DISTINCT c.coupon_id) = 0 THEN 0.0000
        ELSE ROUND(
            COUNT(DISTINCT cr.redemption_id)
            / COUNT(DISTINCT c.coupon_id),
            4
        )
    END AS redemption_rate,
    COALESCE(SUM(cr.discount_amount), 0.00) AS total_discount_amount
FROM promotion AS p
LEFT JOIN coupon AS c
    ON c.promotion_id = p.promotion_id
LEFT JOIN coupon_redemption AS cr
    ON cr.coupon_id = c.coupon_id
GROUP BY p.promotion_id, p.promotion_name
ORDER BY p.promotion_id
```

- 运行结果：共 21 行。

| promotion_id | promotion_name | issued_count | redeemed_count | redemption_rate | total_discount_amount |
| --- | --- | --- | --- | --- | --- |
| 40001 | 测试优惠活动01 | 0 | 0 | 0.0000 | 0.00 |
| 40002 | 测试优惠活动02 | 0 | 0 | 0.0000 | 0.00 |
| 40003 | 测试优惠活动03 | 0 | 0 | 0.0000 | 0.00 |
| 40004 | 测试优惠活动04 | 0 | 0 | 0.0000 | 0.00 |
| 40005 | 测试优惠活动05 | 0 | 0 | 0.0000 | 0.00 |
| 40006 | 测试优惠活动06 | 0 | 0 | 0.0000 | 0.00 |

（仅显示前 6 行，共 21 行，完整结果见 `raw/`。）

- 实际访问路径（`EXPLAIN`）：c: `idx_coupon_promotion`（type=ref）；cr: `uk_redemption_coupon`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Group aggregate: sum(cr.discount_amount), count(distinct c.coupon_id), count(distinct cr.redemption_id), count(distinct c.coupon_id), count(distinct c.coupon_id), count(distinct cr.redemption_id)  `（完整计划见 `raw/`）。

### D ⑤ 结算对账业务查询（`sql/D/05_settlement_business_queries.sql`）

#### Q01 运营商—场站—账期结算汇总（业务线 ⑤）

- 涉及关系数：4；语句特征：分组、聚合、外连接、排序

```sql
SELECT
    op.operator_id,
    op.name AS operator_name,
    st.station_id,
    st.name AS station_name,
    ss.statement_no,
    ss.period_start,
    ss.period_end,
    ss.status,
    COUNT(sd.settlement_detail_id) AS detail_count,
    SUM(sd.detail_type = 'ORDER') AS order_detail_count,
    SUM(sd.detail_type = 'REFUND_ADJUSTMENT') AS refund_detail_count,
    ss.total_kwh,
    ss.total_electricity_fee,
    ss.total_service_fee,
    ss.total_refund_amount,
    ss.total_adjustment_amount,
    ss.payable_amount,
    CASE
        WHEN ss.payable_amount > 0 THEN 'PLATFORM_PAYS_OPERATOR'
        WHEN ss.payable_amount < 0 THEN 'OPERATOR_RETURNS_OR_CARRIES'
        ELSE 'SETTLED_ZERO'
    END AS settlement_direction
FROM settlement_statement AS ss
JOIN `operator` AS op
  ON op.operator_id = ss.operator_id
JOIN station AS st
  ON st.station_id = ss.station_id
LEFT JOIN settlement_detail AS sd
  ON sd.settlement_id = ss.settlement_id
GROUP BY
    op.operator_id,
    op.name,
    st.station_id,
    st.name,
    ss.settlement_id,
    ss.statement_no,
    ss.period_start,
    ss.period_end,
    ss.status,
    ss.total_kwh,
    ss.total_electricity_fee,
    ss.total_service_fee,
    ss.total_refund_amount,
    ss.total_adjustment_amount,
    ss.payable_amount
ORDER BY ss.period_start, op.operator_id, st.station_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：sd: `idx_detail_statement_type_event`（type=ref）；op: `PRIMARY`（type=eq_ref）；st: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: ss.period_start, op.operator_id, st.station_id  (actual time=0.0256..0.0256 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q02 基础订单逐单结算与用户车辆追溯（业务线 ⑤）

- 涉及关系数：6；语句特征：排序、筛选

```sql
SELECT
    ss.statement_no,
    st.station_id,
    st.name AS station_name,
    sd.settlement_detail_id,
    o.order_id,
    u.user_id,
    u.user_status,
    v.vehicle_id,
    v.model AS vehicle_model,
    o.starts_at,
    o.ends_at,
    o.total_kwh AS order_kwh,
    o.gross_amount,
    o.discount_amount,
    sd.electricity_fee,
    sd.service_fee,
    sd.electricity_share_amount,
    sd.service_share_amount,
    sd.platform_service_fee,
    sd.payable_amount AS settlement_payable_amount
FROM settlement_detail AS sd
JOIN settlement_statement AS ss
  ON ss.settlement_id = sd.settlement_id
JOIN station AS st
  ON st.station_id = ss.station_id
JOIN charging_order AS o
  ON o.order_id = sd.order_id
JOIN `user` AS u
  ON u.user_id = o.user_id
JOIN vehicle AS v
  ON v.vehicle_id = o.vehicle_id
WHERE sd.detail_type = 'ORDER'
ORDER BY ss.statement_no, o.order_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：ss: `PRIMARY`（type=eq_ref）；st: `PRIMARY`（type=eq_ref）；o: `PRIMARY`（type=eq_ref）；u: `PRIMARY`（type=eq_ref）；v: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: ss.statement_no, o.order_id  (actual time=0.0188..0.0188 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q03 跨期退款调整的完整追溯链（业务线 ⑤）

- 涉及关系数：5；语句特征：排序、筛选

```sql
SELECT
    refund_statement.statement_no AS refund_statement_no,
    refund_statement.period_start AS refund_period_start,
    refund_statement.period_end AS refund_period_end,
    original_statement.statement_no AS original_statement_no,
    original_statement.period_start AS original_period_start,
    original_statement.period_end AS original_period_end,
    refund_detail.order_id,
    refund_detail.refund_id,
    refund_record.refund_ref,
    refund_record.occurred_at AS refunded_at,
    refund_record.amount AS payment_refund_amount,
    original_detail.payable_amount AS original_settlement_amount,
    refund_detail.refund_amount,
    refund_detail.adjustment_amount,
    refund_detail.payable_amount AS settlement_reversal_amount,
    payment.payment_id,
    payment.trade_ref,
    charging_order.gross_amount,
    charging_order.discount_amount
FROM settlement_detail AS refund_detail
JOIN settlement_statement AS refund_statement
  ON refund_statement.settlement_id = refund_detail.settlement_id
JOIN settlement_detail AS original_detail
  ON original_detail.settlement_detail_id = refund_detail.original_detail_id
JOIN settlement_statement AS original_statement
  ON original_statement.settlement_id = original_detail.settlement_id
JOIN refund_record
  ON refund_record.refund_id = refund_detail.refund_id
JOIN payment_record AS payment
  ON payment.payment_id = refund_record.payment_id
JOIN charging_order
  ON charging_order.order_id = refund_detail.order_id
WHERE refund_detail.detail_type = 'REFUND_ADJUSTMENT'
ORDER BY refund_record.occurred_at, refund_detail.refund_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：refund_statement: `PRIMARY`（type=eq_ref）；original_detail: `PRIMARY`（type=eq_ref）；original_statement: `PRIMARY`（type=eq_ref）；refund_record: `PRIMARY`（type=eq_ref）；charging_order: `PRIMARY`（type=eq_ref）；payment: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: refund_record.occurred_at, refund_detail.refund_id  (actual time=0.0339..0.0339 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q04 待应用调整的双方确认差异（业务线 ⑤）

- 涉及关系数：6；语句特征：CTE、子查询、排序、筛选

```sql
WITH ranked_confirmation AS (
    SELECT
        rc.confirmation_id,
        rc.difference_id,
        rc.confirming_party,
        rc.confirmation_result,
        rc.confirmed_at,
        ROW_NUMBER() OVER (
            PARTITION BY rc.difference_id, rc.confirming_party
            ORDER BY rc.confirmation_id DESC
        ) AS row_num
    FROM reconciliation_confirmation AS rc
)
SELECT
    rd.difference_id,
    ss.statement_no,
    op.operator_id,
    op.name AS operator_name,
    st.station_id,
    st.name AS station_name,
    rd.order_id,
    rd.difference_type,
    rd.expected_value,
    rd.actual_value,
    rd.difference_value,
    rd.difference_unit,
    rd.status,
    platform_confirmation.confirmation_result AS platform_result,
    platform_confirmation.confirmed_at AS platform_confirmed_at,
    operator_confirmation.confirmation_result AS operator_result,
    operator_confirmation.confirmed_at AS operator_confirmed_at,
    'CREATE_ADJUSTMENT' AS next_action
FROM reconciliation_difference AS rd
JOIN settlement_statement AS ss
  ON ss.settlement_id = rd.settlement_id
JOIN `operator` AS op
  ON op.operator_id = ss.operator_id
JOIN station AS st
  ON st.station_id = ss.station_id
JOIN ranked_confirmation AS platform_confirmation
  ON platform_confirmation.difference_id = rd.difference_id
 AND platform_confirmation.confirming_party = 'PLATFORM'
 AND platform_confirmation.row_num = 1
JOIN ranked_confirmation AS operator_confirmation
  ON operator_confirmation.difference_id = rd.difference_id
 AND operator_confirmation.confirming_party = 'OPERATOR'
 AND operator_confirmation.row_num = 1
WHERE rd.status = 'CONFIRMED'
  AND platform_confirmation.confirmation_result = 'AGREE'
  AND operator_confirmation.confirmation_result = 'AGREE'
  AND rd.adjustment_detail_id IS NULL
ORDER BY rd.discovered_at, rd.difference_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：rd: `uk_difference_adjustment_detail`（type=ref）；ss: `PRIMARY`（type=eq_ref）；op: `PRIMARY`（type=eq_ref）；st: `PRIMARY`（type=eq_ref）；<derived2>: `<auto_key0>`（type=ref）

- `EXPLAIN ANALYZE` 首行：`-> Nested loop inner join  (cost=3.85 rows=1) (actual time=0.0182..0.0182 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q05 普通票—红字票链路与净开票额（业务线 ⑤）

- 涉及关系数：4；语句特征：外连接、排序、筛选

```sql
SELECT
    ss.statement_no,
    op.name AS operator_name,
    st.name AS station_name,
    ss.payable_amount,
    normal_invoice.invoice_id AS normal_invoice_id,
    normal_invoice.invoice_number AS normal_invoice_number,
    normal_invoice.invoice_amount AS normal_invoice_amount,
    normal_invoice.status AS normal_invoice_status,
    red_invoice.invoice_id AS red_invoice_id,
    red_invoice.invoice_number AS red_invoice_number,
    red_invoice.invoice_amount AS red_invoice_amount,
    red_invoice.status AS red_invoice_status,
    normal_invoice.invoice_amount
      - COALESCE(red_invoice.invoice_amount, 0.00) AS net_invoice_amount,
    GREATEST(
        ss.payable_amount
        - normal_invoice.invoice_amount
        + COALESCE(red_invoice.invoice_amount, 0.00),
        0.00
    ) AS remaining_invoice_amount
FROM invoice_record AS normal_invoice
JOIN settlement_statement AS ss
  ON ss.settlement_id = normal_invoice.settlement_id
JOIN `operator` AS op
  ON op.operator_id = ss.operator_id
JOIN station AS st
  ON st.station_id = ss.station_id
LEFT JOIN invoice_record AS red_invoice
  ON red_invoice.original_invoice_id = normal_invoice.invoice_id
 AND red_invoice.invoice_type = 'RED_LETTER'
 AND red_invoice.status = 'ISSUED'
WHERE normal_invoice.invoice_type = 'NORMAL'
  AND normal_invoice.status IN ('ISSUED', 'RED_FLUSHED')
ORDER BY ss.statement_no, normal_invoice.invoice_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：ss: `PRIMARY`（type=eq_ref）；red_invoice: `idx_invoice_original`（type=ref）；op: `PRIMARY`（type=eq_ref）；st: `PRIMARY`（type=eq_ref）

- `EXPLAIN ANALYZE` 首行：`-> Sort: ss.statement_no, normal_invoice.invoice_id  (actual time=0.0227..0.0227 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q06 订单资金与结算金额复核（业务线 ⑤）

- 涉及关系数：8；语句特征：CTE、分组、聚合、子查询、外连接、排序、筛选

```sql
WITH successful_payment AS (
    SELECT
        pr.order_id,
        SUM(pr.amount) AS successful_paid_amount
    FROM payment_record AS pr
    WHERE pr.status = 'SUCCESS'
    GROUP BY pr.order_id
), successful_refund AS (
    SELECT
        pr.order_id,
        SUM(rr.amount) AS refunded_amount
    FROM refund_record AS rr
    JOIN payment_record AS pr
      ON pr.payment_id = rr.payment_id
     AND pr.status = 'SUCCESS'
    GROUP BY pr.order_id
)
SELECT
    ss.statement_no,
    st.station_id,
    st.name AS station_name,
    o.order_id,
    o.gross_amount,
    o.discount_amount,
    o.gross_amount - o.discount_amount AS order_payable_amount,
    COALESCE(sp.successful_paid_amount, 0.00) AS successful_paid_amount,
    COALESCE(sr.refunded_amount, 0.00) AS refunded_amount,
    COALESCE(sp.successful_paid_amount, 0.00)
      - COALESCE(sr.refunded_amount, 0.00) AS net_received_amount,
    sd.payable_amount AS original_settlement_amount,
    COALESCE(refund_adjustment.refund_settlement_amount, 0.00)
        AS later_refund_settlement_amount,
    sd.payable_amount
      + COALESCE(refund_adjustment.refund_settlement_amount, 0.00)
        AS settlement_amount_after_refund
FROM settlement_detail AS sd
JOIN settlement_statement AS ss
  ON ss.settlement_id = sd.settlement_id
JOIN station AS st
  ON st.station_id = ss.station_id
JOIN charging_order AS o
  ON o.order_id = sd.order_id
LEFT JOIN successful_payment AS sp
  ON sp.order_id = o.order_id
LEFT JOIN successful_refund AS sr
  ON sr.order_id = o.order_id
LEFT JOIN (
    SELECT
        original_detail_id,
        SUM(payable_amount) AS refund_settlement_amount
    FROM settlement_detail
    WHERE detail_type = 'REFUND_ADJUSTMENT'
    GROUP BY original_detail_id
) AS refund_adjustment
  ON refund_adjustment.original_detail_id = sd.settlement_detail_id
WHERE sd.detail_type = 'ORDER'
ORDER BY ss.statement_no, o.order_id
```

- 运行结果：0 行（主库无该业务线种子数据）。

- 实际访问路径（`EXPLAIN`）：ss: `PRIMARY`（type=eq_ref）；st: `PRIMARY`（type=eq_ref）；o: `PRIMARY`（type=eq_ref）；<derived2>: `<auto_key0>`（type=ref）；<derived3>: `<auto_key0>`（type=ref）；settlement_detail: `idx_detail_original`（type=index）；pr: `PRIMARY`（type=eq_ref）；pr: `ix_payment_order_status`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Sort: ss.statement_no, o.order_id  (actual time=0.0357..0.0357 rows=0 loops=1)`（完整计划见 `raw/`）。

#### Q07 业务查询验收摘要。正式种子下所有结果均应 PASS（业务线 ⑤）

- 涉及关系数：4；语句特征：聚合、子查询、筛选

```sql
SELECT
    'Q07 settlement_business_query_summary' AS check_item,
    (SELECT COUNT(*) FROM settlement_statement) AS statement_count,
    (SELECT COUNT(*) FROM settlement_detail WHERE detail_type = 'ORDER')
        AS order_detail_count,
    (SELECT COUNT(*) FROM settlement_detail WHERE detail_type = 'REFUND_ADJUSTMENT')
        AS refund_detail_count,
    (SELECT COUNT(*) FROM v_reconciliation_pending WHERE next_action = 'CREATE_ADJUSTMENT')
        AS adjustment_queue_count,
    (SELECT COUNT(*) FROM invoice_record WHERE invoice_type = 'RED_LETTER')
        AS red_invoice_count,
    IF(
        (SELECT COUNT(*) FROM settlement_statement) = 40
        AND (SELECT COUNT(*) FROM settlement_detail WHERE detail_type = 'ORDER') = 40
        AND (SELECT COUNT(*) FROM settlement_detail WHERE detail_type = 'REFUND_ADJUSTMENT') = 20
        AND (SELECT COUNT(*) FROM v_reconciliation_pending WHERE next_action = 'CREATE_ADJUSTMENT') = 20
        AND (SELECT COUNT(*) FROM invoice_record WHERE invoice_type = 'RED_LETTER') = 20,
        'PASS',
        'FAIL'
    ) AS result
```

- 运行结果：共 1 行。

| check_item | statement_count | order_detail_count | refund_detail_count | adjustment_queue_count | red_invoice_count | result |
| --- | --- | --- | --- | --- | --- | --- |
| Q07 settlement_business_query_summary | 0 | 0 | 0 | 0 | 0 | FAIL |

- 实际访问路径（`EXPLAIN`）：ss: `idx_settlement_station_period`（type=index）；rd: `idx_difference_statement_status_time`（type=ref）；platform_confirmation: `idx_confirmation_difference_party_id`（type=ref）；newer_platform_confirmation: `idx_confirmation_difference_party_id`（type=ref）；operator_confirmation: `idx_confirmation_difference_party_id`（type=ref）；newer_operator_confirmation: `idx_confirmation_difference_party_id`（type=ref）；settlement_detail: `idx_detail_statement_type_event`（type=index）；settlement_statement: `idx_settlement_station_period`（type=index）

- `EXPLAIN ANALYZE` 首行：`-> Rows fetched before execution  (cost=0..0 rows=1) (actual time=500e-6..600e-6 rows=1 loops=1)`（完整计划见 `raw/`）。

## 3 等价双实现对比（每条业务线 ≥3 组）

| 业务线 | 组 | 主题 | 实现 A | 实现 B | 返回行数 | 结果 | 脚本 | 证据目录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ⑥ | A1 | 预约压力与履约率 | 多表内连接 + 条件聚合 | 先聚合后回连 + EXISTS 校验 | 8 | PASS | `sql/A/12_query_alternatives.sql` | `docs/verification/2026-12-19-sql-materials/a-alternatives/` |
| ⑧ | A2 | 停运公告送达与阅读 | 多表左连接 + 分组聚合 | 相关子查询计数 | 10 | PASS | `sql/A/12_query_alternatives.sql` | `docs/verification/2026-12-19-sql-materials/a-alternatives/` |
| ⑥ | A3 | 排队等待与到站、开单转化 | 左连接 + 条件聚合 | 分组内 EXISTS 计数 | 8 | PASS | `sql/A/12_query_alternatives.sql` | `docs/verification/2026-12-19-sql-materials/a-alternatives/` |
| ⑥ | A4 | 预约→到站→占位→开单转化漏斗 | 多表左连接 + 条件聚合 | 分组内 EXISTS 计数 | 4 | PASS | `sql/A/12_query_alternatives.sql` | `docs/verification/2026-12-19-sql-materials/a-alternatives/` |
| ⑧ | A5 | 停运公告受影响预约处理结果 | 多表左连接 + 分组聚合 | 按公告逐项相关子查询计数 | 10 | PASS | `sql/A/12_query_alternatives.sql` | `docs/verification/2026-12-19-sql-materials/a-alternatives/` |
| ⑧ | A6 | 公告版本次数与最新版本 | 窗口函数 ROW_NUMBER + COUNT OVER | 分组聚合 MAX 后回连最新一条 | 21 | PASS | `sql/A/12_query_alternatives.sql` | `docs/verification/2026-12-19-sql-materials/a-alternatives/` |
| ① | F1 | 指定截止日前的质保设备 | 中位耗时 0.0516 ms | 中位耗时 0.0495 ms | 44 | PASS | `sql/B/11_query_alternatives.sql` | `docs/verification/2026-12-04-b-database/` |
| ① | F2 | 场站设施数量 | 中位耗时 0.0958 ms | 中位耗时 0.0066 ms | 40 | PASS | `sql/B/11_query_alternatives.sql` | `docs/verification/2026-12-04-b-database/` |
| ① | F3 | 设施状态变更历史 | 中位耗时 0.123 ms | 中位耗时 0.24 ms | 114 | PASS | `sql/B/11_query_alternatives.sql` | `docs/verification/2026-12-04-b-database/` |
| ② | T1 | 场站峰平谷电量与费用快照 | 中位耗时 0.259 ms | 中位耗时 0.34 ms | 40 | PASS | `sql/B/11_query_alternatives.sql` | `docs/verification/2026-12-04-b-database/` |
| ② | T2 | 订单支付退款净额，避免多流水连接放大 | 中位耗时 0.261 ms | 中位耗时 0.236 ms | 46 | PASS | `sql/B/11_query_alternatives.sql` | `docs/verification/2026-12-04-b-database/` |
| ② | T3 | 订单最后可信读数，包含无读数订单 | 中位耗时 0.392 ms | 中位耗时 0.27 ms | 57 | PASS | `sql/B/11_query_alternatives.sql` | `docs/verification/2026-12-04-b-database/` |
| ③ | C1 | 场站告警压力与工单闭环 | 实现 A（见脚本注释） | 实现 B（见脚本注释） | 6 | PASS | `sql/C/16_query_alternatives.sql` | `docs/verification/2026-12-18-c-query-alternatives/` |
| ③ | C2 | 工单响应/到场/维修时长 | 实现 A（见脚本注释） | 实现 B（见脚本注释） | 34 | PASS | `sql/C/16_query_alternatives.sql` | `docs/verification/2026-12-18-c-query-alternatives/` |
| ③ | C3 | 设备异常遥测—告警—未结工单 | 实现 A（见脚本注释） | 实现 B（见脚本注释） | 36 | PASS | `sql/C/16_query_alternatives.sql` | `docs/verification/2026-12-18-c-query-alternatives/` |
| ⑦ | C4 | 未解决备件与库存充足性 | 实现 A（见脚本注释） | 实现 B（见脚本注释） | 10 | PASS | `sql/C/16_query_alternatives.sql` | `docs/verification/2026-12-18-c-query-alternatives/` |
| ⑦ | C5 | 库存流水审计 | 实现 A（见脚本注释） | 实现 B（见脚本注释） | 30 | PASS | `sql/C/16_query_alternatives.sql` | `docs/verification/2026-12-18-c-query-alternatives/` |
| ⑦ | C6 | 按场站/告警级别/备件维修消耗 | 实现 A（见脚本注释） | 实现 B（见脚本注释） | 27 | PASS | `sql/C/16_query_alternatives.sql` | `docs/verification/2026-12-18-c-query-alternatives/` |
| ④ | Q1 | 车主有效车辆数（LEFT JOIN + GROUP BY 与相关子查询） | 实现 A（见脚本） | 实现 B（见脚本） | 41 | PASS | `sql/D/07_query_alternatives.sql` | `docs/verification/2026-12-18-d-closeout/sql/` |
| ④ | Q2 | 车队有效车辆数（LEFT JOIN + GROUP BY 与 CTE 预聚合） | 实现 A（见脚本） | 实现 B（见脚本） | 20 | PASS | `sql/D/07_query_alternatives.sql` | `docs/verification/2026-12-18-d-closeout/sql/` |
| ④ | Q3 | 活动发券/核销数（连接聚合与相关子查询） | 实现 A（见脚本） | 实现 B（见脚本） | 22 | PASS | `sql/D/07_query_alternatives.sql` | `docs/verification/2026-12-18-d-closeout/sql/` |
| ⑤ | Q4 | 账期明细数与应付合计（连接聚合与 CTE 预聚合） | 实现 A（见脚本） | 实现 B（见脚本） | 42 | PASS | `sql/D/07_query_alternatives.sql` | `docs/verification/2026-12-18-d-closeout/sql/` |
| ⑤ | Q5 | 未解决差异数（视图与相关子查询） | 实现 A（见脚本） | 实现 B（见脚本） | 42 | PASS | `sql/D/07_query_alternatives.sql` | `docs/verification/2026-12-18-d-closeout/sql/` |
| ⑤ | Q6 | 净开票额（视图与标量子查询） | 实现 A（见脚本） | 实现 B（见脚本） | 42 | PASS | `sql/D/07_query_alternatives.sql` | `docs/verification/2026-12-18-d-closeout/sql/` |

对照结论：同一组两种写法返回完全相同的列与行（A 线、C 线与 D 线逐行比对，B 线比对结果哈希），说明改写没有改变语义；执行计划的差异见各自证据目录中的计划文件。

## 3.1 执行计划与优化分析
- 实跑事实：本目录共实跑 42 条查询，全部执行成功（失败 0 条）；其中有 13 条返回 0 行（A06 Q07、B06 Q03、B06 Q05、D04 Q15、D04 Q17、D04 Q07、D04 Q10、D05 Q01、D05 Q02、D05 Q03、D05 Q04、D05 Q05、D05 Q06），29 条有数据。0 行结果分三类：⑤ 结算对账的 6 条（主库无结算种子数据）、“预期 0 行”的数据质量校验（同枪有效预约冲突扫描 A Q07、同一车辆多车队归属 D Q07），以及时间敏感或参数化过滤在当前数据下无命中（B Q03 当前停运计划、B Q05 异常复核订单、D Q10 车队月结明细等）。
- 连接路径与索引使用：外键关联普遍走 PRIMARY 或外键索引，典型如 A Q05 使用 `ix_notice_type_status` + `uk_notice_recipient_user` + `uk_notification_recipient_channel`，D Q14 使用 `idx_coupon_promotion` + `uk_redemption_coupon`，C Q05 使用 `ix_inventory_txn_warehouse_part_time` + `uq_inventory_warehouse_part`。各查询实际使用的索引逐条记录在 `SQL运行结果汇总.xlsx` 的“SQL清单/执行计划摘要”两表中。
- 只有 PRIMARY 而无二级索引的查询（A Q01、C Q02、B Q03 等）：本库业务表只有数十行（`station` 29 行、`charging_order` 50 行、`maintenance_work_order` 34 行），优化器判断全表扫描成本更低，属于成本选择而非索引失效；带 `CURRENT_TIMESTAMP - INTERVAL n DAY` 时间窗的 C Q01/C Q02 命中行占比较高，同样不足以驱动索引。数据量增长后应结合 `EXPLAIN ANALYZE` 复核时间列索引（如 `alarm(occur_time)`、`maintenance_work_order(dispatch_time)`）。
- CTE / 派生表与 `<auto_key0>`：D Q08、Q10、Q11、Q15、Q16 等使用窗口函数或派生表预聚合，`EXPLAIN` 中出现 `<auto_key0>`，表示优化器把派生表物化并生成内部键做查找，属于 MySQL 8 对这类写法的正常处理，不是缺失索引。
- 等价改写不一定更快：A 线 6 组的 `EXPLAIN ANALYZE` 显示两种写法互有快慢（如 A2 连接聚合约 0.2 ms、相关子查询约 0.03 ms；A4 条件聚合约 0.12 ms、分组内 EXISTS 约 0.17 ms；A6 窗口函数约 0.20 ms、分组聚合回连约 0.18 ms，实际数值以各自计划文件为准）；B 线 6 组的中位耗时差异更明显：F2 场站设施数量 相关子查询写法 0.0066 ms 优于 `LEFT JOIN + COUNT(DISTINCT)` 的 0.0958 ms，而 F3 设施状态变更历史需要拆成 `UNION ALL` 的写法 0.24 ms 反而慢于 `LEFT JOIN` 的 0.123 ms。结论：改写只能以实测计划与耗时为据，本材料同时保留两种写法与各自计划，便于答辩时对比说明。
- 本项目查询写法约定：金额统一 `DECIMAL` 且不在 SQL 中做浮点运算；支付与退款先各自按订单聚合再连接（B Q02、B T2、D Q10、⑤ Q06 均采用），避免“多笔支付 × 多笔退款”重复累计；时间窗统一左闭右开 `>= ? AND < ?`，账期归属按 `confirmed_at`，历史费用读快照表 `order_fee_detail` 与 `tariff_band`，不按当前费率重算；手机号密文、税号密文、确认人姓名等敏感列不出现在运营查询结果中；`EXPLAIN ANALYZE` 仅用于只读 SELECT，不参与业务写入。


## 4 结算线 ⑤ 的补充说明

主库 `charging_platform` 中 `settlement_statement`、`settlement_detail`、`invoice_record`、`reconciliation_difference`、`reconciliation_confirmation` 均为 0 行，因此 `sql/D/05_settlement_business_queries.sql` 的 Q01～Q06 在主库返回 0 行；`sql/D/05_settlement_explain.sql` 的 E01～E05 计划与 ⑤ 实测结果以隔离验证库为准：

- `docs/ppt/08_结算对账实验记录_72b22f7.md`：订单 8980 应付 10.00、退款 3.00、首期应结 7.84、次期调整后 -2.85、净开票 1.50、差异 31 的完整链路；
- `docs/verification/2026-12-18-d-closeout/sql/results.json`：④⑤ 六组双实现全部 PASS（42 行结算账单、42 行净开票）；
- `sql/D/05_settlement_verify.sql`、`sql/D/05_settlement_seed_verify.sql`：结算结构、视图、过程与种子校验脚本。


## 5 复现命令

```powershell
python -m pip show pymysql  # 需已安装
python tools/build_sql_results.py
python scripts/verify_a_queries.py --output docs/verification/2026-12-19-sql-materials/a-alternatives
```

`tools/build_sql_results.py` 读取 `.env` 中的数据库连接，只执行 SELECT/EXPLAIN，结果写入本目录 `代表性SQL及运行结果.md`、`SQL运行结果汇总.xlsx` 与 `raw/`。

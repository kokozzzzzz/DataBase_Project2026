"""任务书 2.1、3.4、4.3 只读复核。生成计数，不导出个人信息。"""
import json
from app.database.connection import database_connection

LINES = {
    "场站与设施": (["v_station_capacity","v_b_gun_availability","v_b_equipment_history","v_b_pile_warranty"],
                 "sp_b_review_equipment_change"),
    "订单与计费": (["v_b_active_order","v_b_fee_segment","v_b_order_funds","v_payment_refunds","v_charge_review"],
                 "sp_b_record_refund"),
    "监控与工单": (["v_c_alarm_board","v_c_work_order_queue","v_c_device_health_24h"],
                 "sp_c_ingest_telemetry"),
    "用户与会员": (["v_active_global_promotion","v_fleet_active_vehicle","v_user_membership_profile"],
                 "sp_calculate_promotion_quote"),
    "结算与对账": (["v_reconciliation_pending","v_settlement_order_detail","v_settlement_statement_summary"],
                 "sp_generate_settlement_statement"),
}

CHECKS = {
    "枪功率超限或场站不一致": """SELECT COUNT(*) FROM charging_gun g JOIN charging_pile p USING(pile_id)
        WHERE g.max_kw>p.rated_kw OR g.station_id<>p.station_id""",
    "同站费率版本重叠": """SELECT COUNT(*) FROM tariff_rule a JOIN tariff_rule b
        ON a.station_id=b.station_id AND a.rule_id<b.rule_id AND a.valid_from<b.valid_until
        AND b.valid_from<a.valid_until""",
    "费率时段缺失或不连续": """SELECT COUNT(*) FROM tariff_rule r LEFT JOIN (
        SELECT rule_id,MAX(ends_minute) last_minute,SUM(previous_end<>starts_minute) gaps FROM (
        SELECT rule_id,starts_minute,ends_minute,LAG(ends_minute,1,0)
        OVER(PARTITION BY rule_id ORDER BY starts_minute) previous_end FROM tariff_band) t GROUP BY rule_id
        ) b USING(rule_id) WHERE b.rule_id IS NULL OR b.last_minute<>1440 OR b.gaps>0""",
    "同枪同时存在多笔充电": """SELECT COUNT(*) FROM (SELECT gun_id FROM charging_order
        WHERE state='ACTIVE' GROUP BY gun_id HAVING COUNT(*)>1) t""",
    "成功支付超过应付": "SELECT COUNT(*) FROM v_b_order_funds WHERE paid>payable",
    "超退或失败支付退款": """SELECT COUNT(*) FROM v_payment_refunds
        WHERE refunded>amount OR (status<>'SUCCESS' AND refunded>0)""",
    "已恢复告警仍有未完工工单": """SELECT COUNT(*) FROM alarm a JOIN maintenance_work_order w USING(alarm_id)
        WHERE a.alarm_status='RESOLVED' AND w.work_order_status NOT IN ('CLOSED','CANCELLED')""",
    "分区副本缺失或采集值不符": """SELECT COUNT(*) FROM device_telemetry d
        LEFT JOIN device_telemetry_partitioned p USING(pile_id,telemetry_id,collect_time)
        WHERE p.telemetry_id IS NULL OR NOT ((d.gun_id,d.voltage,d.current,d.power,d.module_temp,
        d.offline_duration_sec,d.fault_code,d.quality_flag) <=>
        (p.gun_id,p.voltage,p.current,p.power,p.module_temp,p.offline_duration_sec,p.fault_code,p.quality_flag))""",
    "分区副本多余记录": """SELECT COUNT(*) FROM device_telemetry_partitioned p
        LEFT JOIN device_telemetry d USING(pile_id,telemetry_id,collect_time) WHERE d.telemetry_id IS NULL""",
    "订单重复核销": """SELECT COUNT(*) FROM (SELECT order_id FROM coupon_redemption
        GROUP BY order_id HAVING COUNT(*)>1) t""",
    "券与订单用户不一致": """SELECT COUNT(*) FROM coupon_redemption r JOIN coupon c USING(coupon_id)
        JOIN charging_order o ON o.order_id=r.order_id WHERE c.user_id<>o.user_id""",
    "同站同运营商重复账期": """SELECT COUNT(*) FROM (SELECT operator_id,station_id,period_start,period_end
        FROM settlement_statement GROUP BY operator_id,station_id,period_start,period_end HAVING COUNT(*)>1) t""",
    "净开票超额": """SELECT COUNT(*) FROM settlement_statement s JOIN (
        SELECT settlement_id,SUM(IF(invoice_type='RED_LETTER',-invoice_amount,invoice_amount)) net
        FROM invoice_record WHERE status<>'VOID' GROUP BY settlement_id
        ) i USING(settlement_id) WHERE i.net<0 OR i.net>GREATEST(0,s.payable_amount)""",
    "红字发票无对应原票": """SELECT COUNT(*) FROM invoice_record r LEFT JOIN invoice_record n
        ON n.invoice_id=r.original_invoice_id AND n.invoice_type='NORMAL' AND n.settlement_id=r.settlement_id
        WHERE r.invoice_type='RED_LETTER' AND n.invoice_id IS NULL""",
    "自审业务申请": "SELECT COUNT(*) FROM service_application WHERE reviewer_id=applicant_id",
}


def inspect(conn):
    with conn.cursor() as c:
        def scalar(sql):
            c.execute(sql)
            return next(iter(c.fetchone().values()))

        def objects(sql):
            c.execute(sql)
            return [next(iter(r.values())) for r in c.fetchall()]

        c.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        tables=objects("SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE() AND table_type='BASE TABLE'")
        views=objects("SELECT table_name FROM information_schema.views WHERE table_schema=DATABASE()")
        routines=objects("SELECT routine_name FROM information_schema.routines WHERE routine_schema=DATABASE()")
        evidence={}
        for line,(names,procedure) in LINES.items():
            if procedure not in routines or len(names)<3 or not set(names)<=set(views):
                raise RuntimeError("缺少对象或查询权限，需检查"+line)
            evidence[line]={name:scalar(f"SELECT COUNT(*) FROM `{name}`") for name in names}
            evidence[line]["procedure"]=procedure
        counts={t:scalar("SELECT COUNT(*) FROM `"+t.replace("`","``")+"`") for t in sorted(tables)}
        return dict(database=scalar("SELECT DATABASE()"),checked=str(scalar("SELECT NOW()")),
                    version=scalar("SELECT VERSION()"),tables=len(tables),views=len(views),
                    procedures=len(routines),triggers=scalar("SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema=DATABASE()"),
                    evidence=evidence,anomalies={k:scalar(q) for k,q in CHECKS.items()},
                    pending_confirmation=scalar("SELECT COUNT(*) FROM charging_order WHERE state='BILLED' AND confirmed_at IS NULL"),
                    under_20={k:v for k,v in counts.items() if v<20},counts=counts)


if __name__=="__main__":
    with database_connection() as conn:
        report=inspect(conn)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        if any(report["anomalies"].values()):
            raise SystemExit(1)

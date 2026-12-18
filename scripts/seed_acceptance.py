"""独立演示库的补充样本。使用固定的虚构账期，不接触真实支付及外部服务。"""
from datetime import datetime, date
from decimal import Decimal
import re
import secrets

from fastapi import Request, Response
from app.database.connection import database_connection, transaction
from app.database.membership_repository import fetch_fleet_monthly_bill_summary
from app.services import settlement_review, settlement_evidence, settlement_workflow
from app.services.charging_service import record_refund
from app.services.fleet_service import add_vehicle_to_fleet
from app.web import portal, service_applications, auth
from app.web.portal_models import Price, Reconcile


def supplement(config):
    if config.host not in ("localhost","127.0.0.1") or not re.fullmatch(
            r"charging_platform_d_verify_[0-9]{8}(?:_[0-9]{1,6})?",config.database):
        raise ValueError("仅供本机新建的独立演示库使用")
    with database_connection(config) as db, transaction(db), db.cursor() as c:
        def rows(sql, args=None):
            c.execute(sql,args)
            return c.fetchall()

        if rows("SELECT DATABASE() db")[0]["db"] != config.database or rows(
                "SELECT 1 FROM console_account WHERE username LIKE 'sample-%' LIMIT 1"):
            raise ValueError("库名不符或已经补充过样本，请勿重复运行")
        fleets = rows("SELECT fleet_id,enterprise_id FROM fleet WHERE status='ACTIVE' ORDER BY fleet_id LIMIT 20")
        bills = rows("""SELECT s.settlement_id,s.station_id,s.operator_id,d.difference_id,
            v.settlement_detail_id,v.refund_amount,v.order_id FROM settlement_statement s
            JOIN reconciliation_difference d USING(settlement_id)
            JOIN v_settlement_order_detail v ON v.settlement_id=s.settlement_id AND v.order_id=d.order_id
            WHERE d.status='CONFIRMED' AND s.status='GENERATED' AND v.detail_type='REFUND_ADJUSTMENT'
              AND s.period_start='2026-12-01' ORDER BY s.station_id""")
        if len(fleets)!=20 or len(bills)!=20:
            raise ValueError("须先完成基础演示库的车队和跨期结算样本")
        # 仅改变本连接的业务时间。原有十二月结算样本在次年一月三日确认差异。
        c.execute("SET SESSION time_zone='+08:00'")
        c.execute("SET timestamp=UNIX_TIMESTAMP('2026-10-01 08:00:00')")
        def account(name,role,enterprise=None):
            password=secrets.token_urlsafe(24)
            c.execute("""INSERT INTO console_account(username,password_hash,role,enterprise_id)
                VALUES(%s,%s,%s,%s)""",(name,auth.password_hash(password),role,enterprise))
            return c.lastrowid,password

        admin,_=account('sample-review','ADMIN')
        finance,_=account('sample-finance','FINANCE')
        clients=[]
        c.execute("SET timestamp=UNIX_TIMESTAMP('2026-11-01 10:00:00')")
        for index,f in enumerate(fleets,1):
            uid=7200000+index
            name=f"sample-company-{index:02d}"
            aid,password=account(name,'ENTERPRISE',f['enterprise_id'])
            clients.append((f,aid,name,password))
            # 固定历史入队申请与真实的车队成员关系对应。
            c.execute("""INSERT INTO fleet_application(fleet_id,vehicle_id,user_id,applied_at,status,handled_at,handled_by)
                SELECT %s,vehicle_id,user_id,'2026-11-01 09:00:00','APPROVED','2026-11-01 10:00:00',%s
                FROM vehicle WHERE vehicle_id=%s AND user_id=%s""",(f['fleet_id'],aid,uid,uid))
            if c.rowcount!=1:
                raise ValueError("车主与车辆样本不匹配")
            add_vehicle_to_fleet(db,vehicle_id=uid,fleet_id=f['fleet_id'],joined_at=datetime(2026,11,1,10))

        c.execute("SET timestamp=UNIX_TIMESTAMP('2026-12-10 10:00:00')")
        for f,aid,name,password in clients:
            actor=dict(account_id=aid,role='ENTERPRISE')
            auth.login(auth.Login(username=name,password=password),
                       Request(dict(type="http",scheme="http",path="/api/auth/login",headers=[],client=("127.0.0.1",0))),
                       Response(),db)
            fid=f['fleet_id']
            profile=portal.subject(c,actor)
            summary=fetch_fleet_monthly_bill_summary(db,fleet_id=fid,period_start=datetime(2026,11,1),
                                                     period_end=datetime(2026,12,1))
            bill=portal.execute(db,c,actor,profile,Reconcile(action='reconcile',fleet_id=fid,
                month='2026-11',summary_hash=portal.fingerprint(summary)))
            portal.execute(db,c,actor,profile,Price(action='price',fleet_id=fid,content='演示车队申请下一年度专属价格'))
            service_applications.execute(db,c,actor,service_applications.Corporate(action='corporate',
                fleet_id=fid,reconciliation_id=bill['object_id'],reason='演示车队十一月对公申请'))

        c.execute("SET timestamp=UNIX_TIMESTAMP('2027-02-02 10:00:00')")
        for bill in bills:
            sid=bill['settlement_id']
            station=bill['station_id']
            settlement_review.compare(db,finance,settlement_id=sid,
                settlement_detail_id=bill['settlement_detail_id'],source_reference=f'DEMO-CMP-{sid}',
                metric='REFUND',external_value=bill['refund_amount'],segment_start=None)
            source=rows("SELECT settlement_id FROM settlement_statement WHERE station_id=%s AND period_start='2026-11-01'",(station,))[0]
            for party in ('PLATFORM','OPERATOR'):
                settlement_evidence.record(db,settlement_id=source['settlement_id'],party=party,
                    signer='演示凭证签署人',evidence_reference=f'DEMO-{sid}-{party}',
                    signed_at=datetime(2027,1,4),decision='AGREE',recorded_by=finance)
            payment=rows("""SELECT p.payment_id FROM payment_record p WHERE order_id=%s AND status='SUCCESS'
                AND amount>COALESCE((SELECT SUM(amount) FROM refund_record WHERE payment_id=p.payment_id),0)
                ORDER BY payment_id LIMIT 1""",(bill['order_id'],))[0]
            record_refund(db,payment_id=payment['payment_id'],refund_ref=f'DEMO-JAN-{sid}',
                amount=Decimal('0.10'),reason='演示次月补退',at_time=datetime(2027,1,10))
            target=settlement_workflow.generate_settlement(db,operator_id=bill['operator_id'],station_id=station,
                period_start=date(2027,1,1),period_end=date(2027,2,1),electricity_share_rate=Decimal('.8'),
                service_share_rate=Decimal('.8'),platform_fee_rate=Decimal('.1'),operator_discount_rate=Decimal('.5'))
            settlement_review.submit(db,admin,difference_id=bill['difference_id'],
                target_settlement_id=target['settlement_id'],adjustment_amount=Decimal('-0.50'),
                description='演示退款差异转入一月，待另一管理员审核',effective_at=datetime(2027,1,15))

        c.execute("SET timestamp=DEFAULT")
        c.execute("""INSERT INTO alarm(pile_id,alarm_code,alarm_level,alarm_desc,occur_time)
            SELECT pile_id,CONCAT('DEMO-TIMEOUT-',pile_id),'HIGH','模拟超时告警',NOW()-INTERVAL 30 MINUTE
            FROM charging_pile WHERE pile_id BETWEEN 7200001 AND 7200020""")
        c.execute("CALL sp_c_scan_alarm_escalations(NOW(),15,%s,@queued)",(admin,))
        while c.nextset():
            pass
        if rows("SELECT @queued n")[0]["n"]!=20:
            raise ValueError("超时升级数量不符")
        c.execute("UPDATE console_account SET enabled=0,auth_version=auth_version+1 WHERE username LIKE 'sample-%'")

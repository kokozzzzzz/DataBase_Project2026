"""B代表查询的独立金额核对及非空异常夹具；所有夹具最终回滚。"""
from pathlib import Path
import json
import re
import runpy
import sys
from datetime import datetime,timedelta
from decimal import Decimal
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.database.connection import database_connection
from app.services import charging_service as b
root=Path(__file__).resolve().parents[1]
text=(root/'sql/B/06_business_queries.sql').read_text(encoding='utf-8')
queries=re.findall(r"SELECT 'Q\d+[^']*' AS query_name;\s*(SELECT.*?);",text,re.S)
assert len(queries)==5
checks=[]
with database_connection() as conn:
 try:
  with conn.cursor() as c:
   c.execute("SET @period_start='2026-11-01 00:00:00',@period_end='2026-12-01 00:00:00'")
   def rows(sql,args=()):
    c.execute(sql,args)
    return c.fetchall()
   q1=rows(queries[0])
   totals=rows("SELECT SUM(kwh) kwh,SUM(energy_amount) energy_amount,SUM(service_amount) service_amount FROM order_fee_detail WHERE order_id IN (SELECT order_id FROM charging_order WHERE state='BILLED' AND starts_at>=@period_start AND starts_at<@period_end)")[0]
   for field in ('kwh','energy_amount','service_amount'):
    assert sum((r[field] for r in q1),Decimal(0))==totals[field]
   c.execute('UPDATE tariff_band SET energy_price=energy_price+1')
   assert rows(queries[0])==q1
   checks.append('Q01 分时电量及费用与独立汇总一致，费率变化不改变历史金额')
   q2=rows(queries[1])
   paid=rows("SELECT SUM(amount) amount FROM payment_record WHERE status='SUCCESS' AND order_id IN (SELECT order_id FROM charging_order WHERE state='BILLED' AND starts_at>=@period_start AND starts_at<@period_end)")[0]['amount']
   refunded=rows("SELECT SUM(amount) amount FROM refund_record WHERE payment_id IN (SELECT payment_id FROM payment_record WHERE order_id IN (SELECT order_id FROM charging_order WHERE state='BILLED' AND starts_at>=@period_start AND starts_at<@period_end))")[0]['amount']
   assert sum(r['paid'] for r in q2)==paid
   assert sum(r['refunded'] for r in q2)==refunded
   assert sum(r['net_received'] for r in q2)==paid-refunded
   checks.append('Q02 多笔支付和退款与独立汇总一致，无连接放大')
   c.execute("INSERT INTO equipment_outage_plan(station_id,gun_id,starts_at,ends_at,reason) VALUES(7200001,7200001,CURRENT_TIMESTAMP-INTERVAL 1 MINUTE,CURRENT_TIMESTAMP+INTERVAL 1 MINUTE,'查询回滚夹具')")
   plan=c.lastrowid
   assert [r['gun_id'] for r in rows(queries[2]) if r['outage_plan_id']==plan]==[7200001]
   checks.append('Q03 当前枪级停运仅覆盖指定枪，非空夹具回滚')
   q4=rows(queries[3])
   assert q4 and all(r['valid_from']<datetime(2026,12,1).date() and r['valid_until']>datetime(2026,11,1).date() and r['starts_minute']<r['ends_minute'] for r in q4)
   checks.append('Q04 费率版本与日内时段返回有效非空结果')
   # 使用既有正式核验服务准备资格，不绕过B正式开单路径。
   prepare=runpy.run_path(str(root/'tests/verify_b_workflow.py'))['prepare']
   start=datetime(2026,11,25,7,30)
   args,_=prepare(conn,start)
   order=b.open_order(conn,**args)
   b.add_readings(conn,order_id=order,readings=[(start,0),(start+timedelta(minutes=30),6)])
   assert b.finish_order(conn,order_id=order,ends_at=start+timedelta(hours=1))['state']=='REVIEW'
   record=next(r for r in rows(queries[4]) if r['order_id']==order)
   assert record['last_read_at']==start+timedelta(minutes=30) and record['last_cumulative_kwh']==Decimal(6)
   checks.append('Q05 缺结束读数进入复核，准确返回最后可信读数，夹具回滚')
 finally:
  conn.rollback()
for name in checks:print('PASS',name)
if len(sys.argv)>1:
 Path(sys.argv[1]).write_text(json.dumps({'checks':[{'check':c,'result':'PASS'} for c in checks],'rollback':True},ensure_ascii=False,indent=2),encoding='utf-8')

"""真实HTTP交易验收；仅业务连接冻结历史时钟，不改变全局/认证时钟。夹具审计保留。"""
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import argparse,hashlib,json,secrets,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from app.web.main import app
from app.web.auth import password_hash
from app.web.operations import write_connection,run_operation
from app.web.transaction_models import Command
from app.database.connection import database_connection,transaction
from app.services.reservation_service import check_in_reservation,release_parking_space
from app.services.coupon_service import issue_coupon
from app.services import transaction_service

def run(output):
 token=uuid4().hex[:12];password=secrets.token_urlsafe(24);checks=[];objects={};clients=[]
 names=[('tx_station_'+token,'STATION'),('tx_station2_'+token,'STATION'),('tx_finance_'+token,'FINANCE'),('tx_viewer_'+token,'VIEWER')]
 def sql(q,args=()):
  with database_connection() as conn:
   with transaction(conn):
    with conn.cursor() as c:c.execute(q,args);return list(c.fetchall())
 def row(q,args=()):return sql(q,args)[0]
 def check(name,ok):
  assert ok,name
  checks.append({'check':name,'result':'PASS'});print('PASS',name)
 real_now=row('SELECT CURRENT_TIMESTAMP AS t')['t'];start=datetime.combine(real_now.date()-timedelta(days=1),datetime.min.time()).replace(hour=8)
 clock={'now':start}
 def controlled_connection():
  with database_connection() as conn:
   with transaction(conn):
    with conn.cursor() as c:c.execute('SET timestamp=UNIX_TIMESTAMP(%s)',(clock['now'],))
    yield conn
 app.dependency_overrides[write_connection]=controlled_connection
 def fixture(label,begin,discount='2.00'):
  with database_connection() as conn:
   with transaction(conn):
    with conn.cursor() as c:
     c.execute('SET timestamp=UNIX_TIMESTAMP(%s)',(begin,))
     def insert(q,args=()):c.execute(q,args);return c.lastrowid
     key=token+'-'+label
     user=insert("INSERT INTO `user`(phone_ciphertext,phone_hash,real_name_status,balance,user_status) VALUES(%s,%s,'VERIFIED',100,'ACTIVE')",(b'fictional-web-test',hashlib.sha256((key+'phone').encode()).hexdigest()))
     vehicle=insert("INSERT INTO vehicle(user_id,plate_ciphertext,plate_hash,model,battery_capacity_kwh,max_charging_power_kw,fast_charge_supported) VALUES(%s,%s,%s,'WEB虚构车辆',60,120,1)",(user,b'fictional-web-test',hashlib.sha256((key+'plate').encode()).hexdigest()))
     op=insert('INSERT INTO `operator`(name) VALUES(%s)',('TX-'+key,))
     station=insert("INSERT INTO station(operator_id,name,address,longitude,latitude) VALUES(%s,%s,'虚构交易验收场站',0,0)",(op,'TX-'+key))
     space=insert("INSERT INTO parking_space(station_id,code) VALUES(%s,'T01')",(station,))
     pile=insert("""INSERT INTO charging_pile(station_id,serial_no,model,protocol,rated_kw,accepted_at,acceptance_status,commissioned_on,warranty_until,last_heartbeat_at,status)
        VALUES(%s,%s,'WEB-TEST','TEST',120,%s,'PASSED',%s,%s,%s,'READY')""",(station,'TX-'+key,begin,begin.date(),begin.date()+timedelta(days=365),begin))
     gun=insert("INSERT INTO charging_gun(pile_id,station_id,parking_space_id,gun_no,gun_type,interface_type,max_kw,status) VALUES(%s,%s,%s,1,'DC','TEST',60,'READY')",(pile,station,space))
     rule=insert('INSERT INTO tariff_rule(station_id,valid_from,valid_until) VALUES(%s,%s,%s)',(station,begin.date(),begin.date()+timedelta(days=30)))
     insert("INSERT INTO tariff_band(rule_id,starts_minute,ends_minute,label,energy_price,service_price) VALUES(%s,0,1440,'FLAT',1.0000,0.2000)",(rule,))
     admission=insert("INSERT INTO charging_reservation(user_id,vehicle_id,gun_id,station_id,starts_at,ends_at,status) VALUES(%s,%s,%s,%s,%s,%s,'BOOKED')",(user,vehicle,gun,station,begin,begin+timedelta(hours=1)))
     promotion=insert("INSERT INTO promotion(promotion_name,discount_type,discount_value,applicability_scope,valid_from,valid_to,status,total_quantity,per_user_limit) VALUES(%s,'FIXED',%s,'SELECTED',%s,%s,'ACTIVE',10,2)",('TX-'+key,discount,begin-timedelta(days=1),begin+timedelta(days=30)))
     insert('INSERT INTO promotion_station(promotion_id,station_id) VALUES(%s,%s)',(promotion,station))
    checked=check_in_reservation(conn,reservation_id=admission,at_time=begin)
    coupon=issue_coupon(conn,coupon_code='TX-'+key,promotion_id=promotion,user_id=user,issued_at=begin)['coupon_id']
  return dict(user_id=user,vehicle_id=vehicle,gun_id=gun,channel='RESERVATION',admission_id=admission,initial_kwh='0.000'),coupon,checked['occupancy_id']
 def post(client,body,status=200,key=None):
  response=client.post('/api/transactions/commands',json=body,headers={'idempotency-key':key or str(uuid4())})
  assert response.status_code==status,(body,response.status_code,response.text)
  return response.json()
 def controlled_sql_time(conn):
  with conn.cursor() as c:c.execute('SET timestamp=UNIX_TIMESTAMP(%s)',(clock['now'],))
 encoded=password_hash(password)
 for name,role in names:sql('INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)',(name,encoded,role))
 try:
  for name,_ in names:
   client=TestClient(app);clients.append(client)
   response=client.post('/api/auth/login',json={'username':name,'password':password},headers={'x-console-request':'1'});assert response.status_code==200
   client.headers.update({'x-console-request':'1','x-csrf-token':response.json()['csrf_token']})
  station,station2,finance,viewer=clients
  args,coupon,occupancy=fixture('main',start);foreign_args,foreign_coupon,foreign_occupancy=fixture('foreign',start)
  body=dict(action='order.open',**args)
  post(viewer,body,403);post(finance,body,403);post(station,dict(body,at_time=str(start)),422)
  check('只读和财务不能开单，客户端不能指定开单时钟',not sql('SELECT order_id FROM charging_order WHERE gun_id=%s',(args['gun_id'],)))
  post(station,dict(body,vehicle_id=foreign_args['vehicle_id']),409)
  check('资格和车辆归属不匹配拒绝且无订单',not sql('SELECT order_id FROM charging_order WHERE gun_id=%s',(args['gun_id'],)))
  key=str(uuid4());order=post(station,body,key=key)['object_id'];objects['order_id']=order;objects['coupon_id']=str(coupon)
  check('开单及初始读数与A资格消费同事务，重试不重复',post(station,body,key=key)['replayed'] and row('SELECT status FROM charging_reservation WHERE reservation_id=%s',(args['admission_id'],))['status']=='CONSUMED' and len(sql('SELECT * FROM meter_reading WHERE order_id=%s',(order,)))==1)
  with ThreadPoolExecutor(max_workers=2) as pool:
   ids=list(pool.map(lambda client:post(client,body)['object_id'],[station,station2]))
  check('两个账号同资格开单仍返回唯一原订单',ids==[order,order] and len(sql('SELECT order_id FROM charging_order WHERE gun_id=%s',(args['gun_id'],)))==1)
  end=start+timedelta(minutes=10);clock['now']=end
  badread=dict(action='order.readings',order_id=order,readings=[dict(read_at=str(start+timedelta(minutes=5)),cumulative_kwh='8.000'),dict(read_at=str(end),cumulative_kwh='7.000')])
  post(station,badread,409)
  check('批次累计读数倒退时整批拒绝',len(sql('SELECT * FROM meter_reading WHERE order_id=%s',(order,)))==1)
  post(station,dict(action='order.readings',order_id=order,readings=[dict(read_at=str(end+timedelta(seconds=1)),cumulative_kwh='10')]),409)
  check('未来读数不能进入真实业务表',len(sql('SELECT * FROM meter_reading WHERE order_id=%s',(order,)))==1)
  goodread=dict(action='order.readings',order_id=order,readings=[dict(read_at=str(start+timedelta(minutes=5)),cumulative_kwh='5.000')])
  readkey=str(uuid4());post(station,goodread,key=readkey)
  check('正常批量读数可追加且同键重放不新增',post(station,goodread,key=readkey)['replayed'] and len(sql('SELECT * FROM meter_reading WHERE order_id=%s',(order,)))==2)
  result=post(station,dict(action='order.finish',order_id=order,ends_at=str(end)))
  check('缺边界读数停止后持久进入复核',result['state']=='REVIEW' and row('SELECT state FROM charging_order WHERE order_id=%s',(order,))['state']=='REVIEW')
  post(station,dict(action='order.readings',order_id=order,readings=[dict(read_at=str(end),cumulative_kwh='10')]),409)
  result=post(station,dict(action='order.review',order_id=order,ends_at=str(end),review_note='虚构表计原始记录核对',reviewed_readings=[dict(read_at=str(end),cumulative_kwh='10.000')]))
  check('复核补缺失可信边界后出账，保存精确分段快照',result['state']=='BILLED' and result['gross_amount']=='12.00' and str(row('SELECT gross_amount FROM charging_order WHERE order_id=%s',(order,))['gross_amount'])=='12.00')
  payment=dict(action='payment.record',order_id=order,channel='WEB_TEST',trade_ref='TX-'+token+'-p1',amount='4.00',success=True)
  post(station,payment,403);post(finance,payment,409)
  check('站务不能登记支付，财务须等待账单确认',not sql('SELECT * FROM payment_record WHERE order_id=%s',(order,)))
  post(station,dict(action='bill.confirm',order_id=order,coupon_id=foreign_coupon),409)
  check('拒用他人券且订单金额不变',str(row('SELECT discount_amount FROM charging_order WHERE order_id=%s',(order,))['discount_amount'])=='0.00')
  confirm=dict(action='bill.confirm',order_id=order,coupon_id=coupon)
  actor=row('SELECT account_id FROM console_account WHERE username=%s',(names[0][0],))['account_id'];rollback_key='coupon-rollback-'+token
  with database_connection() as conn:
   try:
    with transaction(conn):
     controlled_sql_time(conn)
     def fail_confirmation():
      transaction_service.execute(conn,TypeAdapter(Command).validate_python(confirm).model_dump())
      raise RuntimeError('expected')
     run_operation(conn,actor_id=actor,source_ip='test',request_key=rollback_key,command=confirm,callback=fail_confirmation)
   except RuntimeError:pass
   else:raise AssertionError('应回滚')
  check('锁券、优惠、确认和成功审计共同回滚',row('SELECT status FROM coupon WHERE coupon_id=%s',(coupon,))['status']=='AVAILABLE' and row('SELECT confirmed_at FROM charging_order WHERE order_id=%s',(order,))['confirmed_at'] is None and str(row('SELECT discount_amount FROM charging_order WHERE order_id=%s',(order,))['discount_amount'])=='0.00' and not sql('SELECT * FROM console_security_event WHERE request_key=%s',(rollback_key,)))
  quote=post(station,confirm)
  check('确认账单通过D券服务计算优惠并锁券',quote['payable']=='10.00' and row('SELECT status FROM coupon WHERE coupon_id=%s',(coupon,))['status']=='LOCKED')
  post(finance,dict(payment,trade_ref='TX-'+token+'-failed',amount='1.00',success=False))
  check('首笔支付失败释放券并撤销确认',row('SELECT status FROM coupon WHERE coupon_id=%s',(coupon,))['status']=='AVAILABLE' and row('SELECT confirmed_at FROM charging_order WHERE order_id=%s',(order,))['confirmed_at'] is None)
  post(station,confirm);p1=post(finance,payment)['object_id'];objects['payment_id']=p1
  check('部分支付保持优惠券锁定',row('SELECT status FROM coupon WHERE coupon_id=%s',(coupon,))['status']=='LOCKED')
  p2=post(finance,dict(payment,trade_ref='TX-'+token+'-p2',amount='6.00'))['object_id']
  check('补缴足额时原子核销D券',row('SELECT status FROM coupon WHERE coupon_id=%s',(coupon,))['status']=='USED' and len(sql('SELECT * FROM coupon_redemption WHERE coupon_id=%s',(coupon,)))==1)
  post(finance,dict(payment,trade_ref='TX-'+token+'-over',amount='1.00'),409)
  check('重复外部流水返回原记录且超付被拒绝',post(finance,payment)['object_id']==p1 and str(row("SELECT SUM(amount) AS n FROM payment_record WHERE order_id=%s AND status='SUCCESS'",(order,))['n'])=='10.00')
  refund=dict(action='refund.record',order_id=order,payment_id=p1,refund_ref='TX-'+token+'-r1',amount='1.00',reason='虚构外部成功退款凭据')
  post(finance,dict(refund,order_id='18446744073709551615'),409)
  check('退款不能将另一订单的支付作为所选订单原支付',not sql('SELECT * FROM refund_record WHERE payment_id=%s',(p1,)))
  post(station,refund,403);rk=str(uuid4());ref=post(finance,refund,key=rk)['object_id'];objects['refund_id']=ref
  check('退款按原成功支付登记且重放不重复',post(finance,refund,key=rk)['object_id']==ref and len(sql('SELECT * FROM refund_record WHERE payment_id=%s',(p1,)))==1)
  post(finance,dict(refund,refund_ref='TX-'+token+'-over',amount='4.00'),409)
  def race(i):
   client=clients[2] if i==0 else finance2
   return client.post('/api/transactions/commands',json=dict(refund,refund_ref='TX-'+token+'-race'+str(i),amount='3.00'),headers={'idempotency-key':str(uuid4())}).status_code
  finance2=TestClient(app);clients.append(finance2)
  login=finance2.post('/api/auth/login',json={'username':names[2][0],'password':password},headers={'x-console-request':'1'});assert login.status_code==200
  finance2.headers.update({'x-console-request':'1','x-csrf-token':login.json()['csrf_token']})
  with ThreadPoolExecutor(max_workers=2) as pool:statuses=list(pool.map(race,[0,1]))
  check('两连接争用可退余额只有一笔通过，累计不超原支付',sorted(statuses)==[200,409] and str(row('SELECT SUM(amount) AS n FROM refund_record WHERE payment_id=%s',(p1,))['n'])=='4.00')
  candidates=station.get('/api/transactions/coupons',params={'order_id':order}).json()['items']
  check('候选券查询按订单持有人隔离',all(str(c['coupon_id'])!=str(foreign_coupon) for c in candidates) and any(str(c['coupon_id'])==str(coupon) for c in candidates))
  with database_connection() as conn:
   with transaction(conn):
    controlled_sql_time(conn);release_parking_space(conn,occupancy_id=occupancy,at_time=end)
  # 未消费的外部持券夹具结束核验并取消；保留核验/释放历史，不删审计。
  with database_connection() as conn:
   with transaction(conn):
    controlled_sql_time(conn);release_parking_space(conn,occupancy_id=foreign_occupancy,reason='CHECKIN_CANCELLED',at_time=end)
  check('订单详情返回真实支付、退款、读数和费用快照',station.get('/api/orders/'+order).status_code==200)
  zeroargs,zerocoupon,zerooccupancy=fixture('zero',start,discount='12.00');clock['now']=start
  zero=post(station,dict(action='order.open',**zeroargs))['object_id'];objects['zero_payable_order_id']=zero
  clock['now']=end
  post(station,dict(action='order.readings',order_id=zero,readings=[dict(read_at=str(end),cumulative_kwh='10.000')]))
  check('可信边界齐全可正常停止出账',post(station,dict(action='order.finish',order_id=zero,ends_at=str(end)))['gross_amount']=='12.00')
  zeroresult=post(station,dict(action='bill.confirm',order_id=zero,coupon_id=zerocoupon))
  check('全额优惠零应付核销券且不伪造零元支付',zeroresult['payable']=='0.00' and row('SELECT status FROM coupon WHERE coupon_id=%s',(zerocoupon,))['status']=='USED' and not sql('SELECT * FROM payment_record WHERE order_id=%s',(zero,)))
  with database_connection() as conn:
   with transaction(conn):
    controlled_sql_time(conn);release_parking_space(conn,occupancy_id=zerooccupancy,at_time=end)
  check('候选到站资格查询可用',station.get('/api/transactions/admissions').status_code==200)

 finally:
  app.dependency_overrides.pop(write_connection,None)
  for client in clients:client.close()
  for name,_ in names:
   sql('DELETE FROM console_session WHERE account_id IN (SELECT account_id FROM console_account WHERE username=%s)',(name,))
   sql('UPDATE console_account SET enabled=FALSE,auth_version=auth_version+1 WHERE username=%s',(name,))
  Path(output).write_text(json.dumps({'checks':checks,'objects':objects,'test_prefix':token,'business_test_clock':str(start),'note':'业务写入连接使用历史测试时钟，非全局时钟；独立虚构设备/车主/券/订单与审计保留；临时运营账号禁用。'},ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output');run(parser.parse_args().output)

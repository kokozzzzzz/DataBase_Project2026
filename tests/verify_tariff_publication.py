"""真实库费率发布验收。保留标记场站/版本/审计，禁用临时账号；不修改既有业务费率。"""
from pathlib import Path
from datetime import timedelta
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import argparse,hashlib,json,secrets,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from app.web.main import app
from app.web.auth import password_hash
from app.web.facility_models import Command
from app.web.operations import run_operation
from app.database.connection import database_connection,transaction
from app.services.facility_service import execute

def run(output):
 suffix=uuid4().hex[:12];password=secrets.token_urlsafe(24);checks=[];objects={};clients=[]
 names=[('tariff_'+suffix,'STATION'),('tariff2_'+suffix,'STATION'),('tariffviewer_'+suffix,'VIEWER'),('review_'+suffix,'ADMIN')]
 def sql(q,args=()):
  with database_connection() as conn:
   with transaction(conn):
    with conn.cursor() as c:c.execute(q,args);return list(c.fetchall())
 def check(name,ok):
  assert ok,name
  checks.append({'check':name,'result':'PASS'});print('PASS',name)
 def historical():
  data=[sql('SELECT fee_id,order_id,band_id,energy_price,service_price,energy_amount,service_amount FROM order_fee_detail ORDER BY fee_id'),sql('SELECT order_id,gross_amount,discount_amount,confirmed_at FROM charging_order ORDER BY order_id')]
  return hashlib.sha256(json.dumps(data,default=str,sort_keys=True).encode()).hexdigest()
 def post(client,body,status=200,key=None):
  response=client.post('/api/facilities/commands',json=body,headers={'idempotency-key':key or str(uuid4())})
  assert response.status_code==status,(response.status_code,response.text)
  return response.json()
 initial=historical();encoded=password_hash(password)
 for name,role in names:sql('INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)',(name,encoded,role))
 try:
  for name,_ in names:
   client=TestClient(app);clients.append(client)
   response=client.post('/api/auth/login',json={'username':name,'password':password},headers={'x-console-request':'1'})
   assert response.status_code==200
   client.headers.update({'x-console-request':'1','x-csrf-token':response.json()['csrf_token']})
  first,second,viewer,admin=clients
  def approve(app_id,client=admin,status=200):
   response=client.post('/api/service/commands',headers={'idempotency-key':str(uuid4())},
       json=dict(action='review',application_id=app_id,approve=True,conclusion='核对分时电价及生效日期'))
   assert response.status_code==status,response.text
   return response.json().get('rule_id')
  operator=post(first,{'action':'operator.create','name':'TARIFF-'+suffix})['object_id']
  station=post(first,dict(action='station.create',operator_id=operator,name='费率验收-'+suffix,address='虚构费率测试场站',longitude='0',latitude='0'))['object_id'];objects['station_id']=station
  today=sql('SELECT CURRENT_DATE AS d')[0]['d']
  def day(n):return str(today+timedelta(days=n))
  band=dict(starts_minute=0,ends_minute=1440,label='FLAT',energy_price='1.2000',service_price='0.3000',service_basis='KWH')
  body=dict(action='tariff.publish',station_id=station,valid_from=day(1),valid_until=day(30),free_minutes=5,minimum_fee='0.00',bands=[band])
  post(viewer,body,status=403);check('只读账号不能发布费率',not sql('SELECT rule_id FROM tariff_rule WHERE station_id=%s',(station,)))
  post(first,dict(body,valid_from=day(0)),status=422);check('拒绝当天及追溯生效',not sql('SELECT rule_id FROM tariff_rule WHERE station_id=%s',(station,)))
  key=str(uuid4());old=post(first,body,key=key)['object_id'];objects['initial_rule_id']=old
  replay=post(first,body,key=key)
  check('发布原子保存版本和完整时段，重试只返回原版本',replay['replayed'] and replay['object_id']==old and len(sql('SELECT rule_id FROM tariff_rule WHERE station_id=%s',(station,)))==1 and len(sql('SELECT band_id FROM tariff_band WHERE rule_id=%s',(old,)))==1)
  post(first,dict(body,valid_from=day(2)),status=409)
  check('重叠日期未经明确接续即拒绝',len(sql('SELECT rule_id FROM tariff_rule WHERE station_id=%s',(station,)))==1)
  following=dict(body,valid_from=day(10),valid_until=day(60),previous_rule_id=old,expected_previous_until=day(31))
  post(first,following,status=409);check('旧版本日期变化拒绝过期接续',str(sql('SELECT valid_until FROM tariff_rule WHERE rule_id=%s',(old,))[0]['valid_until'])==day(30))
  following['expected_previous_until']=day(30)
  req=post(first,following)
  check('调价审批前旧版本未变',req['pending'] and str(sql('SELECT valid_until FROM tariff_rule WHERE rule_id=%s',(old,))[0]['valid_until'])==day(30))
  approve(req['object_id'],first,403)
  new=approve(req['object_id']);objects['successor_rule_id']=new
  approve(req['object_id'],status=409)
  check('明确接续原子截断原版本并保留旧单价',str(sql('SELECT valid_until FROM tariff_rule WHERE rule_id=%s',(old,))[0]['valid_until'])==day(10) and str(sql('SELECT energy_price FROM tariff_band WHERE rule_id=%s',(old,))[0]['energy_price'])=='1.2000')
  adjacent=approve(post(first,dict(body,valid_from=day(60),valid_until=day(90)))['object_id']);objects['adjacent_rule_id']=adjacent
  check('左闭右开允许相邻版本',bool(adjacent))
  competing=dict(body,valid_from=day(90),valid_until=day(120))
  def attempt(client):return client.post('/api/facilities/commands',json=competing,headers={'idempotency-key':str(uuid4())}).status_code
  with ThreadPoolExecutor(max_workers=2) as pool:statuses=list(pool.map(attempt,[first,second]))
  approve(sql('SELECT application_id FROM service_application WHERE pending_station=%s',(station,))[0]['application_id'])
  check('两账号竞争重叠日期仅一方成功',sorted(statuses)==[200,409] and len(sql('SELECT rule_id FROM tariff_rule WHERE station_id=%s AND valid_from=%s',(station,day(90))))==1)
  rollback=dict(body,valid_from=day(5),valid_until=day(10),previous_rule_id=old,expected_previous_until=day(10))
  command=TypeAdapter(Command).validate_python(rollback)
  actor=sql('SELECT account_id FROM console_account WHERE username=%s',(names[0][0],))[0]['account_id'];rollbackkey='rollback-'+suffix
  with database_connection() as conn:
   try:
    with transaction(conn):
     def fail_after_publication():
      from app.services.tariff_service import publish
      publish(conn,command.model_dump(exclude={'action'}))
      raise RuntimeError('expected rollback')
     run_operation(conn,actor_id=actor,source_ip='test',request_key=rollbackkey,command=command.model_dump(mode='json'),callback=fail_after_publication)
   except RuntimeError:pass
   else:raise AssertionError('应回滚')
  check('接续及新时段和成功审计共同回滚',str(sql('SELECT valid_until FROM tariff_rule WHERE rule_id=%s',(old,))[0]['valid_until'])==day(10) and not sql('SELECT rule_id FROM tariff_rule WHERE station_id=%s AND valid_from=%s',(station,day(5))) and not sql('SELECT event_id FROM console_security_event WHERE request_key=%s',(rollbackkey,)))
  view=first.get('/api/facilities/tariffs',params={'station_id':station})
  check('费率查询展示真实版本、字符串编号及精确价格',view.status_code==200 and isinstance(view.json()['items'][0]['rule_id'],str) and view.json()['items'][0]['bands'][0]['energy_price']=='1.2000')
  check('既有账单金额和分段价格快照未改变',historical()==initial)
 finally:
  for client in clients:client.close()
  for name,_ in names:
   sql('DELETE FROM console_session WHERE account_id IN (SELECT account_id FROM console_account WHERE username=%s)',(name,))
   sql('UPDATE console_account SET enabled=FALSE,auth_version=auth_version+1 WHERE username=%s',(name,))
  Path(output).write_text(json.dumps({'checks':checks,'objects':objects,'test_prefix':suffix,'history_sha256_before':initial,'history_sha256_after':historical(),'note':'虚构费率场站和审计保留；临时账号禁用，未改原场站费率。'},ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output');run(parser.parse_args().output)

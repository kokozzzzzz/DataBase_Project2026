"""真实HTTP/事务设施验收；登记测试设施和成功审计保留，临时账号禁用。"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
from uuid import uuid4
import json,secrets,sys,threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.web.main import app
from app.web.auth import password_hash
from app.database.connection import database_connection,transaction
from app.database import c_repository
from app.services import facility_service

def run(output):
 suffix=uuid4().hex[:12];password=secrets.token_urlsafe(24)
 accounts=[('facility_'+suffix,'STATION'),('reviewer_'+suffix,'STATION'),('viewer_'+suffix,'VIEWER')]
 checks=[];objects={}
 def sql(statement,args=()):
  with database_connection() as c:
   with transaction(c):
    with c.cursor() as x:x.execute(statement,args);return list(x.fetchall())
 def check(name,ok):
  if not ok:raise AssertionError(name)
  checks.append({'check':name,'result':'PASS'});print('PASS',name)
 encoded=password_hash(password)
 for name,role in accounts:sql('INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)',(name,encoded,role))
 def login(name):
  client=TestClient(app)
  response=client.post('/api/auth/login',json={'username':name,'password':password},headers={'x-console-request':'1'})
  assert response.status_code==200,response.text
  client.headers.update({'x-console-request':'1','x-csrf-token':response.json()['csrf_token']})
  return client
 def post(client,body,key=None,status=200):
  response=client.post('/api/facilities/commands',json=body,headers={'idempotency-key':key or str(uuid4())})
  assert response.status_code==status,(body,response.status_code,response.text)
  return response.json()
 clients=[]
 try:
  first=login(accounts[0][0]);second=login(accounts[1][0]);viewer=login(accounts[2][0]);clients=[first,second,viewer]
  check('只读角色不能登记设施',viewer.post('/api/facilities/commands',json={'action':'operator.create','name':'forbidden'},headers={'idempotency-key':str(uuid4())}).status_code==403)
  body={'action':'operator.create','name':'FACILITY-'+suffix};key=str(uuid4())
  op=post(first,body,key);replay=post(first,body,key)
  check('同键重试返回原对象并仅有一条成功审计',op['object_id']==replay['object_id'] and replay['replayed'] and len(sql("SELECT event_id FROM console_security_event WHERE request_key=%s AND outcome='WRITE_OK'",(key,)))==1)
  post(first,dict(body,name='DIFFERENT-'+suffix),key,status=409)
  check('同键不同内容拒绝',len(sql('SELECT operator_id FROM `operator` WHERE name=%s',('DIFFERENT-'+suffix,)))==0)
  post(first,body,status=409)
  check('唯一冲突失败不生成第二条业务记录',len(sql('SELECT operator_id FROM `operator` WHERE name=%s',(body['name'],)))==1)
  station=dict(action='station.create',operator_id=op['object_id'],name='测试场站-'+suffix,address='课程虚构设施',longitude='116.400000',latitude='39.900000',parking_fee_hour='0.00',opens_minute=0,closes_minute=1440)
  station_id=post(first,station)['object_id'];objects['station_id']=station_id
  options=first.get('/api/facilities/options').json();row=next(r for r in options['stations'] if r['station_id']==station_id)
  update=dict(station,action='station.update',station_id=station_id,expected_revision=row['revision'],address='修订后的虚构地址')
  post(first,update);post(first,dict(update,address='过期覆盖'),status=409)
  check('场站资料更新后拒绝旧快照覆盖',sql('SELECT address FROM station WHERE station_id=%s',(station_id,))[0]['address']==update['address'])
  invalid=dict(station,operator_id='18446744073709551615',name='无关联站-'+suffix)
  post(first,invalid,status=409)
  check('无效关联拒绝且不落业务数据',not sql('SELECT station_id FROM station WHERE name=%s',(invalid['name'],)))
  space=post(first,dict(action='space.create',station_id=station_id,code='A-01'))['object_id']
  pile=post(first,dict(action='pile.create',station_id=station_id,serial_no='TEST-'+suffix,model='MODEL-OLD',protocol='TEST',rated_kw='120.00'))['object_id'];objects['pile_id']=pile
  gun_body=dict(action='gun.create',station_id=station_id,pile_id=pile,parking_space_id=space,gun_no=1,gun_type='DC',interface_type='TEST',max_kw='60.00')
  failed_key=str(uuid4())
  post(first,dict(gun_body,max_kw='121.00'),key=failed_key,status=422)
  assert not sql('SELECT event_id FROM console_security_event WHERE request_key=%s',(failed_key,))
  gun=post(first,gun_body)['object_id'];objects['gun_id']=gun
  check('登记链路和枪功率保护',sql('SELECT status FROM charging_gun WHERE gun_id=%s',(gun,))[0]['status']=='DISABLED')
  post(first,dict(action='gun.enable',gun_id=gun),status=409)
  post(first,dict(action='pile.commission',pile_id=pile,protocol_report='TEST-'+suffix,warranty_until=(date.today()-timedelta(days=1)).isoformat()),status=422)
  accepted=post(first,dict(action='pile.commission',pile_id=pile,protocol_report='TEST-'+suffix,warranty_until=(date.today()+timedelta(days=365)).isoformat()))
  check('保存协议联调凭证',accepted['protocol_report']=='TEST-'+suffix)
  check('投运验收保留OFFLINE不伪造健康状态',sql('SELECT status FROM charging_pile WHERE pile_id=%s',(pile,))[0]['status']=='OFFLINE')
  with database_connection() as conn:
   with transaction(conn):
    with conn.cursor() as c:c.execute('SELECT CURRENT_TIMESTAMP(6) AS t');now=c.fetchone()['t']
    c_repository.ingest_telemetry(conn,pile_id=int(pile),gun_id=int(gun),collect_time=now,voltage=None,current=None,power=None,module_temp=None,offline_duration_sec=0,fault_code=None,quality_flag='NORMAL',offline_threshold_sec=180)
  post(first,dict(action='gun.enable',gun_id=gun))
  check('C健康心跳后才允许启用禁用枪',sql('SELECT status FROM charging_gun WHERE gun_id=%s',(gun,))[0]['status']=='READY')
  req=post(first,dict(action='change.request',pile_id=pile,proposed_model='MODEL-NEW',reason='铭牌核对'))['object_id'];objects['request_id']=req
  post(first,dict(action='change.review',request_id=req,approve=True),status=403)
  post(second,dict(action='change.review',request_id=req,approve=True))
  check('审批人与申请人分离，审批原子更新型号',sql('SELECT model FROM charging_pile WHERE pile_id=%s',(pile,))[0]['model']=='MODEL-NEW')
  post(second,dict(action='change.review',request_id=req,approve=True),status=409)
  with database_connection() as conn:
   conn.begin()
   try:
    try:
     with conn.cursor() as c:c.execute("UPDATE equipment_change_request SET state='PENDING',reviewer_id=NULL,reviewed_at=NULL WHERE request_id=%s",(req,))
    except Exception as exc:assert exc.args[0]==1644
    else:raise AssertionError('数据库允许已审批申请逆转')
   finally:conn.rollback()
  check('数据库触发器拒绝绕过审批状态机',True)
  barrier=threading.Barrier(2);racekey=str(uuid4());racebody={'action':'operator.create','name':'RACE-'+suffix}
  def worker():
   client=login(accounts[0][0])
   try:barrier.wait(timeout=10);return post(client,racebody,racekey)
   finally:client.close()
  with ThreadPoolExecutor(max_workers=2) as pool:
   futures=[pool.submit(worker) for _ in range(2)];results=[f.result(timeout=30) for f in futures]
  check('两连接同键只登记一次且一笔重放',results[0]['object_id']==results[1]['object_id'] and sum(r['replayed'] for r in results)==1)
  check('业务拒绝保留失败审计',len(sql("SELECT event_id FROM console_security_event WHERE account_id IN (SELECT account_id FROM console_account WHERE username IN (%s,%s)) AND outcome='WRITE_FAIL'",(accounts[0][0],accounts[1][0])))>=3)
  account_id=sql('SELECT account_id FROM console_account WHERE username=%s',(accounts[0][0],))[0]['account_id']
  with database_connection() as conn:
   conn.begin()
   try:
    from app.web.operations import run_operation
    def failed_callback():
        facility_service.insert(conn,'operator',{'name':'ROLLBACK-'+suffix})
        raise RuntimeError('intentional rollback fixture')
    try:
        run_operation(conn,actor_id=account_id,source_ip='test',request_key='rollback-'+suffix,command={'action':'fixture.rollback'},callback=failed_callback)
    except RuntimeError:
        pass
    else:
        raise AssertionError('回滚夹具应失败')
   finally:conn.rollback()
  check('业务和幂等审计共同回滚',not sql('SELECT operator_id FROM `operator` WHERE name=%s',('ROLLBACK-'+suffix,)) and not sql('SELECT event_id FROM console_security_event WHERE request_key=%s',('rollback-'+suffix,)))
 finally:
  for client in clients:client.close()
  for name,_ in accounts:
   sql('DELETE FROM console_session WHERE account_id IN (SELECT account_id FROM console_account WHERE username=%s)',(name,))
   sql('UPDATE console_account SET enabled=FALSE,auth_version=auth_version+1 WHERE username=%s',(name,))
  Path(output).write_text(json.dumps({'checks':checks,'objects':objects,'test_prefix':suffix,'note':'测试设施、健康遥测、型号申请及审计保留；临时运营账号禁用，会话删除。回滚夹具无残留。'},ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser(description='真实测试库设施HTTP验收，会保留标记夹具与审计，临时账号禁用')
 parser.add_argument('output',help='JSON验收报告输出路径')
 run(parser.parse_args().output)

"""B数据库部署与实测。需本机管理员密码文件；不输出凭据。--deploy先私有备份再安装缺失增量。"""
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import argparse,hashlib,json,re,secrets,statistics,subprocess,sys,tempfile,os,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pymysql
from app.database.config import DatabaseConfig

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--admin-password-file',required=True);parser.add_argument('--output',required=True)
 parser.add_argument('--transaction-fixture-report',default='docs/verification/2026-12-04-b-transactions/real-http-final.json',help='本机交易夹具报告，须对应仍保留的TX测试数据')
 parser.add_argument('--deploy',action='store_true');parser.add_argument('--mysqldump');parser.add_argument('--backup-dir')
 a=parser.parse_args();cfg=DatabaseConfig.from_env();pw=Path(a.admin_password_file).read_text().strip()
 def connect(user='root',password=pw):return pymysql.connect(host=cfg.host,port=cfg.port,user=user,password=password,database=cfg.database,charset='utf8mb4',cursorclass=pymysql.cursors.DictCursor,autocommit=False,init_command="SET SESSION time_zone='+08:00'")
 admin=connect();out=Path(a.output);out.mkdir(parents=True,exist_ok=True);checks=[];users=[];tag=secrets.token_hex(6);fixture=None
 def sql(q,args=None):
  with admin.cursor() as c:c.execute(q,args);return list(c.fetchall())
 def check(name,ok):
  if not ok:raise AssertionError(name)
  checks.append({'check':name,'result':'PASS'});print('PASS',name)
 def source(path):
  delimiter=';';buffer=[]
  with admin.cursor() as c:
   for line in Path(path).read_text(encoding='utf-8').splitlines():
    if line.lstrip().startswith('--') or not line.strip():continue
    if line.upper().startswith('DELIMITER '):delimiter=line.split()[1];continue
    buffer.append(line)
    if line.rstrip().endswith(delimiter):
     statement='\n'.join(buffer).rstrip()[:-len(delimiter)];c.execute(statement)
     while c.nextset():pass
     buffer=[]
  assert not buffer
 def call(conn,q,args):
  with conn.cursor() as c:
   c.execute(q,args)
   while c.nextset():pass
   c.execute('SELECT @b_test_id AS id');return c.fetchone()['id']
 def denied(conn,label,q,args=(),codes=(1142,1143,1370)):
  try:
   with conn.cursor() as c:c.execute(q,args)
  except pymysql.MySQLError as e:check(label,e.args[0] in codes)
  else:raise AssertionError(label+'未被拒绝')
  finally:conn.rollback()
 try:
  if a.deploy:
   assert a.mysqldump and a.backup_dir,'部署前必须配置私有备份'
   assert not sql("SELECT ROUTINE_NAME FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=DATABASE() AND ROUTINE_NAME='sp_b_record_refund'"),'已安装，禁止重复部署'
   assert not sql("SELECT User FROM mysql.user WHERE User='cp_b_refund_definer'"),'同名DEFINER已存在，先人工核对权限'
   backupdir=Path(a.backup_dir);backupdir.mkdir(parents=True,exist_ok=True)
   stamp=datetime.now().strftime('%Y%m%d_%H%M%S');backup=backupdir/('before_b_database_'+stamp+'.sql')
   handle=tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=backupdir,suffix='.cnf',delete=False)
   try:
    escaped=pw.replace(chr(92),chr(92)*2).replace(chr(34),chr(92)+chr(34))
    handle.write('[client]\nuser=root\npassword="'+escaped+'"\nhost='+cfg.host+'\nport='+str(cfg.port)+'\n');handle.close()
    with backup.open('xb') as stream:
     subprocess.run([a.mysqldump,'--defaults-extra-file='+handle.name,'--single-transaction','--routines','--triggers','--events','--no-tablespaces','--set-gtid-purged=OFF',cfg.database],stdout=stream,stderr=subprocess.PIPE,check=True)
   finally:
    handle.close();Path(handle.name).unlink(missing_ok=True)
   (out/'backup.json').write_text(json.dumps({'file':backup.name,'bytes':backup.stat().st_size,'sha256':hashlib.sha256(backup.read_bytes()).hexdigest()},indent=2),encoding='utf-8')
   source('sql/B/09_refund_procedure.sql');source('sql/B/10_security_roles.sql');admin.commit()
   check('备份后部署B②过程、锁定DEFINER和三个数据库角色',True)
  env=sql('SELECT VERSION() AS version,@@session.time_zone AS time_zone,CURRENT_TIMESTAMP AS checked_at')[0]
  metadata=sql("SELECT ROUTINE_NAME,SECURITY_TYPE,DEFINER FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=DATABASE() AND ROUTINE_NAME IN ('sp_b_record_refund','sp_b_review_equipment_change')")
  check('①②各有实际存储过程',len(metadata)==2)
  views=sql("SELECT TABLE_NAME FROM information_schema.VIEWS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME LIKE 'v_b_%'")
  check('两线各三个视图',len(views)>=6)
  triggers=sql("SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE() AND TRIGGER_NAME IN ('b_change_review_guard','b_billed_order_guard','b_fee_snapshot_no_update','b_fee_snapshot_no_delete')")
  check('设施审批与交易快照保护触发器存在',len(triggers)==4)
  check('退款DEFINER禁止登录',sql("SELECT account_locked FROM mysql.user WHERE User='cp_b_refund_definer' AND Host='localhost'")[0]['account_locked']=='Y')
  globals=sql("SELECT PRIVILEGE_TYPE FROM information_schema.USER_PRIVILEGES WHERE GRANTEE=%s",("'cp_b_refund_definer'@'localhost'",))
  check('锁定DEFINER无全局业务或管理权限',all(row['PRIVILEGE_TYPE']=='USAGE' for row in globals))
  definer_grants=sql("SHOW GRANTS FOR 'cp_b_refund_definer'@'localhost'")
  # Use only the explicitly marked transaction fixture; all positive capability probes roll back.
  fixture_report=json.loads(Path(a.transaction_fixture_report).read_text(encoding='utf-8'))
  order_id=fixture_report['objects']['order_id']
  payments=sql("SELECT p.payment_id,p.amount FROM payment_record p JOIN charging_order o ON o.order_id=p.order_id JOIN charging_gun g ON g.gun_id=o.gun_id JOIN station s ON s.station_id=g.station_id WHERE p.order_id=%s AND p.status='SUCCESS' AND p.amount=6 AND s.name=%s",(order_id,'TX-'+fixture_report['test_prefix']+'-main'));assert payments,'需先准备交易验收夹具'
  payment=payments[0]['payment_id']
  pile=sql("SELECT pile_id,model FROM charging_pile WHERE serial_no LIKE 'TX-%%' ORDER BY pile_id DESC LIMIT 1")[0]
  with admin.cursor() as c:
   c.execute("INSERT INTO equipment_change_request(pile_id,requester_id,old_model,proposed_model,reason) VALUES(%s,123,%s,%s,%s)",(pile['pile_id'],pile['model'],'RBAC-'+tag,'B数据库权限测试申请，仅验收用途'))
   fixture=c.lastrowid
  admin.commit()
  grant_evidence={}
  for i,role in enumerate(['cp_b_reporting','cp_b_facility_reviewer','cp_b_refund_recorder']):
   name='b_probe_'+tag+'_'+str(i);password=secrets.token_urlsafe(24);users.append(name)
   sql("CREATE USER %s@'%%' IDENTIFIED BY %s",(name,password))
   sql("GRANT '"+role+"'@'%%' TO %s@'%%'",(name,))
   sql("SET DEFAULT ROLE ALL TO %s@'%%'",(name,));admin.commit()
   conn=connect(name,password)
   try:
    with conn.cursor() as c:
     c.execute('SELECT CURRENT_ROLE() AS active_role');active=c.fetchone()['active_role']
     for view in views:c.execute('SELECT * FROM `'+view['TABLE_NAME']+'` LIMIT 1');c.fetchall()
    check(role+' 实际账号激活角色并读取全部B视图',role in active)
    denied(conn,role+' 拒读D车主密文','SELECT phone_ciphertext FROM `user` LIMIT 1')
    denied(conn,role+' 拒改账单金额','UPDATE charging_order SET gross_amount=gross_amount WHERE order_id=0')
    denied(conn,role+' 拒删退款记录','DELETE FROM refund_record WHERE refund_id=0')
    denied(conn,role+' 拒直接插入退款表',"INSERT INTO refund_record(payment_id,refund_ref,amount,reason) SELECT %s,'forbidden',1,'probe' WHERE 0",(payment,))
    denied(conn,role+' 无DROP权限','DROP TABLE `b_absent_probe_'+tag+'`')
    if role=='cp_b_facility_reviewer':
     with conn.cursor() as c:
      c.execute('CALL sp_b_review_equipment_change(%s,456,TRUE)',(fixture,))
      while c.nextset():pass
      c.execute('SELECT model FROM charging_pile WHERE pile_id=%s',(pile['pile_id'],));changed=c.fetchone()['model']
     conn.rollback();check('设施审核角色可真实审批并完整回滚',changed=='RBAC-'+tag and sql('SELECT model FROM charging_pile WHERE pile_id=%s',(pile['pile_id'],))[0]['model']==pile['model'])
    else:denied(conn,role+' 拒调用设施审批过程','CALL sp_b_review_equipment_change(%s,456,TRUE)',(fixture,))
    if role=='cp_b_refund_recorder':
     before=sql('SELECT COUNT(*) AS n FROM refund_record WHERE payment_id=%s',(payment,))[0]['n']
     rid=call(conn,'CALL sp_b_record_refund(%s,%s,0.01,%s,NULL,@b_test_id)',(payment,'RBAC-'+tag,'仅权限验收，事务回滚'))
     conn.rollback();check('财务角色仅经过程登记退款并可回滚',bool(rid) and sql('SELECT COUNT(*) AS n FROM refund_record WHERE payment_id=%s',(payment,))[0]['n']==before)
     denied(conn,'过程拒绝超退','CALL sp_b_record_refund(%s,%s,999999,%s,NULL,@b_test_id)',(payment,'OVER-'+tag,'超额测试'),(1644,))
     denied(conn,'过程拒绝超过两位金额精度','CALL sp_b_record_refund(%s,%s,0.001,%s,NULL,@b_test_id)',(payment,'PREC-'+tag,'精度测试'),(1644,))
    else:denied(conn,role+' 拒调用退款过程','CALL sp_b_record_refund(%s,%s,0.01,%s,NULL,@b_test_id)',(payment,'DENY-'+tag,'拒绝测试'))
   finally:conn.rollback();conn.close()
   grant_evidence[role]=sql('SHOW GRANTS FOR '+"'"+role+"'@'%'")
  admin.rollback()
  # One repeatable-read snapshot for equality and plan comparisons.
  with admin.cursor() as c:
   c.execute('START TRANSACTION READ ONLY')
   c.execute("SET @b_start='2026-11-01',@b_end='2026-12-01',@b_cutoff='2030-01-01'")
   source_text=Path('sql/B/11_query_alternatives.sql').read_text(encoding='utf-8')
   queries=re.findall(r'-- QUERY (F[123]|T[123])([AB]) ([^\n]+)\n(.*?);',source_text,re.S)
   assert len(queries)==12
   groups={};comparison=[]
   def normalized(rows):
    def value(v):
     if isinstance(v,(int,Decimal)):return format(Decimal(v).normalize(),'f')
     if hasattr(v,'isoformat'):return v.isoformat()
     return v
    return [{k:value(v) for k,v in row.items()} for row in rows]
   for key,variant,title,query in queries:
    c.execute(query);rows=normalized(c.fetchall());groups.setdefault(key,{})[variant]=(title,query,rows)
   for key,pair in groups.items():
    check(key+' 两种SQL结果非空且完全一致',bool(pair['A'][2]) and pair['A'][2]==pair['B'][2])
    item={'id':key,'business':'①' if key.startswith('F') else '②','title':pair['A'][0],'rows':len(pair['A'][2]),'sha256':hashlib.sha256(json.dumps(pair['A'][2],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),'plans':{}}
    timings={'A':[],'B':[]};client_times={'A':[],'B':[]}
    for repeat in range(3):
     for variant in (['A','B'] if repeat%2==0 else ['B','A']):
      started=time.perf_counter();c.execute(pair[variant][1]);c.fetchall()
      client_times[variant].append((time.perf_counter()-started)*1000)
      c.execute('EXPLAIN ANALYZE '+pair[variant][1]);plan='\n'.join(str(next(iter(row.values()))) for row in c.fetchall())
      match=re.search(r'actual time=[0-9.eE+-]+\.\.([0-9.eE+-]+)',plan);assert match,plan
      timings[variant].append(float(match[1]))
      if repeat==0:(out/(key+variant+'-explain.txt')).write_text(plan.rstrip()+'\n',encoding='utf-8')
    for variant in ['A','B']:item['plans'][variant]={'root_ms_samples':timings[variant],'median_root_ms':statistics.median(timings[variant]),'client_ms_samples':client_times[variant],'median_client_ms':statistics.median(client_times[variant])}
    comparison.append(item)
  admin.rollback()
  indexes=sql("SELECT TABLE_NAME,INDEX_NAME,NON_UNIQUE,SEQ_IN_INDEX,COLUMN_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN ('station','charging_pile','charging_gun','tariff_rule','tariff_band','charging_order','order_fee_detail','meter_reading','payment_record','refund_record') ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX")
  (out/'results.json').write_text(json.dumps({'environment':env,'checks':checks,'routines':metadata,'views':views,'triggers':triggers,'role_grants':grant_evidence,'definer_grants':definer_grants,'queries':comparison,'indexes':indexes,'fixture_request_id':fixture,'fixture_order_id':order_id,'note':'角色探针全部回滚；RBAC测试申请保留PENDING并明确标识；临时登录账号清理，角色/锁定DEFINER保留。时间样本仅小型测试库实测，不是普遍性能结论。'},ensure_ascii=False,default=str,indent=2),encoding='utf-8')
 finally:
  admin.rollback()
  for name in users:
   with admin.cursor() as c:c.execute("DROP USER IF EXISTS %s@'%%'",(name,))
  admin.commit();admin.close()
 with connect() as cleanup:
  with cleanup.cursor() as c:
   c.execute("SELECT COUNT(*) AS n FROM mysql.user WHERE User LIKE %s",('b_probe_'+tag+'_%',))
   remaining=c.fetchone()['n']
 check('临时数据库登录账号全部清理',remaining==0)
 result_path=out/'results.json';report=json.loads(result_path.read_text(encoding='utf-8'))
 report['checks']=checks;report['temporary_accounts_remaining']=remaining
 result_path.write_text(json.dumps(report,ensure_ascii=False,default=str,indent=2),encoding='utf-8')
 print('B database checks complete:',len(checks))
if __name__=='__main__':main()

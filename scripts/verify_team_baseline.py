"""统一验收入口。写入场景需显式授权并提供仓库外备份路径。"""
from pathlib import Path
import argparse
from datetime import datetime
import hashlib
import json
import os
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database.config import DatabaseConfig
from app.database.connection import database_connection
ROOT = Path(__file__).resolve().parents[1]

def snapshot():
    with database_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT VERSION() AS version,@@port AS port,DATABASE() AS db,@@session.time_zone AS time_zone')
            environment = cur.fetchone()
            cur.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME")
            names = [r['TABLE_NAME'] for r in cur.fetchall()]
            tables = {}
            for name in names:
                cur.execute('SELECT * FROM `' + name.replace('`', '``') + '`')
                rows = sorted(json.dumps(r, sort_keys=True, default=str, ensure_ascii=False) for r in cur.fetchall())
                tables[name] = {'rows': len(rows), 'sha256': hashlib.sha256('\n'.join(rows).encode()).hexdigest()}
            return {'environment': environment, 'tables': tables}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--mysql', type=Path, required=True)
    parser.add_argument('--write-checks', action='store_true')
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--backup-user')
    parser.add_argument('--backup-password-file', type=Path)
    parser.add_argument('--console-user',required=True,help='用于真实API验收的运营账号，需ADMIN或VIEWER')
    parser.add_argument('--console-password-file',type=Path,help='本机受限密码文件；省略时交互输入')
    args = parser.parse_args()
    if args.write_checks and (not args.backup or args.backup.resolve().is_relative_to(ROOT)):
        parser.error('写入场景必须指定仓库外 --backup 文件')
    out = args.output.resolve()
    if out.exists() and any(out.iterdir()):
        parser.error('输出目录非空，请使用新目录以保留历史证据')
    out.mkdir(parents=True, exist_ok=True)
    report = {'started_at': datetime.now().isoformat(), 'baseline': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(), 'checks': []}
    def save():
        (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1')
    def run(name, command, sql=False):
        result = subprocess.run(command,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',timeout=180)
        (out/(name+'.txt')).write_text(result.stdout,encoding='utf-8')
        bad = any(line.rstrip().split(chr(9))[-1] in ('FAIL','WARN','CHECK') for line in result.stdout.splitlines()) if sql else False
        item = {'name': name, 'exit_code':result.returncode, 'result':'PASS' if result.returncode==0 and not bad else 'FAIL'}
        report['checks'].append(item)
        save()
        print(name,item['result'],flush=True)
        if item['result']!='PASS':
            raise RuntimeError(name+'失败，查看对应输出；后续检查已停止')
    before = snapshot()
    report['before'] = before
    support={'device_telemetry_partitioned','c_alarm_escalation_notification','console_account','console_session','console_security_event'}
    business={k:v for k,v in before['tables'].items() if k not in support}
    if not before['environment']['version'].startswith('8.4.') or len(business)!=51 or any(t['rows']<20 for t in business.values()):
        raise RuntimeError('环境或51张业务表最低数据量不符合要求；支持表单独统计')
    if args.write_checks:
        cfg = DatabaseConfig.from_env()
        dump = args.mysql.with_name('mysqldump.exe')
        args.backup.parent.mkdir(parents=True,exist_ok=True)
        backup_password = args.backup_password_file.read_text(encoding='utf-8').strip() if args.backup_password_file else cfg.password
        command=[str(dump),'--no-defaults','--protocol=TCP','-h'+cfg.host,'-P'+str(cfg.port),'-u'+(args.backup_user or cfg.user),'--single-transaction','--routines','--triggers','--events','--hex-blob','--no-tablespaces','--set-gtid-purged=OFF',cfg.database]
        if cfg.ssl_ca:
            command[2:2]=['--ssl-mode=VERIFY_CA','--ssl-ca='+cfg.ssl_ca]
        with args.backup.open('xb') as stream:
            result=subprocess.run(command,env=dict(env,MYSQL_PWD=backup_password),stdout=stream,stderr=subprocess.PIPE,timeout=120)
        if result.returncode:
            raise RuntimeError('备份失败；未开始写入检查：'+result.stderr.decode('utf-8',errors='replace').replace(backup_password,'[REDACTED]'))
        report['backup']={'bytes':args.backup.stat().st_size,'sha256':hashlib.sha256(args.backup.read_bytes()).hexdigest(),'note':'备份仅保留于仓库外；未执行恢复，本轮不宣称恢复验收'}
    try:
        run('pytest',[sys.executable,'-m','pytest','-q','-p','no:cacheprovider'])
        for name,path in [('all_sql','sql/00_verify_all.sql'),('d_sql','sql/D/00_verify_d_all.sql')]:
            run(name,[sys.executable,'-m','app.run_sql','--file',path,'--mysql',str(args.mysql)],sql=True)
        if args.write_checks:
            run('a_module',[sys.executable,'tests/verify_a_module.py','--output',str(out/'a_module')])
            run('a_boundaries',[sys.executable,'tests/verify_a_boundaries.py','--output',str(out/'a_boundaries')])
            run('b_structure',[sys.executable,'tests/verify_b_structure.py','--output',str(out/'b_structure')])
            run('b_queries',[sys.executable,'tests/verify_b_queries.py',str(out/'b_query_correctness.json')])
            run('b_workflow',[sys.executable,'tests/verify_b_workflow.py','--output',str(out/'b_workflow.json')])
            run('c_gap_closure',[sys.executable,'-m','app.run_sql','--file','sql/C/11_gap_closure_tests.sql','--mysql',str(args.mysql)],sql=True)
            run('c_module',[sys.executable,'tests/verify_c_module.py','--output',str(out/'c_module')])
            run('abcd_integration',[sys.executable,'tests/verify_abcd_integration.py','--output',str(out/'abcd_integration.json')])
        for name,path in [('b_query_sql','sql/B/06_business_queries.sql'),('b_explain','sql/B/07_explain.sql')]:
            run(name,[sys.executable,'-m','app.run_sql','--file',path,'--mysql',str(args.mysql)],sql=True)
        from fastapi.testclient import TestClient
        from app.web.main import app
        paths=['/api/health','/api/overview','/api/overview?month=2026-11','/api/stations']
        paths += ['/api/resources/'+r for r in ['orders','settlements','alarms','work-orders','inventory','members','reservations','queues','notices']]
        from getpass import getpass
        password=args.console_password_file.read_text(encoding='utf-8').strip() if args.console_password_file else getpass('运营验收账号密码：')
        with TestClient(app) as client:
            login=client.post('/api/auth/login',json={'username':args.console_user,'password':password},headers={'x-console-request':'1'})
            if login.status_code!=200:raise RuntimeError('运营账号认证失败，未绕过权限校验')
            results=[{'path':p,'status':client.get(p).status_code} for p in paths]
            for entity,key,url in [('orders','order_id','orders'),('stations','station_id','stations')]:
                data=client.get('/api/resources/orders' if entity=='orders' else '/api/stations').json()
                row=data['items'][0]
                path='/api/'+url+'/'+str(row[key])
                results.append({'path':path,'status':client.get(path).status_code})
            logout=client.post('/api/auth/logout',headers={'x-console-request':'1','x-csrf-token':login.json()['csrf_token']})
            if logout.status_code!=200:raise RuntimeError('验收会话退出失败')
        (out/'api.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        report['checks'].append({'name':'real_api','result':'PASS' if all(r['status']==200 for r in results) else 'FAIL','count':len(results)})
    finally:
        report['after']=snapshot()
        report['changed_tables']={k:{'before':v['rows'],'after':report['after']['tables'][k]['rows']} for k,v in before['tables'].items() if v!=report['after']['tables'][k]}
        report['finished_at']=datetime.now().isoformat()
        save()
    if any(c['result']!='PASS' for c in report['checks']):
        raise RuntimeError('存在失败检查')

if __name__=='__main__':
    main()

"""真实MySQL/HTTP认证验收；临时账号结束时禁用，保留安全审计。"""
from pathlib import Path
import json,secrets,sys
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.web.main import app
from app.web.auth import COOKIE,password_hash,token_hash
from app.database.connection import database_connection,transaction

def run(output):
    suffix=uuid4().hex[:16]
    username='verify_auth_'+suffix
    warehouse='verify_stock_'+suffix
    password=secrets.token_urlsafe(24)
    checks=[]
    headers={'x-console-request':'1'}
    def execute(sql,args=()):
      with database_connection() as c:
       with transaction(c):
        with c.cursor() as x:
         x.execute(sql,args)
         return x.fetchall()
    def check(name,ok):
      if not ok:raise AssertionError(name)
      checks.append({'check':name,'result':'PASS'})
      print('PASS',name)
    encoded=password_hash(password)
    try:
      execute('INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s),(%s,%s,%s)',(username,encoded,'ADMIN',warehouse,encoded,'WAREHOUSE'))
      with TestClient(app) as client:
       check('未登录查询被拒绝',client.get('/api/stations').status_code==401)
       for _ in range(5):
        assert client.post('/api/auth/login',json={'username':username,'password':'incorrect-password'},headers=headers).status_code==401
       check('失败5次真实持久锁定，正确密码仍拒绝',client.post('/api/auth/login',json={'username':username,'password':password},headers=headers).status_code==401)
       row=execute('SELECT failed_count,locked_until FROM console_account WHERE username=%s',(username,))[0]
       assert row['failed_count']==5 and row['locked_until'] is not None
       execute('UPDATE console_account SET locked_until=CURRENT_TIMESTAMP-INTERVAL 1 SECOND WHERE username=%s',(username,))
       response=client.post('/api/auth/login',json={'username':username,'password':password},headers=headers)
       check('锁定期结束可登录且Cookie禁止脚本读取',response.status_code==200 and 'HttpOnly' in response.headers.get('set-cookie','') and 'SameSite=strict' in response.headers.get('set-cookie',''))
       data=response.json();csrf=data['csrf_token'];raw=client.cookies.get(COOKIE)
       stored=execute('SELECT token_hash FROM console_session WHERE token_hash=%s',(token_hash(raw),))
       check('仅保存会话摘要，不保存原令牌',len(stored)==1 and stored[0]['token_hash']!=raw)
       check('登录后可查询真实业务数据',client.get('/api/stations').status_code==200)
       me=client.get('/api/auth/me')
       check('身份接口不泄露密码哈希',me.status_code==200 and 'password_hash' not in me.text and password not in me.text)
       check('缺少CSRF无法退出',client.post('/api/auth/logout',headers=headers).status_code==403)
       check('跨来源请求被拒绝',client.post('/api/auth/logout',headers=dict(headers,origin='https://evil.example',**{'x-csrf-token':csrf})).status_code==403)
       check('退出后旧Cookie不能复用',client.post('/api/auth/logout',headers=dict(headers,**{'x-csrf-token':csrf})).status_code==200)
       client.cookies.set(COOKIE,raw)
       assert client.get('/api/stations').status_code==401
       client.cookies.clear()
       assert client.post('/api/auth/login',json={'username':warehouse,'password':password},headers=headers).status_code==200
       check('仓管可读库存但不能读结算',client.get('/api/resources/inventory').status_code==200 and client.get('/api/resources/settlements').status_code==403)
       execute('UPDATE console_session SET last_seen_at=CURRENT_TIMESTAMP-INTERVAL 31 MINUTE WHERE token_hash=%s',(token_hash(client.cookies.get(COOKIE)),))
       check('30分钟闲置会话失效',client.get('/api/resources/inventory').status_code==401)
       client.cookies.clear()
       assert client.post('/api/auth/login',json={'username':warehouse,'password':password},headers=headers).status_code==200
       execute('UPDATE console_session SET expires_at=CURRENT_TIMESTAMP-INTERVAL 1 SECOND WHERE token_hash=%s',(token_hash(client.cookies.get(COOKIE)),))
       check('绝对到期会话失效',client.get('/api/resources/inventory').status_code==401)
       client.cookies.clear()
       assert client.post('/api/auth/login',json={'username':warehouse,'password':password},headers=headers).status_code==200
       execute('UPDATE console_account SET auth_version=auth_version+1 WHERE username=%s',(warehouse,))
       check('账号安全版本变化撤销旧会话',client.get('/api/resources/inventory').status_code==401)
    finally:
      execute('DELETE FROM console_session WHERE account_id IN (SELECT account_id FROM console_account WHERE username IN (%s,%s))',(username,warehouse))
      execute('UPDATE console_account SET enabled=FALSE,auth_version=auth_version+1 WHERE username IN (%s,%s)',(username,warehouse))
      Path(output).write_text(json.dumps({'checks':checks,'note':'临时账号已禁用、会话删除；保留认证审计。未输出密码或令牌。'},ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':run(sys.argv[1])

"""可复用业务写入框架：幂等、业务修改和成功审计同一事务。"""
import hashlib,json,re
from fastapi import HTTPException
from app.database.connection import database_connection,transaction

def fingerprint(command):
    return hashlib.sha256(json.dumps(command,sort_keys=True,default=str,ensure_ascii=False).encode()).hexdigest()

def run_operation(conn,*,actor_id,source_ip,request_key,command,callback):
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{8,64}',request_key):
        raise HTTPException(422,detail={'code':'INVALID_REQUEST_KEY','message':'请提供8至64字符的Idempotency-Key'})
    digest=fingerprint(command)
    with conn.cursor() as c:
        c.execute("""INSERT INTO console_security_event(account_id,source_ip,outcome,request_key,details)
            VALUES(%s,%s,'WRITE_PENDING',%s,%s)
            ON DUPLICATE KEY UPDATE event_id=LAST_INSERT_ID(event_id)""",
            (actor_id,source_ip,request_key,json.dumps({'fingerprint':digest,'action':command['action']})))
        c.execute('SELECT * FROM console_security_event WHERE account_id=%s AND request_key=%s FOR UPDATE',(actor_id,request_key))
        event=c.fetchone();details=json.loads(event['details']) if isinstance(event['details'],str) else event['details']
        if details['fingerprint']!=digest:raise HTTPException(409,detail={'code':'IDEMPOTENCY_CONFLICT','message':'同一请求编号不能用于不同内容'})
        if event['outcome']=='WRITE_OK':return dict(details['result'],replayed=True)
        result=callback()
        details['result']=result
        c.execute("UPDATE console_security_event SET outcome='WRITE_OK',object_type=%s,object_id=%s,details=%s WHERE event_id=%s",
            (result['object_type'],result['object_id'],json.dumps(details,ensure_ascii=False,default=str),event['event_id']))
        return dict(result,replayed=False)

def write_connection():
    with database_connection() as conn:
        with transaction(conn):yield conn


def verify_actor(conn,user):
    with conn.cursor() as c:
        c.execute('SELECT enabled,role,auth_version FROM console_account WHERE account_id=%s FOR SHARE',(int(user['account_id']),))
        account=c.fetchone()
    if not account or not account['enabled'] or account['role']!=user['role'] or account['auth_version']!=user['auth_version']:
        raise HTTPException(401,'账号权限已变化，请重新登录')


def failure_audit(conn,user,request,code):
    import pymysql,logging
    conn.rollback()
    try:
        with conn.cursor() as c:
            c.execute("INSERT INTO console_security_event(account_id,source_ip,outcome,details) VALUES(%s,%s,'WRITE_FAIL',%s)",
                (user['account_id'],request.client.host if request.client else 'unknown',json.dumps({'code':code,'action_path':request.url.path})))
        conn.commit()
    except pymysql.MySQLError:
        conn.rollback()
        logging.getLogger(__name__).warning('Business failure audit unavailable')

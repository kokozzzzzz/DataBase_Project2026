"""运营账号、服务端会话及权限依赖；不复用车主余额/会员身份作为权限。"""
from datetime import timedelta
import hashlib
import hmac
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, ConfigDict
from app.database.connection import database_connection, transaction

COOKIE = 'chargeflow_session'
ALL = frozenset(['overview','stations','orders','alarms','work-orders','inventory','members','settlements','reservations','queues','notices'])
ROLE_READS = {
 'ADMIN': ALL, 'VIEWER': ALL,
 'STATION': frozenset(['stations','orders','reservations','queues']),
 'MAINTENANCE': frozenset(['stations','alarms','work-orders','inventory']),
 'WAREHOUSE': frozenset(['inventory','work-orders']),
 'MEMBERSHIP': frozenset(['members']),
 'FINANCE': frozenset(['orders','settlements']),
 'NOTICE': frozenset(['stations','notices','reservations','queues']),
}

PASSWORD_MIN = 8
PASSWORD_MAX = 128
PASSWORD_RANGE = f'{PASSWORD_MIN} 至 {PASSWORD_MAX} 个字符'


def password_hash(password):
    if not isinstance(password,str) or not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise ValueError(f'密码长度须为 {PASSWORD_RANGE}')
    salt=secrets.token_bytes(16)
    digest=hashlib.scrypt(password.encode(),salt=salt,n=32768,r=8,p=1,maxmem=128*1024*1024)
    return 'scrypt$'+salt.hex()+'$'+digest.hex()

def password_matches(password, encoded):
    try:
        algorithm,salt,digest=encoded.split('$')
        if algorithm!='scrypt' or len(salt)!=32 or len(digest)!=128 or len(password)>PASSWORD_MAX:
            return False
        actual=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=1,maxmem=128*1024*1024)
        return hmac.compare_digest(actual.hex(),digest)
    except (ValueError,TypeError,AttributeError):
        return False

DUMMY_HASH=password_hash(secrets.token_urlsafe(24))

def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()

def csrf_token(token):
    return hashlib.sha256(('csrf:'+token).encode()).hexdigest()

def session_valid(row, now):
    return (row['enabled'] and row['session_version']==row['auth_version']
        and row['expires_at']>now and row['last_seen_at']+timedelta(minutes=30)>now)

def principal(row):
    return {'account_id':str(row['account_id']),'username':row['username'],'role':row['role'],
            'permissions':sorted(ROLE_READS.get(row['role'],())),'auth_version':row['auth_version']}

def authorize(user, permission):
    # 权限以服务端账号角色为准，不信任请求中的role或permissions。
    if permission not in ROLE_READS.get(user['role'],()):
        raise HTTPException(403,'当前账号无此操作权限')

def auth_connection():
    with database_connection() as conn:
        with transaction(conn):
            yield conn

def current_principal(request:Request,conn=Depends(auth_connection)):
    token=request.cookies.get(COOKIE,'')
    if not 32<=len(token)<=128:
        raise HTTPException(401,'请先登录工作台')
    with conn.cursor() as c:
        c.execute("""SELECT a.*,s.auth_version AS session_version,s.last_seen_at,s.expires_at
            FROM console_session s JOIN console_account a ON a.account_id=s.account_id
            WHERE token_hash=%s FOR UPDATE""",(token_hash(token),))
        row=c.fetchone()
        c.execute('SELECT CURRENT_TIMESTAMP AS now_time')
        now=c.fetchone()['now_time']
        if row is None or not session_valid(row,now):
            raise HTTPException(401,'登录已失效，请重新登录')
        c.execute('UPDATE console_session SET last_seen_at=%s WHERE token_hash=%s',(now,token_hash(token)))
    # 释放认证行锁，业务写连接将在自身事务再次校验账号版本。
    conn.commit()
    return principal(row)

def mutation_origin(request:Request):
    origin=request.headers.get('origin')
    expected=str(request.base_url).rstrip('/')
    if request.headers.get('x-console-request')!='1' or (origin and origin!=expected):
        raise HTTPException(403,'请求来源校验失败')

def require_permission(permission):
    def dependency(user=Depends(current_principal)):
        authorize(user,permission)
        return user
    return dependency

class Login(BaseModel):
    model_config=ConfigDict(extra='forbid')
    username:str=Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9_.-]+$')
    password:str=Field(min_length=1,max_length=PASSWORD_MAX)

router=APIRouter(prefix='/api/auth',tags=['运营登录'])

@router.post('/login',dependencies=[Depends(mutation_origin)])
def login(body:Login,request:Request,response:Response,conn=Depends(auth_connection)):
    ip=request.client.host if request.client else 'unknown'
    with conn.cursor() as c:
        c.execute('SELECT CURRENT_TIMESTAMP AS now_time')
        now=c.fetchone()['now_time']
        c.execute("""SELECT COUNT(*) AS n FROM console_security_event
            WHERE source_ip=%s AND outcome='LOGIN_FAILED' AND occurred_at>%s""",(ip,now-timedelta(minutes=15)))
        if c.fetchone()['n']>=30:
            raise HTTPException(429,'登录尝试过多，请稍后重试')
        c.execute('SELECT * FROM console_account WHERE username=%s FOR UPDATE',(body.username,))
        row=c.fetchone()
        matched=password_matches(body.password,row['password_hash'] if row else DUMMY_HASH)
        locked=row and row['locked_until'] and row['locked_until']>now
        ok=bool(row and row['enabled'] and not locked and matched)
        if ok and row["role"] in ("OWNER","ENTERPRISE"):
            if row["role"]=="OWNER":
                c.execute("SELECT 1 FROM `user` WHERE user_id=%s AND user_status='ACTIVE'",(row["owner_id"],))
            else:
                c.execute("SELECT 1 FROM enterprise_customer WHERE enterprise_id=%s AND status='ACTIVE'",(row["enterprise_id"],))
            ok=bool(c.fetchone())
        account_id=row['account_id'] if row else None
        if not ok:
            if row and not locked:
                recent=row['failed_since'] and row['failed_since']>now-timedelta(minutes=15)
                count=row['failed_count']+1 if recent else 1
                c.execute('UPDATE console_account SET failed_count=%s,failed_since=%s,locked_until=%s WHERE account_id=%s',
                    (count,row['failed_since'] if recent else now,now+timedelta(minutes=15) if count>=5 else None,account_id))
            c.execute("INSERT INTO console_security_event(account_id,source_ip,outcome) VALUES(%s,%s,'LOGIN_FAILED')",(account_id,ip))
            # 失败计数和审计必须提交，不能因返回401被事务回滚。
            conn.commit()
            raise HTTPException(401,'账号或密码错误，或账号暂不可用')
        c.execute('UPDATE console_account SET failed_count=0,failed_since=NULL,locked_until=NULL WHERE account_id=%s',(account_id,))
        token=secrets.token_urlsafe(32)
        c.execute('INSERT INTO console_session(token_hash,account_id,auth_version,expires_at) VALUES(%s,%s,%s,%s)',
            (token_hash(token),account_id,row['auth_version'],now+timedelta(hours=8)))
        c.execute("INSERT INTO console_security_event(account_id,source_ip,outcome) VALUES(%s,%s,'LOGIN_OK')",(account_id,ip))
    response.set_cookie(COOKIE,token,httponly=True,samesite='strict',secure=request.url.scheme=='https',max_age=8*3600,path='/')
    response.headers['Cache-Control']='no-store'
    return {'user':principal(row),'csrf_token':csrf_token(token)}

@router.get('/me')
def me(request:Request,response:Response,user=Depends(current_principal)):
    response.headers['Cache-Control']='no-store'
    return {'user':user,'csrf_token':csrf_token(request.cookies[COOKIE])}

@router.post('/logout',dependencies=[Depends(mutation_origin)])
def logout(request:Request,response:Response,user=Depends(current_principal),conn=Depends(auth_connection)):
    token=request.cookies.get(COOKIE,'')
    if not hmac.compare_digest(request.headers.get('x-csrf-token',''),csrf_token(token)):
        raise HTTPException(403,'请求校验失败，请刷新页面')
    with conn.cursor() as c:
        c.execute('DELETE FROM console_session WHERE token_hash=%s',(token_hash(token),))
        c.execute("INSERT INTO console_security_event(account_id,source_ip,outcome) VALUES(%s,%s,'LOGOUT')",(user['account_id'],request.client.host if request.client else 'unknown'))
    response.delete_cookie(COOKIE,path='/')
    return {'status':'ok'}

ACTION_ROLES = {
 'd.customer.register':frozenset(['ADMIN','MEMBERSHIP']),
 'd.customer.verify':frozenset(['ADMIN']),
 'd.vehicle.bind':frozenset(['ADMIN','MEMBERSHIP']),
 'd.vehicle.unbind':frozenset(['ADMIN','MEMBERSHIP']),
 'd.promotion.create':frozenset(['ADMIN','MEMBERSHIP']),
 'd.promotion.update':frozenset(['ADMIN','MEMBERSHIP']),
 'd.promotion.submit':frozenset(['ADMIN','MEMBERSHIP']),
 'd.promotion.review':frozenset(['ADMIN']),
 'd.promotion.status':frozenset(['ADMIN']),
 'd.fleet.limit':frozenset(['ADMIN','MEMBERSHIP']),
 'a.reservation.create':frozenset(['ADMIN','STATION']),
 'a.reservation.reschedule':frozenset(['ADMIN','STATION']),
 'a.reservation.change-gun':frozenset(['ADMIN','STATION']),
 'a.reservation.cancel':frozenset(['ADMIN','STATION']),
 'a.reservation.check-in':frozenset(['ADMIN','STATION']),
 'a.queue.join':frozenset(['ADMIN','STATION']),
 'a.queue.call-next':frozenset(['ADMIN','STATION']),
 'a.queue.check-in':frozenset(['ADMIN','STATION']),
 'a.queue.cancel':frozenset(['ADMIN','STATION']),
 'a.parking.release':frozenset(['ADMIN','STATION']),
 'a.admission.expire':frozenset(['ADMIN','STATION']),
 'a.checkin.release-stale':frozenset(['ADMIN','STATION']),
 'a.notice.create':frozenset(['ADMIN','NOTICE']),
 'a.notice.update':frozenset(['ADMIN','NOTICE']),
 'a.notice.publish':frozenset(['ADMIN','NOTICE']),
 'a.notice.withdraw':frozenset(['ADMIN','NOTICE']),
 'a.notice.recovery':frozenset(['ADMIN','NOTICE']),
 'a.notice.expire':frozenset(['ADMIN','NOTICE']),
 'a.notification.status':frozenset(['ADMIN','NOTICE']),
 'b.facility.manage':frozenset(['ADMIN','STATION']),
 'b.order.open':frozenset(['ADMIN','STATION']),
 'b.order.reading':frozenset(['ADMIN','STATION']),
 'b.order.finish':frozenset(['ADMIN','STATION']),
 'b.order.review':frozenset(['ADMIN','STATION']),
 'b.order.confirm':frozenset(['ADMIN','STATION']),
 'b.payment.record':frozenset(['ADMIN','FINANCE']),
 'b.refund.record':frozenset(['ADMIN','FINANCE']),
 'd.coupon.issue':frozenset(['ADMIN','MEMBERSHIP']),
 'd.membership.change':frozenset(['ADMIN','MEMBERSHIP']),
 'd.vehicle.status':frozenset(['ADMIN','MEMBERSHIP']),
 'd.fleet.join':frozenset(['ADMIN','MEMBERSHIP']),
 'd.fleet.leave':frozenset(['ADMIN','MEMBERSHIP']),
 'd.settlement.generate':frozenset(['ADMIN','FINANCE']),
 'd.settlement.evidence':frozenset(['ADMIN','FINANCE']),
 'd.settlement.confirm':frozenset(['ADMIN','FINANCE']),
 'd.difference.record':frozenset(['ADMIN','FINANCE']),
 'd.difference.confirm':frozenset(['ADMIN','FINANCE']),
 'd.difference.record-operator':frozenset(['ADMIN','FINANCE']),
 'd.settlement.compare':frozenset(['ADMIN','FINANCE']),
 'd.difference.review':frozenset(['ADMIN']),
 'd.difference.adjust':frozenset(['ADMIN','FINANCE']),
 'd.invoice.issue':frozenset(['ADMIN','FINANCE']),
 'd.invoice.red':frozenset(['ADMIN','FINANCE']),
 'c.work-order.dispatch':frozenset(['ADMIN','MAINTENANCE']),
 'c.work-order.advance':frozenset(['ADMIN','MAINTENANCE']),
 'c.work-order.verify':frozenset(['ADMIN','MAINTENANCE']),
 'c.work-order.cancel':frozenset(['ADMIN','MAINTENANCE']),
 'c.work-order.plan-part':frozenset(['ADMIN','MAINTENANCE']),
 'c.work-order.install-part':frozenset(['ADMIN','MAINTENANCE']),
 'c.inventory.receive':frozenset(['ADMIN','WAREHOUSE']),
 'c.inventory.issue':frozenset(['ADMIN','WAREHOUSE']),
 'c.inventory.return':frozenset(['ADMIN','WAREHOUSE']),
 'c.inventory.adjust':frozenset(['ADMIN','WAREHOUSE']),
 'c.inventory.reverse':frozenset(['ADMIN','WAREHOUSE']),
 'c.part.create':frozenset(['ADMIN','WAREHOUSE']),
 'c.warehouse.create':frozenset(['ADMIN','WAREHOUSE']),
 'a.reservation.create':frozenset(['ADMIN','STATION']),
 'a.reservation.reschedule':frozenset(['ADMIN','STATION']),
 'a.reservation.change-gun':frozenset(['ADMIN','STATION']),
 'a.reservation.cancel':frozenset(['ADMIN','STATION']),
 'a.reservation.check-in':frozenset(['ADMIN','STATION']),
 'a.queue.join':frozenset(['ADMIN','STATION']),
 'a.queue.call-next':frozenset(['ADMIN','STATION']),
 'a.queue.cancel':frozenset(['ADMIN','STATION']),
 'a.queue.check-in':frozenset(['ADMIN','STATION']),
 'a.occupancy.release':frozenset(['ADMIN','STATION']),
 'a.occupancy.release-stale':frozenset(['ADMIN','STATION']),
 'a.admission.expire-overdue':frozenset(['ADMIN','STATION']),
 'a.notice.create':frozenset(['ADMIN','NOTICE']),
 'a.notice.update':frozenset(['ADMIN','NOTICE']),
 'a.notice.publish':frozenset(['ADMIN','NOTICE']),
 'a.notice.withdraw':frozenset(['ADMIN','NOTICE']),
 'a.notice.publish-recovery':frozenset(['ADMIN','NOTICE']),
 'a.notice.update-notification':frozenset(['ADMIN','NOTICE']),
 'a.notice.expire':frozenset(['ADMIN','NOTICE']),
}

def check_mutation(request):
    mutation_origin(request)
    if not hmac.compare_digest(request.headers.get('x-csrf-token',''),csrf_token(request.cookies.get(COOKIE,''))):
        raise HTTPException(403,'请求校验失败，请刷新页面')


def require_action(action):
    def dependency(request:Request,user=Depends(current_principal)):
        check_mutation(request)
        if user['role'] not in ACTION_ROLES.get(action,()):
            raise HTTPException(403,'当前账号无此操作权限')
        return user
    return dependency

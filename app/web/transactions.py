from fastapi import APIRouter,Depends,Request,HTTPException,Query
import pymysql
from app.services import transaction_service
from app.services.charging_billing import ChargingError
from app.services.coupon_service import CouponOperationError
from app.database.connection import database_connection
from .auth import current_principal,require_action,require_permission
from .operations import write_connection,run_operation,verify_actor,failure_audit
from .transaction_models import Command
from .facilities import encode
router=APIRouter(prefix='/api/transactions',tags=['B交易与账单'])
PERMISSIONS={'order.open':'b.order.open','order.readings':'b.order.reading','order.finish':'b.order.finish',
 'order.review':'b.order.review','bill.confirm':'b.order.confirm','payment.record':'b.payment.record','refund.record':'b.refund.record'}

def transaction_actor(body:Command,request:Request,user=Depends(current_principal)):
    return require_action(PERMISSIONS[body.action])(request,user)

@router.post('/commands')
def command(body:Command,request:Request,user=Depends(transaction_actor),conn=Depends(write_connection)):
    try:
        verify_actor(conn,user)
        return encode(run_operation(conn,actor_id=int(user['account_id']),source_ip=request.client.host if request.client else 'unknown',
            request_key=request.headers.get('idempotency-key',''),command=body.model_dump(mode='json'),
            callback=lambda:transaction_service.execute(conn,body.model_dump())))
    except HTTPException:
        conn.rollback();raise
    except (ChargingError,CouponOperationError) as exc:
        failure_audit(conn,user,request,'TRANSACTION_REJECTED')
        raise HTTPException(409,detail={'code':'TRANSACTION_REJECTED','message':str(exc)}) from exc
    except pymysql.MySQLError as exc:
        failure_audit(conn,user,request,'DATABASE_'+str(exc.args[0]))
        if exc.args[0] in (1062,1452,3819,1644,1205,1213):
            raise HTTPException(409,detail={'code':'DATABASE_CONFLICT','message':'数据或状态冲突，请刷新后核对重试'}) from exc
        raise

@router.get('/admissions',dependencies=[Depends(require_permission('reservations'))])
def admissions():
    with database_connection() as conn:
        with conn.cursor() as c:
            c.execute('START TRANSACTION READ ONLY')
            c.execute("""SELECT 'RESERVATION' AS channel,reservation_id AS admission_id,user_id,vehicle_id,gun_id,station_id,
             starts_at AS valid_from,TIMESTAMPADD(MINUTE,late_grace_minutes,ends_at) AS valid_until
             FROM charging_reservation WHERE status='CHECKED_IN' AND starts_at<=CURRENT_TIMESTAMP
             AND TIMESTAMPADD(MINUTE,late_grace_minutes,ends_at)>CURRENT_TIMESTAMP
             UNION ALL SELECT 'QUEUE',queue_id,user_id,vehicle_id,gun_id,station_id,called_at,call_expires_at
             FROM queue_record WHERE status='CHECKED_IN' AND called_at<=CURRENT_TIMESTAMP AND call_expires_at>CURRENT_TIMESTAMP
             ORDER BY valid_until LIMIT 100""")
            result=list(c.fetchall())
        conn.rollback()
    return encode({'items':result,'limit':100})

@router.get('/coupons',dependencies=[Depends(require_permission('orders'))])
def coupons(order_id:int=Query(gt=0,le=18446744073709551615)):
    with database_connection() as conn:
        with conn.cursor() as c:
            c.execute('START TRANSACTION READ ONLY')
            c.execute("""SELECT c.coupon_id,c.promotion_id,c.status,c.valid_from,c.valid_to,c.locked_order_id
              FROM coupon c JOIN charging_order o ON o.user_id=c.user_id
              WHERE o.order_id=%s AND ((c.status='AVAILABLE' AND c.valid_from<=CURRENT_TIMESTAMP AND c.valid_to>CURRENT_TIMESTAMP)
              OR (c.status IN ('LOCKED','USED') AND c.locked_order_id=o.order_id)) ORDER BY c.coupon_id DESC LIMIT 100""",(order_id,))
            result=list(c.fetchall())
        conn.rollback()
    return encode({'items':result,'note':'候选券不保证适用，范围、门槛和到期等仍由D券服务核验'})

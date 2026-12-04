"""网页交易适配：复用正式B/D服务，不在前端或适配层重算金额。"""
from . import charging_service as b
from .facility_service import one
from .charging_billing import ChargingError

def execute(conn,data):
    data=dict(data);action=data.pop('action')
    now=one(conn,'SELECT CURRENT_TIMESTAMP AS t')['t']
    times=[row['read_at'] for row in data.get('readings',[])]+[row['read_at'] for row in data.get('reviewed_readings',[])]
    if 'ends_at' in data:times.append(data['ends_at'])
    if any(t>now for t in times):raise ChargingError('不得提交未来时间的读数或结束时间')
    if action=='order.open':
        initial=data.pop('initial_kwh')
        key=b.open_order(conn,at_time=now,**data)
        start=one(conn,'SELECT starts_at FROM charging_order WHERE order_id=%s',(key,))['starts_at']
        b.add_readings(conn,order_id=key,readings=[(start,initial)])
        return {'object_type':'charging_order','object_id':str(key),'starts_at':str(start)}
    if action=='order.readings':
        data['readings']=[(row['read_at'],row['cumulative_kwh']) for row in data['readings']]
        b.add_readings(conn,**data)
        return {'object_type':'charging_order','object_id':str(data['order_id'])}
    if action=='order.review':
        state=one(conn,'SELECT state FROM charging_order WHERE order_id=%s FOR UPDATE',(data['order_id'],))
        if not state or state['state']!='REVIEW':raise ChargingError('仅异常复核中的订单可走复核操作')
        data['reviewed_readings']=[(row['read_at'],row['cumulative_kwh']) for row in data['reviewed_readings']]
        result=b.finish_order(conn,**data)
        return dict(object_type='charging_order',object_id=str(data['order_id']),**result)
    if action=='order.finish':
        result=b.finish_order(conn,**data)
        return dict(object_type='charging_order',object_id=str(data['order_id']),**result)
    if action=='bill.confirm':
        payable=b.confirm_bill(conn,at_time=now,**data)
        return {'object_type':'charging_order','object_id':str(data['order_id']),'payable':str(payable)}
    if action=='payment.record':
        key=b.record_payment(conn,at_time=now,**data)
        return {'object_type':'payment_record','object_id':str(key)}
    if action=='refund.record':
        order_id=data.pop('order_id')
        order=one(conn,'SELECT order_id FROM charging_order WHERE order_id=%s FOR UPDATE',(order_id,))
        payment=one(conn,'SELECT order_id FROM payment_record WHERE payment_id=%s FOR UPDATE',(data['payment_id'],))
        if not order or not payment or payment['order_id']!=order_id:raise ChargingError('原成功支付必须属于所选订单')
        key=b.record_refund(conn,at_time=now,**data)
        return {'object_type':'refund_record','object_id':str(key)}
    raise ChargingError('未知交易操作')

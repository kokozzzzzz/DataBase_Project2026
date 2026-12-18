"""工作台只读查询，固定资源白名单，筛选值全部参数化。"""
from datetime import date, timedelta
from decimal import Decimal
import calendar

RESOURCES = {
    'orders': dict(sql='''SELECT f.order_id,f.user_id,f.station_id,s.name AS station_name,o.gun_id,
        f.state AS status,f.starts_at,f.ends_at,f.total_kwh,f.gross_amount,f.discount_amount,
        f.payable,f.paid,f.refunded,f.net_received,f.review_reason,f.confirmed_at
        FROM v_b_order_funds f JOIN station s ON s.station_id=f.station_id
        JOIN charging_order o ON o.order_id=f.order_id''',
        key='order_id', search=['station_name','order_id','user_id'], status='status'),
    'settlements': dict(sql='''SELECT settlement_id,statement_no,station_id,station_name,operator_name,
        period_start,period_end,status,total_kwh,payable_amount,total_refund_amount,
        unresolved_difference_count,net_invoice_amount FROM v_settlement_statement_summary''',
        key='settlement_id', search=['statement_no','station_name','operator_name'],status='status'),
    'alarms': dict(sql='''SELECT alarm_id,pile_id,gun_id,station_id,station_name,alarm_code,
        alarm_level,alarm_status AS status,occur_time,work_order_count,recover_verify_status
        FROM v_c_alarm_board''',key='alarm_id',search=['alarm_code','station_name'],status='status'),
    'work-orders': dict(sql='''SELECT work_order_id,work_order_no,station_id,station_name,
        alarm_code,alarm_level,work_order_status AS status,maintainer_id,dispatch_time,
        arrive_time,repair_finish_time FROM v_c_work_order_queue''',
        key='work_order_id',search=['work_order_no','station_name','alarm_code'],status='status'),
    'inventory': dict(sql='''SELECT inventory_id,warehouse_name,part_code,part_name,model,unit,
        quantity,locked_quantity,available_quantity,updated_at FROM v_c_inventory_available''',
        key='inventory_id',search=['part_code','part_name','warehouse_name'],status=None),
    'members': dict(sql='''SELECT user_id,real_name_status,user_status AS status,registered_at,
        level_name,balance,active_vehicle_count FROM v_user_membership_profile''',
        key='user_id',search=['user_id','level_name'],status='status'),
    'reservations': dict(sql='''SELECT r.reservation_id,r.station_id,s.name AS station_name,r.gun_id,r.user_id,
        r.vehicle_id,r.starts_at,r.ends_at,r.status,r.source FROM charging_reservation r
        JOIN station s ON s.station_id=r.station_id''',
        key='reservation_id',search=['station_name','reservation_id','user_id'],status='status'),
    'queues':dict(sql='''SELECT q.queue_id,q.station_id,s.name AS station_name,q.user_id,q.gun_id,
        q.vehicle_id,q.ticket_no,q.queue_date,q.status,q.priority_class
        FROM queue_record q JOIN station s ON s.station_id=q.station_id''',
        key='queue_id',search=['ticket_no','station_name','user_id'],status='status'),
    'notices': dict(sql='''SELECT n.notice_id,n.station_id,s.name AS station_name,n.title,
        n.notice_type,n.status,n.effective_from,n.effective_to,n.published_at
        FROM station_notice n JOIN station s ON s.station_id=n.station_id''',
        key='notice_id',search=['title','station_name'],status='status'),
}

def rows(conn, sql, args=()):
    with conn.cursor() as cursor:
        cursor.execute(sql,args)
        return cursor.fetchall()

def one(conn,sql,args=()):
    result=rows(conn,sql,args)
    return result[0] if result else None

def resource(conn, name, *, q='', status=None, station_id=None, page=1, page_size=12):
    spec=RESOURCES[name]
    predicates=[];args=[]
    if q:
        predicates.append('('+' OR '.join(f'CAST({col} AS CHAR) LIKE %s' for col in spec['search'])+')')
        args.extend(['%'+q+'%']*len(spec['search']))
    if status and spec['status']:
        predicates.append('status=%s');args.append(status)
    if station_id is not None and name not in ('inventory','members'):
        predicates.append('station_id=%s');args.append(station_id)
    where=' WHERE '+' AND '.join(predicates) if predicates else ''
    base=' FROM ('+spec['sql']+') AS resource'
    total=one(conn,'SELECT COUNT(*) AS n'+base+where,args)['n']
    items=rows(conn,'SELECT *'+base+where+' ORDER BY '+spec['key']+' DESC LIMIT %s OFFSET %s',[*args,page_size,(page-1)*page_size])
    statuses=rows(conn,'SELECT DISTINCT status'+base+' ORDER BY status') if spec['status'] else []
    return dict(items=items,total=total,page=page,page_size=page_size,statuses=[r['status'] for r in statuses])

def stations(conn, *, q='', status=None, page=1,page_size=9):
    base='''FROM station s JOIN `operator` op ON op.operator_id=s.operator_id
        LEFT JOIN (SELECT station_id,COUNT(*) AS pile_count FROM charging_pile GROUP BY station_id) p ON p.station_id=s.station_id
        LEFT JOIN (SELECT station_id,COUNT(*) AS gun_count,SUM(device_availability='READY') AS ready_count,
            SUM(device_availability='OCCUPIED') AS occupied_count,
            SUM(device_availability IN ('FAULT','OFFLINE','DISABLED')) AS attention_count
            FROM v_b_gun_availability GROUP BY station_id) g ON g.station_id=s.station_id'''
    conditions=[];args=[]
    if q:
        conditions.append('(s.name LIKE %s OR s.address LIKE %s OR op.name LIKE %s)');args.extend(['%'+q+'%']*3)
    if status:
        conditions.append('s.status=%s');args.append(status)
    where=' WHERE '+' AND '.join(conditions) if conditions else ''
    total=one(conn,'SELECT COUNT(*) AS n '+base+where,args)['n']
    items=rows(conn,'''SELECT s.station_id,s.name,s.address,s.status,op.name AS operator_name,
        s.longitude,s.latitude,s.parking_fee_hour,s.opens_minute,s.closes_minute,
        COALESCE(p.pile_count,0) AS pile_count,COALESCE(g.gun_count,0) AS gun_count,
        COALESCE(g.ready_count,0) AS ready_count,COALESCE(g.occupied_count,0) AS occupied_count,
        COALESCE(g.attention_count,0) AS attention_count '''+base+where+
        ' ORDER BY s.station_id DESC LIMIT %s OFFSET %s',[*args,page_size,(page-1)*page_size])
    return dict(items=items,total=total,page=page,page_size=page_size)

def station_detail(conn, station_id):
    station=one(conn,'''SELECT s.*,o.name AS operator_name,(SELECT COUNT(*) FROM parking_space ps WHERE ps.station_id=s.station_id) space_count FROM station s
        JOIN `operator` o ON o.operator_id=s.operator_id WHERE s.station_id=%s''',(station_id,))
    if not station:return None
    return dict(station=station,guns=rows(conn,'''SELECT a.*,p.serial_no,p.model,p.rated_kw
        FROM v_b_gun_availability a JOIN charging_pile p ON p.pile_id=a.pile_id
        WHERE a.station_id=%s ORDER BY a.pile_id,a.gun_no''',(station_id,)),
        outages=rows(conn,'''SELECT outage_plan_id,gun_id,starts_at,ends_at,reason,status
        FROM equipment_outage_plan WHERE station_id=%s ORDER BY starts_at DESC LIMIT 20''',(station_id,)))

def order_detail(conn,order_id):
    order=one(conn,RESOURCES['orders']['sql']+' WHERE f.order_id=%s',(order_id,))
    if not order:return None
    return dict(order=order,fees=rows(conn,'''SELECT f.fee_id,f.starts_at,f.ends_at,f.kwh,b.label,
        f.energy_price,f.service_price,f.service_basis,f.service_units,f.energy_amount,f.service_amount
        FROM order_fee_detail f JOIN tariff_band b ON b.band_id=f.band_id
        WHERE f.order_id=%s ORDER BY f.starts_at''',(order_id,)),
        readings=rows(conn,'SELECT read_at,cumulative_kwh FROM meter_reading WHERE order_id=%s ORDER BY read_at',(order_id,)),
        payments=rows(conn,'''SELECT p.payment_id,p.channel,p.trade_ref,p.amount,p.status,p.occurred_at,
            v.refunded,v.refund_status FROM payment_record p JOIN v_payment_refunds v USING(payment_id)
            WHERE p.order_id=%s ORDER BY p.occurred_at,p.payment_id''',(order_id,)),
        refunds=rows(conn,'''SELECT r.refund_id,r.payment_id,r.refund_ref,r.amount,r.reason,r.occurred_at
            FROM refund_record r JOIN payment_record p ON p.payment_id=r.payment_id
            WHERE p.order_id=%s ORDER BY r.occurred_at''',(order_id,)))

def overview(conn, month=None):
    if month is None:
        latest=one(conn,"SELECT MAX(occurred_at) AS t FROM payment_record WHERE status='SUCCESS'")['t']
        day=latest.date() if latest else date.today()
        month=day.strftime('%Y-%m')
    year,number=map(int,month.split('-')); start=date(year,number,1)
    end=date(year+1,1,1) if number==12 else date(year,number+1,1)
    money=one(conn,"SELECT COALESCE(SUM(amount),0) AS paid,COUNT(*) AS payments FROM payment_record WHERE status='SUCCESS' AND occurred_at>=%s AND occurred_at<%s",(start,end))
    energy=one(conn,"SELECT COALESCE(SUM(total_kwh),0) AS kwh,COUNT(*) AS orders FROM charging_order WHERE state='BILLED' AND ends_at>=%s AND ends_at<%s",(start,end))
    totals=one(conn,'''SELECT (SELECT COUNT(*) FROM station) AS stations,
        (SELECT COUNT(*) FROM charging_gun) AS guns,
        (SELECT COUNT(*) FROM charging_order WHERE state='ACTIVE') AS active_orders,
        (SELECT COUNT(*) FROM alarm WHERE alarm_status IN ('OPEN','ACKNOWLEDGED')) AS open_alarms,
        (SELECT COUNT(*) FROM reconciliation_difference WHERE status<>'RESOLVED') AS unresolved_differences''')
    grouped=rows(conn,"SELECT DATE(occurred_at) AS day,SUM(amount) AS amount FROM payment_record WHERE status='SUCCESS' AND occurred_at>=%s AND occurred_at<%s GROUP BY DATE(occurred_at) ORDER BY day",(start,end))
    indexed={r['day']:r['amount'] for r in grouped}
    trend=[dict(day=(start+timedelta(days=i)).isoformat(),amount=indexed.get(start+timedelta(days=i),Decimal('0'))) for i in range((end-start).days)]
    states=rows(conn,'SELECT device_availability AS status,COUNT(*) AS count FROM v_b_gun_availability GROUP BY device_availability ORDER BY count DESC')
    top=rows(conn,'''SELECT s.station_id,s.name AS station_name,COUNT(*) AS orders,SUM(f.total_kwh) AS kwh,
        SUM(f.net_received) AS net_received FROM v_b_order_funds f JOIN station s ON s.station_id=f.station_id
        WHERE f.state='BILLED' AND f.ends_at>=%s AND f.ends_at<%s GROUP BY s.station_id,s.name
        ORDER BY net_received DESC,s.station_id LIMIT 5''',(start,end))
    return dict(month=month,period_start=start,period_end=end,money=money,energy=energy,totals=totals,
        trend=trend,device_states=states,top_stations=top,recent_orders=resource(conn,'orders',page_size=5)['items'],
        server_time=one(conn,'SELECT CURRENT_TIMESTAMP AS t')['t'])

"""B设施登记、投运和型号变更服务。事务由调用方控制，不能直接恢复C故障。"""
from datetime import date
from decimal import Decimal
import hashlib,json

class FacilityError(ValueError):
    def __init__(self,code,message,status=409):
        super().__init__(message);self.code=code;self.status=status

def one(conn,sql,args=()):
    with conn.cursor() as c:
        c.execute(sql,args);return c.fetchone()

def revision(row):
    return hashlib.sha256(json.dumps(row,sort_keys=True,default=str,ensure_ascii=False).encode()).hexdigest()

def insert(conn,table,data):
    # table/column names only come from fixed server-side action definitions below.
    with conn.cursor() as c:
        c.execute('INSERT INTO `'+table+'` ('+','.join('`'+k+'`' for k in data)+') VALUES ('+','.join(['%s']*len(data))+')',tuple(data.values()))
        return c.lastrowid

STATION_FIELDS=('operator_id','name','address','longitude','latitude','parking_fee_hour','opens_minute','closes_minute')
CREATE={
 'operator.create':('operator',('name',)),
 'station.create':('station',STATION_FIELDS),
 'space.create':('parking_space',('station_id','code')),
 'pile.create':('charging_pile',('station_id','serial_no','model','protocol','rated_kw')),
 'gun.create':('charging_gun',('pile_id','station_id','parking_space_id','gun_no','gun_type','interface_type','max_kw')),
}

def execute(conn,command,actor_id):
    data=dict(command);action=data.pop('action')
    if action=='tariff.publish':
        from .tariff_service import publish
        return publish(conn,data,applicant=actor_id)
    if action in CREATE:
        table,fields=CREATE[action]
        if action=='gun.create':
            pile=one(conn,'SELECT * FROM charging_pile WHERE pile_id=%s FOR UPDATE',(data['pile_id'],))
            if not pile:raise FacilityError('PILE_NOT_FOUND','充电桩不存在',404)
            if pile['station_id']!=data['station_id']:raise FacilityError('STATION_MISMATCH','枪、桩和车位必须属于同一场站')
            if Decimal(str(data['max_kw']))>pile['rated_kw']:raise FacilityError('POWER_EXCEEDED','枪功率不能超过所属桩功率',422)
        values={k:data[k] for k in fields}
        if action=='gun.create':values['status']='DISABLED'
        entity_id=insert(conn,table,values)
        return {'object_type':table,'object_id':str(entity_id)}
    if action=='station.update':
        row=one(conn,'SELECT '+','.join(STATION_FIELDS)+' FROM station WHERE station_id=%s FOR UPDATE',(data['station_id'],))
        if not row:raise FacilityError('STATION_NOT_FOUND','场站不存在',404)
        if revision(row)!=data['expected_revision']:raise FacilityError('STALE_REVISION','场站资料已被更新，请重新打开表单')
        with conn.cursor() as c:
            c.execute('UPDATE station SET '+','.join(k+'=%s' for k in STATION_FIELDS)+' WHERE station_id=%s',tuple(data[k] for k in STATION_FIELDS)+(data['station_id'],))
        return {'object_type':'station','object_id':str(data['station_id'])}
    if action=='pile.commission':
        pile=one(conn,'SELECT * FROM charging_pile WHERE pile_id=%s FOR UPDATE',(data['pile_id'],))
        if not pile:raise FacilityError('PILE_NOT_FOUND','充电桩不存在',404)
        today=one(conn,'SELECT CURRENT_DATE AS today')['today']
        if pile['commissioned_on'] or pile['status']=='FAULT':raise FacilityError('COMMISSION_STATE','设备已经投运或处于故障，不能重复办理投运')
        if data['warranty_until']<today:raise FacilityError('WARRANTY_EXPIRED','质保截止日期不能早于投运日期',422)
        with conn.cursor() as c:
            c.execute("UPDATE charging_pile SET accepted_at=CURRENT_TIMESTAMP,acceptance_status='PASSED',commissioned_on=CURRENT_DATE,warranty_until=%s WHERE pile_id=%s",(data['warranty_until'],data['pile_id']))
        # 保持OFFLINE。只有C真实健康心跳才能恢复桩；不自动启用枪。
        return {'object_type':'charging_pile','object_id':str(data['pile_id']), 'protocol':pile['protocol'],'protocol_report':data['protocol_report'],
                'note':'投运验收已登记；请上报健康心跳，枪仍需单独启用'}
    if action=='gun.enable':
        gun=one(conn,'SELECT * FROM charging_gun WHERE gun_id=%s FOR UPDATE',(data['gun_id'],))
        if not gun:raise FacilityError('GUN_NOT_FOUND','充电枪不存在',404)
        pile=one(conn,'SELECT * FROM charging_pile WHERE pile_id=%s FOR UPDATE',(gun['pile_id'],))
        if gun['status']!='DISABLED' or not pile['commissioned_on'] or pile['acceptance_status']!='PASSED' or pile['status']!='READY':
            raise FacilityError('ENABLE_STATE','仅已投运且健康在线桩下的禁用枪可启用')
        alarm=one(conn,"SELECT alarm_id FROM alarm WHERE pile_id=%s AND (gun_id IS NULL OR gun_id=%s) AND alarm_status IN ('OPEN','ACKNOWLEDGED') LIMIT 1 FOR SHARE",(gun['pile_id'],data['gun_id']))
        if alarm:raise FacilityError('ACTIVE_ALARM','设备仍有未解除告警，不允许启用')
        if one(conn,"SELECT order_id FROM charging_order WHERE active_gun_id=%s FOR SHARE",(data['gun_id'],)):
            raise FacilityError('ACTIVE_ORDER','充电枪仍有进行中订单')
        with conn.cursor() as c:c.execute("UPDATE charging_gun SET status='READY' WHERE gun_id=%s",(data['gun_id'],))
        return {'object_type':'charging_gun','object_id':str(data['gun_id'])}
    if action=='change.request':
        pile=one(conn,'SELECT model FROM charging_pile WHERE pile_id=%s FOR UPDATE',(data['pile_id'],))
        if not pile:raise FacilityError('PILE_NOT_FOUND','充电桩不存在',404)
        if pile['model']==data['proposed_model']:raise FacilityError('UNCHANGED_MODEL','新型号应与当前型号不同',422)
        key=insert(conn,'equipment_change_request',dict(pile_id=data['pile_id'],requester_id=actor_id,old_model=pile['model'],proposed_model=data['proposed_model'],reason=data['reason']))
        return {'object_type':'equipment_change_request','object_id':str(key)}
    if action=='change.review':
        import pymysql
        messages={'B_SELF_REVIEW':('SELF_REVIEW','申请人不能审核自己的申请',403),
          'B_STALE_MODEL':('STALE_MODEL','当前型号已变化，请重新申请',409),
          'B_ALREADY_REVIEWED':('ALREADY_REVIEWED','申请已处理',409),
          'B_CHANGE_NOT_FOUND':('REQUEST_NOT_FOUND','变更申请不存在',404)}
        try:
            with conn.cursor() as c:
                c.execute('CALL sp_b_review_equipment_change(%s,%s,%s)',(data['request_id'],actor_id,data['approve']))
                while c.nextset():pass
        except pymysql.MySQLError as exc:
            if exc.args[0]==1644 and exc.args[1] in messages:
                code,message,status=messages[exc.args[1]]
                raise FacilityError(code,message,status) from exc
            raise
        return {'object_type':'equipment_change_request','object_id':str(data['request_id'])}
    raise FacilityError('UNKNOWN_ACTION','未支持的操作',422)

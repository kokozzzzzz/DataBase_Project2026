"""费率发布：未来生效，按场站串行化，时段及成功审计由调用方同事务提交。"""
from .facility_service import FacilityError,one,insert

def publish(conn,data,*,applicant=None):
    station=one(conn,'SELECT station_id FROM station WHERE station_id=%s FOR UPDATE',(data['station_id'],))
    if not station:raise FacilityError('STATION_NOT_FOUND','场站不存在',404)
    today=one(conn,'SELECT CURRENT_DATE AS today')['today']
    if data['valid_from']<=today:raise FacilityError('TARIFF_BACKDATE','费率须从明天或之后生效，禁止追溯修改已开始的交易',422)
    with conn.cursor() as c:
        c.execute('SELECT * FROM tariff_rule WHERE station_id=%s ORDER BY valid_from FOR UPDATE',(data['station_id'],))
        rules=list(c.fetchall())
    previous_id=data['previous_rule_id']
    previous=next((row for row in rules if row['rule_id']==previous_id),None)
    if previous_id is not None:
        if not previous:raise FacilityError('PREVIOUS_RULE_NOT_FOUND','接续版本不存在或不属于该场站',404)
        if previous['valid_until']!=data['expected_previous_until']:raise FacilityError('STALE_TARIFF','原版本已变化，请刷新重新选择')
        if not previous['valid_from']<data['valid_from']<previous['valid_until']:
            raise FacilityError('INVALID_TARIFF_SUCCESSION','接续日期须在原版本区间内；相邻版本无需选择接续')
    for row in rules:
        if row['rule_id']==previous_id:continue
        if row['valid_from']<data['valid_until'] and row['valid_until']>data['valid_from']:
            raise FacilityError('TARIFF_OVERLAP','该场站已有重叠费率版本；需要接续时请明确选择原版本')
    if rules and applicant is not None:
        import json
        pending=one(conn,"SELECT application_id FROM service_application WHERE pending_station=%s FOR UPDATE",
                    (data["station_id"],))
        if pending:
            raise FacilityError("PENDING_PRICE",f"本场站已有调价申请 #{pending['application_id']} 待审核")
        payload=json.dumps(dict(action="tariff.publish",**data),default=str)
        key=insert(conn,"service_application",dict(kind="TARIFF",applicant_id=applicant,
                   station_id=data["station_id"],reason="调整场站费率",tariff_snapshot=payload))
        return dict(object_type="service_application",object_id=str(key),pending=True)
    if previous:
        with conn.cursor() as c:c.execute('UPDATE tariff_rule SET valid_until=%s WHERE rule_id=%s',(data['valid_from'],previous_id))
    rule_id=insert(conn,'tariff_rule',{k:data[k] for k in ('station_id','valid_from','valid_until','free_minutes','minimum_fee')})
    for band in data['bands']:
        insert(conn,'tariff_band',dict(rule_id=rule_id,**band))
    return {'object_type':'tariff_rule','object_id':str(rule_id),'previous_rule_id':str(previous_id) if previous_id else None,
            'previous_until':str(data['valid_from']) if previous_id else None,'note':'新费率按日期生效；已有出账金额和分段价格快照保持原值'}

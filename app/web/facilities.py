from fastapi import APIRouter,Depends,Request,HTTPException
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from decimal import Decimal
import pymysql
from app.database.connection import database_connection
from app.services import facility_service as service
from .auth import require_permission,require_action
from .facility_models import Command
from .operations import write_connection,run_operation,verify_actor,failure_audit
router=APIRouter(prefix='/api/facilities',tags=['B设施维护'])
def conflict_message(code, action):
    if code == 1062:
        return {
            'operator.create': '运营商名称已存在，请选择已有运营商或使用其他名称。',
            'station.create': '该运营商下已存在同名场站，请核对名称。',
            'station.update': '该运营商下已存在同名场站，请核对名称。',
            'space.create': '该场站已存在此车位编号，请选择已有车位或使用其他编号。',
            'pile.create': '设备序列号已存在，请核对设备档案。',
            'gun.create': '该桩下的枪序号重复，或所选车位已关联其他充电枪，请核对后重试。',
        }.get(action, '记录与已有数据重复，请刷新并核对后重试。')
    if code == 1452:
        return '所选关联记录不存在或归属不匹配，请刷新并确认桩、枪和车位属于同一场站。'
    if code in (1205, 1213):
        return '该记录正在被其他操作处理，请稍后保持原内容重试。'
    return '操作不符合数据或状态约束，请核对关联记录及当前状态后重试。'


def encode(value):
    def ids(v):
        if isinstance(v,dict):return {k:str(x) if k.endswith('_id') and isinstance(x,int) else ids(x) for k,x in v.items()}
        if isinstance(v,list):return [ids(x) for x in v]
        return v
    return JSONResponse(jsonable_encoder(ids(value),custom_encoder={Decimal:str}))

@router.get('/options',dependencies=[Depends(require_permission('stations'))])
def options():
    with database_connection() as conn:
        with conn.cursor() as c:
            c.execute('START TRANSACTION READ ONLY')
            result={}
            for name,sql in {
             'operators':'SELECT operator_id,name FROM `operator` ORDER BY operator_id DESC LIMIT 500',
             'stations':'SELECT station_id,'+','.join(service.STATION_FIELDS)+' FROM station ORDER BY station_id DESC LIMIT 500',
             'spaces':'SELECT parking_space_id,station_id,code FROM parking_space ORDER BY parking_space_id DESC LIMIT 500',
             'piles':'SELECT pile_id,station_id,serial_no,model,status,acceptance_status,commissioned_on FROM charging_pile ORDER BY pile_id DESC LIMIT 500',
             'guns':'SELECT gun_id,pile_id,station_id,gun_no,status FROM charging_gun ORDER BY gun_id DESC LIMIT 500',
             'changes':'SELECT * FROM equipment_change_request ORDER BY request_id DESC LIMIT 100',
            }.items():
                c.execute(sql);result[name]=list(c.fetchall())
            for row in result['stations']:row['revision']=service.revision({k:row[k] for k in service.STATION_FIELDS})
        conn.rollback()
    return encode(result)

@router.post('/commands')
def command(body:Command,request:Request,user=Depends(require_action('b.facility.manage')),conn=Depends(write_connection)):
    try:
        verify_actor(conn,user)
        result=run_operation(conn,actor_id=int(user['account_id']),source_ip=request.client.host if request.client else 'unknown',
            request_key=request.headers.get('idempotency-key',''),command=body.model_dump(mode='json'),
            callback=lambda:service.execute(conn,body.model_dump(),int(user['account_id'])))
        return encode(result)
    except HTTPException as exc:
        conn.rollback()
        raise
    except service.FacilityError as exc:
        failure_audit(conn,user,request,exc.code)
        raise HTTPException(exc.status,detail={'code':exc.code,'message':str(exc)}) from exc
    except pymysql.MySQLError as exc:
        code=exc.args[0]
        failure_audit(conn,user,request,"DATABASE_"+str(code))
        if code in (1062,1452,3819,1644,1205,1213):
            raise HTTPException(409,detail={'code':'DATABASE_CONFLICT','message':conflict_message(code,body.action)}) from exc
        raise


@router.get('/tariffs',dependencies=[Depends(require_permission('stations'))])
def tariffs(station_id:int):
    if not 0<station_id<=18446744073709551615:raise HTTPException(422,'无效场站编号')
    with database_connection() as conn:
        with conn.cursor() as c:
            c.execute('START TRANSACTION READ ONLY')
            c.execute('SELECT * FROM tariff_rule WHERE station_id=%s ORDER BY valid_from DESC LIMIT 100',(station_id,))
            rules=list(c.fetchall())
            for rule in rules:
                c.execute('SELECT * FROM tariff_band WHERE rule_id=%s ORDER BY starts_minute',(rule['rule_id'],))
                rule['bands']=list(c.fetchall())
        conn.rollback()
    return encode({'items':rules,'limit':100})

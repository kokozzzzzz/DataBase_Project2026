"""本地运营API（查询只读，业务写入按权限独立事务），启动：python -m uvicorn app.web.main:app --host 127.0.0.1 --port 18080。"""
from decimal import Decimal
from pathlib import Path
import logging
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
import pymysql
from app.database.config import DatabaseConfigError
from app.database.connection import database_connection
from . import repository as repo
from .facilities import router as facilities_router
from .transactions import router as transactions_router
from .d_operations import router as d_operations_router
from .a_operations import router as a_operations_router
from .c_operations import router as c_operations_router
from .portal import router as portal_router
from .service_applications import router as service_router
from .auth import router as auth_router, require_permission, current_principal, authorize

app=FastAPI(title='充衡运营工作台',version='0.4.0',docs_url='/api/docs',openapi_url='/api/openapi.json',redoc_url=None)
app.include_router(portal_router)
app.include_router(service_router)
app.include_router(auth_router)
app.include_router(facilities_router)
app.include_router(transactions_router)
app.include_router(d_operations_router)
app.include_router(c_operations_router)
app.include_router(a_operations_router)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver'])

@app.middleware('http')
async def prevent_api_cache(request:Request,call_next):
    response=await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control']='no-store'
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    if request.url.path not in ("/api/d-operations/commands","/api/portal/commands","/api/service/commands","/api/auth/login"):
        return await request_validation_exception_handler(request, exc)
    error = exc.errors()[0]
    field = error["loc"][-1]
    messages = {"username":"账号限 1 至 64 位字母、数字、点、下划线或短横线",
                "password":"请检查密码长度，开户须为 8 至 128 个字符", "assignments":"请选择 1 至 100 辆车",
                "content":"请填写内容，最多 500 字", "reply":"请填写回复，最多 500 字",
                "battery_capacity_kwh":"电池容量须为正数，最多两位小数","max_charging_power_kw":"最大功率须为正数，最多两位小数",
                "model":"请填写车型，最多 100 字","tax_number": "纳税人识别号请填写 15 至 20 位字母或数字",
                "signed_at": "请填写凭证签署时间", "evidence_reference": "请填写凭证编号，最多 160 个字符",
                "phone": "手机号须为 11 位有效手机号码", "plate": "请填写 5 至 12 位车牌号",
                "real_name": "姓名须为 2 至 50 个字符", "discount_value": "请填写正数优惠值，最多四位小数",
                "limit_amount": "额度须大于零，最多两位小数", "reason": "请填写原因，最多 255 个字符"}
    if request.url.path == "/api/service/commands":
        messages.update(reason="请填写申请说明，最多 500 字",conclusion="请填写处理意见，最多 500 字",name="请填写运营商名称，最多 100 字")
    reason = error.get("ctx", {}).get("error")
    message = str(reason) if isinstance(reason, ValueError) else messages.get(field, "请检查必填项和输入格式")
    return JSONResponse({"detail": {"code": "INVALID_FIELD", "message": message,
                                    "field": str(field) if str(field).isascii() and error["type"] != "extra_forbidden" else None}},
                        status_code=422)

def connection():
    with database_connection() as conn:
        # 查询连接显式只读；写接口单独使用operations.write_connection。
        with conn.cursor() as cursor:
            cursor.execute('SET TRANSACTION READ ONLY')
            cursor.execute('START TRANSACTION READ ONLY')
        yield conn
        conn.rollback()

def payload(value):
    # 金额以十进制字符串传输，不在JSON序列化时转成二进制浮点。
    def identifiers(item):
        if isinstance(item,dict):
            return {key:str(val) if key.endswith('_id') and isinstance(val,int) else identifiers(val)
                    for key,val in item.items()}
        if isinstance(item,(list,tuple)):
            return [identifiers(val) for val in item]
        return item
    # BIGINT编号也以字符串传输，避免浏览器超过2^53时丢失精度。
    return JSONResponse(jsonable_encoder(identifiers(value),custom_encoder={Decimal:str}))

@app.exception_handler(pymysql.MySQLError)
@app.exception_handler(DatabaseConfigError)
def database_unavailable(request,exc):
    logging.getLogger(__name__).error('Console database request failed: %s',type(exc).__name__)
    return JSONResponse(status_code=503,content={'detail':'暂时无法处理运营请求，请确认数据库已启动并重试。'})

@app.get('/api/health')
def health(conn=Depends(connection)):
    env=repo.one(conn,'SELECT VERSION() AS version,@@session.time_zone AS time_zone')
    return dict(status='ok',database=env,mode='business-writes')

@app.get('/api/overview',dependencies=[Depends(require_permission('overview'))])
def overview(month: str|None=Query(None,pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),conn=Depends(connection)):
    if month and not 2000<=int(month[:4])<=2100:
        raise HTTPException(422,'请选择2000至2100年的月份')
    return payload(repo.overview(conn,month))

@app.get('/api/stations',dependencies=[Depends(require_permission('stations'))])
def stations(q: str=Query('',max_length=100),status: Literal['OPEN','CLOSED']|None=None,
             page:int=Query(1,ge=1,le=100000),page_size:int=Query(9,ge=1,le=100),conn=Depends(connection)):
    return payload(repo.stations(conn,q=q,status=status,page=page,page_size=page_size))

@app.get('/api/stations/{station_id}',dependencies=[Depends(require_permission('stations'))])
def station_detail(station_id:int,conn=Depends(connection)):
    value=repo.station_detail(conn,station_id)
    if value is None:raise HTTPException(404,'未找到该场站')
    return payload(value)

@app.get('/api/orders/{order_id}',dependencies=[Depends(require_permission('orders'))])
def order_detail(order_id:int,conn=Depends(connection)):
    value=repo.order_detail(conn,order_id)
    if value is None:raise HTTPException(404,'未找到该订单')
    return payload(value)

Entity=Literal['orders','settlements','alarms','work-orders','inventory','members','reservations','queues','notices']
@app.get('/api/resources/{entity}')
def resource(entity:Entity,q:str=Query('',max_length=100),status:str|None=Query(None,max_length=32),
             station_id:int|None=Query(None,gt=0),page:int=Query(1,ge=1,le=100000),
             page_size:int=Query(12,ge=1,le=100),user=Depends(current_principal),conn=Depends(connection)):
    authorize(user,entity)
    return payload(repo.resource(conn,entity,q=q,status=status,station_id=station_id,page=page,page_size=page_size))

dist=Path(__file__).resolve().parents[2]/'frontend/dist'
if dist.is_dir():
    # hash路由允许一个Python进程提供构建后的前端和API，避免额外常驻开发服务。
    app.mount('/',StaticFiles(directory=dist,html=True),name='console')

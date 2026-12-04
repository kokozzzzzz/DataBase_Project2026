from datetime import datetime
from decimal import Decimal
import pytest
from pydantic import TypeAdapter,ValidationError
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.web.facility_models import Command
from app.web import auth
from app.web.main import app
from app.web.operations import fingerprint
from app.services.facility_service import revision

BASE=dict(action='station.create',operator_id='1',name='测试站',address='地址',longitude='116.400000',latitude='39.900000')
@pytest.mark.parametrize('change',[{'name':' '},{'longitude':'NaN'},{'longitude':'181'},{'latitude':'91'}, {'parking_fee_hour':'-1'},{'parking_fee_hour':'0.001'}, {'opens_minute':100,'closes_minute':99},{'operator_id':'0'},{'role':'ADMIN'},{'status':'READY'}])
def test_invalid_facility_command(change):
    with pytest.raises(ValidationError):TypeAdapter(Command).validate_python(dict(BASE,**change))

def test_bigint_is_parsed_without_float_loss():
    model=TypeAdapter(Command).validate_python(dict(BASE,operator_id='18446744073709551615'))
    assert model.operator_id==18446744073709551615

def test_request_fingerprint_is_order_independent_and_payload_sensitive():
    assert fingerprint({'a':1,'b':2})==fingerprint({'b':2,'a':1})
    assert fingerprint({'a':1})!=fingerprint({'a':2})

def test_revision_changes_for_metadata_change():
    assert revision({'a':Decimal('1.00'),'b':1})==revision({'b':1,'a':Decimal('1.00')})
    assert revision({'name':'old'})!=revision({'name':'new'})

@pytest.mark.parametrize('role',['VIEWER','WAREHOUSE','FINANCE','UNKNOWN'])
def test_write_role_denial_precedes_database_access(role):
    from app.web.operations import write_connection
    app.dependency_overrides[auth.current_principal]=lambda:{'role':role,'account_id':'1'}
    app.dependency_overrides[write_connection]=lambda:object()
    try:
        with TestClient(app) as client:
            token='this-is-a-test-session-cookie-with-long-enough-length'
            client.cookies.set(auth.COOKIE,token)
            response=client.post('/api/facilities/commands',json={'action':'operator.create','name':'demo'},headers={'x-console-request':'1','x-csrf-token':auth.csrf_token(token),'idempotency-key':'test-deny-0001'})
            assert response.status_code==403
    finally:app.dependency_overrides.clear()

@pytest.mark.parametrize('key',['','short','contains space','中文编号abcdef','x'*65])
def test_invalid_request_key_is_rejected_before_sql(key):
    from app.web.operations import run_operation
    with pytest.raises(HTTPException) as error:
        run_operation(object(),actor_id=1,source_ip='test',request_key=key,command={'action':'operator.create'},callback=lambda:None)
    assert error.value.status_code==422

@pytest.mark.parametrize('headers',[{}, {'x-console-request':'1'}, {'x-console-request':'1','origin':'https://evil.example'}])
def test_facility_write_requires_origin_and_csrf(headers):
    from app.web.operations import write_connection
    app.dependency_overrides[auth.current_principal]=lambda:{'role':'ADMIN','account_id':'1','auth_version':1}
    app.dependency_overrides[write_connection]=lambda:object()
    try:
        with TestClient(app) as client:
            response=client.post('/api/facilities/commands',json={'action':'operator.create','name':'demo'},headers=headers)
            assert response.status_code==403
    finally:app.dependency_overrides.clear()

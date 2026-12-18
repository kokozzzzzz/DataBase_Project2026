"""工作台HTTP边界与查询参数测试，不依赖真实数据库。"""
from contextlib import contextmanager
from decimal import Decimal
from unittest.mock import Mock
import pytest
import pymysql
pytest.importorskip('fastapi',reason='网页接口测试需安装requirements-web.txt')
pytest.importorskip('httpx',reason='网页接口测试需安装requirements-web.txt')
from fastapi.testclient import TestClient
from app.web.main import app,connection
from app.web import repository
from app.web.auth import current_principal

@pytest.fixture
def client():
    app.dependency_overrides[connection]=lambda:object()
    app.dependency_overrides[current_principal]=lambda:{"role":"ADMIN"}
    with TestClient(app) as value:
        yield value
    app.dependency_overrides.clear()

@pytest.mark.parametrize('path',[
    '/api/resources/orders?page=0',
    '/api/resources/orders?page_size=101',
    '/api/resources/orders?q='+'x'*101,
    '/api/resources/anything',
    '/api/resources/user%20DROP%20TABLE',
    '/api/overview?month=2026-13',
    '/api/overview?month=0000-01',
    '/api/stations?status=UNKNOWN',
])
def test_invalid_query_is_rejected(client,path):
    assert client.get(path).status_code==422

def test_financial_decimal_is_serialized_as_text(client,monkeypatch):
    monkeypatch.setattr(repository,'overview',lambda *args:{'paid':Decimal('0.10')})
    assert client.get('/api/overview').json()['paid']=='0.10'

def test_missing_order_returns_404(client,monkeypatch):
    monkeypatch.setattr(repository,'order_detail',lambda *args:None)
    assert client.get('/api/orders/9999999').status_code==404

def test_bigint_identifier_keeps_all_digits(client,monkeypatch):
    value=18446744073709551615
    monkeypatch.setattr(repository,'order_detail',lambda *args:{'order':{'order_id':value}})
    assert client.get('/api/orders/1').json()['order']['order_id']==str(value)

def test_database_errors_do_not_leak_sql_or_credentials(client,monkeypatch):
    def fail(*args,**kwargs):
        raise pymysql.OperationalError(1045,'secret SQL and credential')
    monkeypatch.setattr(repository,'overview',fail)
    response=client.get('/api/overview')
    assert response.status_code==503
    assert 'secret' not in response.text

def test_console_has_no_write_endpoint(client):
    assert client.post('/api/stations',json={'name':'unexpected'}).status_code==405

def test_untrusted_host_is_rejected(client):
    assert client.get('/api/health',headers={'host':'remote.example'}).status_code==400

def test_search_value_never_enters_sql_text():
    cursor=Mock()
    cursor.fetchall.side_effect=[[{'n':0}],[],[]]
    conn=Mock()
    conn.cursor.return_value.__enter__=Mock(return_value=cursor)
    conn.cursor.return_value.__exit__=Mock(return_value=False)
    attack="' OR 1=1 --"
    result=repository.resource(conn,'orders',q=attack)
    assert result['total']==0
    for call in cursor.execute.call_args_list:
        sql=call.args[0]
        assert attack not in sql
    assert any('%'+attack+'%' in list(call.args[1]) for call in cursor.execute.call_args_list if len(call.args)>1)

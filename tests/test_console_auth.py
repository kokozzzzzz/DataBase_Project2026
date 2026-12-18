from datetime import datetime,timedelta
from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.web import auth
from app.web.main import app

@pytest.fixture
def isolated():
    app.dependency_overrides[auth.auth_connection]=lambda:object()
    yield
    app.dependency_overrides.clear()

def test_password_salts_and_rejects_wrong_password():
    password='course-test-password-2026'
    first=auth.password_hash(password)
    assert first!=auth.password_hash(password)
    assert auth.password_matches(password,first)
    assert not auth.password_matches('different-password',first)
    assert not auth.password_matches(password,'broken')

@pytest.mark.parametrize('size', [8, 12, 128])
def test_console_password_lengths(size):
    password = 'a' * size
    assert auth.password_matches(password, auth.password_hash(password))


@pytest.mark.parametrize('password',['short','x'*7,'x'*129])
def test_password_policy(password):
    with pytest.raises(ValueError):auth.password_hash(password)

@pytest.mark.parametrize('role,permission',[('WAREHOUSE','settlements'),('MEMBERSHIP','orders'),('STATION','members'),('NOTICE','inventory'),('UNKNOWN','stations')])
def test_cross_role_permission_is_denied(role,permission):
    with pytest.raises(HTTPException) as error:auth.authorize({'role':role,'permissions':list(auth.ALL)},permission)
    assert error.value.status_code==403

@pytest.mark.parametrize('role,permission',[('ADMIN','settlements'),('WAREHOUSE','inventory'),('STATION','orders'),('FINANCE','settlements')])
def test_assigned_permission_is_allowed(role,permission):
    auth.authorize({'role':role},permission)

def test_session_idle_absolute_disabled_and_version_boundaries():
    now=datetime(2026,12,3,12)
    row=dict(enabled=True,session_version=1,auth_version=1,expires_at=now+timedelta(hours=1),last_seen_at=now-timedelta(minutes=29))
    assert auth.session_valid(row,now)
    for changes in [dict(last_seen_at=now-timedelta(minutes=30)),dict(expires_at=now),dict(enabled=False),dict(auth_version=2)]:
        assert not auth.session_valid(dict(row,**changes),now)

@pytest.mark.parametrize('path',['/api/overview','/api/stations','/api/orders/1','/api/resources/members','/api/resources/settlements'])
def test_anonymous_cannot_read_business_data(isolated,path):
    with TestClient(app) as client:assert client.get(path).status_code==401

def test_role_is_enforced_on_http_resource(isolated):
    app.dependency_overrides[auth.current_principal]=lambda:{'role':'WAREHOUSE'}
    from app.web.main import connection
    app.dependency_overrides[connection]=lambda:object()
    with TestClient(app) as client:assert client.get('/api/resources/settlements').status_code==403

@pytest.mark.parametrize('headers',[{}, {'x-console-request':'1','origin':'https://evil.example'}])
def test_login_requires_same_origin_custom_header(isolated,headers):
    with TestClient(app) as client:
        assert client.post('/api/auth/login',json={'username':'demo','password':'irrelevant'},headers=headers).status_code==403

def test_client_cannot_choose_role(isolated):
    with TestClient(app) as client:
        assert client.post('/api/auth/login',json={'username':'demo','password':'irrelevant','role':'ADMIN'},headers={'x-console-request':'1'}).status_code==422

def test_logout_rejects_missing_csrf(isolated):
    app.dependency_overrides[auth.current_principal]=lambda:{'account_id':'1','role':'ADMIN'}
    with TestClient(app) as client:
        client.cookies.set(auth.COOKIE,'test-session-cookie-that-is-long-enough')
        assert client.post('/api/auth/logout',headers={'x-console-request':'1'}).status_code==403

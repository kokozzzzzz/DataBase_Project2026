"""截图版登录名兼容检查，不访问本机账号文件或数据库。"""
from unittest.mock import Mock

import pytest

from scripts.screenshot_demo import ROLES, check_accounts


def test_new_logins():
    assert [entry[1] for entry in ROLES] == ['owner', 'company', 'admin']


@pytest.mark.parametrize('names', [
    ('owner', 'company', 'admin'),
    ('demo.owner', 'demo.fleet', 'demo.admin'),
    ('owner', 'fleet', 'admin'),
    ('demo.owner', 'company', 'admin'),
])
def test_existing_logins(names):
    cursor = Mock()
    rows = [
        dict(username=login, role=role, owner_id=uid, enterprise_id=eid)
        for login, (_, _, role, uid, eid) in zip(names, ROLES)
    ]
    cursor.fetchall.return_value = rows
    result = check_accounts(cursor)
    sql, params = cursor.execute.call_args.args
    assert sql.strip().startswith('SELECT') and 'enabled=1' in sql
    assert set(params) == {'admin', 'owner', 'company', 'demo.admin', 'demo.owner', 'demo.fleet', 'fleet'}
    assert len(params) == sql.count('%s')
    assert result == '，'.join(f"{entry[0]} {row['username']}" for entry, row in zip(ROLES, rows))


@pytest.mark.parametrize('change', [{'role': 'VIEWER'}, {'enterprise_id': 50002}, {'username': 'fleet', 'enterprise_id': None}])
def test_wrong_role_or_binding(change):
    cursor = Mock()
    rows = [dict(username=name, role=role, owner_id=uid, enterprise_id=eid)
            for _, name, role, uid, eid in ROLES]
    rows[1].update(change)
    cursor.fetchall.return_value = rows
    with pytest.raises(RuntimeError, match='企业'):
        check_accounts(cursor)

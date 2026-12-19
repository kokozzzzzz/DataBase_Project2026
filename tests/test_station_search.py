"""场站及充电枪查询回归，无需外部数据库。"""
from unittest.mock import Mock

import pytest

from app.web import repository, portal
from app.web.station_search import station_filter


@pytest.mark.parametrize("q,ids", [
    ("望京", {7200001}),
    ("望京花园充电站", {7200001}),
    ("望京花园新能源服务有限公司", {7200001}),
    ("望京北路36号", {7200001}),
    ("朝阳区", {7200001, 7200003, 7200009, 7200015, 7200019, 9102}),
    ("海淀区", {7200002, 7200007, 7200016, 9101}),
    ("学院路", {9101, 9001}),  # 场站名、地址及运营商名均命中，同一场站仅返回一次
])
def test_station_candidates(monkeypatch, q, ids):
    monkeypatch.setenv("CHARGEFLOW_DEMO", "1")
    for owner in (False, True):
        sql, params = station_filter(q, include_gun=owner)
        assert sql.count("%s") == len(params)
        assert params[:3] == [q, q, q]
        assert {p for p in params if isinstance(p, int)} == ids
        assert "LOCATE(%s,op.name)" in sql
        assert ("g.gun_id" in sql) == owner
        assert "DATABASE() IN" in sql


def test_ordinary_database_search(monkeypatch):
    monkeypatch.delenv("CHARGEFLOW_DEMO", raising=False)
    for term in ("海淀区", "学院路", "  100%_  "):
        sql, params = station_filter(term)
        assert params == [term.strip()] * 3
        assert term.strip() not in sql
    assert station_filter("   ") == ("1=1", [])


def test_status_and_count_share_filter(monkeypatch):
    monkeypatch.setenv("CHARGEFLOW_DEMO", "1")
    count, listing = Mock(return_value={"n": 25}), Mock(return_value=[])
    monkeypatch.setattr(repository, "one", count)
    monkeypatch.setattr(repository, "rows", listing)
    result = repository.stations(None, q="北京市", status="OPEN", page=2, page_size=9)
    assert result["total"] == 25
    assert count.call_args.args[1].split(" WHERE ")[1] == listing.call_args.args[1].split(" WHERE ")[1].split(" ORDER BY ")[0]
    assert listing.call_args.args[2] == [*count.call_args.args[2], 9, 9]
    assert count.call_args.args[2][-1] == "OPEN"


def test_gun_page_does_not_move_order_page(monkeypatch):
    listing = Mock(return_value=[])
    monkeypatch.setattr(portal, "one", Mock(return_value={"n": 135}))
    monkeypatch.setattr(portal, "rows", listing)
    result = portal.owner_panel(None, 5, "123", page=2, gun_page=50, gun_page_size=12)
    assert result["gun_total"] == 135 and result["gun_page"] == 12
    calls = [call.args for call in listing.call_args_list]
    guns = next(params for _, sql, params in calls if "JOIN v_b_gun_availability" in sql)
    orders = next(params for _, sql, params in calls if "v_b_order_funds" in sql)
    assert guns[-3:] == ["123", 12, 132]
    assert orders == (5, 20)

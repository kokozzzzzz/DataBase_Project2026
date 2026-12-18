from fastapi.exceptions import RequestValidationError
from types import SimpleNamespace
import json
import pytest
from pydantic import ValidationError
from app.web.validation import explain
from app.web.facility_models import TariffPublish
from app.web.transactions import transaction_conflict
from app.web.main import validation_error
import asyncio


@pytest.mark.parametrize("ranges,part", [
    ([(0,1430)],"23:50—24:00"),
    ([(620,1440),(0,600)],"10:00—10:20"),
    ([(0,600),(590,1440)],"09:50—10:00"),
    ([(0,600),(600,400)],"结束分钟须大于"),
])
def test_tariff_feedback(ranges,part):
    with pytest.raises(ValidationError,match=part):
        TariffPublish(action="tariff.publish",station_id=1,valid_from="2027-01-01",
                      valid_until="2027-02-01",bands=[
                          dict(starts_minute=a,ends_minute=b,label="FLAT",energy_price=1,service_price=0)
                          for a,b in ranges])


def test_nested_field():
    field,msg=explain(dict(type="greater_than_equal",loc=("body","tariff.publish","bands",1,"energy_price"),ctx={"ge":0}),{})
    assert field=="energy_price" and "第2行" in msg and "电价" in msg


@pytest.mark.parametrize("route",["a","c","transactions","facilities","portal","service","d-operations"])
def test_feedback_never_echoes_unknown_fields(route):
    req=SimpleNamespace(url=SimpleNamespace(path=f"/api/{route}/commands"))
    err=RequestValidationError([dict(type="extra_forbidden",loc=("body","secret_field"),input="secret_value")])
    response=asyncio.run(validation_error(req,err))
    assert response.status_code==422 and b"secret" not in response.body
    assert json.loads(response.body)["detail"]["field"] is None


def test_fund_feedback():
    assert "退款流水号" in transaction_conflict("refund.record",1062)
    assert "支付流水号" in transaction_conflict("payment.record",1062)
    assert "稍后" in transaction_conflict("refund.record",1213)

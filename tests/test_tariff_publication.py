from datetime import date,timedelta
import pytest
from pydantic import TypeAdapter,ValidationError
from app.web.facility_models import Command

BAND=dict(starts_minute=0,ends_minute=1440,label='FLAT',energy_price='1.2000',service_price='0.3000',service_basis='KWH')
BASE=dict(action='tariff.publish',station_id='1',valid_from='2030-01-01',valid_until='2031-01-01',bands=[BAND])
@pytest.mark.parametrize('change',[
 {'valid_until':'2030-01-01'}, {'minimum_fee':'-1'}, {'minimum_fee':'0.001'}, {'free_minutes':-1},
 {'bands':[]}, {'bands':[dict(BAND,starts_minute=1)]}, {'bands':[dict(BAND,ends_minute=1439)]},
 {'bands':[dict(BAND,ends_minute=700),dict(BAND,starts_minute=699)]},
 {'bands':[dict(BAND,ends_minute=700),dict(BAND,starts_minute=701)]},
 {'bands':[dict(BAND,energy_price='NaN')]}, {'bands':[dict(BAND,energy_price='0.00001')]},
 {'bands':[dict(BAND,service_price='-0.01')]}, {'bands':[dict(BAND,service_basis='HOUR')]},
 {'previous_rule_id':'1'}, {'expected_previous_until':'2032-01-01'}, {'bands':[dict(BAND,ends_minute=1441)]},
])
def test_invalid_tariff_rejected(change):
 with pytest.raises(ValidationError):TypeAdapter(Command).validate_python(dict(BASE,**change))

def test_bands_are_sorted_and_decimal_prices_exact():
 model=TypeAdapter(Command).validate_python(dict(BASE,bands=[dict(BAND,starts_minute=600),dict(BAND,ends_minute=600)]))
 assert [b.starts_minute for b in model.bands]==[0,600]
 assert str(model.bands[0].energy_price)=='1.2000'

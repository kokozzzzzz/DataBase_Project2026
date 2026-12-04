from datetime import datetime
import pytest
from pydantic import TypeAdapter,ValidationError
from fastapi.testclient import TestClient
from app.web.transaction_models import Command
from app.web import auth,transactions
from app.web.main import app
from app.web.operations import write_connection

BODIES=[
 dict(action='order.open',channel='RESERVATION',admission_id='1',user_id='1',vehicle_id='1',gun_id='1',initial_kwh='0.000'),
 dict(action='order.readings',order_id='1',readings=[dict(read_at='2026-12-01T08:00:00',cumulative_kwh='1.000')]),
 dict(action='order.finish',order_id='1',ends_at='2026-12-01T08:00:00'),
 dict(action='order.review',order_id='1',ends_at='2026-12-01T08:00:00',review_note='人工核对凭据'),
 dict(action='bill.confirm',order_id='1'),
 dict(action='payment.record',order_id='1',channel='TEST',trade_ref='fixture',amount='1.00'),
 dict(action='refund.record',order_id='1',payment_id='1',refund_ref='fixture',amount='1.00',reason='测试'),
]
@pytest.mark.parametrize('body',BODIES)
@pytest.mark.parametrize('role',['STATION','FINANCE','VIEWER'])
def test_transaction_role_matrix(body,role,monkeypatch):
 allowed=role=='STATION' and body['action'] not in ('payment.record','refund.record') or role=='FINANCE' and body['action'] in ('payment.record','refund.record')
 app.dependency_overrides[auth.current_principal]=lambda:{'role':role,'account_id':'1','auth_version':1}
 app.dependency_overrides[write_connection]=lambda:object()
 monkeypatch.setattr(transactions,'verify_actor',lambda c,u:None)
 monkeypatch.setattr(transactions,'run_operation',lambda *a,**kw:dict(object_type='test',object_id='1',replayed=False))
 try:
  with TestClient(app) as client:
   token='a-valid-test-cookie-for-csrf-checks';client.cookies.set(auth.COOKIE,token)
   response=client.post('/api/transactions/commands',json=body,headers={'x-console-request':'1','x-csrf-token':auth.csrf_token(token),'idempotency-key':'test-transaction'})
   assert response.status_code==(200 if allowed else 403),response.text
 finally:app.dependency_overrides.clear()

@pytest.mark.parametrize('body',[
 dict(BODIES[0],at_time='2026-01-01T00:00:00'),dict(BODIES[0],minimum_balance='0'),dict(BODIES[0],role='ADMIN'),
 dict(BODIES[0],start_soc=True),dict(BODIES[0],initial_kwh='NaN'),dict(BODIES[0],initial_kwh='0.0001'),
 dict(BODIES[2],ends_at='2026-01-01T00:00:00Z'),dict(BODIES[2],ends_at='2026-01-01T00:00:00.001'),
 dict(BODIES[3],review_note=' '),dict(BODIES[5],amount='0'),dict(BODIES[5],amount='0.001'),dict(BODIES[5],success='true'),
 dict(BODIES[6],reason=' '),dict(BODIES[1],readings=[]),dict(BODIES[1],readings=BODIES[1]['readings']*501),
])
def test_transaction_invalid_inputs(body):
 with pytest.raises(ValidationError):TypeAdapter(Command).validate_python(body)

def test_future_business_time_rejected_before_writes(monkeypatch):
 from app.services import transaction_service as service
 from app.services.charging_billing import ChargingError
 monkeypatch.setattr(service,'one',lambda *a:{'t':datetime(2026,12,1,8)})
 with pytest.raises(ChargingError,match='未来'):
  service.execute(object(),dict(action='order.readings',order_id=1,readings=[dict(read_at=datetime(2026,12,1,9),cumulative_kwh=1)]))

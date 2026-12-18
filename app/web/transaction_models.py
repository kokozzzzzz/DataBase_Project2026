"""运营交易命令。时间为北京时间、秒精度；金额和累计电量保持Decimal。"""
from datetime import datetime
from decimal import Decimal
from typing import Annotated,Literal,Union
from pydantic import Field,field_validator
from .facility_models import Input,Identifier
Kwh=Annotated[Decimal,Field(ge=0,max_digits=12,decimal_places=3,allow_inf_nan=False)]
Money=Annotated[Decimal,Field(gt=0,max_digits=12,decimal_places=2,allow_inf_nan=False)]
Soc=Annotated[int,Field(strict=True,ge=0,le=100)]
class Reading(Input):
    read_at:datetime;cumulative_kwh:Kwh
    @field_validator('read_at')
    @classmethod
    def local_seconds(cls,v):
        if v.tzinfo is not None or v.microsecond:raise ValueError('时间须采用北京时间，精确到秒，不带时区')
        return v
class Open(Input):
    action:Literal['order.open'];channel:Literal['RESERVATION','QUEUE']
    admission_id:Identifier;user_id:Identifier;vehicle_id:Identifier;gun_id:Identifier
    initial_kwh:Kwh;start_soc:Soc|None=None
class Readings(Input):
    action:Literal['order.readings'];order_id:Identifier
    readings:list[Reading]=Field(min_length=1,max_length=500)
class Finish(Input):
    action:Literal['order.finish'];order_id:Identifier;ends_at:datetime
    end_soc:Soc|None=None
    disconnected:Annotated[bool,Field(strict=True)]=False
    _seconds=field_validator('ends_at')(classmethod(Reading.local_seconds.__func__))
class Review(Input):
    action:Literal['order.review'];order_id:Identifier;ends_at:datetime
    end_soc:Soc|None=None
    review_note:str=Field(min_length=1,max_length=255)
    reviewed_readings:list[Reading]=Field(default_factory=list,max_length=500)
    _seconds=field_validator('ends_at')(classmethod(Reading.local_seconds.__func__))
class Confirm(Input):
    action:Literal['bill.confirm'];order_id:Identifier;coupon_id:Identifier|None=None
class Payment(Input):
    action:Literal['payment.record'];order_id:Identifier
    channel:str=Field(min_length=1,max_length=24)
    trade_ref:str=Field(min_length=1,max_length=64)
    amount:Money;success:Annotated[bool,Field(strict=True)]=True
class Refund(Input):
    action:Literal['refund.record'];order_id:Identifier;payment_id:Identifier
    refund_ref:str=Field(min_length=1,max_length=64)
    amount:Money;reason:str=Field(min_length=1,max_length=255)
Command=Annotated[Union[Open,Readings,Finish,Review,Confirm,Payment,Refund],Field(discriminator='action')]

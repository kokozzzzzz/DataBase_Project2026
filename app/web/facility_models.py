from datetime import date
from decimal import Decimal
from typing import Annotated,Literal,Union
from pydantic import BaseModel,Field,ConfigDict,model_validator

Identifier=Annotated[int,Field(gt=0,le=18446744073709551615)]
Name=Annotated[str,Field(min_length=1,max_length=100)]
Power=Annotated[Decimal,Field(gt=0,max_digits=8,decimal_places=2,allow_inf_nan=False)]
class Input(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class OperatorCreate(Input):
    action:Literal['operator.create'];name:Name
class StationFields(Input):
    operator_id:Identifier;name:Name
    address:str=Field(min_length=1,max_length=255)
    longitude:Decimal=Field(ge=-180,le=180,max_digits=9,decimal_places=6,allow_inf_nan=False)
    latitude:Decimal=Field(ge=-90,le=90,max_digits=8,decimal_places=6,allow_inf_nan=False)
    parking_fee_hour:Decimal=Field(default=Decimal('0.00'),ge=0,max_digits=9,decimal_places=2,allow_inf_nan=False)
    opens_minute:int=Field(default=0,ge=0,lt=1440)
    closes_minute:int=Field(default=1440,gt=0,le=1440)
    @model_validator(mode='after')
    def valid_hours(self):
        if self.opens_minute>=self.closes_minute:raise ValueError('营业开始时间必须早于结束时间')
        return self
class StationCreate(StationFields):action:Literal['station.create']
class StationUpdate(StationFields):
    action:Literal['station.update'];station_id:Identifier
    expected_revision:str=Field(pattern=r'^[0-9a-f]{64}$')
class SpaceCreate(Input):
    action:Literal['space.create'];station_id:Identifier;code:str=Field(min_length=1,max_length=30)
class PileCreate(Input):
    action:Literal['pile.create'];station_id:Identifier
    serial_no:str=Field(min_length=1,max_length=64)
    model:str=Field(min_length=1,max_length=64)
    protocol:str=Field(min_length=1,max_length=40)
    rated_kw:Power
class GunCreate(Input):
    action:Literal['gun.create'];pile_id:Identifier;station_id:Identifier;parking_space_id:Identifier
    gun_no:int=Field(gt=0,le=65535);gun_type:Literal['DC','AC']
    interface_type:str=Field(min_length=1,max_length=40);max_kw:Power
class Commission(Input):
    action:Literal['pile.commission'];pile_id:Identifier;warranty_until:date
class Enable(Input):action:Literal['gun.enable'];gun_id:Identifier
class ChangeRequest(Input):
    action:Literal['change.request'];pile_id:Identifier
    proposed_model:str=Field(min_length=1,max_length=64);reason:str=Field(min_length=1,max_length=255)
class ChangeReview(Input):
    action:Literal['change.review'];request_id:Identifier;approve:Annotated[bool,Field(strict=True)]
Command=Annotated[Union[OperatorCreate,StationCreate,StationUpdate,SpaceCreate,PileCreate,GunCreate,Commission,Enable,ChangeRequest,ChangeReview],Field(discriminator='action')]

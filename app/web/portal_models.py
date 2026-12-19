"""客户自助操作只接收业务参数，不接收登录身份。"""
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .facility_models import Input
from .d_models import Id, PositiveMoney, VehicleInfo
from .a_models import Time


class Bind(Input):
    action: Literal["vehicle.bind"]
    vehicle: VehicleInfo


class Unbind(Input):
    action: Literal["vehicle.unbind"]
    vehicle_id: Id


class Book(Input):
    action: Literal["reserve"]
    vehicle_id: Id
    gun_id: Id
    starts_at: Time
    ends_at: Time


class Queue(Input):
    action: Literal["queue"]
    vehicle_id: Id
    gun_id: Id


class Admission(Input):
    action: Literal["cancel", "arrive", "start"]
    channel: Literal["RESERVATION", "QUEUE"]
    admission_id: Id


class Order(Input):
    action: Literal["finish", "pay"]
    order_id: Id


class Confirm(Input):
    action: Literal["confirm"]
    order_id: Id
    coupon_id: Id | None = None


class Feedback(Input):
    action: Literal["invoice", "report", "rating"]
    order_id: Id
    content: str = Field(min_length=1, max_length=500)
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)

    @model_validator(mode="after")
    def validate_rating(self):
        if (self.action == "rating") != (self.rating is not None):
            raise ValueError("评价时请选 1 至 5 星，其他申请无需评分")
        return self


class Price(Input):
    action: Literal["price"]
    fleet_id: Id
    content: str = Field(min_length=1, max_length=500)


class Card(Input):
    action: Literal["issue", "disable"]
    fleet_id: Id
    assignments: list[Id] = Field(min_length=1, max_length=100)


class Quota(Input):
    action: Literal["limit"]
    fleet_id: Id
    effective_from: date
    limit_amount: PositiveMoney
    reason: str = Field(min_length=1, max_length=255)


class Reply(Input):
    action: Literal["reply"]
    request_id: Id
    approve: bool = Field(strict=True)
    reply: str = Field(min_length=1, max_length=500)


class Account(Input):
    model_config = {"str_strip_whitespace": False}
    action: Literal["account"]
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,64}$")
    password: str = Field(min_length=8, max_length=128)
    kind: Literal["OWNER", "ENTERPRISE"]
    subject_id: Id


class Reconcile(Input):
    action: Literal["reconcile"]
    fleet_id: Id
    month: str = Field(pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$")
    summary_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class Join(Input):
    action: Literal["apply"]
    vehicle_id: Id
    fleet_id: Id
    enterprise_name: str = Field(min_length=1,max_length=150)


class Withdraw(Input):
    action: Literal["withdraw"]
    application_id: Id


class Decide(Input):
    action: Literal["accept","reject"]
    fleet_id: Id
    application_id: Id


class Remove(Input):
    action: Literal["remove"]
    fleet_id: Id
    fleet_vehicle_id: Id


Command = Annotated[Reconcile | Join | Withdraw | Decide | Remove | Bind | Unbind | Book | Queue | Admission | Order | Confirm | Feedback |
                    Price | Card | Quota | Reply | Account, Field(discriminator="action")]

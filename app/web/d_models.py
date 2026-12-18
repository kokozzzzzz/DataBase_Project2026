"""D 运营命令的输入约束。金额和编号传入服务时保持精度。"""

from datetime import date, datetime
from decimal import Decimal
import re
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, field_validator, model_validator

from .facility_models import Identifier, Input


def exact_id(value):
    if type(value) is int or (isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value)):
        return value
    raise ValueError("编号必须是正整数")


Id = Annotated[Identifier, BeforeValidator(exact_id)]
Rate = Annotated[Decimal, Field(ge=0, le=1, max_digits=7, decimal_places=6, allow_inf_nan=False)]
Money = Annotated[Decimal, Field(max_digits=14, decimal_places=2, allow_inf_nan=False)]
PositiveMoney = Annotated[Money, Field(gt=0)]
MeasuredValue = Annotated[Decimal, Field(max_digits=13, decimal_places=4, allow_inf_nan=False)]
InvoiceNumber = Annotated[str, Field(min_length=1, max_length=50)]


class IssueCoupons(Input):
    action: Literal["coupon.issue"]
    promotion_id: Id
    user_ids: list[Id] = Field(min_length=1, max_length=100)

    @field_validator("user_ids")
    @classmethod
    def unique_users(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("同一批次不能重复填写用户编号")
        return sorted(values)


class ChangeMembership(Input):
    action: Literal["membership.change"]
    user_id: Id
    target_level_id: Id
    change_reason: str = Field(min_length=1, max_length=255)


class VehicleStatus(Input):
    action: Literal["vehicle.status"]
    user_id: Id
    vehicle_id: Id
    target_status: Literal["ACTIVE", "DISABLED"]


class FleetAssignment(Input):
    action: Literal["fleet.join", "fleet.leave"]
    user_id: Id
    vehicle_id: Id
    fleet_id: Id


class GenerateSettlement(Input):
    action: Literal["settlement.generate"]
    operator_id: Id
    station_id: Id
    period_start: date
    period_end: date
    electricity_share_rate: Rate
    service_share_rate: Rate
    platform_fee_rate: Rate
    operator_discount_rate: Rate

    @model_validator(mode="after")
    def check_period(self):
        if self.period_start >= self.period_end:
            raise ValueError("账期结束日期必须晚于开始日期")
        return self


class RecordDifference(Input):
    action: Literal["difference.record"]
    settlement_id: Id
    order_id: Id
    difference_type: Literal["ENERGY", "PRICE", "PAYMENT", "REFUND", "OTHER"]
    expected_value: MeasuredValue | None = None
    actual_value: MeasuredValue | None = None
    difference_unit: Literal["CNY", "kWh", "CNY_per_kWh"] | None = None
    description: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def check_values(self):
        values = (self.expected_value, self.actual_value, self.difference_unit)
        if any(value is None for value in values) and not all(value is None for value in values):
            raise ValueError("预期值、实际值和单位须一起填写或留空")
        return self


class ConfirmDifference(Input):
    action: Literal["difference.confirm"]
    difference_id: Id
    confirmation_result: Literal["AGREE", "REJECT"]
    confirmation_note: str | None = Field(default=None, max_length=500)


class RecordOperatorConfirmation(Input):
    action: Literal["difference.record-operator"]
    difference_id: Id
    confirmation_result: Literal["AGREE", "REJECT"]
    operator_signer: str = Field(min_length=1, max_length=100)
    evidence_reference: str = Field(min_length=1, max_length=200)
    confirmation_note: str | None = Field(default=None, max_length=270)


class AdjustDifference(Input):
    action: Literal["difference.adjust"]
    difference_id: Id
    target_settlement_id: Id
    adjustment_amount: Money
    description: str = Field(min_length=1, max_length=200)
    effective_at: datetime

    @field_validator("effective_at")
    @classmethod
    def check_time(cls, value):
        if value.tzinfo is not None or value.microsecond:
            raise ValueError("请选择北京时间，精确到秒")
        return value


class ConfirmSettlement(Input):
    action: Literal["settlement.confirm"]
    settlement_id: Id


class IssueInvoice(Input):
    action: Literal["invoice.issue"]
    settlement_id: Id
    invoice_number: InvoiceNumber
    invoice_title: str = Field(min_length=1, max_length=200)
    invoice_amount: PositiveMoney


class RedInvoice(Input):
    action: Literal["invoice.red"]
    original_invoice_id: Id
    invoice_number: InvoiceNumber
    invoice_amount: PositiveMoney


Command = Annotated[
    IssueCoupons | ChangeMembership | VehicleStatus | FleetAssignment | GenerateSettlement | RecordDifference | ConfirmDifference
    | RecordOperatorConfirmation | AdjustDifference | ConfirmSettlement | IssueInvoice | RedInvoice,
    Field(discriminator="action"),
]

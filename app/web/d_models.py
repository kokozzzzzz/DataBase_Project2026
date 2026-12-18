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


class CompareStatement(Input):
    action: Literal["settlement.compare"]
    settlement_id: Id
    settlement_detail_id: Id
    metric: Literal["ENERGY", "PRICE", "PAYMENT", "REFUND"]
    source_reference: str = Field(min_length=1, max_length=160)
    external_value: MeasuredValue = Field(ge=0)
    segment_start: datetime | None = None

    @model_validator(mode="after")
    def validate_segment(self):
        if (self.metric == "PRICE") != (self.segment_start is not None):
            raise ValueError("仅比对电价时须填写分时计费的开始时间")
        if self.segment_start and (self.segment_start.tzinfo or self.segment_start.microsecond):
            raise ValueError("请按北京时间填写，精确到秒")
        return self


class ReviewAdjustment(Input):
    action: Literal["difference.review"]
    request_id: Id
    approve: bool = Field(strict=True)
    review_note: str = Field(min_length=1, max_length=255)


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


class SettlementEvidence(Input):
    action: Literal["settlement.evidence"]
    settlement_id: Id
    party: Literal["PLATFORM", "OPERATOR"]
    signer: str = Field(min_length=1, max_length=100)
    evidence_reference: str = Field(min_length=1, max_length=160)
    signed_at: datetime
    decision: Literal["AGREE", "REJECT"]

    @field_validator("signed_at")
    @classmethod
    def local_time(cls, value):
        if value.tzinfo or value.microsecond:
            raise ValueError("签署时间请用北京时间，精确到秒")
        return value


class IssueInvoice(Input):
    action: Literal["invoice.issue"]
    settlement_id: Id
    invoice_number: InvoiceNumber
    invoice_title: str = Field(min_length=1, max_length=200)
    invoice_amount: PositiveMoney
    buyer_type: Literal["PERSONAL", "ENTERPRISE"] = "PERSONAL"
    tax_number: str | None = Field(default=None, pattern=r"^[A-Za-z0-9]{15,20}$")

    @model_validator(mode="after")
    def tax_required(self):
        if self.buyer_type == "ENTERPRISE" and not self.tax_number:
            raise ValueError("企业抬头请填写纳税人识别号")
        if self.buyer_type == "PERSONAL" and self.tax_number:
            raise ValueError("个人抬头请留空纳税人识别号")
        return self


class RedInvoice(Input):
    action: Literal["invoice.red"]
    original_invoice_id: Id
    invoice_number: InvoiceNumber
    invoice_amount: PositiveMoney


class VehicleInfo(Input):
    plate: str = Field(pattern=r"^[\u4e00-\u9fffA-Za-z0-9-]{5,12}$")
    model: str = Field(min_length=1, max_length=100)
    battery_capacity_kwh: PositiveMoney = Field(lt=1000000)
    max_charging_power_kw: PositiveMoney = Field(lt=1000000)
    fast_charge_supported: bool = Field(strict=True)


class Register(Input):
    action: Literal["customer.register"]
    phone: str = Field(pattern=r"^1[3-9][0-9]{9}$")
    registration_channel: Literal["APP", "WEB", "WECHAT", "OTHER"]
    real_name: str | None = Field(default=None, min_length=2, max_length=50)
    vehicle: VehicleInfo
    newcomer_promotion_id: Id | None = None


class RealName(Input):
    action: Literal["customer.verify"]
    user_id: Id
    real_name: str = Field(min_length=2, max_length=50)
    approve: bool = Field(strict=True)


class Bind(Input):
    action: Literal["vehicle.bind"]
    user_id: Id
    vehicle: VehicleInfo


class Unbind(Input):
    action: Literal["vehicle.unbind"]
    user_id: Id
    vehicle_id: Id


class PromotionData(Input):
    promotion_name: str = Field(min_length=1, max_length=100)
    discount_type: Literal["FIXED", "PERCENTAGE"]
    discount_value: Decimal = Field(gt=0, max_digits=10, decimal_places=4)
    minimum_spend: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    station_ids: list[Id] = Field(max_length=100)
    valid_from: datetime
    valid_to: datetime
    total_quantity: int = Field(gt=0, le=4294967295, strict=True)
    per_user_limit: int = Field(gt=0, le=4294967295, strict=True)

    @model_validator(mode="after")
    def check_fields(self):
        if any(t.tzinfo or t.microsecond for t in (self.valid_from, self.valid_to)):
            raise ValueError("请填写北京时间，精确到秒")
        if self.valid_to <= self.valid_from:
            raise ValueError("活动结束时间必须晚于开始时间")
        if self.per_user_limit > self.total_quantity:
            raise ValueError("每人限领数量不能超过总发放量")
        if self.discount_type == "PERCENTAGE" and self.discount_value > 1:
            raise ValueError("比例优惠须大于 0 且不超过 1")
        if len(set(self.station_ids)) != len(self.station_ids):
            raise ValueError("活动适用场站不能重复")
        return self


class CreatePromotion(PromotionData):
    action: Literal["promotion.create"]


class UpdatePromotion(PromotionData):
    action: Literal["promotion.update"]
    promotion_id: Id


class SubmitPromotion(Input):
    action: Literal["promotion.submit"]
    promotion_id: Id


class ReviewPromotion(Input):
    action: Literal["promotion.review"]
    promotion_id: Id
    approve: bool = Field(strict=True)
    reason: str = Field(min_length=1, max_length=255)


class PromotionStatus(Input):
    action: Literal["promotion.status"]
    promotion_id: Id
    target_status: Literal["ACTIVE", "PAUSED", "ENDED"]


class FleetLimit(Input):
    action: Literal["fleet.limit"]
    fleet_id: Id
    limit_amount: PositiveMoney
    effective_from: date
    reason: str = Field(min_length=1, max_length=255)

    @field_validator("effective_from")
    @classmethod
    def month_start(cls, value):
        if value.day != 1 or not 2000 <= value.year <= 2100:
            raise ValueError("月额度生效日须为 2000 至 2100 年的月初第一天")
        return value


Command = Annotated[
    Register | RealName | Bind | Unbind | CreatePromotion | UpdatePromotion | SubmitPromotion
    | ReviewPromotion | PromotionStatus | FleetLimit |
    IssueCoupons | ChangeMembership | VehicleStatus | FleetAssignment | GenerateSettlement | RecordDifference | ConfirmDifference
    | RecordOperatorConfirmation | CompareStatement | ReviewAdjustment | AdjustDifference | SettlementEvidence | ConfirmSettlement | IssueInvoice | RedInvoice,
    Field(discriminator="action"),
]

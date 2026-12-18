"""预约、排队、到站与公告工作台请求。"""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, model_validator

from .facility_models import Input
from .d_models import Id


def local_time(value):
    if isinstance(value, str):
        try:
            value = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            raise ValueError("请填写北京时间，格式为 YYYY-MM-DDTHH:mm:ss") from None
    if not isinstance(value, datetime) or value.tzinfo is not None or value.microsecond:
        raise ValueError("请填写北京时间，精确到秒，不带时区")
    return value


Time = Annotated[datetime, BeforeValidator(local_time)]
Reason = Annotated[str, Field(min_length=1, max_length=255)]
Title = Annotated[str, Field(min_length=1, max_length=200)]
Content = Annotated[str, Field(min_length=1, max_length=10000)]
Severity = Literal["INFO", "WARNING", "EMERGENCY"]
Method = Literal["QR_CODE", "STAFF", "AUTO"]


class Schedule(Input):
    starts_at: Time
    ends_at: Time
    source: Literal["STAFF", "WEB", "APP", "WECHAT", "MINI_PROGRAM"] = "STAFF"
    late_grace_minutes: int = Field(15, strict=True, ge=1, le=120)

    @model_validator(mode="after")
    def interval(self):
        if not 300 <= (self.ends_at - self.starts_at).total_seconds() <= 86400:
            raise ValueError("预约结束时间应比开始时间晚 5 分钟至 24 小时")
        return self


class Reserve(Schedule):
    action: Literal["reservation.create"]
    user_id: Id
    vehicle_id: Id
    gun_id: Id


class Reschedule(Schedule):
    action: Literal["reservation.reschedule"]
    reservation_id: Id


class ChangeGun(Reschedule):
    action: Literal["reservation.change-gun"]
    new_gun_id: Id


class CancelReservation(Input):
    action: Literal["reservation.cancel"]
    reservation_id: Id
    reason: Reason


class CheckReservation(Input):
    action: Literal["reservation.check-in"]
    reservation_id: Id
    method: Method = "STAFF"


class JoinQueue(Input):
    action: Literal["queue.join"]
    station_id: Id
    user_id: Id
    vehicle_id: Id
    gun_id: Id
    priority_class: Literal["WALK_IN", "RESERVATION_LATE"] = "WALK_IN"
    hold_minutes: int = Field(10, strict=True, ge=1, le=60)


class CallNext(Input):
    action: Literal["queue.call-next"]
    station_id: Id


class CheckQueue(Input):
    action: Literal["queue.check-in"]
    queue_id: Id
    method: Method = "STAFF"


class CancelQueue(Input):
    action: Literal["queue.cancel"]
    queue_id: Id
    reason: Reason


class Release(Input):
    action: Literal["parking.release"]
    occupancy_id: Id
    reason: Literal["VEHICLE_LEFT", "STAFF", "CHECKIN_CANCELLED", "OTHER"]


class Batch(Input):
    action: Literal["admission.expire", "checkin.release-stale", "notice.expire"]


class NoticeText(Input):
    title: Title
    content: Content
    effective_from: Time
    effective_to: Time | None = None

    @model_validator(mode="after")
    def interval(self):
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise ValueError("公告截止时间须晚于生效时间")
        return self


class NoticeCreate(NoticeText):
    action: Literal["notice.create"]
    station_id: Id
    severity: Severity
    notice_type: Literal["PUBLIC", "OUTAGE_TARGETED"]
    related_outage_plan_id: Id | None = None


class NoticeUpdate(Input):
    action: Literal["notice.update"]
    notice_id: Id
    title: Title | None = None
    content: Content | None = None
    severity: Severity | None = None
    effective_to: Time | None = None


class Publish(Input):
    action: Literal["notice.publish"]
    notice_id: Id


class Withdraw(Input):
    action: Literal["notice.withdraw"]
    notice_id: Id
    reason: Reason


class Recovery(NoticeText):
    action: Literal["notice.recovery"]
    original_notice_id: Id
    severity: Severity = "WARNING"


class Notification(Input):
    action: Literal["notification.status"]
    notification_id: Id
    status: Literal["PENDING", "SENT", "FAILED", "READ"]
    provider_message_id: Annotated[str, Field(min_length=1, max_length=64)] | None = None
    failure_reason: Reason | None = None

    @model_validator(mode="after")
    def failure(self):
        if self.status == "FAILED" and not self.failure_reason:
            raise ValueError("发送失败时请填写失败原因")
        if self.status != "FAILED" and self.failure_reason:
            raise ValueError("仅发送失败时填写失败原因")
        return self


Command = Annotated[
    Reserve | Reschedule | ChangeGun | CancelReservation | CheckReservation
    | JoinQueue | CallNext | CheckQueue | CancelQueue | Release | Batch
    | NoticeCreate | NoticeUpdate | Publish | Withdraw | Recovery | Notification,
    Field(discriminator="action"),
]

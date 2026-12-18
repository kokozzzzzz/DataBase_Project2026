"""A 模块（⑥预约排队与到站 / ⑧公告与通知）网页命令模型。

按课内数据库完整性的分类，本模型属于应用层的“用户定义完整性”输入前置校验：
对值约束（数据类型、长度、取值范围、空值/格式）和结构约束（时间先后、公告类型与
停运计划的对应关系）在事务开始前做“立即执行”式检查；数据库端的 CHECK、外码（参照
完整性）、唯一索引与触发器/存储过程仍是最终完整性保证，不能被接口层替代。

时间统一为北京时间、精确到秒、不带时区；操作者取服务端会话，不接受客户端传入。
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import AfterValidator, Field, model_validator

from .facility_models import Identifier, Input


def _local_seconds(value: datetime) -> datetime:
    if value.tzinfo is not None or value.microsecond:
        raise ValueError("时间须采用北京时间，精确到秒，不带时区")
    return value


LocalDateTime = Annotated[datetime, AfterValidator(_local_seconds)]
Source = Literal["STAFF", "WEB", "APP", "WECHAT", "MINI_PROGRAM"]
CheckinMethod = Literal["QR_CODE", "STAFF", "AUTO"]
Severity = Literal["INFO", "WARNING", "EMERGENCY"]
NoticeType = Literal["PUBLIC", "OUTAGE_TARGETED"]
NotificationStatus = Literal["PENDING", "SENT", "FAILED", "READ"]
Title = Annotated[str, Field(min_length=1, max_length=200)]
Content = Annotated[str, Field(min_length=1, max_length=20000)]
Reason = Annotated[str, Field(min_length=1, max_length=255)]


def _validate_window(starts_at: datetime, ends_at: datetime) -> None:
    if starts_at >= ends_at:
        raise ValueError("开始时间必须早于结束时间")
    minutes = int((ends_at - starts_at).total_seconds() // 60)
    if not 5 <= minutes <= 1440:
        raise ValueError("预约时长必须在 5 分钟到 24 小时之间")


class ReservationCreate(Input):
    action: Literal["reservation.create"]
    user_id: Identifier
    vehicle_id: Identifier
    gun_id: Identifier
    starts_at: LocalDateTime
    ends_at: LocalDateTime
    source: Source = "STAFF"
    late_grace_minutes: int = Field(default=15, ge=1, le=120)

    @model_validator(mode="after")
    def valid_window(self):
        _validate_window(self.starts_at, self.ends_at)
        return self


class ReservationReschedule(Input):
    action: Literal["reservation.reschedule"]
    reservation_id: Identifier
    starts_at: LocalDateTime
    ends_at: LocalDateTime
    source: Source = "STAFF"
    late_grace_minutes: int = Field(default=15, ge=1, le=120)

    @model_validator(mode="after")
    def valid_window(self):
        _validate_window(self.starts_at, self.ends_at)
        return self


class ReservationChangeGun(Input):
    action: Literal["reservation.change-gun"]
    reservation_id: Identifier
    new_gun_id: Identifier
    starts_at: LocalDateTime
    ends_at: LocalDateTime
    source: Source = "STAFF"
    late_grace_minutes: int = Field(default=15, ge=1, le=120)

    @model_validator(mode="after")
    def valid_window(self):
        _validate_window(self.starts_at, self.ends_at)
        return self


class ReservationCancel(Input):
    action: Literal["reservation.cancel"]
    reservation_id: Identifier
    reason: Reason


class ReservationCheckIn(Input):
    action: Literal["reservation.check-in"]
    reservation_id: Identifier
    method: CheckinMethod = "STAFF"


class QueueJoin(Input):
    action: Literal["queue.join"]
    station_id: Identifier
    user_id: Identifier
    vehicle_id: Identifier
    gun_id: Identifier
    priority_class: Literal["WALK_IN", "RESERVATION_LATE"] = "WALK_IN"
    hold_minutes: int = Field(default=10, ge=1, le=60)


class QueueCallNext(Input):
    action: Literal["queue.call-next"]
    station_id: Identifier


class QueueCancel(Input):
    action: Literal["queue.cancel"]
    queue_id: Identifier
    reason: Reason


class QueueCheckIn(Input):
    action: Literal["queue.check-in"]
    queue_id: Identifier
    method: CheckinMethod = "STAFF"


class OccupancyRelease(Input):
    action: Literal["occupancy.release"]
    occupancy_id: Identifier
    reason: Literal["VEHICLE_LEFT", "STAFF", "CHECKIN_CANCELLED", "OTHER"] = "VEHICLE_LEFT"


class OccupancyReleaseStale(Input):
    action: Literal["occupancy.release-stale"]
    hold_minutes: int = Field(default=30, ge=1, le=1440)


class AdmissionExpireOverdue(Input):
    action: Literal["admission.expire-overdue"]


class NoticeCreate(Input):
    action: Literal["notice.create"]
    station_id: Identifier
    notice_type: NoticeType
    severity: Severity = "INFO"
    title: Title
    content: Content
    effective_from: LocalDateTime
    effective_to: LocalDateTime | None = None
    related_outage_plan_id: Identifier | None = None

    @model_validator(mode="after")
    def check_notice_scope(self):
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise ValueError("失效时间必须晚于生效时间")
        if self.notice_type == "OUTAGE_TARGETED":
            if self.related_outage_plan_id is None:
                raise ValueError("停运定向公告必须选择关联停运计划")
        elif self.related_outage_plan_id is not None:
            raise ValueError("公开公告不能关联停运计划")
        return self


class NoticeUpdate(Input):
    action: Literal["notice.update"]
    notice_id: Identifier
    title: Title | None = None
    content: Content | None = None
    severity: Severity | None = None
    effective_to: LocalDateTime | None = None

    @model_validator(mode="after")
    def require_change(self):
        if all(value is None for value in (self.title, self.content, self.severity, self.effective_to)):
            raise ValueError("至少填写一个要修改的字段")
        return self


class NoticePublish(Input):
    action: Literal["notice.publish"]
    notice_id: Identifier


class NoticeWithdraw(Input):
    action: Literal["notice.withdraw"]
    notice_id: Identifier
    reason: Reason


class NoticePublishRecovery(Input):
    action: Literal["notice.publish-recovery"]
    original_notice_id: Identifier
    title: Title
    content: Content
    severity: Severity = "WARNING"
    effective_from: LocalDateTime
    effective_to: LocalDateTime | None = None

    @model_validator(mode="after")
    def check_effective(self):
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise ValueError("失效时间必须晚于生效时间")
        return self


class NoticeUpdateNotification(Input):
    action: Literal["notice.update-notification"]
    notification_id: Identifier
    status: NotificationStatus
    provider_message_id: str | None = Field(default=None, max_length=64)
    failure_reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def check_result_fields(self):
        reason = (self.failure_reason or "").strip()
        if self.status == "FAILED" and not reason:
            raise ValueError("标记通知失败时必须填写失败原因")
        if self.status != "FAILED" and reason:
            raise ValueError("只有失败状态可以填写失败原因")
        return self


class NoticeExpire(Input):
    action: Literal["notice.expire"]


Command = Annotated[
    Union[
        ReservationCreate,
        ReservationReschedule,
        ReservationChangeGun,
        ReservationCancel,
        ReservationCheckIn,
        QueueJoin,
        QueueCallNext,
        QueueCancel,
        QueueCheckIn,
        OccupancyRelease,
        OccupancyReleaseStale,
        AdmissionExpireOverdue,
        NoticeCreate,
        NoticeUpdate,
        NoticePublish,
        NoticeWithdraw,
        NoticePublishRecovery,
        NoticeUpdateNotification,
        NoticeExpire,
    ],
    Field(discriminator="action"),
]

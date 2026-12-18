"""C 设备运维与备件库存网页命令模型。"""
from typing import Annotated, Literal, Union

from pydantic import Field, field_validator, model_validator

from .facility_models import Identifier, Input

Code = Annotated[str, Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")]
Text50 = Annotated[str, Field(min_length=1, max_length=50)]
PositiveQty = Annotated[int, Field(ge=1, le=1_000_000)]


class Dispatch(Input):
    action: Literal["work-order.dispatch"]
    alarm_id: Identifier
    work_order_no: Code | None = None
    work_order_type: Literal["REPAIR", "INSPECTION", "PREVENTIVE"] = "REPAIR"
    maintainer_id: Identifier | None = None


class Advance(Input):
    action: Literal["work-order.advance"]
    work_order_id: Identifier
    step: Literal["ACCEPT", "ARRIVE", "REPAIR"]
    maintainer_id: Identifier | None = None
    repair_result: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def require_repair_result(self):
        if self.step == "REPAIR" and not self.repair_result:
            raise ValueError("维修完成时必须填写维修结果")
        if self.step != "REPAIR" and self.repair_result:
            raise ValueError("只有维修完成步骤可以填写维修结果")
        return self


class Verify(Input):
    action: Literal["work-order.verify"]
    work_order_id: Identifier
    passed: Annotated[bool, Field(strict=True)]
    remark: str | None = Field(default=None, max_length=500)


class Cancel(Input):
    action: Literal["work-order.cancel"]
    work_order_id: Identifier
    reason: Annotated[str, Field(min_length=1, max_length=255)]


class PlanPart(Input):
    action: Literal["work-order.plan-part"]
    work_order_id: Identifier
    spare_part_id: Identifier
    warehouse_id: Identifier
    planned_qty: PositiveQty
    remark: str | None = Field(default=None, max_length=255)


class InstallPart(Input):
    action: Literal["work-order.install-part"]
    work_order_id: Identifier
    spare_part_id: Identifier
    warehouse_id: Identifier
    quantity: PositiveQty


class Receive(Input):
    action: Literal["inventory.receive"]
    warehouse_id: Identifier
    spare_part_id: Identifier
    quantity: PositiveQty
    transaction_no: Code | None = None


class Issue(Input):
    action: Literal["inventory.issue"]
    work_order_id: Identifier
    spare_part_id: Identifier
    warehouse_id: Identifier
    quantity: PositiveQty
    transaction_no: Code | None = None


class Return(Input):
    action: Literal["inventory.return"]
    work_order_id: Identifier
    spare_part_id: Identifier
    warehouse_id: Identifier
    quantity: PositiveQty
    transaction_no: Code | None = None


class Adjust(Input):
    action: Literal["inventory.adjust"]
    warehouse_id: Identifier
    spare_part_id: Identifier
    delta: Annotated[int, Field(ge=-1_000_000, le=1_000_000)]
    transaction_no: Code | None = None
    reason: Annotated[str, Field(min_length=1, max_length=255)]

    @field_validator("delta")
    @classmethod
    def non_zero_delta(cls, value: int) -> int:
        if value == 0:
            raise ValueError("盘点调整数量不能为 0")
        return value


class Reverse(Input):
    action: Literal["inventory.reverse"]
    transaction_id: Identifier
    transaction_no: Code | None = None
    reason: Annotated[str, Field(min_length=1, max_length=255)]


class PartCreate(Input):
    action: Literal["part.create"]
    part_code: Code
    part_name: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=20)
    model: str | None = Field(default=None, max_length=100)
    spec: str | None = Field(default=None, max_length=100)


class WarehouseCreate(Input):
    action: Literal["warehouse.create"]
    warehouse_code: Code
    warehouse_name: str = Field(min_length=1, max_length=100)
    location: str | None = Field(default=None, max_length=200)


Command = Annotated[
    Union[
        Dispatch,
        Advance,
        Verify,
        Cancel,
        PlanPart,
        InstallPart,
        Receive,
        Issue,
        Return,
        Adjust,
        Reverse,
        PartCreate,
        WarehouseCreate,
    ],
    Field(discriminator="action"),
]

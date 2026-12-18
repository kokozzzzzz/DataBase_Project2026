"""只返回界面可展示的字段和约束，不回显请求正文、密码或数据库异常。"""
LABELS = dict(
    station_id="场站", operator_id="运营商", gun_id="充电枪", pile_id="充电桩",
    parking_space_id="车位", name="名称", code="车位编号", serial_no="设备序列号",
    address="地址", longitude="经度", latitude="纬度", parking_fee_hour="每小时停车费",
    opens_minute="营业开始分钟", closes_minute="营业结束分钟", rated_kw="额定功率",
    max_kw="最大功率", gun_no="枪序号", protocol="通信协议", interface_type="接口标准",
    warranty_until="质保截止日期", protocol_report="协议测试记录", proposed_model="申请新型号",
    valid_from="生效日", valid_until="截止日", starts_minute="开始分钟", ends_minute="结束分钟",
    energy_price="电价", service_price="服务价", minimum_fee="最低费用", free_minutes="免费服务分钟",
    bands="费率时段", label="峰平谷", service_basis="服务计价单位",
    order_id="订单", admission_id="开单资格", payment_id="原支付记录", amount="金额",
    refund_ref="退款流水号", trade_ref="支付流水号", channel="渠道", initial_kwh="开单累计读数",
    readings="表计读数", reviewed_readings="复核读数", read_at="抄表时间", cumulative_kwh="累计电量",
    start_soc="开单电量百分比", end_soc="结束电量百分比", review_note="复核说明",
    user_id="用户", vehicle_id="车辆", reservation_id="预约", queue_id="排队记录",
    starts_at="开始时间", ends_at="结束时间", effective_from="生效时间", effective_to="截止时间",
    title="公告标题", notice_id="公告", original_notice_id="原公告", related_outage_plan_id="停运计划",
    occupancy_id="车位占用记录", fleet_id="车队", reconciliation_id="对账单", enterprise_id="企业",
    work_order_id="工单", inventory_id="库存记录", quantity="数量", part_id="备件", alarm_id="告警",
    settlement_id="结算单", difference_id="差异记录", adjustment_amount="调整金额", coupon_id="优惠券",
    action="操作", kind="申请类型", request_id="申请", application_id="申请", severity="重要程度",
    model="型号", reason="原因", content="公告内容", status="状态", method="核验方式",
)


def explain(error, messages):
    loc = error.get("loc") or ()
    kind = error["type"]
    ctx = error.get("ctx") or {}
    if kind == "extra_forbidden":
        return None, "提交内容包含多余字段，请刷新页面后重新填写"
    if kind == "json_invalid":
        return None, "提交内容格式有误，请刷新后重新提交"
    if kind.startswith("union_tag"):
        return "action", "请选择有效的办理操作"
    field = next((key for key in reversed(loc) if key in LABELS or key in messages), None)
    label = LABELS.get(field, "该项")
    prefix = ""
    for i, item in enumerate(loc[:-1]):
        if isinstance(loc[i+1], int) and item in ("bands","readings","reviewed_readings","assignments"):
            prefix = f"{LABELS.get(item,'车辆分配')}第{loc[i+1]+1}行，"
            break
    reason = ctx.get("error")
    if kind == "value_error" and isinstance(reason, ValueError):
        return field, prefix + str(reason)
    if field in messages:
        return field, prefix + messages[field]
    constraints = {
        "greater_than": ("gt","须大于"), "greater_than_equal": ("ge","不能小于"),
        "less_than": ("lt","须小于"), "less_than_equal": ("le","不能大于"),
        "string_too_long": ("max_length","最多可填"), "string_too_short": ("min_length","至少填写"),
        "decimal_max_places": ("decimal_places","最多保留"),
        "too_short": ("min_length","至少需要"), "too_long": ("max_length","最多允许"),
    }
    if kind in constraints:
        key, rule = constraints[kind]
        unit = "个字符" if kind.startswith("string") else "项" if kind.startswith("too") else "位小数" if kind=="decimal_max_places" else ""
        return field, f"{prefix}{label}{rule} {ctx[key]} {unit}".rstrip()
    if kind == "missing" or kind.endswith("_type") and field and field.endswith("_id"):
        return field, prefix + ("请选择" if field and field.endswith("_id") else "请填写") + label
    if kind.startswith("date"):
        return field, prefix + "请核对" + label + ("，时间请精确到秒" if kind.startswith("datetime") else "，请按年、月、日选择日期")
    if kind.startswith("int"):
        return field, prefix + label + "须为整数"
    if kind.startswith("decimal"):
        return field, prefix + "请核对" + label + "的数值和小数位数"
    return field, prefix + "请核对" + label + "的格式或选项"

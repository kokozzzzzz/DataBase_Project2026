# -*- coding: utf-8 -*-
"""生成 03_功能结构图与业务流程图 的可编辑 SVG/PNG（matplotlib，无外部依赖）。"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

import db_stats
_S = db_stats.stats()
S_TABLES = _S['base_tables']
S_VIEWS = _S['views']
S_PROCS = _S['routines']
S_TRIG = _S['triggers']

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/materials/03_功能结构图与业务流程图"

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DengXian", "sans-serif"]
plt.rcParams["axes.unicode_minus"] = False

DARK = "#0E3828"
GREEN = "#16563E"
MID = "#34735C"
LIGHT = "#52917A"
PALE = "#E4F4EC"
PANEL = "#F1FAF6"
BORDER = "#B9D8C8"
TEXT = "#273630"
MUTED = "#5E7569"
WHITE = "#FFFFFF"
WARN = "#9A5B00"
WARN_BG = "#FFF4E0"
BLUE_BG = "#EAF2FB"
BLUE_EDGE = "#44779F"


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h), dpi=170)
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    return fig, ax


def box(ax, x, y, w, h, text, fs=9.5, fc=PANEL, ec=BORDER, tc=TEXT, bold=False, lw=1.1, rounding=0.08):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={rounding}",
                                fc=fc, ec=ec, lw=lw, zorder=2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", zorder=3, linespacing=1.28)


def arrow(ax, p1, p2, text=None, color=MID, lw=1.5, fs=8.4, style="-|>", rad=0.0, tpos=0.5, tdy=0.12, tc=MUTED):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=13, color=color, lw=lw,
                                 connectionstyle=f"arc3,rad={rad}", zorder=1, shrinkA=2, shrinkB=2))
    if text:
        x = p1[0] + (p2[0] - p1[0]) * tpos
        y = p1[1] + (p2[1] - p1[1]) * tpos + tdy
        ax.text(x, y, text, ha="center", va="bottom", fontsize=fs, color=tc, zorder=4,
                bbox=dict(boxstyle="round,pad=0.15", fc=WHITE, ec="none", alpha=0.9))


def title(ax, main, sub, w):
    ax.text(0.42, 9.55, main, ha="left", va="center", fontsize=17, fontweight="bold", color=DARK)
    ax.text(0.42, 9.18, sub, ha="left", va="center", fontsize=9.6, color=MUTED)


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=170, facecolor=WHITE)
    fig.savefig(OUT / f"{name}.svg", facecolor=WHITE)
    plt.close(fig)
    print("saved", name)


# ----------------------------------------------------------------------------- diagram 1
def diagram_function_structure():
    W, H = 16, 10
    fig, ax = canvas(W, H)
    title(ax, "图 1  系统功能结构图",
          "新能源汽车充电桩运营服务平台 · 三类用户（平台管理端 / 车主端 / 企业端）+ 公共支撑；①–⑧ 为八条业务线编号", W)

    # root
    box(ax, 5.2, 8.18, 5.6, 0.78, "新能源汽车充电桩运营服务平台", fs=15, fc=GREEN, ec=GREEN, tc=WHITE, bold=True)
    root_bottom = (8.0, 8.18)

    groups = [
        (0.30, 7.05, "平台管理端（运营工作台）", 10,
         ["运营概览", "场站设施 ①", "充电订单 ②", "设备运维 ③", "备件库存 ⑦",
          "用户会员 ④", "结算对账 ⑤", "预约排队 ⑥", "公告通知 ⑧", "客户服务与账号管理"], 5, 1.02, 0.72),
        (7.55, 2.70, "车主端（车主工作台）", 7,
         ["找站选枪", "预约 / 排队", "充电订单与支付", "订单申诉 / 开票", "车辆", "优惠券", "公告"], 7, 0.74, 0.58),
        (10.42, 2.62, "企业端（企业工作台）", 4,
         ["车辆与用车人\n（入队 / 移出 / 开停卡）", "月结对账", "额度与价格申请", "对公结算 / 服务记录"], 4, 1.28, 0.72),
        (13.18, 2.45, "公共支撑", 4,
         ["统一登录与角色\n（RBAC / CSRF / 审计）", "事务 · 幂等 · 回滚", f"MySQL 数据库对象\n{S_TABLES} 表 / {S_VIEWS} 视图 / {S_PROCS} 过程 / {S_TRIG} 触发器", "定时任务：\n心跳离线扫描 / 告警升级"], 4, 1.28, 0.72),
    ]
    # root connectors
    ys = 7.80
    ax.plot([8.0, 8.0], [root_bottom[1], 8.02], color=MID, lw=1.5, zorder=1)
    ax.plot([0.30 + 7.05 / 2, 13.18 + 2.45 / 2], [8.02, 8.02], color=MID, lw=1.5, zorder=1)

    for x0, w, gtitle, n, items, per_col, step, bh in groups:
        cx = x0 + w / 2
        ax.plot([cx, cx], [8.02, ys + 0.5], color=MID, lw=1.5, zorder=1)
        box(ax, x0, ys, w, 0.5, gtitle, fs=12, fc=PALE, ec=LIGHT, tc=DARK, bold=True)
        ncol = 2 if per_col == 5 else 1
        rows = per_col if ncol == 2 else n
        top = ys - 0.16
        bottom = top - rows * step - 0.06
        ax.add_patch(Rectangle((x0 - 0.04, bottom), w + 0.08, ys - bottom, fc="#FAFEFC", ec=BORDER, lw=1.0, zorder=0))
        for i, it in enumerate(items):
            col = i % ncol if ncol == 2 else 0
            row = i // ncol if ncol == 2 else i
            if ncol == 2:
                cw = (w - 0.22) / 2
                ix = x0 + 0.08 + col * (cw + 0.06)
            else:
                cw = w - 0.16
                ix = x0 + 0.08
            iy = top - 0.06 - row * step - bh
            fs = 9.8 if ncol == 2 else (9.2 if len(it) > 12 else 9.8)
            box(ax, ix, iy, cw, bh, it, fs=fs, fc=WHITE, ec=BORDER)

    ax.text(0.42, 0.62,
            "读图：系统按“平台管理端 / 车主端 / 企业端”三类用户提供界面，统一登录与角色鉴权；八条业务线（①–⑧）由平台端维护，"
            f"车主端与企业端通过统一账号读取/提交与自身相关的数据；数据库对象以最终演示库为准：{db_stats.line()}。",
            fontsize=9.0, color=MUTED, ha="left", va="center")
    save(fig, "01_系统功能结构图")


# ----------------------------------------------------------------------------- diagram 2
def diagram_overall_flow():
    W, H = 16, 10
    fig, ax = canvas(W, H)
    title(ax, "图 2  整体业务流程图（八条业务线闭环）",
          "设备可用 → 用户充电 → 费用结算 → 故障处置 → 运营对账；跨业务共享设备状态、订单、支付、工单、库存与通知", W)

    phases = [
        (0.40, "① 设备可用", "场站—车位—桩—枪档案\n投运验收 · 投运/启停\n变更双人审批 · 状态历史", "① 场站与充电设施（B）"),
        (3.55, "② 用户充电", "选枪 → 预约 / 排队\n到站核验 → 开单 → 读数\n结束计费（峰平谷+服务费）", "⑥ 预约排队与到站（A）+ ② 订单与计费（B）"),
        (6.70, "③ 费用结算", "优惠核销 → 账单确认\n支付 / 退款凭证\n结算差异 → 双方确认 → 调整 → 开票/红冲", "② 交易（B）+ ④ 会员（D）+ ⑤ 结算（D）"),
        (9.85, "④ 故障处置", "遥测 → 告警 → 派单 → 维修\n备件领用 / 安装 / 退回 → 复核\n连续健康窗口 ≥3条、≥10分钟 → 恢复", "③ 设备监控与工单（C）+ ⑦ 备件库存（C）"),
        (13.00, "⑤ 运营对账", "账期结算单 / 明细\n对账差异逐单核查\n平台—运营商双方确认 · 发票与红冲", "⑤ 结算与对账（D）"),
    ]
    bw, bh, by = 2.70, 2.35, 5.95
    for x, name, body, owner in phases:
        ax.add_patch(FancyBboxPatch((x, by), bw, bh, boxstyle="round,pad=0,rounding_size=0.08",
                                    fc=PANEL, ec=BORDER, lw=1.2, zorder=2))
        box(ax, x, by + bh - 0.48, bw, 0.48, name, fs=12.5, fc=PALE, ec=LIGHT, tc=DARK, bold=True)
        ax.text(x + bw / 2, by + bh - 0.72, body, ha="center", va="top", fontsize=8.8, color=TEXT, linespacing=1.32)
        ax.text(x + bw / 2, by + 0.18, owner, ha="center", va="center", fontsize=8.1, color=MID, fontweight="bold")
        if x < 13.0:
            arrow(ax, (x + bw, by + bh / 2 + 0.2), (x + 3.55 - 0.02, by + bh / 2 + 0.2), color=MID, lw=1.8)

    # 恢复开单回环
    arrow(ax, (9.85 + bw / 2, by), (6.70 + bw / 2, by), text="健康恢复后允许开单（跨模块闭环）", color=WARN, lw=1.6,
          rad=0.16, tpos=0.5, tdy=-0.42, tc=WARN)

    # supporting rows
    box(ax, 0.40, 3.35, 7.70, 1.15,
        "④ 用户与会员运营（D）：用户 / 车辆 / 会员等级与历史 / 优惠券（核销与订单一对一）/ 企业车队与额度 / 月结\n"
        "→ 为 ② 交易提供用户—车辆—优惠券，为 ⑧ 通知提供接收人，为 ⑤ 结算提供车队与会员口径",
        fs=8.8, fc=BLUE_BG, ec=BLUE_EDGE, tc=DARK)
    box(ax, 8.30, 3.35, 7.40, 1.15,
        "⑧ 场站服务公告与通知（A）：公告版本 / 发布·修改·撤回 / 定向停运 / 恢复通知 / 接收人快照 / 通知状态\n"
        "→ 停运期间拦截预约与开单，恢复需与设备健康（③）和维修计划（B）对齐；外部短信/邮件未接入，只入队",
        fs=8.8, fc=WARN_BG, ec=WARN, tc=DARK)

    # legend / notes
    ax.text(0.42, 2.45,
            "跨模块共享对象：设备状态（B）与告警/工单（C）联动；订单/支付/退款（B）与结算/差异/发票（D）联动；预约与资格（A）→ 开单（B）；"
            "停运计划（B）→ 公告与通知（A）→ 预约/开单拦截（A/B）。",
            fontsize=9.1, color=TEXT, ha="left", va="center")
    ax.text(0.42, 1.85,
            "八条业务线：① 场站与充电设施（B）、② 充电订单与计费（B）、③ 设备监控与故障工单（C）、④ 用户与会员运营（D）、"
            "⑤ 结算与对账（D）、⑥ 预约排队与到站（A）、⑦ 备件库存与领用（C）、⑧ 场站服务公告与通知（A）。",
            fontsize=9.1, color=MUTED, ha="left", va="center")
    ax.text(0.42, 1.25,
            "说明：①–⑤ 为任务书原有业务线，⑥⑦⑧ 为小组新增业务线；图中数据对象与约束均与 sql/ 与 docs/materials/01_数据字典 一致。",
            fontsize=8.8, color=MUTED, ha="left", va="center")
    save(fig, "02_整体业务流程图_八条业务线闭环")


# ----------------------------------------------------------------------------- diagram 3
def diagram_charging_flow():
    W, H = 16, 10
    fig, ax = canvas(W, H)
    title(ax, "图 3  充电交易主流程（预约 → 交易 → 结算）",
          "参与：A 预约排队与到站 / B 订单与计费 / D 会员与结算；主要数据对象按流程标注", W)

    top = [
        ("1. 预约 / 排队", "charging_reservation\nqueue_record", "A ⑥"),
        ("2. 到站核验", "arrival_checkin\nparking_occupancy", "A ⑥"),
        ("3. 开单", "charging_order\nadmission_id 资格消费", "B ②"),
        ("4. 追加读数", "meter_reading\n(order_id, read_at)", "B ②"),
        ("5. 结束计费", "order_fee_detail\n峰平谷 + 服务费分段", "B ②"),
    ]
    bot = [
        ("9. 开票 / 红冲", "invoice_record\n净开票 ≤ 应结；红冲留原票", "D ⑤"),
        ("8. 差异与确认", "reconciliation_difference\nreconciliation_confirmation / evidence", "D ⑤"),
        ("7. 结算单生成", "settlement_statement\nsettlement_detail", "D ⑤"),
        ("6. 账单确认 → 支付 / 退款", "payment_record / refund_record\n优惠 coupon_redemption（一对一）", "B ② + D ④"),
    ]
    bw, bh = 2.72, 1.62
    y1 = 6.85
    xs = [0.40 + i * 3.12 for i in range(5)]
    for i, (n, d, who) in enumerate(top):
        x = xs[i]
        box(ax, x, y1, bw, bh, "", fc=PANEL, ec=BORDER)
        ax.text(x + bw / 2, y1 + bh - 0.28, n, ha="center", va="center", fontsize=10.6, color=DARK, fontweight="bold")
        ax.text(x + bw / 2, y1 + 0.60, d, ha="center", va="center", fontsize=8.2, color=TEXT, linespacing=1.25)
        ax.text(x + bw / 2, y1 + 0.14, who, ha="center", va="center", fontsize=8.2, color=MID, fontweight="bold")
        if i < 4:
            arrow(ax, (x + bw, y1 + bh / 2), (x + 3.12 - 0.02, y1 + bh / 2))
    # 下折到第二行（自右向左）
    y2 = 3.95
    arrow(ax, (xs[4] + bw / 2, y1), (xs[4] + bw / 2, y2 + bh + 0.02), color=MID)
    for i, (n, d, who) in enumerate(bot):
        x = xs[4 - i]
        box(ax, x, y2, bw, bh, "", fc=PANEL, ec=BORDER)
        ax.text(x + bw / 2, y2 + bh - 0.28, n, ha="center", va="center", fontsize=10.2, color=DARK, fontweight="bold")
        ax.text(x + bw / 2, y2 + 0.60, d, ha="center", va="center", fontsize=7.8, color=TEXT, linespacing=1.25)
        ax.text(x + bw / 2, y2 + 0.14, who, ha="center", va="center", fontsize=8.2, color=MID, fontweight="bold")
        if i < 3:
            arrow(ax, (x, y2 + bh / 2), (xs[4 - i - 1] + bw + 0.02, y2 + bh / 2))

    # 异常与复核分支
    box(ax, 0.40, 2.10, 5.05, 1.45,
        "异常 / 复核分支：\n"
        "· 结束计费缺边界读数 → charging_order.state = REVIEW，补读数复核后再确认；\n"
        "· 超付、超退、重复核销、同枪重复进行中订单 → 约束/存储过程拒绝并回滚。",
        fs=8.3, fc=WARN_BG, ec=WARN, tc=DARK)
    box(ax, 5.65, 2.10, 5.05, 1.45,
        "跨期退款：按原支付登记 refund_record；源结算单保留原额，次期结算单冲减；\n"
        "差异自动登记（外部凭证 9.50 与系统 10.00 → 差异），双方确认后调整同一事务提交。",
        fs=8.3, fc=WARN_BG, ec=WARN, tc=DARK)
    box(ax, 10.90, 2.10, 4.70, 1.45,
        "实测样例（08 记录，隔离还原库）：\n"
        "订单 8980 应付 10.00（电费 10 + 服务费 2 − 优惠 2）；退款 3.00；\n"
        "首期应结 7.84；次期调整后 −2.85；净开票 1.50（普通票 2.00、红字票 0.50）。",
        fs=8.3, fc=BLUE_BG, ec=BLUE_EDGE, tc=DARK)

    ax.text(0.42, 1.25,
            "状态机与约束依据：sql/B（订单、费率、交易保护）、sql/A（预约/排队/核验）、sql/D（券、结算、确认、发票）；数据库对象见 docs/materials/01_数据字典。",
            fontsize=8.9, color=MUTED, ha="left", va="center")
    save(fig, "03_业务流程图_充电交易主流程")


# ----------------------------------------------------------------------------- diagram 4
def diagram_maintenance_flow():
    W, H = 16, 10
    fig, ax = canvas(W, H)
    title(ax, "图 4  设备故障告警 → 维修工单 → 备件领用 → 健康恢复闭环",
          "参与：C ③设备监控与工单 / ⑦备件库存与领用 + B ②设备状态与开单；核心规则：复核 ≠ 恢复，需连续健康窗口", W)

    row1 = [
        ("遥测采集", "device_telemetry\nsp_c_ingest_telemetry"),
        ("告警生成 / 合并", "alarm\n（来源采样、等级）"),
        ("派单", "maintenance_work_order\nsp_c_dispatch_work_order"),
        ("接单 / 到场 / 维修", "ACCEPTED → ARRIVED\nsp_c_advance_work_order"),
        ("备件计划 / 领用 / 安装 / 退回", "work_order_part\ninventory_transaction"),
    ]
    row2 = [
        ("维修完成", "REPAIRED\nrepair_finish_time"),
        ("维修复核", "sp_c_verify_work_order\n通过/退回返修"),
        ("工单关闭", "work_order_status=CLOSED\n（告警仍 ACKNOWLEDGED、设备仍 FAULT）"),
        ("连续健康窗口", "≥3 条 NORMAL、首尾跨度 ≥10 分钟\n无故障码、离线时长为 0"),
        ("告警恢复 / 设备 READY", "sp_c_evaluate_alarm_recovery\nsp_c_evaluate_device_recovery"),
    ]
    bw, bh = 2.72, 1.56
    xs = [0.40 + i * 3.12 for i in range(5)]
    y1 = 6.95
    for i, (n, d) in enumerate(row1):
        x = xs[i]
        box(ax, x, y1, bw, bh, "", fc=PANEL, ec=BORDER)
        ax.text(x + bw / 2, y1 + bh - 0.27, n, ha="center", va="center", fontsize=9.8, color=DARK, fontweight="bold")
        ax.text(x + bw / 2, y1 + 0.52, d, ha="center", va="center", fontsize=7.7, color=TEXT, linespacing=1.25)
        if i < 4:
            arrow(ax, (x + bw, y1 + bh / 2), (x + 3.12 - 0.02, y1 + bh / 2))
    # 下折
    arrow(ax, (xs[4] + bw / 2, y1), (xs[4] + bw / 2, 5.55), color=MID)
    y2 = 3.80
    for i, (n, d) in enumerate(row2):
        x = xs[4 - i]
        fcc = WARN_BG if "健康" in n or "恢复" in n else PANEL
        ecc = WARN if "健康" in n or "恢复" in n else BORDER
        box(ax, x, y2, bw, bh, "", fc=fcc, ec=ecc)
        ax.text(x + bw / 2, y2 + bh - 0.27, n, ha="center", va="center", fontsize=9.8, color=DARK, fontweight="bold")
        ax.text(x + bw / 2, y2 + 0.50, d, ha="center", va="center", fontsize=7.7, color=TEXT, linespacing=1.25)
        if i < 4:
            arrow(ax, (x, y2 + bh / 2), (xs[4 - i - 1] + bw + 0.02, y2 + bh / 2))
    arrow(ax, (xs[4] + bw / 2, 5.53), (xs[4] + bw / 2, y2 + bh + 0.02), color=MID)
    # 恢复 → 允许开单
    arrow(ax, (xs[0] + bw / 2, y2), (xs[0] + bw / 2, 2.72), color=GREEN, lw=1.8)
    box(ax, 0.40, 2.02, 3.15, 0.66, "设备 READY → 允许重新开单（B）", fs=9.0, fc=PALE, ec=LIGHT, tc=DARK, bold=True)

    # side branches
    box(ax, 3.75, 2.02, 6.05, 1.32,
        "分支：\n"
        "· 复核不通过 → REPAIR_REQUIRED 返修后再到场复核；\n"
        "· 健康窗口中出现异常样本 → 从最近异常之后重新计时；\n"
        "· 告警超时：sp_c_scan_alarm_escalations 按分钟逐级升级，\n"
        "  写入 c_alarm_escalation_notification（仅入队，不代表送达）",
        fs=8.3, fc=WARN_BG, ec=WARN, tc=DARK)
    box(ax, 9.98, 2.02, 5.60, 1.32,
        "独立任务：sp_c_scan_heartbeat_offline 按最近心跳判定超时，\n"
        "阈值由调用参数传入；超时桩置 OFFLINE 并幂等创建 equipment_offline_task。\n"
        "实测（09）：第 7、12 分钟仅 2 条样本仍不可用；第 17 分钟满足 3 条/10 分钟恢复。",
        fs=8.3, fc=BLUE_BG, ec=BLUE_EDGE, tc=DARK)

    ax.text(0.42, 1.36,
            "关键约束：work_order_part 满足 installed_qty + returned_qty ≤ issued_qty，关单要求 issued_qty = installed_qty + returned_qty；"
            "库存流水只追加/冲正，不可改删。",
            fontsize=8.7, color=TEXT, ha="left", va="center")
    save(fig, "04_业务流程图_设备故障维修与健康恢复")


# ----------------------------------------------------------------------------- diagram 5
def diagram_outage_flow():
    W, H = 16, 10
    fig, ax = canvas(W, H)
    title(ax, "图 5  停运公告与恢复通知流程",
          "参与：B 设备停运计划 / A 公告与通知 / C 健康恢复 / B 预约与开单拦截；外部短信与邮件未接入，通知只入队", W)

    row1 = [
        ("设备停运计划", "equipment_outage_plan\n(站点/枪 + 起止时间 + 状态)"),
        ("发布停运公告", "station_notice +\nnotice_revision（版本）"),
        ("生成接收人快照", "notice_recipient\n（预约 / 排队 / 影响用户）"),
        ("通知记录入队", "notification_record\nQUEUED → SENT / FAILED / READ"),
        ("影响预约 / 排队 / 开单", "A/B 按停运计划拦截\n预约核验与开单校验"),
    ]
    row2 = [
        ("恢复条件", "C 健康恢复 + 维修结束 /\n计划到期（恢复时机对齐）"),
        ("恢复通知", "sp_publish_recovery_notice\n接收人按停运快照"),
        ("公告版本归档", "notice_revision 保留历次\n修改/撤回"),
        ("投递统计与回执", "v_a_notice_delivery_stats\n已读/失败/重试"),
        ("结束 / 追溯", "事件与回执留痕\n失败不丢失"),
    ]
    bw, bh = 2.72, 1.56
    xs = [0.40 + i * 3.12 for i in range(5)]
    y1 = 6.95
    for i, (n, d) in enumerate(row1):
        x = xs[i]
        box(ax, x, y1, bw, bh, "", fc=PANEL, ec=BORDER)
        ax.text(x + bw / 2, y1 + bh - 0.27, n, ha="center", va="center", fontsize=9.8, color=DARK, fontweight="bold")
        ax.text(x + bw / 2, y1 + 0.50, d, ha="center", va="center", fontsize=7.7, color=TEXT, linespacing=1.25)
        if i < 4:
            arrow(ax, (x + bw, y1 + bh / 2), (x + 3.12 - 0.02, y1 + bh / 2))
    arrow(ax, (xs[4] + bw / 2, y1), (xs[4] + bw / 2, 5.55), color=MID)
    y2 = 3.80
    for i, (n, d) in enumerate(row2):
        x = xs[4 - i]
        fcc = WARN_BG if "恢复" in n or "恢复条件" in n else PANEL
        ecc = WARN if "恢复" in n or "恢复条件" in n else BORDER
        box(ax, x, y2, bw, bh, "", fc=fcc, ec=ecc)
        ax.text(x + bw / 2, y2 + bh - 0.27, n, ha="center", va="center", fontsize=9.8, color=DARK, fontweight="bold")
        ax.text(x + bw / 2, y2 + 0.50, d, ha="center", va="center", fontsize=7.7, color=TEXT, linespacing=1.25)
        if i < 4:
            arrow(ax, (x, y2 + bh / 2), (xs[4 - i - 1] + bw + 0.02, y2 + bh / 2))
    arrow(ax, (xs[4] + bw / 2, 5.53), (xs[4] + bw / 2, y2 + bh + 0.02), color=MID)

    box(ax, 0.40, 2.02, 7.40, 1.32,
        "角色与状态说明（A ⑧）：\n"
        "· 公告状态：草稿 → 已发布 → 已撤回 / 已过期；每次修改留存 notice_revision 版本；\n"
        "· 通知状态机：QUEUED（入队）→ SENT / FAILED → READ；失败可重试，已撤回/已过期通知禁止重发；\n"
        "· 接收人快照按停运计划与场站/枪关联的预约、排队和影响用户生成，不事后改写。",
        fs=8.3, fc=PANEL, ec=BORDER, tc=DARK)
    box(ax, 8.00, 2.02, 7.58, 1.32,
        "边界与联验：\n"
        "· 外部短信/邮件发送器未实现：通知只写入队列并维护状态，不宣称送达；\n"
        "· 停运计划登记由 C 负责、A 通知、B/a 读取拦截（equipment_outage_plan 为共享表）；\n"
        "· 与 C 健康恢复、B 维修计划对齐恢复时机，避免“设备未恢复但恢复通知”“通知未发但已放行”等不一致。",
        fs=8.3, fc=WARN_BG, ec=WARN, tc=DARK)

    ax.text(0.42, 1.36,
            "数据库对象：station_notice、notice_revision、notice_recipient、notification_record、equipment_outage_plan；"
            "过程：sp_publish_notice、sp_update_notice、sp_withdraw_notice、sp_publish_recovery_notice、sp_update_notification_status。",
            fontsize=8.7, color=MUTED, ha="left", va="center")
    save(fig, "05_业务流程图_停运公告与恢复通知")


def main():
    diagram_function_structure()
    diagram_overall_flow()
    diagram_charging_flow()
    diagram_maintenance_flow()
    diagram_outage_flow()


if __name__ == "__main__":
    main()

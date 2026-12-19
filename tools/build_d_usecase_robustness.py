# -*- coding: utf-8 -*-
"""补充 ④⑤（D 线）的用例图与鲁棒图（matplotlib，输出 PNG + SVG）。

A/B/C 线的用例图、鲁棒图由各线用 Graphviz 生成；D 线此前只有 Mermaid 局部 ER 源，
本脚本按同一「边界—控制—实体」约定补齐 ④⑤ 的需求分析图，供小组报告第二章引用。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/materials/03_功能结构图与业务流程图"

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DengXian", "sans-serif"]
plt.rcParams["axes.unicode_minus"] = False

INK = "#1F2A24"
MUTED = "#5E7168"
BOUNDARY_FILL = "#FCE4D6"
BOUNDARY_EDGE = "#C55A11"
CONTROL_FILL = "#DDEBF7"
CONTROL_EDGE = "#1F4E79"
ENTITY_FILL = "#E2F0D9"
ENTITY_EDGE = "#548235"
SYS_FILL = "#F7FBFF"
SYS_EDGE = "#2F5597"
UC_FILL = "#DDEBF7"
WHITE = "#FFFFFF"


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h), dpi=170)
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    return fig, ax


def actor(ax, x, y, name, role=""):
    """画 UML 参与者小人；y 为小人中心，标签写在小人下方。"""
    ax.add_patch(plt.Circle((x, y + 0.34), 0.13, fc="white", ec=INK, lw=1.3, zorder=3))
    ax.plot([x, x], [y + 0.21, y - 0.08], color=INK, lw=1.3, zorder=3)
    ax.plot([x - 0.20, x + 0.20], [y + 0.12, y + 0.12], color=INK, lw=1.3, zorder=3)
    ax.plot([x, x - 0.17], [y - 0.08, y - 0.30], color=INK, lw=1.3, zorder=3)
    ax.plot([x, x + 0.17], [y - 0.08, y - 0.30], color=INK, lw=1.3, zorder=3)
    label = name if not role else f"{name}\n{role}"
    ax.text(x, y - 0.38, label, ha="center", va="top", fontsize=8.4, color=INK, linespacing=1.22)


def use_case(ax, cx, cy, w, h, text, fs=8.6):
    ax.add_patch(Ellipse((cx, cy), w, h, fc=UC_FILL, ec=SYS_EDGE, lw=1.1, zorder=2))
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fs, color=INK, zorder=3)


def caption(ax, main, sub, y=8.18):
    ax.text(0.36, y, main, ha="left", va="center", fontsize=15, fontweight="bold", color="#10321F")
    ax.text(0.36, y - 0.33, sub, ha="left", va="center", fontsize=9.0, color=MUTED)


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=170, facecolor=WHITE)
    fig.savefig(OUT / f"{name}.svg", facecolor=WHITE)
    plt.close(fig)
    print("saved", name)


def use_case_diagram(name, title_text, subtitle, boundary_title, left_cases, right_cases,
                     left_actors, right_actors):
    """left_cases/right_cases: [(row_y, 文本, [关联参与者下标...])]；actors: [(y, 姓名, 说明)]。"""
    fig, ax = canvas(16, 6.3)
    ax.set_ylim(2.45, 8.75)
    caption(ax, title_text, subtitle, y=8.42)
    ax.add_patch(FancyBboxPatch((3.95, 2.62), 8.15, 4.86, boxstyle="round,pad=0,rounding_size=0.16",
                                fc=SYS_FILL, ec=SYS_EDGE, lw=1.4, linestyle="--", zorder=0))
    ax.text(8.02, 7.66, boundary_title, ha="center", fontsize=11.5, color=SYS_EDGE, fontweight="bold")

    left_x, right_x = 5.75, 10.30
    for row_y, text, owners in left_cases:
        use_case(ax, left_x, row_y, 3.35, 0.60, text)
        for owner in owners:
            ax_y = left_actors[owner][0]
            ax.plot([1.38, 3.95], [ax_y, row_y], color="#6E6E6E", lw=0.9, zorder=1)
    for row_y, text, owners in right_cases:
        use_case(ax, right_x, row_y, 3.55, 0.60, text)
        for owner in owners:
            ax_y = right_actors[owner][0]
            ax.plot([12.20, 14.30], [ax_y, row_y], color="#6E6E6E", lw=0.9, zorder=1)

    for y, name_, role in left_actors:
        actor(ax, 1.05, y, name_, role)
    for y, name_, role in right_actors:
        actor(ax, 14.70, y, name_, role)
    save(fig, name)


def robustness_diagram(name, title_text, subtitle, boundary_nodes, control_nodes, entity_nodes,
                       actor_nodes, control_edges, entity_edges):
    fig, ax = canvas(16, 6.47)
    caption(ax, title_text, subtitle, y=8.14)
    ax.set_ylim(1.95, 8.42)
    for cx, label, edge in ((2.95, "边界对象（Boundary）", BOUNDARY_EDGE),
                            (7.70, "控制对象（Control）", CONTROL_EDGE),
                            (12.75, "实体对象（Entity）", ENTITY_EDGE)):
        ax.text(cx, 7.62, label, ha="center", fontsize=10.5, color=edge, fontweight="bold")

    def node(x, y, text, fill, edge, w, h, fs=8.2):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                    fc=fill, ec=edge, lw=1.1, zorder=2))
        ax.text(x, y, text, ha="center", va="center", fontsize=fs, color=INK, linespacing=1.22, zorder=3)

    for y, text in boundary_nodes:
        node(2.95, y, text, BOUNDARY_FILL, BOUNDARY_EDGE, 3.30, 0.82)
    for y, text in control_nodes:
        node(7.70, y, text, CONTROL_FILL, CONTROL_EDGE, 3.70, 0.82)
    for y, text in entity_nodes:
        node(12.75, y, text, ENTITY_FILL, ENTITY_EDGE, 4.70, 0.58, fs=7.9)

    for y, name_, role in actor_nodes:
        actor(ax, 0.55, y - 0.05, name_, role)
    for i, (y0, y1) in zip(range(len(boundary_nodes)), control_edges, strict=False):
        ax.add_patch(FancyArrowPatch((4.62, y0), (5.83, y1), arrowstyle="-|>", mutation_scale=11,
                                     color="#555555", lw=0.9, shrinkA=1, shrinkB=1, zorder=1,
                                     connectionstyle="arc3,rad=0.0"))
    for (y0, y1) in entity_edges:
        ax.add_patch(FancyArrowPatch((9.57, y0), (10.38, y1), arrowstyle="-|>", mutation_scale=10,
                                     color="#7A7A7A", lw=0.8, shrinkA=1, shrinkB=1, zorder=1,
                                     connectionstyle="arc3,rad=0.03"))
    save(fig, name)


def main():
    rows = [6.95, 6.20, 5.45, 4.70, 3.95, 3.20]

    # ------------------------------------------------------------- ④ 用例图
    use_case_diagram(
        "06_④用户会员与优惠_用例图",
        "图 6  ④ 用户与会员运营 用例图",
        "参与者：车主、会员运营、企业车队管理员、只读岗位 ｜ 覆盖注册实名、会员等级、优惠券、车队额度与月结",
        "④ 用户与会员运营 系统边界",
        [(rows[0], "注册、实名认证与绑定车辆", [0]),
         (rows[1], "领取活动优惠券", [0]),
         (rows[2], "查看本人订单与优惠核销", [0]),
         (rows[3], "订单 / 开票申诉与评价", [0]),
         (rows[4], "查看会员档案与等级历史", [1]),
         (rows[5], "会员与优惠核销率统计查询", [1])],
        [(rows[0], "调整会员等级并留痕", [0]),
         (rows[1], "批量 / 定向发券与限领控制", [0]),
         (rows[2], "维护优惠活动与适用场站", [0]),
         (rows[3], "维护企业车队与用车人", [1]),
         (rows[4], "设置企业 / 车队 / 车辆额度", [1]),
         (rows[5], "查询车队月度充电明细与月结", [1])],
        [(5.50, "车主用户", "（实名 / 领券 / 核销）"), (3.25, "只读岗位", "（跨模块查询）")],
        [(6.35, "会员运营", "（定级 / 发券 / 活动）"), (3.90, "企业车队管理员", "（车辆 / 额度 / 月结）")],
    )

    # ------------------------------------------------------------- ④ 鲁棒图
    robustness_diagram(
        "07_④用户会员与优惠_鲁棒图",
        "图 7  ④ 用户与会员运营 鲁棒图",
        "参与者 → 边界对象 → 控制对象 → 实体对象；«boundary» 界面、«control» 业务控制、«entity» 数据实体",
        [(6.80, "«boundary»\n会员运营工作台（会员详情 / 发券表单）"),
         (5.50, "«boundary»\n车主工作台（注册实名 / 领券 / 车辆）"),
         (4.20, "«boundary»\n企业车队工作台（车辆 / 额度 / 月结）"),
         (2.90, "«boundary»\n只读查询界面（会员与核销统计）")],
        [(6.80, "«control»\n会员控制器\n等级变更 / 历史留痕"),
         (5.50, "«control»\n车辆与车队控制器\n绑定 / 进退队 / 归属唯一"),
         (4.20, "«control»\n优惠活动控制器\n活动 / 发券 / 限领 / 定向人群"),
         (2.90, "«control»\n优惠试算与核销控制器\nsp_calculate_promotion_quote")],
        [(7.32, "«entity» membership_level / membership_record（等级与历史）"),
         (6.66, "«entity» user / vehicle（用户与车辆）"),
         (6.00, "«entity» enterprise_customer / fleet（企业与车队）"),
         (5.34, "«entity» fleet_vehicle（入退队时段与有效归属）"),
         (4.68, "«entity» promotion / promotion_station（活动与适用场站）"),
         (4.02, "«entity» coupon / coupon_redemption（券与核销）"),
         (3.36, "«entity» fleet_quota_record（额度与周期）")],
        [(6.80, "会员运营", "（定级/发券）"), (5.50, "车主", "（实名/领券）"),
         (4.20, "企业车队", "（车辆/额度）"), (2.90, "只读岗位", "（统计查询）")],
        [(6.80, 6.80), (5.50, 5.50), (4.20, 4.20), (2.90, 2.90)],
        [(6.80, 7.32), (6.80, 6.66), (6.80, 5.34), (5.50, 6.66), (5.50, 5.34), (4.20, 6.00),
         (4.20, 5.34), (4.20, 3.36), (4.20, 4.68), (2.90, 6.66), (2.90, 4.68), (2.90, 4.02)],
    )

    # ------------------------------------------------------------- ⑤ 用例图
    use_case_diagram(
        "08_⑤结算对账与开票_用例图",
        "图 8  ⑤ 结算对账与开票 用例图",
        "参与者：平台财务、平台管理员、开票经办人、只读岗位 ｜ 覆盖结算生成、差异确认、调整审批、开票与红冲",
        "⑤ 结算与对账 系统边界",
        [(rows[0], "生成运营商—场站—账期结算单", [0]),
         (rows[1], "查询结算单、明细与汇总", [0]),
         (rows[2], "登记外部对账差异", [0]),
         (rows[3], "双方确认对账差异（各取最新一次）", [0]),
         (rows[4], "核对订单资金与结算金额", [0]),
         (rows[5], "提交结算调整申请", [0])],
        [(rows[0], "审批结算调整（不可自审）", [0]),
         (rows[1], "登记普通发票并校验可开票额", [1]),
         (rows[2], "开具红字发票（红冲原票）", [1]),
         (rows[3], "核对净开票额与剩余可开票", [1]),
         (rows[4], "查询待处理差异与对账结果", [2])],
        [(5.08, "平台财务", "（结算 / 差异 / 开票）")],
        [(6.67, "平台管理员", "（调整审批）"), (5.20, "开票经办人", "（普通票 / 红字票）"),
         (3.67, "只读岗位", "（对账结果查询）")],
    )

    # ------------------------------------------------------------- ⑤ 鲁棒图
    robustness_diagram(
        "09_⑤结算对账与开票_鲁棒图",
        "图 9  ⑤ 结算对账与开票 鲁棒图",
        "参与者 → 边界对象 → 控制对象 → 实体对象；结算单只增不改、跨期退款生成负向调整、双方确认各取最新一次",
        [(6.80, "«boundary»\n结算对账工作台（结算单 / 明细 / 差异）"),
         (5.50, "«boundary»\n外部凭证界面（运营商签署 / 凭证登记）"),
         (4.20, "«boundary»\n财务开票界面（普通票 / 红字票）"),
         (2.90, "«boundary»\n只读查询界面（待处理差异 / 对账结果）")],
        [(6.80, "«control»\n结算单生成控制器\nsp_generate_settlement_statement"),
         (5.50, "«control»\n差异登记与确认控制器\n双方各自最新确认"),
         (4.20, "«control»\n调整申请与审批控制器\n同差异仅一笔待审"),
         (2.90, "«control»\n开票与红冲控制器\n可开票额校验 / 原票回指")],
        [(7.32, "«entity» settlement_statement / settlement_detail（结算单与明细）"),
         (6.66, "«entity» reconciliation_difference（对账差异）"),
         (6.00, "«entity» reconciliation_confirmation（双方确认）"),
         (5.34, "«entity» settlement_evidence / settlement_comparison（凭证与比对）"),
         (4.68, "«entity» settlement_adjustment_request（调整申请与审批）"),
         (4.02, "«entity» invoice_record（普通票 / 红字票 / 原票回指）"),
         (3.36, "«entity» charging_order / payment_record / refund_record（资金事实）")],
        [(6.80, "平台财务", "（结算/差异）"), (5.50, "运营商对账", "（外部凭证）"),
         (4.20, "开票经办", "（开票/红冲）"), (2.90, "只读岗位", "（结果查询）")],
        [(6.80, 6.80), (5.50, 5.50), (4.20, 4.20), (2.90, 2.90)],
        [(6.80, 7.32), (6.80, 6.66), (6.80, 3.36), (5.50, 6.66), (5.50, 6.00), (5.50, 5.34),
         (4.20, 5.34), (4.20, 4.68), (4.20, 7.32), (2.90, 4.02), (2.90, 6.66), (2.90, 6.00)],
    )


if __name__ == "__main__":
    main()

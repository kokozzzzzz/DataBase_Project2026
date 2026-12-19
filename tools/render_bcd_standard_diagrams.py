"""生成 B、C、D 模块黑白规范业务图（用例图、鲁棒图、局部 E-R 图）。

运行（仓库根目录）：
    python tools/render_bcd_standard_diagrams.py
    python tools/render_bcd_standard_diagrams.py --module b c d
依赖：Pillow（生成标准图标）、Graphviz（neato）。默认 Graphviz 路径可用 --graphviz-dir 指定。
输出：modules/{b,c,d}/业务图/*.dot 与同名 *.png。
"""
from __future__ import annotations

import argparse
import html
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BASE = {
    "b": ROOT / "modules" / "b" / "业务图",
    "c": ROOT / "modules" / "c" / "业务图",
    "d": ROOT / "modules" / "d" / "业务图",
}
ICONS = {key: base / "icons" for key, base in BASE.items()}

GRAPH_ATTR = 'graph [splines=line, outputorder=edgesfirst, bgcolor=white, pad=0.32, fontname="Microsoft YaHei", fontsize=12];'
NODE_ATTR = 'node [fontname="Microsoft YaHei", fontsize=10, color=black, fontcolor=black];'
EDGE_ATTR = 'edge [fontname="Microsoft YaHei", fontsize=13, color=black, fontcolor=black];'


def make_icons(module: str) -> None:
    icons = ICONS[module]
    icons.mkdir(parents=True, exist_ok=True)
    S = 4

    def save(img, w, h, name):
        img.resize((w, h), Image.LANCZOS).save(icons / name)

    def line(d, pts, width=3):
        d.line([(x * S, y * S) for x, y in pts], fill=(0, 0, 0, 255), width=width * S, joint="curve")

    W, H = 120, 220
    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    d.ellipse((42 * S, 8 * S, 78 * S, 44 * S), outline=(0, 0, 0, 255), width=3 * S)
    line(d, [(60, 44), (60, 100)]); line(d, [(25, 65), (95, 65)])
    line(d, [(60, 100), (30, 145)]); line(d, [(60, 100), (90, 145)])
    save(img, W, H, "actor.png")

    W, H = 160, 240
    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    d.ellipse((42 * S, 8 * S, 122 * S, 88 * S), outline=(0, 0, 0, 255), width=3 * S)
    line(d, [(38, 2), (38, 98)])
    save(img, W, H, "boundary.png")

    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    d.ellipse((36 * S, 38 * S, 116 * S, 118 * S), outline=(0, 0, 0, 255), width=3 * S)
    line(d, [(76, 38), (76, 14), (112, 14), (98, 4)])
    line(d, [(112, 14), (98, 24)])
    save(img, W, H, "control.png")

    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    d.ellipse((36 * S, 18 * S, 116 * S, 98 * S), outline=(0, 0, 0, 255), width=3 * S)
    line(d, [(26, 112), (126, 112)])
    save(img, W, H, "entity.png")


def render(dot_path: Path, neato: str, dpi: int = 160) -> None:
    png = dot_path.with_suffix(".png")
    result = subprocess.run([neato, "-n2", f"-Gdpi={dpi}", "-Tpng", dot_path.name, "-o", png.name],
                            cwd=dot_path.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"render failed {dot_path.name}: {result.stdout}")
    print("rendered", dot_path.parent.name, png.name, png.stat().st_size)


def write_dot(module: str, filename: str, graph_name: str, body: str, kind: str = "digraph") -> Path:
    base = BASE[module]
    base.mkdir(parents=True, exist_ok=True)
    path = base / filename
    content = f"""{kind} {graph_name} {{
  {GRAPH_ATTR}
  {NODE_ATTR}
  {EDGE_ATTR}
{body}
}}
"""
    path.write_text(content, encoding="utf-8")
    return path


def n(name, shape, x, y, label, **attrs):
    extra = "".join(f", {k}={json.dumps(v, ensure_ascii=False)}" for k, v in attrs.items())
    return f'  {name} [shape={shape}, pos="{x},{y}!", label={json.dumps(label, ensure_ascii=False)}{extra}];'


def html_n(name, shape, x, y, label_html, **attrs):
    extra = "".join(f", {k}={json.dumps(v, ensure_ascii=False)}" for k, v in attrs.items())
    return f'  {name} [shape={shape}, pos="{x},{y}!", label=<{label_html}>{extra}];'


def icon_n(name, icon, x, y, label, width=1.0, height=1.35, fontsize=10.5):
    text = html.escape(label).replace("\n", "<BR/>")
    label_html = (f'<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0" BGCOLOR="white">'
                  f'<TR><TD><FONT POINT-SIZE="{fontsize}">{text}</FONT></TD></TR></TABLE>>')
    return (f'  {name} [shape=none, image="icons/{icon}.png", label={label_html}, labelloc=b, imagepos=tc, '
            f'width={width}, height={height}, fixedsize=true, pos="{x},{y}!"];')


def e_dir(a, b, label=None, dashed=False, arrowhead="open", dir="forward", extra=""):
    opts = []
    if label:
        opts.append(f"label={json.dumps(label, ensure_ascii=False)}")
    if dashed:
        opts.append("style=dashed")
    if arrowhead:
        opts.append(f"arrowhead={arrowhead}")
    if dir:
        opts.append(f"dir={dir}")
    if extra:
        opts.append(extra)
    return f"  {a} -> {b} [{', '.join(opts)}];"


def e_line(a, b, extra=""):
    opts = ["dir=none"]
    if extra:
        opts.append(extra)
    return f"  {a} -- {b} [{', '.join(opts)}];"


# ---------------------------------------------------------------------------
# 标准用例图模板：单列用例、左右参与者、系统边界、直线关联与虚线 include/extend
# ---------------------------------------------------------------------------
def build_usecase(module: str, filename: str, graph_name: str, title: str, boundary_text: str,
                  rows, actors, actor_edges, rel_edges=(), note=None, boundary_width=5.2, spacing=52):
    nrows = len(rows)
    cx = 400
    y_top = 360 + (nrows - 1) * spacing / 2.0
    row_y = {rid: y_top - i * spacing for i, (rid, _) in enumerate(rows)}
    y_bot = y_top - (nrows - 1) * spacing
    bh_points = (nrows - 1) * spacing + 96
    boundary_cy = (y_top + y_bot) / 2.0
    title_y = y_top + 42 + 22
    parts = [
        f'  title [shape=plaintext, pos="{cx},{title_y}!", fontsize=14, label={json.dumps(title, ensure_ascii=False)}];',
        f'  boundary [shape=box, style=dashed, color=black, label="", width={boundary_width}, height={bh_points / 72.0:.2f}, fixedsize=true, pos="{cx},{boundary_cy}!"];',
    ]
    # actors
    used_y = {"L": [], "R": []}
    actor_xy = {}
    for actor in actors:
        aid, label, side = actor["id"], actor["label"], actor["side"]
        targets = [uc for a, uc in actor_edges if a == aid]
        if "y" in actor:
            y = actor["y"]
        elif targets:
            y = sum(row_y[t] for t in targets) / len(targets)
        else:
            y = boundary_cy
        actor_xy[aid] = (side, y)
        x = 112 if side == "L" else 688
        parts.append(icon_n(aid, "actor", x, y, label, width=0.78, height=1.45, fontsize=13.5))
    # use cases
    for rid, label in rows:
        parts.append(n(rid, "ellipse", cx, row_y[rid], label, style="filled", fillcolor="white", fontsize="14"))
    # actor associations (solid straight lines, no arrows)
    for a, uc in actor_edges:
        parts.append(e_dir(a, uc, dir="none", arrowhead=None))
    # dashed include/extend arrows
    for item in rel_edges:
        a, b, label = item[0], item[1], item[2]
        dx = item[3] if len(item) > 3 else 72
        parts.append(e_dir(a, b, dashed=True, arrowhead="open"))
    # relation labels placed as white-backed plaintext to the right of vertical dashed arrows
    # (reuse plaintext with white-ish area not needed since positioned in vertical gap)
    for idx, item in enumerate(rel_edges):
        a, b, label = item[0], item[1], item[2]
        dx = item[3] if len(item) > 3 else 76
        y = (row_y[a] + row_y[b]) / 2.0
        parts.append(n(f"rel_label_{idx}", "plaintext", cx + dx, y, label, fontsize="11.5"))
    if note:
        parts.append(f'  note [shape=plaintext, pos="400,{y_bot - 60}!", fontsize=11, label={json.dumps(note, ensure_ascii=False)}];')
    return write_dot(module, filename, graph_name, "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# 标准鲁棒图模板：4 行 Boundary -> Control -> Entity，全部直线、无箭头关联
# ---------------------------------------------------------------------------
def build_robustness(module: str, filename: str, graph_name: str, rows, note):
    parts = []
    ys = [450, 330, 210, 90]
    for (b, c, e, bl, cl, el), y in zip(rows, ys):
        parts.append(icon_n(b, "boundary", 70, y, bl, width=1.0, height=1.35, fontsize=12))
        parts.append(icon_n(c, "control", 280, y, cl, width=1.15, height=1.35, fontsize=12))
        parts.append(icon_n(e, "entity", 500, y, el, width=1.25, height=1.35, fontsize=11.5))
        parts.append(e_dir(b, c, dir="none", arrowhead=None))
        parts.append(e_dir(c, e, dir="none", arrowhead=None))
    parts.append(f'  note [shape=plaintext, pos="290,10!", fontsize=10.5, label={json.dumps(note, ensure_ascii=False)}];')
    return write_dot(module, filename, graph_name, "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# Chen ER helpers（与 A 模块统一：黑白、直线、中文标注、主码下划线）
# ---------------------------------------------------------------------------
def chen_attr(name, x, y, label, pk=False):
    if pk:
        return html_n(name, "ellipse", x, y, f"<U>{label}</U>", style="filled", fillcolor="white", fontsize="14", margin="0.02,0.02")
    return n(name, "ellipse", x, y, label, style="filled", fillcolor="white", fontsize="14", margin="0.02,0.02")


def chen_entity(name, x, y, label):
    return n(name, "box", x, y, label, style="filled", fillcolor="white", fontsize="15.5", margin="0.04,0.04")


def chen_rel(name, x, y, label):
    return n(name, "diamond", x, y, label, style="filled", fillcolor="white", fontsize="14",
             margin="0.02,0.02", height="0.6")


def chen_edges(ent_a, rel, ent_b, ca, cb):
    out = []
    if ca is None:
        out.append(f"  {ent_a} -- {rel};")
    else:
        out.append(f"  {ent_a} -- {rel} [taillabel={json.dumps(ca, ensure_ascii=False)}, labeldistance=2.2, labelangle=30];")
    if cb is None:
        out.append(f"  {rel} -- {ent_b};")
    else:
        out.append(f"  {rel} -- {ent_b} [headlabel={json.dumps(cb, ensure_ascii=False)}, labeldistance=2.2, labelangle=30];")
    return out


def finish_er(module, filename, graph_name, parts, attr_links, note, comment=""):
    for ent, attrs in attr_links.items():
        for attr in attrs:
            parts.append(f"  {ent} -- {attr};")
    parts.append(f'  note [shape=plaintext, pos="{note[1]},{note[2]}!", fontsize=11.5, label={json.dumps(note[0], ensure_ascii=False)}];')
    body = "\n".join(parts)
    if comment:
        body += "\n" + comment
    return write_dot(module, filename, graph_name, body, kind="graph")


# ===========================================================================
# B 模块业务图
# ===========================================================================
def b_use_cases():
    # 01 ① 设施管理用例图
    build_usecase(
        "b", "01_①设施管理_用例图.dot", "use_case_b_facilities",
        "① 设施与充电设施管理", "① 设施与充电设施管理系统边界",
        [
            ("uc_register", "登记场站与设施档案"),
            ("uc_edit", "修改场站资料"),
            ("uc_accept", "办理投运验收"),
            ("uc_enable", "启用或禁用充电枪"),
            ("uc_apply", "申请型号变更"),
            ("uc_review", "审批型号变更"),
            ("uc_query", "查询设施档案与状态"),
        ],
        [
            {"id": "ops", "label": "场站运营人员", "side": "L", "y": 400},
            {"id": "c_ops", "label": "C 运维监控模块", "side": "R", "y": 360},
            {"id": "reviewer", "label": "审核运营人员", "side": "R", "y": 230},
        ],
        [
            ("ops", "uc_register"), ("ops", "uc_edit"), ("ops", "uc_accept"),
            ("ops", "uc_enable"), ("ops", "uc_apply"), ("ops", "uc_query"),
            ("reviewer", "uc_review"), ("reviewer", "uc_query"),
            ("c_ops", "uc_enable"),
        ],
    )
    # 02 ② 充电交易用例图
    build_usecase(
        "b", "02_②充电交易_用例图.dot", "use_case_b_trading",
        "② 充电订单与计费交易", "② 充电订单与计费交易系统边界",
        [
            ("uc_query", "查询订单与账单"),
            ("uc_tariff", "发布或接续费率版本"),
            ("uc_open", "核验资格并开单"),
            ("uc_readings", "追加可信累计读数"),
            ("uc_finish", "停止并分时出账"),
            ("uc_review", "人工复核异常订单"),
            ("uc_bill", "确认账单并锁券"),
            ("uc_pay", "登记支付凭证"),
            ("uc_refund", "登记退款凭证"),
        ],
        [
            {"id": "station_ops", "label": "站务运营人员", "side": "L", "y": 410},
            {"id": "finance_ops", "label": "财务运营人员", "side": "L", "y": 180},
            {"id": "a_qual", "label": "A 资格核验模块", "side": "R", "y": 440},
            {"id": "d_coupon", "label": "D 优惠券模块", "side": "R", "y": 240},
        ],
        [
            ("station_ops", "uc_query"), ("station_ops", "uc_tariff"), ("station_ops", "uc_open"),
            ("station_ops", "uc_readings"), ("station_ops", "uc_finish"), ("station_ops", "uc_review"),
            ("station_ops", "uc_bill"),
            ("finance_ops", "uc_pay"), ("finance_ops", "uc_refund"),
            ("a_qual", "uc_open"), ("d_coupon", "uc_bill"),
        ],
    )


def b_robustness():
    build_robustness(
        "b", "03_①设施管理_鲁棒图.dot", "robustness_b_facilities",
        [
            ("b_facility_form", "c_auth", "e_operator", "设施登记界面", "设施档案控制器\n登记/校验/审计", "运营商与场站"),
            ("b_facility_edit", "c_device", "e_device", "设施维护界面", "设施状态控制器\n车位/桩/枪", "车位、充电桩与充电枪"),
            ("b_change_form", "c_change", "e_change", "变更审批界面", "审批过程控制器\n锁行/禁止自审", "型号变更申请"),
            ("b_facility_query", "c_query", "e_state", "设施查询看板", "档案查询视图\n状态/停运/待办", "状态日志、停运与待办"),
        ],
        "说明：身份、参数、角色、幂等与事务审计由公共控制完成；\n投运与枪启用校验C健康状态；枪启用与型号变更受数据库约束保护。",
    )
    build_robustness(
        "b", "04_②充电交易_鲁棒图.dot", "robustness_b_trading",
        [
            ("b_trade", "c_auth", "e_audit", "交易操作表单", "身份与事务控制器\n角色/幂等/审计", "请求键与操作审计"),
            ("b_order", "c_bill", "e_order", "开单与读数界面", "交易计费控制器\n分时出账/人工复核", "订单、读数与费用"),
            ("b_qual", "c_a", "e_a", "资格核验接口", "A资格消费控制器\n核验/占位/消费", "预约、排队与占位"),
            ("b_fund", "c_fund", "e_fund", "账单与资金界面", "D优惠券与凭证控制器\n锁券/核销/收退款", "券核销、支付与退款"),
        ],
        "说明：B交易控制器调用A资格消费与D优惠券服务；订单、读数、费用、券、\n资金及成功审计在同一事务提交或回滚，外部流水单独做幂等校验。",
    )


# ===========================================================================
# C 模块业务图
# ===========================================================================
def c_use_cases():
    build_usecase(
        "c", "01_③设备监控与故障工单_用例图.dot", "use_case_c_monitoring",
        "③ 设备监控与故障工单", "③ 设备监控与故障工单系统边界",
        [
            ("uc_ingest", "上传设备遥测"),
            ("uc_alarm", "识别故障并合并告警"),
            ("uc_dispatch", "派发维修工单"),
            ("uc_progress", "接单/到场/登记修复"),
            ("uc_verify", "复核维修结果"),
            ("uc_rework", "复核失败退回维修"),
            ("uc_restore", "关闭待办并恢复设备"),
            ("uc_cancel", "取消未接单工单"),
            ("uc_board", "查看设备健康看板"),
        ],
        [
            {"id": "gateway", "label": "设备采集网关", "side": "L", "y": 555},
            {"id": "ops", "label": "平台运维人员", "side": "L", "y": 300},
            {"id": "maintainer", "label": "维修人员", "side": "R", "y": 412},
            {"id": "facility", "label": "B 设施设备模块", "side": "R", "y": 275},
        ],
        [
            ("gateway", "uc_ingest"), ("ops", "uc_dispatch"), ("ops", "uc_verify"),
            ("ops", "uc_restore"), ("ops", "uc_cancel"), ("ops", "uc_board"),
            ("maintainer", "uc_progress"),
            ("facility", "uc_restore"),
        ],
        [
            ("uc_ingest", "uc_alarm", "«extend»"),
            ("uc_alarm", "uc_dispatch", "«include»"),
            ("uc_progress", "uc_verify", "«include»"),
            ("uc_verify", "uc_rework", "«extend»"),
        ],
        note="注：复核未通过退回维修；复核通过且无其他未结工单时恢复设备并关闭待办；B 模块共享设备状态与离线待办。",
    )
    build_usecase(
        "c", "02_⑦备件库存与领用管理_用例图.dot", "use_case_c_inventory",
        "⑦ 备件库存与领用管理", "⑦ 备件库存与领用管理系统边界",
        [
            ("uc_archive", "维护备件与仓库档案"),
            ("uc_receive", "备件收货入库"),
            ("uc_adjust", "有原因的库存调整"),
            ("uc_reverse", "冲正错误库存流水"),
            ("uc_query", "查询可用库存与流水"),
            ("uc_plan", "制定工单备件计划"),
            ("uc_issue", "工单领用备件"),
            ("uc_install", "登记安装数量"),
            ("uc_return", "退回未安装备件"),
            ("uc_reconcile", "核对工单备件并关单"),
        ],
        [
            {"id": "warehouse", "label": "仓库操作员", "side": "L", "y": 490},
            {"id": "maintainer", "label": "维修人员", "side": "L", "y": 256},
            {"id": "supervisor", "label": "库存管理员", "side": "R", "y": 386},
            {"id": "work_order", "label": "③ 维修工单", "side": "R", "y": 230},
        ],
        [
            ("warehouse", "uc_archive"), ("warehouse", "uc_receive"), ("warehouse", "uc_adjust"),
            ("warehouse", "uc_reverse"), ("warehouse", "uc_query"),
            ("maintainer", "uc_plan"), ("maintainer", "uc_issue"), ("maintainer", "uc_install"),
            ("maintainer", "uc_return"), ("maintainer", "uc_reconcile"),
            ("supervisor", "uc_query"),
            ("work_order", "uc_plan"), ("work_order", "uc_reconcile"),
        ],
        [
            ("uc_plan", "uc_issue", "«include»"),
            ("uc_return", "uc_reconcile", "«include»"),
        ],
        note="注：领用、安装与退回数量汇总核对满足“领用=安装+退回”后方可关单；流水只追加，冲正登记反向流水。",
    )


def c_robustness():
    build_robustness(
        "c", "03_③设备监控与故障工单_鲁棒图.dot", "robustness_c_monitoring",
        [
            ("b_gateway", "c_ingest", "e_telemetry", "遥测接入网关", "遥测接入控制器\n校验/去重/写采样", "设备遥测"),
            ("b_alarm_board", "c_alarm", "e_alarm", "告警看板", "告警识别控制器\n合并/查询/恢复", "告警"),
            ("b_work_order", "c_order", "e_order", "工单操作界面", "工单控制器\n派单/接单/修复", "维修工单"),
            ("b_verify", "c_verify", "e_offline", "复核恢复界面", "复核恢复控制器\n归档/恢复/关待办", "离线待办与设备状态"),
        ],
        "说明：桩枪与离线待办引用B设施主数据；遥测可关联告警来源，告警可多次派单；\n复核通过且无其他未结工单后恢复设备并关闭待办。",
    )
    build_robustness(
        "c", "04_⑦备件库存与领用管理_鲁棒图.dot", "robustness_c_inventory",
        [
            ("b_warehouse", "c_stock", "e_inventory", "仓库操作界面", "库存写入控制器\n行锁/版本号/流水", "备件库存与仓库档案"),
            ("b_adjust", "c_txn", "e_txn", "库存调整界面", "流水追溯控制器\n冲正/不可变流水", "库存流水"),
            ("b_part_form", "c_part", "e_wo_part", "工单备件界面", "工单备件控制器\n计划/领用/安装/退料", "工单备件核算"),
            ("b_query", "c_check", "e_wo", "查询与关单界面", "关单对账控制器\n无损耗规则校验", "维修工单"),
        ],
        "说明：库存数量与不可变流水同事务提交；领用=安装+退回后方可关单；\n冲正通过原流水反向登记，不修改或删除历史流水。",
    )


# ===========================================================================
# D 模块业务图
# ===========================================================================
def d_use_cases():
    build_usecase(
        "d", "01_④用户会员运营_用例图.dot", "use_case_d_membership",
        "④ 用户与会员运营", "④ 用户与会员运营系统边界",
        [
            ("uc_level", "调整会员等级"),
            ("uc_vehicle", "启停用户车辆"),
            ("uc_fleet", "加入或退出车队"),
            ("uc_coupon", "定向发放优惠券"),
            ("uc_quote", "优惠券试算与核销"),
            ("uc_profile", "查看会员档案与优惠券"),
            ("uc_bill", "查看车队月结汇总"),
        ],
        [
            {"id": "member_ops", "label": "会员运营人员", "side": "L", "y": 380},
            {"id": "b_order", "label": "B 充电订单模块", "side": "R", "y": 370},
            {"id": "readonly", "label": "只读查看人员", "side": "R", "y": 230},
        ],
        [
            ("member_ops", "uc_level"), ("member_ops", "uc_vehicle"), ("member_ops", "uc_fleet"),
            ("member_ops", "uc_coupon"), ("member_ops", "uc_profile"), ("member_ops", "uc_bill"),
            ("b_order", "uc_quote"),
            ("readonly", "uc_profile"), ("readonly", "uc_bill"),
        ],
    )
    build_usecase(
        "d", "02_⑤结算与对账_用例图.dot", "use_case_d_settlement",
        "⑤ 结算与对账", "⑤ 结算与对账系统边界",
        [
            ("uc_query", "查询结算单与明细"),
            ("uc_generate", "生成账期结算单"),
            ("uc_diff", "登记对账差异"),
            ("uc_platform", "平台确认差异"),
            ("uc_operator", "登记运营商确认凭证"),
            ("uc_adjust", "差异调整入账"),
            ("uc_confirm", "确认结算单"),
            ("uc_invoice", "开具普通发票"),
            ("uc_red", "开具红字发票"),
        ],
        [
            {"id": "finance", "label": "财务结算人员", "side": "L", "y": 360},
            {"id": "b_module", "label": "B 订单与资金模块", "side": "R", "y": 450},
            {"id": "operator", "label": "运营商（外部凭证）", "side": "R", "y": 300},
        ],
        [
            ("finance", "uc_query"), ("finance", "uc_generate"), ("finance", "uc_diff"),
            ("finance", "uc_platform"), ("finance", "uc_operator"), ("finance", "uc_adjust"),
            ("finance", "uc_confirm"), ("finance", "uc_invoice"), ("finance", "uc_red"),
            ("b_module", "uc_generate"), ("operator", "uc_operator"),
        ],
    )


def d_robustness():
    build_robustness(
        "d", "03_④用户会员运营_鲁棒图.dot", "robustness_d_membership",
        [
            ("b_member", "c_member", "e_user", "会员运营界面", "会员等级控制器\n锁用户/写历史", "用户、等级与等级历史"),
            ("b_fleet", "c_fleet", "e_fleet", "车队管理界面", "车队车辆控制器\n唯一有效关系", "企业、车队与车队车辆"),
            ("b_issue", "c_issue", "e_coupon", "发券操作界面", "定向发券控制器\n活动/限领校验", "优惠活动与优惠券"),
            ("b_quote", "c_quote", "e_redemption", "优惠试算接口", "券试算核销控制器\n锁券/核销", "核销记录与订单"),
        ],
        "说明：等级、车辆归属、车队关系与发券均在公共身份、幂等及审计控制下写入；\n优惠券试算与核销由D校验规则、与B订单事务协同完成。",
    )
    build_robustness(
        "d", "04_⑤结算与对账_鲁棒图.dot", "robustness_d_settlement",
        [
            ("b_settle", "c_generate", "e_statement", "结算生成界面", "结算生成控制器\n账期/分成/退款冲减", "结算单与明细"),
            ("b_diff", "c_diff", "e_diff", "差异对账界面", "差异确认控制器\n平台/运营商确认", "对账差异与确认记录"),
            ("b_adjust", "c_adjust", "e_detail", "调整入账界面", "调整入账控制器\n追加调整明细", "结算明细（调整行）"),
            ("b_invoice", "c_invoice", "e_invoice", "发票管理界面", "发票控制器\n普通票/红字票", "发票记录"),
        ],
        "说明：结算数据取B已核验订单、支付与退款；差异与调整追加可追溯明细，\n不覆盖原明细；红字票保留并回指原普通发票。",
    )


# ===========================================================================
# 局部 E-R 图
# ===========================================================================
def c_er():
    # 05 ③ 设备监控与故障工单
    p = [
        chen_entity("b_device", 80, 450, "桩枪主数据"), chen_attr("a_device", 80, 550, "桩枪标识", pk=True),
        chen_entity("telemetry", 380, 560, "设备遥测"),
        chen_attr("a_tel_id", 270, 660, "采样编号", pk=True),
        chen_attr("a_collect", 385, 660, "采集时间"),
        chen_attr("a_fault", 500, 660, "故障码"),
        chen_entity("alarm", 380, 300, "告警"),
        chen_attr("a_alarm_id", 270, 185, "告警编号", pk=True),
        chen_attr("a_alarm_status", 385, 185, "告警状态"),
        chen_attr("a_alarm_level", 495, 185, "告警级别"),
        chen_entity("workorder", 690, 300, "维修工单"),
        chen_attr("a_wo_id", 590, 185, "工单编号", pk=True),
        chen_attr("a_wo_status", 705, 185, "工单状态"),
        chen_attr("a_wo_verify", 820, 185, "核验结果"),
        chen_rel("r_collect", 230, 505, "采集"),
        chen_rel("r_trigger", 230, 375, "触发"),
        chen_rel("r_source", 380, 430, "来源采样"),
        chen_rel("r_dispatch", 535, 300, "派单"),
    ]
    p += chen_edges("b_device", "r_collect", "telemetry", "1", "m")
    p += chen_edges("b_device", "r_trigger", "alarm", "1", "m")
    p += chen_edges("telemetry", "r_source", "alarm", "1", "m")
    p += chen_edges("alarm", "r_dispatch", "workorder", "1", "m")
    links = {
        "b_device": ["a_device"], "telemetry": ["a_tel_id", "a_collect", "a_fault"],
        "alarm": ["a_alarm_id", "a_alarm_status", "a_alarm_level"],
        "workorder": ["a_wo_id", "a_wo_status", "a_wo_verify"],
    }
    note = ("注：桩枪主数据为 B 模块逻辑引用；遥测分区查询副本与升级通知队列为技术支持对象；\n"
            "设备遥测和告警分别可关联多条记录，其余属性见数据字典。", 430, 70)
    comment = """  // 字段完整映射：
  // device_telemetry: telemetry_id,pile_id,gun_id,collect_time,voltage,current,power,module_temp,offline_duration_sec,fault_code,quality_flag
  // alarm: alarm_id,pile_id,gun_id,alarm_code,alarm_level,alarm_desc,occur_time,recover_time,alarm_status,recover_verify_status,source_telemetry_id,closed_time
  // maintenance_work_order: work_order_id,work_order_no,alarm_id,work_order_type,maintainer_id,dispatch_time,accept_time,arrive_time,repair_finish_time,verify_time,work_order_status,repair_result,verify_result,verify_remark
  // device_telemetry_partitioned / c_alarm_escalation_notification: 技术支持对象，见 sql/C/10_c_gap_closure.sql"""
    finish_er("c", "05_③设备监控与故障工单_局部ER图.dot", "er_c_monitoring", p, links, note, comment)

    # 06 ⑦ 备件库存与领用管理（外圈闭环 + 内部紧凑平面布局，全部外键关系）
    p = [
        chen_entity("warehouse", 90, 450, "仓库"),
        chen_attr("a_wh_id", 55, 555, "仓库编号", pk=True),
        chen_attr("a_wh_name", 165, 555, "仓库名称"),
        chen_entity("work_order_part", 390, 450, "工单备件"),
        chen_attr("a_plan_qty", 510, 520, "计划数量"),
        chen_attr("a_issue_qty", 510, 430, "领用数量"),
        chen_attr("a_install_qty", 510, 340, "安装数量"),
        chen_attr("a_return_qty", 510, 250, "退回数量"),
        chen_entity("workorder", 390, 210, "维修工单"),
        chen_attr("a_wo_id", 510, 150, "工单编号", pk=True),
        chen_entity("transaction", 90, 210, "库存流水"),
        chen_attr("a_txn_id", 65, 95, "流水编号", pk=True),
        chen_attr("a_txn_type", 175, 95, "流水类型"),
        chen_entity("spare_part", 320, 260, "备件"),
        chen_attr("a_part_id", 298, 355, "备件编号", pk=True),
        chen_entity("inventory", 205, 355, "库存"),
        chen_attr("a_inv_id", 255, 405, "库存编号", pk=True),
        chen_attr("a_qty", 175, 295, "当前数量"),
        chen_rel("r_wp", 240, 450, "领料"),
        chen_rel("r_pwo", 390, 280, "用料"),
        chen_rel("r_wot", 240, 210, "领用"),
        chen_rel("r_wt", 90, 330, "发生于"),
        chen_rel("r_wi", 147.5, 402.5, "存放"),
        chen_rel("r_si", 262.5, 307.5, "结存"),
        chen_rel("r_st", 180, 250, "涉及"),
        chen_rel("r_sp", 370, 396, "配套"),
    ]
    p += chen_edges("warehouse", "r_wp", "work_order_part", "1", "m")
    p += chen_edges("work_order_part", "r_pwo", "workorder", None, None)
    p += chen_edges("workorder", "r_wot", "transaction", "1", None)
    p += chen_edges("transaction", "r_wt", "warehouse", None, "1")
    p += chen_edges("warehouse", "r_wi", "inventory", "1", "m")
    p += chen_edges("spare_part", "r_si", "inventory", "1", "m")
    p += chen_edges("spare_part", "r_st", "transaction", "1", None)
    p += chen_edges("spare_part", "r_sp", "work_order_part", "1", None)
    p += [n("m_pwo_part", "plaintext", 405, 405, "m", fontsize="13"),
          n("n_pwo_order", "plaintext", 402, 242, "1", fontsize="13"),
          n("m_sp_part", "plaintext", 350, 424, "m", fontsize="13"),
          n("m_st_txn", "plaintext", 132, 242, "m", fontsize="13"),
          n("m_wo_txn", "plaintext", 140, 194, "m", fontsize="13"),
          n("m_wt_txn", "plaintext", 103, 262, "m", fontsize="13")]
    links = {
        "warehouse": ["a_wh_id", "a_wh_name"],
        "work_order_part": ["a_plan_qty", "a_issue_qty", "a_install_qty", "a_return_qty"],
        "workorder": ["a_wo_id"], "transaction": ["a_txn_id", "a_txn_type"],
        "spare_part": ["a_part_id"], "inventory": ["a_inv_id", "a_qty"],
    }
    note = ("注：仓库、备件分别与库存、库存流水、工单备件建立 1:m 关系；库存流水通过原流水编号自关联冲正，\n"
            "流水只追加不修改删除，其余属性与索引见数据字典。", 300, -10)
    comment = """  // 字段完整映射：
  // spare_part: spare_part_id,part_code,part_name,model,spec,unit,part_status
  // warehouse: warehouse_id,warehouse_code,warehouse_name,location,warehouse_status
  // inventory: inventory_id,warehouse_id,spare_part_id,quantity,locked_quantity,version_no,updated_at
  // inventory_transaction: transaction_id,transaction_no,warehouse_id,spare_part_id,work_order_id,transaction_type,quantity_change,before_quantity,after_quantity,occurred_at,operator_id,related_transaction_id
  // work_order_part: work_order_part_id,work_order_id,spare_part_id,warehouse_id,planned_qty,issued_qty,installed_qty,returned_qty,part_usage_status,remark
  // maintenance_work_order: work_order_id,work_order_no,alarm_id,work_order_status"""
    finish_er("c", "06_⑦备件库存与领用管理_局部ER图.dot", "er_c_inventory", p, links, note, comment)


def b_er():
    # 05 ① 设施管理
    p = [
        chen_entity("operator", 100, 650, "运营商"),
        chen_attr("a_op_id", 50, 750, "运营商编号", pk=True),
        chen_attr("a_op_name", 170, 750, "运营商名称"),
        chen_entity("station", 370, 650, "场站"),
        chen_attr("a_station_id", 320, 750, "场站编号", pk=True),
        chen_attr("a_station_status", 440, 750, "营业状态"),
        chen_entity("parking_space", 370, 420, "车位"),
        chen_attr("a_space_id", 315, 315, "车位编号", pk=True),
        chen_attr("a_space_code", 435, 315, "车位编码"),
        chen_entity("charging_pile", 650, 650, "充电桩"),
        chen_attr("a_pile_id", 595, 750, "充电桩编号", pk=True),
        chen_attr("a_pile_status", 715, 750, "运行状态"),
        chen_entity("charging_gun", 650, 420, "充电枪"),
        chen_attr("a_gun_id", 590, 315, "充电枪编号", pk=True),
        chen_attr("a_gun_type", 700, 315, "枪类型"),
        chen_attr("a_gun_status", 795, 315, "枪状态"),
        chen_entity("status_log", 950, 650, "状态日志"),
        chen_attr("a_log_id", 890, 750, "日志编号", pk=True),
        chen_attr("a_log_new", 1005, 750, "新状态"),
        chen_entity("outage_plan", 100, 420, "停运计划"),
        chen_attr("a_outage_id", 70, 300, "停运计划编号", pk=True),
        chen_attr("a_outage_status", 185, 300, "停运状态"),
        chen_entity("change_request", 950, 500, "型号变更申请"),
        chen_attr("a_req_id", 1080, 545, "申请编号", pk=True),
        chen_attr("a_req_state", 1080, 455, "审批状态"),
        chen_entity("offline_task", 950, 350, "离线待办"),
        chen_attr("a_task_id", 1080, 380, "待办编号", pk=True),
        chen_attr("a_task_closed", 1080, 290, "关闭时间"),
        chen_rel("r_own", 225, 650, "拥有"),
        chen_rel("r_deploy", 500, 650, "部署"),
        chen_rel("r_equip", 650, 535, "配备"),
        chen_rel("r_space", 370, 535, "配置车位"),
        chen_rel("r_bind", 510, 420, "绑定"),
        chen_rel("r_log", 800, 650, "记录"),
        chen_rel("r_outage", 235, 535, "制定"),
        chen_rel("r_change", 800, 575, "型号变更"),
        chen_rel("r_offline", 800, 500, "离线待办"),
    ]
    p += chen_edges("operator", "r_own", "station", "1", "m")
    p += chen_edges("station", "r_deploy", "charging_pile", "1", "m")
    p += chen_edges("charging_pile", "r_equip", "charging_gun", "1", "m")
    p += chen_edges("station", "r_space", "parking_space", "1", "m")
    p += chen_edges("parking_space", "r_bind", "charging_gun", "1", "1")
    p += chen_edges("charging_pile", "r_log", "status_log", "1", "m")
    p += chen_edges("station", "r_outage", "outage_plan", "1", "m")
    p += chen_edges("charging_pile", "r_change", "change_request", "1", "m")
    p += chen_edges("charging_pile", "r_offline", "offline_task", "1", "m")
    links = {
        "operator": ["a_op_id", "a_op_name"], "station": ["a_station_id", "a_station_status"],
        "parking_space": ["a_space_id", "a_space_code"],
        "charging_pile": ["a_pile_id", "a_pile_status"],
        "charging_gun": ["a_gun_id", "a_gun_type", "a_gun_status"],
        "status_log": ["a_log_id", "a_log_new"],
        "outage_plan": ["a_outage_id", "a_outage_status"],
        "change_request": ["a_req_id", "a_req_state"],
        "offline_task": ["a_task_id", "a_task_closed"],
    }
    note = ("注：状态日志也可记录充电枪（桩编号与枪编号二选一）；停运计划可限定单枪；车位与枪按唯一外键 1:1 绑定；\n"
            "申请人与审核人为运营账号逻辑映射；其余属性见数据字典。", 540, 190)
    comment = """  // 字段完整映射：
  // operator: operator_id,name
  // station: station_id,operator_id,name,address,longitude,latitude,parking_fee_hour,opens_minute,closes_minute,status
  // charging_pile: pile_id,station_id,serial_no,model,protocol,rated_kw,accepted_at,acceptance_status,commissioned_on,warranty_until,last_heartbeat_at,status
  // parking_space: parking_space_id,station_id,code
  // charging_gun: gun_id,pile_id,station_id,parking_space_id,gun_no,gun_type,interface_type,max_kw,status
  // equipment_status_log: log_id,pile_id,gun_id,old_status,new_status,changed_at
  // equipment_outage_plan: outage_plan_id,station_id,gun_id,starts_at,ends_at,reason,status
  // equipment_change_request: request_id,pile_id,requester_id,old_model,proposed_model,reason,requested_at,state,reviewer_id,reviewed_at
  // equipment_offline_task: task_id,pile_id,created_at,closed_at,active_pile_id"""
    finish_er("b", "05_①设施管理_局部ER图.dot", "er_b_facilities", p, links, note, comment)

    # 06 ② 充电交易与计费
    p = [
        chen_entity("station", 80, 640, "场站"),
        chen_attr("a_station_id", 80, 740, "场站编号", pk=True),
        chen_entity("tariff_rule", 350, 640, "费率版本"),
        chen_attr("a_rule_id", 300, 740, "费率编号", pk=True),
        chen_attr("a_effective", 420, 740, "生效日期"),
        chen_entity("tariff_band", 650, 640, "费率时段"),
        chen_attr("a_band_id", 555, 740, "时段编号", pk=True),
        chen_attr("a_energy_price", 655, 740, "电费单价"),
        chen_attr("a_service_price", 765, 740, "服务费单价"),
        chen_entity("charging_gun", 80, 400, "充电枪"),
        chen_attr("a_gun_id", 80, 300, "充电枪编号", pk=True),
        chen_entity("charging_order", 350, 400, "充电订单"),
        chen_attr("a_order_id", 250, 520, "订单编号", pk=True),
        chen_attr("a_order_state", 360, 520, "订单状态"),
        chen_attr("a_discount", 470, 520, "优惠金额"),
        chen_entity("order_fee_detail", 650, 400, "费用明细"),
        chen_attr("a_fee_id", 830, 490, "明细编号", pk=True),
        chen_attr("a_energy_amt", 830, 395, "电费金额"),
        chen_attr("a_service_amt", 830, 300, "服务费金额"),
        chen_entity("meter_reading", 140, 170, "订单读数"),
        chen_attr("a_meter_time", 75, 70, "读数时间", pk=True),
        chen_attr("a_meter_kwh", 190, 70, "累计电量"),
        chen_entity("payment_record", 580, 170, "支付流水"),
        chen_attr("a_pay_id", 490, 70, "支付编号", pk=True),
        chen_attr("a_pay_amt", 590, 70, "支付金额"),
        chen_attr("a_pay_state", 690, 70, "支付状态"),
        chen_entity("refund_record", 830, 170, "退款流水"),
        chen_attr("a_refund_id", 800, 70, "退款编号", pk=True),
        chen_attr("a_refund_amt", 905, 70, "退款金额"),
        chen_rel("r_tariff", 215, 640, "制定"),
        chen_rel("r_band", 500, 640, "分段"),
        chen_rel("r_rule_fee", 650, 520, "分段快照"),
        chen_rel("r_order_fee", 500, 400, "账单分段"),
        chen_rel("r_open", 215, 400, "开单"),
        chen_rel("r_meter", 245, 285, "记录读数"),
        chen_rel("r_pay", 465, 285, "支付记录"),
        chen_rel("r_refund", 705, 170, "部分退款"),
    ]
    p += chen_edges("station", "r_tariff", "tariff_rule", "1", "m")
    p += chen_edges("tariff_rule", "r_band", "tariff_band", "1", "m")
    p += chen_edges("tariff_band", "r_rule_fee", "order_fee_detail", "1", "m")
    p += chen_edges("charging_order", "r_order_fee", "order_fee_detail", "1", "m")
    p += chen_edges("charging_gun", "r_open", "charging_order", "1", "m")
    p += chen_edges("charging_order", "r_meter", "meter_reading", "1", "m")
    p += chen_edges("charging_order", "r_pay", "payment_record", "1", "m")
    p += chen_edges("payment_record", "r_refund", "refund_record", "1", "m")
    links = {
        "station": ["a_station_id"], "tariff_rule": ["a_rule_id", "a_effective"],
        "tariff_band": ["a_band_id", "a_energy_price", "a_service_price"],
        "charging_gun": ["a_gun_id"],
        "charging_order": ["a_order_id", "a_order_state", "a_discount"],
        "order_fee_detail": ["a_fee_id", "a_energy_amt", "a_service_amt"],
        "meter_reading": ["a_meter_time", "a_meter_kwh"],
        "payment_record": ["a_pay_id", "a_pay_amt", "a_pay_state"],
        "refund_record": ["a_refund_id", "a_refund_amt"],
    }
    note = ("注：用户、车辆、A 预约/排队资格、D 优惠券与核销及操作审计为跨模块逻辑引用（见数据字典）；\n"
            "订单费用明细保存分时单价快照，支付可多次补缴，退款回指原成功支付。", 430, -25)
    comment = """  // 字段完整映射：
  // tariff_rule: rule_id,station_id,valid_from,valid_until,free_minutes,minimum_fee
  // tariff_band: band_id,rule_id,starts_minute,ends_minute,label,energy_price,service_price,service_basis
  // charging_order: order_id,gun_id,user_id,vehicle_id,channel,admission_id,starts_at,ends_at,start_soc,end_soc,state,active_gun_id,total_kwh,gross_amount,discount_amount,confirmed_at,review_reason,review_note
  // meter_reading: order_id,read_at,cumulative_kwh
  // order_fee_detail: fee_id,order_id,band_id,starts_at,ends_at,kwh,energy_price,service_price,service_basis,service_units,energy_amount,service_amount
  // payment_record: payment_id,order_id,channel,trade_ref,amount,status,occurred_at
  // refund_record: refund_id,payment_id,refund_ref,amount,reason,occurred_at
  // station: station_id,operator_id,name; charging_gun: gun_id,pile_id,station_id,parking_space_id,gun_no,gun_type,status"""
    finish_er("b", "06_②充电交易_局部ER图.dot", "er_b_trading", p, links, note, comment)


def d_er():
    # 05 ④ 用户与会员运营（完整 12 张表实体 + B 场站/订单外部实体）
    p = [
        chen_entity("level", 110, 790, "会员等级"),
        chen_attr("a_level_id", 55, 890, "等级编号", pk=True),
        chen_attr("a_level_name", 170, 890, "等级名称"),
        chen_entity("record", 400, 790, "等级变更记录"),
        chen_attr("a_record_id", 350, 890, "记录编号", pk=True),
        chen_attr("a_change_type", 470, 890, "变更类型"),
        chen_entity("user", 255, 620, "用户"),
        chen_attr("a_user_id", 275, 500, "用户编号", pk=True),
        chen_entity("vehicle", 120, 420, "车辆"),
        chen_attr("a_vehicle_id", 45, 510, "车辆编号", pk=True),
        chen_entity("enterprise", 90, 110, "企业客户"),
        chen_attr("a_ent_id", 45, 20, "企业编号", pk=True),
        chen_attr("a_ent_name", 160, 20, "企业名称"),
        chen_entity("fleet", 380, 110, "车队"),
        chen_attr("a_fleet_id", 330, 20, "车队编号", pk=True),
        chen_attr("a_fleet_name", 445, 20, "车队名称"),
        chen_entity("fleet_vehicle", 380, 350, "车队车辆"),
        chen_attr("a_fv_id", 380, 440, "记录编号", pk=True),
        chen_entity("quota", 200, 240, "额度记录"),
        chen_attr("a_quota_id", 310, 285, "额度记录编号", pk=True),
        chen_attr("a_quota_limit", 75, 230, "额度上限"),
        chen_entity("promotion", 470, 650, "优惠活动"),
        chen_attr("a_promo_id", 520, 740, "活动编号", pk=True),
        chen_attr("a_promo_type", 555, 590, "优惠类型"),
        chen_entity("promotion_station", 680, 650, "活动适用场站"),
        chen_attr("a_ps_time", 680, 740, "关联时间"),
        chen_entity("coupon", 470, 460, "优惠券"),
        chen_attr("a_coupon_id", 610, 500, "优惠券编号", pk=True),
        chen_attr("a_coupon_status", 610, 420, "券状态"),
        chen_entity("coupon_redemption", 470, 270, "优惠券核销"),
        chen_attr("a_redemption_id", 410, 160, "核销编号", pk=True),
        chen_attr("a_redemption_amt", 525, 160, "优惠金额"),
        chen_entity("station", 900, 650, "场站"),
        chen_attr("a_station_id", 900, 740, "场站编号", pk=True),
        chen_entity("order", 700, 270, "充电订单"),
        chen_attr("a_order_id", 850, 270, "订单编号", pk=True),
        chen_rel("r_level_record", 255, 790, "变更等级"),
        chen_rel("r_level_user", 182, 705, "当前等级"),
        chen_rel("r_user_record", 327, 705, "等级历史"),
        chen_rel("r_own", 187, 520, "拥有"),
        chen_rel("r_hold", 362, 540, "持有"),
        chen_rel("r_ent_fleet", 235, 110, "下设"),
        chen_rel("r_fleet_veh", 380, 230, "包含"),
        chen_rel("r_join", 250, 385, "加入"),
        chen_rel("r_ent_quota", 145, 175, "企业额度"),
        chen_rel("r_fleet_quota", 290, 175, "车队额度"),
        chen_rel("r_veh_quota", 160, 330, "车辆额度"),
        chen_rel("r_promo", 575, 650, "配置"),
        chen_rel("r_apply", 790, 650, "适用"),
        chen_rel("r_issue", 470, 555, "发放"),
        chen_rel("r_lock", 585, 365, "锁定"),
        chen_rel("r_redeem", 470, 365, "核销"),
        chen_rel("r_use", 585, 270, "使用"),
    ]
    p += chen_edges("level", "r_level_record", "record", "1", "m")
    p += chen_edges("level", "r_level_user", "user", "1", "m")
    p += chen_edges("user", "r_user_record", "record", "1", "m")
    p += chen_edges("user", "r_own", "vehicle", "1", "m")
    p += chen_edges("user", "r_hold", "coupon", "1", "m")
    p += chen_edges("enterprise", "r_ent_fleet", "fleet", "1", "m")
    p += chen_edges("fleet", "r_fleet_veh", "fleet_vehicle", "1", "m")
    p += chen_edges("vehicle", "r_join", "fleet_vehicle", "1", "m")
    p += chen_edges("enterprise", "r_ent_quota", "quota", "1", "m")
    p += chen_edges("fleet", "r_fleet_quota", "quota", "1", "m")
    p += chen_edges("vehicle", "r_veh_quota", "quota", "1", "m")
    p += chen_edges("promotion", "r_promo", "promotion_station", "1", "m")
    p += chen_edges("station", "r_apply", "promotion_station", "1", "m")
    p += chen_edges("promotion", "r_issue", "coupon", "1", "m")
    p += chen_edges("coupon", "r_lock", "order", "1", "1")
    p += chen_edges("coupon", "r_redeem", "coupon_redemption", "1", "1")
    p += chen_edges("coupon_redemption", "r_use", "order", "1", "1")
    links = {
        "level": ["a_level_id", "a_level_name"], "record": ["a_record_id", "a_change_type"],
        "user": ["a_user_id"], "vehicle": ["a_vehicle_id"],
        "enterprise": ["a_ent_id", "a_ent_name"], "fleet": ["a_fleet_id", "a_fleet_name"],
        "fleet_vehicle": ["a_fv_id"], "quota": ["a_quota_id", "a_quota_limit"],
        "promotion": ["a_promo_id", "a_promo_type"], "promotion_station": ["a_ps_time"],
        "coupon": ["a_coupon_id", "a_coupon_status"], "coupon_redemption": ["a_redemption_id", "a_redemption_amt"],
        "station": ["a_station_id"], "order": ["a_order_id"],
    }
    note = ("注：活动适用场站关联表以活动编号与场站编号为复合主码；优惠券核销记录表保存核销编号、优惠金额与时间；\n"
            "额度记录三个目标外键按额度范围仅取其一；其余属性见数据字典。", 450, -60)
    comment = """  // 字段完整映射：
  // membership_level: level_id,level_code,level_name,description,sort_order,status,created_at,updated_at
  // user: user_id,phone_ciphertext,phone_hash,real_name,real_name_status,registration_channel,registered_at,level_id,balance,user_status,created_at,updated_at
  // vehicle: vehicle_id,user_id,plate_ciphertext,plate_hash,model,battery_capacity_kwh,max_charging_power_kw,fast_charge_supported,vehicle_status,created_at,updated_at
  // membership_record: membership_record_id,user_id,level_id,change_type,effective_at,change_reason,created_at
  // promotion: promotion_id,promotion_name,description,discount_type,discount_value,minimum_spend,max_discount_amount,applicability_scope,total_quantity,per_user_limit,valid_from,valid_to,status,created_at,updated_at
  // promotion_station: promotion_id,station_id,created_at
  // coupon: coupon_id,coupon_code,promotion_id,user_id,issued_at,valid_from,valid_to,status,locked_order_id,locked_at,used_at,created_at
  // coupon_redemption: redemption_id,coupon_id,order_id,discount_amount,redeemed_at,created_at
  // enterprise_customer: enterprise_id,enterprise_name,credit_code_ciphertext,credit_code_hash,contact_name,contact_phone_ciphertext,status,created_at,updated_at
  // fleet: fleet_id,enterprise_id,fleet_name,contact_name,contact_phone_ciphertext,status,created_at,updated_at
  // fleet_vehicle: fleet_vehicle_id,fleet_id,vehicle_id,joined_at,left_at,status
  // fleet_quota_record: quota_record_id,quota_scope,enterprise_id,fleet_id,vehicle_id,quota_type,quota_limit,period_start,period_end,change_reason,created_at
  // station: station_id,name; charging_order: order_id,user_id,vehicle_id,state"""
    finish_er("d", "05_④用户会员运营_局部ER图.dot", "er_d_membership", p, links, note, comment)

    # 06 ⑤ 结算与对账（完整 5 张内部表 + 5 个 B 外部实体）
    p = [
        chen_entity("operator", 90, 690, "运营商"),
        chen_attr("a_operator_id", 90, 790, "运营商编号", pk=True),
        chen_entity("station", 90, 480, "场站"),
        chen_attr("a_station_id", 90, 375, "场站编号", pk=True),
        chen_entity("statement", 390, 580, "结算单"),
        chen_attr("a_statement_id", 290, 685, "结算单编号", pk=True),
        chen_attr("a_payable", 400, 685, "应付金额"),
        chen_attr("a_statement_status", 510, 685, "结算状态"),
        chen_entity("invoice", 640, 580, "发票记录"),
        chen_attr("a_invoice_id", 760, 640, "发票编号", pk=True),
        chen_attr("a_invoice_amt", 760, 550, "发票金额"),
        chen_attr("a_invoice_type", 760, 460, "发票类型"),
        chen_entity("detail", 280, 350, "结算明细"),
        chen_attr("a_detail_id", 360, 410, "明细编号", pk=True),
        chen_attr("a_detail_type", 470, 410, "明细类型"),
        chen_entity("difference", 560, 350, "对账差异"),
        chen_attr("a_diff_id", 600, 250, "差异编号", pk=True),
        chen_attr("a_diff_status", 715, 250, "差异状态"),
        chen_entity("confirmation", 860, 350, "差异确认"),
        chen_attr("a_confirm_id", 830, 250, "确认编号", pk=True),
        chen_attr("a_confirm_result", 940, 250, "确认结果"),
        chen_entity("order", 430, 120, "充电订单"),
        chen_attr("a_order_id", 430, 30, "订单编号", pk=True),
        chen_entity("payment_record", 90, 200, "支付流水"),
        chen_attr("a_pay_id", 45, 105, "支付编号", pk=True),
        chen_attr("a_pay_amt", 155, 105, "支付金额"),
        chen_entity("refund_record", 250, 100, "退款流水"),
        chen_attr("a_refund_id", 210, 20, "退款编号", pk=True),
        chen_attr("a_refund_amt", 310, 20, "退款金额"),
        chen_rel("r_operator", 240, 635, "运营商账期"),
        chen_rel("r_station", 240, 530, "场站账期"),
        chen_rel("r_detail", 335, 465, "包含明细"),
        chen_rel("r_diff", 475, 465, "产生差异"),
        chen_rel("r_invoice", 515, 580, "开票"),
        chen_rel("r_adjust", 415, 350, "调整"),
        chen_rel("r_order_detail", 355, 235, "订单结算"),
        chen_rel("r_order_diff", 495, 235, "差异订单"),
        chen_rel("r_confirm", 710, 350, "确认"),
        chen_rel("r_pay", 185, 275, "支付"),
        chen_rel("r_refund", 265, 225, "退款"),
    ]
    p += chen_edges("operator", "r_operator", "statement", "1", "m")
    p += chen_edges("station", "r_station", "statement", "1", "m")
    p += chen_edges("statement", "r_detail", "detail", "1", "m")
    p += chen_edges("statement", "r_diff", "difference", "1", "m")
    p += chen_edges("statement", "r_invoice", "invoice", "1", "m")
    p += chen_edges("detail", "r_adjust", "difference", "1", "1")
    p += chen_edges("order", "r_order_detail", "detail", "1", "m")
    p += chen_edges("order", "r_order_diff", "difference", "1", "m")
    p += chen_edges("difference", "r_confirm", "confirmation", "1", "m")
    p += chen_edges("detail", "r_pay", "payment_record", "1", "1")
    p += chen_edges("detail", "r_refund", "refund_record", "1", "1")
    links = {
        "operator": ["a_operator_id"], "station": ["a_station_id"],
        "statement": ["a_statement_id", "a_payable", "a_statement_status"],
        "invoice": ["a_invoice_id", "a_invoice_amt", "a_invoice_type"],
        "detail": ["a_detail_id", "a_detail_type"],
        "difference": ["a_diff_id", "a_diff_status"],
        "confirmation": ["a_confirm_id", "a_confirm_result"],
        "order": ["a_order_id"], "payment_record": ["a_pay_id", "a_pay_amt"],
        "refund_record": ["a_refund_id", "a_refund_amt"],
    }
    note = ("注：明细通过原明细编号自关联退款冲减（图中以本注说明），发票通过原发票编号回指原票；\n"
            "支付流水/退款流水与结算明细按唯一外键 1:1 可选追溯；其余属性与索引见数据字典。", 470, -60)
    comment = """  // 字段完整映射：
  // settlement_statement: settlement_id,statement_no,operator_id,station_id,period_start,period_end,electricity_share_rate,service_share_rate,platform_fee_rate,operator_discount_rate,total_kwh,total_electricity_fee,total_service_fee,total_discount_amount,total_refund_amount,total_adjustment_amount,electricity_share_amount,service_share_amount,platform_service_fee,payable_amount,status,generated_at,confirmed_at,paid_at,created_at,updated_at
  // settlement_detail: settlement_detail_id,settlement_id,order_id,detail_type,original_detail_id,payment_id,refund_id,event_at,charging_kwh,electricity_fee,service_fee,minimum_fee_adjustment,discount_amount,refund_amount,adjustment_amount,electricity_share_amount,service_share_amount,platform_service_fee,payable_amount,description,base_order_id,created_at
  // reconciliation_difference: difference_id,settlement_id,order_id,difference_type,expected_value,actual_value,difference_value,difference_unit,description,status,resolution,adjustment_detail_id,discovered_at,resolved_at,created_at
  // reconciliation_confirmation: confirmation_id,difference_id,confirming_party,confirmer_name,confirmation_result,confirmation_note,confirmed_at,created_at
  // invoice_record: invoice_id,settlement_id,invoice_number,invoice_type,invoice_title,tax_number_ciphertext,invoice_amount,issued_at,status,original_invoice_id,created_at,updated_at
  // operator: operator_id,name; station: station_id; charging_order: order_id; payment_record: payment_id,order_id; refund_record: refund_id,payment_id"""
    finish_er("d", "06_⑤结算与对账_局部ER图.dot", "er_d_settlement", p, links, note, comment)


def render_module(module: str, neato: str) -> None:
    """渲染 B/C/D 的用例图、鲁棒图；局部 E-R 图（63 表口径）统一由 tools/render_er_diagrams.py 生成。"""
    make_icons(module)
    if module == "b":
        b_use_cases(); b_robustness()
    elif module == "c":
        c_use_cases(); c_robustness()
    elif module == "d":
        d_use_cases(); d_robustness()
    for dot in sorted(BASE[module].glob("*.dot")):
        if "局部ER图" in dot.name:
            continue  # 局部 E-R 图改由 tools/render_er_diagrams.py 统一生成，避免旧版式覆盖
        render(dot, neato)
    import render_er_diagrams as er63  # 同目录脚本：统一重绘本模块 2 张局部 E-R 图
    gv_dir = str(Path(neato).resolve().parent)
    for key in {"b": ["b-facility", "b-trading"], "c": ["c-monitor", "c-inventory"],
                "d": ["d-member", "d-settlement"]}[module]:
        diag = er63.DIAGRAMS[key]()
        er63.render_diagram(diag, neato, 160)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module", nargs="*", choices=["b", "c", "d"], default=["b", "c", "d"])
    parser.add_argument("--graphviz-dir", default="")
    args = parser.parse_args()
    neato = "neato"
    if args.graphviz_dir:
        candidate = Path(args.graphviz_dir) / ("neato.exe" if Path(args.graphviz_dir).drive else "neato")
        neato = str(candidate)
    else:
        default = Path("D:/Database2026/tools/Graphviz-10.0.1-win64/bin/neato.exe")
        if default.exists():
            neato = str(default)
    for module in args.module:
        render_module(module, neato)


if __name__ == "__main__":
    main()

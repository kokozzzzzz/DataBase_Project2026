"""生成 A 模块黑白规范图（Chen ER 图、标准 UML 用例图、鲁棒图），全部使用直线。

运行（仓库根目录）：
    python modules/a/工具/render_standard_diagrams.py
依赖：Pillow（生成图标）、Graphviz（neato）。本机 Graphviz 默认路径可通过 --graphviz-dir 指定。
输出：modules/a/业务图/*.dot 与同名 *.png、icons/*.png。
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

BASE = Path(__file__).resolve().parents[1] / "业务图"
ICONS = BASE / "icons"
GRAPH_ATTR = 'graph [splines=line, outputorder=edgesfirst, bgcolor=white, pad=0.25, fontname="Microsoft YaHei", fontsize=10];'
NODE_ATTR = 'node [fontname="Microsoft YaHei", fontsize=10, color=black, fontcolor=black];'
EDGE_ATTR = 'edge [fontname="Microsoft YaHei", fontsize=8.5, color=black, fontcolor=black];'


def make_icons() -> None:
    ICONS.mkdir(parents=True, exist_ok=True)
    S = 4

    def save(img, w, h, name):
        img.resize((w, h), Image.LANCZOS).save(ICONS / name)

    def line(d, pts, width=3):
        d.line([(x * S, y * S) for x, y in pts], fill=(0, 0, 0, 255), width=width * S, joint="curve")

    # 参与者（UML Actor）：细长留白在下方供文字标签使用
    W, H = 120, 220
    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    d.ellipse((42 * S, 8 * S, 78 * S, 44 * S), outline=(0, 0, 0, 255), width=3 * S)
    line(d, [(60, 44), (60, 100)]); line(d, [(25, 65), (95, 65)])
    line(d, [(60, 100), (30, 145)]); line(d, [(60, 100), (90, 145)])
    save(img, W, H, "actor.png")

    # 边界对象 Boundary：圆 + 左侧竖线
    W, H = 160, 240
    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    d.ellipse((42 * S, 8 * S, 122 * S, 88 * S), outline=(0, 0, 0, 255), width=3 * S)
    line(d, [(38, 2), (38, 98)])
    save(img, W, H, "boundary.png")

    # 控制对象 Control：圆 + 顶部箭头
    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    d.ellipse((36 * S, 38 * S, 116 * S, 118 * S), outline=(0, 0, 0, 255), width=3 * S)
    line(d, [(76, 38), (76, 14), (112, 14), (98, 4)])
    line(d, [(112, 14), (98, 24)])
    save(img, W, H, "control.png")

    # 实体对象 Entity：圆 + 下方横线
    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0)); d = ImageDraw.Draw(img)
    d.ellipse((36 * S, 18 * S, 116 * S, 98 * S), outline=(0, 0, 0, 255), width=3 * S)
    line(d, [(26, 112), (126, 112)])
    save(img, W, H, "entity.png")


def render(dot_path: Path, neato: str, dpi: int = 160) -> None:
    png = dot_path.with_suffix(".png")
    result = subprocess.run([neato, "-n2", f"-Gdpi={dpi}", "-Tpng", dot_path.name, "-o", png.name],
                            cwd=BASE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"render failed {dot_path.name}: {result.stdout}")
    print("rendered", png.name, png.stat().st_size)


def write_dot(name: str, graph_name: str, body: str, kind: str = "graph") -> Path:
    path = BASE / name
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
    return f'  {name} [shape={shape}, pos="{x},{y}!", label="{label}"{extra}];'


def html_n(name, shape, x, y, label_html, **attrs):
    extra = "".join(f", {k}={json.dumps(v, ensure_ascii=False)}" for k, v in attrs.items())
    return f'  {name} [shape={shape}, pos="{x},{y}!", label=<{label_html}>{extra}];'


def icon_n(name, icon, x, y, label, width=1.0, height=1.75, fontsize=9.5):
    # 白底 HTML 标签：即使直线经过标签区域，也不会压住文字
    text = html.escape(label).replace("\n", "<BR/>")
    label_html = (f'<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0" BGCOLOR="white">'
                  f'<TR><TD><FONT POINT-SIZE="{fontsize}">{text}</FONT></TD></TR></TABLE>>')
    return (f'  {name} [shape=none, image="icons/{icon}.png", label={label_html}, labelloc=b, imagepos=tc, '
            f'width={width}, height={height}, fixedsize=true, pos="{x},{y}!"];')


def e(a, b, label=None, style=None, arrowhead=None, dir=None, dashed=False, tail=None, head=None):
    opts = []
    if label:
        opts.append(f"label={json.dumps(label, ensure_ascii=False)}")
    if dashed or style == "dashed":
        opts.append("style=dashed")
    if arrowhead:
        opts.append(f"arrowhead={arrowhead}")
    if dir:
        opts.append(f"dir={dir}")
    if tail:
        opts.append(f"taillabel={json.dumps(tail, ensure_ascii=False)}")
    if head:
        opts.append(f"headlabel={json.dumps(head, ensure_ascii=False)}")
    return f"  {a} -- {b} [{', '.join(opts)}];"


def e_dir(a, b, label=None, dashed=False, arrowhead="open", dir="forward"):
    opts = []
    if label:
        opts.append(f"label={json.dumps(label, ensure_ascii=False)}")
    if dashed:
        opts.append("style=dashed")
    if arrowhead:
        opts.append(f"arrowhead={arrowhead}")
    if dir:
        opts.append(f"dir={dir}")
    return f"  {a} -> {b} [{', '.join(opts)}];"


# ---------------------------------------------------------------------------
# 01 ⑥ 用例图（标准 UML：参与者小人、系统边界矩形、用例椭圆、直线）
# ---------------------------------------------------------------------------
def diagram_01():
    parts = []
    parts += [
        '  boundary [shape=box, style=dashed, color=black, label="⑥ 预约、排队与到站管理系统边界", labelloc=t, '
        'width=8.4, height=7.0, fixedsize=true, pos="720,330!"];',
        icon_n("driver", "actor", 120, 450, "车主用户", width=0.95, height=1.75),
        icon_n("ops", "actor", 120, 190, "场站运维人员", width=0.95, height=1.75),
        icon_n("tx", "actor", 1250, 150, "B 充电订单模块", width=0.95, height=1.75),
        icon_n("admin", "actor", 1250, 470, "平台运营管理员", width=0.95, height=1.75),
    ]
    use_cases = {
        "uc_create": (560, 560, "创建预约"), "uc_reschedule": (880, 560, "改约"),
        "uc_cancel": (560, 455, "取消预约"), "uc_queue": (880, 455, "现场排队入队"),
        "uc_arrive": (560, 350, "到站核验"), "uc_call": (880, 350, "叫下一号"),
        "uc_occupy": (560, 245, "车位占用/释放"), "uc_query": (880, 245, "查询预约/排队/占用"),
        "uc_consume": (880, 140, "消费预约/排队资格"),
    }
    for key, (x, y, label) in use_cases.items():
        parts.append(n(key, "ellipse", x, y, label, style="filled", fillcolor="white"))
    for uc in ["uc_create", "uc_cancel", "uc_reschedule", "uc_queue", "uc_arrive", "uc_query"]:
        parts.append(e_dir("driver", uc, dir="none", arrowhead=None))
    for uc in ["uc_call", "uc_arrive", "uc_occupy", "uc_query"]:
        parts.append(e_dir("ops", uc, dir="none", arrowhead=None))
    parts.append(e_dir("admin", "uc_query", dir="none", arrowhead=None))
    parts.append(e_dir("tx", "uc_consume", dir="none", arrowhead=None))
    parts.append(e_dir("uc_arrive", "uc_occupy", label="«include»\n核验即占位", dashed=True))
    parts.append(e_dir("uc_consume", "uc_arrive", label="«extend»\n开单时消费", dashed=True))
    parts.append(e_dir("uc_queue", "uc_call", label="«include»", dashed=True))
    return write_dot("01_⑥预约排队_用例图.dot", "use_case_reservation", "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# 02 ⑧ 用例图
# ---------------------------------------------------------------------------
def diagram_02():
    parts = [
        '  boundary [shape=box, style=dashed, color=black, label="⑧ 场站服务公告与通知系统边界", labelloc=t, '
        'width=8.4, height=8.0, fixedsize=true, pos="720,360!"];',
        icon_n("ops", "actor", 120, 560, "场站运维人员", width=0.95, height=1.75),
        icon_n("admin", "actor", 120, 360, "平台运营管理员", width=0.95, height=1.75),
        icon_n("driver", "actor", 120, 150, "车主用户", width=0.95, height=1.75),
        icon_n("plan", "actor", 1250, 560, "共享停运计划\n（B/C）", width=0.95, height=1.75),
        icon_n("channel", "actor", 1250, 220, "通知渠道", width=0.95, height=1.75),
    ]
    use_cases = {
        "uc_create": (560, 600, "创建公告草稿"), "uc_edit": (880, 600, "修改公告"),
        "uc_publish": (560, 490, "发布公告"), "uc_withdraw": (880, 490, "撤回公告"),
        "uc_revision": (560, 380, "保留版本快照"), "uc_recipient": (880, 380, "生成定向接收人"),
        "uc_send": (560, 270, "发送通知"), "uc_expire": (880, 270, "公告自动过期"),
        "uc_view": (560, 160, "查看公开公告"), "uc_stats": (880, 160, "查看送达/阅读统计"),
    }
    for key, (x, y, label) in use_cases.items():
        parts.append(n(key, "ellipse", x, y, label, style="filled", fillcolor="white"))
    parts.append(e_dir("ops", "uc_create", dir="none", arrowhead=None))
    for uc in ["uc_create", "uc_edit", "uc_publish", "uc_withdraw", "uc_stats"]:
        parts.append(e_dir("admin", uc, dir="none", arrowhead=None))
    parts.append(e_dir("driver", "uc_view", dir="none", arrowhead=None))
    parts.append(e_dir("plan", "uc_recipient", label="提供停运范围", dir="none", arrowhead=None))
    parts.append(e_dir("uc_send", "channel", label="投递通知", dir="none", arrowhead=None))
    parts.append(e_dir("uc_publish", "uc_revision", label="«include»", dashed=True))
    parts.append(e_dir("uc_publish", "uc_recipient", label="«include»\n仅定向停运公告", dashed=True))
    parts.append(e_dir("uc_recipient", "uc_send", label="«include»", dashed=True))
    return write_dot("02_⑧公告通知_用例图.dot", "use_case_notice", "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# 03 ⑥ 鲁棒图（标准 Boundary/Control/Entity 图标，全部直线，不压文字）
# ---------------------------------------------------------------------------
def diagram_03():
    parts = []
    boundary = [
        ("b_booking", 130, 560, "车主预约界面"), ("b_checkin", 130, 410, "到站核验界面"),
        ("b_board", 130, 260, "场站叫号看板"), ("b_release", 130, 110, "车位释放界面"),
    ]
    controls = [
        ("c_res", 520, 560, "预约控制器\n创建/取消/改约/换枪"),
        ("c_checkin", 520, 410, "到站核验控制器\n窗口/设备/车位校验"),
        ("c_queue", 520, 260, "叫号控制器\n优先级/超时"),
        ("c_occ", 520, 110, "车位占用控制器\n入位/释放"),
    ]
    entities = [
        ("e_res", 960, 640, "预约\ncharging_reservation"),
        ("e_queue", 960, 490, "现场排队\nqueue_record"),
        ("e_checkin", 960, 340, "到站核验\narrival_checkin"),
        ("e_occ", 960, 190, "车位占用\nparking_occupancy"),
        ("e_party", 1260, 640, "用户/车辆\nuser/vehicle"),
        ("e_facility", 1260, 490, "设施与营业时间\nstation/charging_gun"),
        ("e_outage", 1260, 340, "停运计划\nequipment_outage_plan"),
        ("e_order", 1260, 190, "充电订单\ncharging_order（B）"),
    ]
    for name, x, y, label in boundary:
        parts.append(icon_n(name, "boundary", x, y, label, width=1.2, height=1.7))
    for name, x, y, label in controls:
        parts.append(icon_n(name, "control", x, y, label, width=1.25, height=1.7))
    for name, x, y, label in entities:
        parts.append(icon_n(name, "entity", x, y, label, width=1.35, height=1.7, fontsize=8.8))
    edges = [
        ("b_booking", "c_res"), ("b_checkin", "c_checkin"), ("b_board", "c_queue"), ("b_release", "c_occ"),
        ("c_res", "e_res"), ("c_res", "e_party"), ("c_res", "e_facility"), ("c_res", "e_outage"),
        ("c_checkin", "e_res"), ("c_checkin", "e_queue"), ("c_checkin", "e_checkin"),
        ("c_checkin", "e_occ"), ("c_checkin", "e_order"), ("c_queue", "e_queue"),
        ("c_occ", "e_occ"), ("c_occ", "e_order"),
    ]
    for a, b in edges:
        parts.append(e_dir(a, b))
    # 仅保留少量必要文字说明，避免直线与标签重叠
    parts.append('  note [shape=plaintext, pos="1040,-30!", fontsize=9, label="说明：边界对象接收输入；控制对象完成校验与业务规则；实体对象持久化预约/排队/核验/占用数据。"];')
    return write_dot("03_⑥预约到站_鲁棒图.dot", "robustness_reservation", "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# 04 ⑧ 鲁棒图
# ---------------------------------------------------------------------------
def diagram_04():
    parts = []
    boundary = [
        ("b_admin", 130, 560, "公告管理界面"), ("b_driver", 130, 400, "车主公告列表"),
        ("b_channel", 130, 240, "通知渠道适配器"),
    ]
    controls = [
        ("c_notice", 520, 560, "公告控制器\n创建/修改/发布/撤回"),
        ("c_recipient", 520, 400, "接收人生成器\n按停运范围筛选"),
        ("c_notify", 520, 240, "通知控制器\n发送/失败/阅读"),
        ("c_query", 520, 90, "公告查询与统计控制器"),
        ("c_expire", 520, -50, "过期批处理控制器"),
    ]
    entities = [
        ("e_notice", 960, 620, "公告\nstation_notice"),
        ("e_revision", 960, 470, "版本快照\nnotice_revision"),
        ("e_recipient", 960, 320, "接收对象\nnotice_recipient"),
        ("e_notification", 960, 170, "通知记录\nnotification_record"),
        ("e_outage", 1260, 620, "停运计划\nequipment_outage_plan"),
        ("e_admission", 1260, 470, "受影响资格\ncharging_reservation\nqueue_record"),
        ("e_party", 1260, 320, "用户/车辆\nuser/vehicle"),
    ]
    for name, x, y, label in boundary:
        parts.append(icon_n(name, "boundary", x, y, label, width=1.2, height=1.7))
    for name, x, y, label in controls:
        parts.append(icon_n(name, "control", x, y, label, width=1.25, height=1.7))
    for name, x, y, label in entities:
        parts.append(icon_n(name, "entity", x, y, label, width=1.35, height=1.7, fontsize=8.8))
    edges = [
        ("b_admin", "c_notice"), ("c_notice", "e_notice"), ("c_notice", "e_revision"),
        ("c_notice", "c_recipient"), ("c_recipient", "e_outage"), ("c_recipient", "e_admission"),
        ("c_recipient", "e_recipient"), ("c_recipient", "c_notify"), ("c_notify", "e_notification"),
        ("c_notify", "b_channel"), ("b_driver", "c_query"), ("c_query", "e_notice"),
        ("c_query", "e_notification"), ("e_recipient", "e_party"), ("c_expire", "e_notice"),
        ("c_expire", "e_revision"),
    ]
    for a, b in edges:
        parts.append(e_dir(a, b))
    parts.append('  note [shape=plaintext, pos="1000,-80!", fontsize=9, label="说明：公告控制器维护公告状态机并留版本；接收人生成器按共享停运计划筛选受影响资格；通知控制器更新发送/失败/阅读状态。"];')
    return write_dot("04_⑧公告通知_鲁棒图.dot", "robustness_notice", "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# Chen ER helpers
# ---------------------------------------------------------------------------
def chen_attr(name, x, y, label, pk=False):
    if pk:
        return html_n(name, "ellipse", x, y, f"<U>{label}</U>", style="filled", fillcolor="white", fontsize="9")
    return n(name, "ellipse", x, y, label, style="filled", fillcolor="white", fontsize="9")


def chen_entity(name, x, y, label):
    return n(name, "box", x, y, label, style="filled", fillcolor="white", fontsize="9.5")


def chen_rel(name, x, y, label):
    return n(name, "diamond", x, y, label, style="filled", fillcolor="white", fontsize="9")


def chen_edges(ent_a, rel, ent_b, ca, cb):
    return [
        f"  {ent_a} -- {rel} [taillabel={json.dumps(ca, ensure_ascii=False)}, labeldistance=1.8, labelangle=25];",
        f"  {rel} -- {ent_b} [headlabel={json.dumps(cb, ensure_ascii=False)}, labeldistance=1.8, labelangle=25];",
    ]


# ---------------------------------------------------------------------------
# 05 ⑥ 局部 E-R 图（Chen 表示法：矩形实体、椭圆属性、菱形联系、直线、1/m/n）
# ---------------------------------------------------------------------------
def diagram_05():
    parts = []
    # 顶部外部实体：用户、车辆、充电枪
    parts += [
        chen_entity("user", 200, 1200, "用户 user"), chen_attr("a_user_id", 200, 1340, "user_id", pk=True),
        chen_entity("vehicle", 470, 1200, "车辆 vehicle"), chen_attr("a_vehicle_id", 470, 1340, "vehicle_id", pk=True),
        chen_entity("gun", 740, 1200, "充电枪 charging_gun"), chen_attr("a_gun_id", 740, 1340, "gun_id", pk=True),
        chen_rel("r_create", 350, 1020, "创建"), chen_rel("r_use", 590, 1020, "使用"), chen_rel("r_gun_res", 830, 1020, "预约"),
        # 核心实体：预约
        chen_entity("reservation", 950, 780, "预约 charging_reservation"),
        chen_attr("a_res_id", 790, 945, "reservation_id", pk=True),
        chen_attr("a_starts", 950, 1010, "starts_at"),
        chen_attr("a_ends", 1070, 930, "ends_at"),
        chen_attr("a_status", 1190, 930, "status"),
        # 核验与占用
        chen_rel("r_checkin_res", 1150, 780, "到站核验"),
        chen_entity("checkin", 1350, 780, "到站核验 arrival_checkin"),
        chen_attr("a_checkin_id", 1350, 930, "checkin_id", pk=True),
        chen_attr("a_checked_at", 1350, 1030, "checked_in_at"),
        chen_attr("a_method", 1530, 930, "checkin_method"),
        chen_rel("r_make_occ", 1570, 780, "生成占用"),
        chen_entity("occupancy", 1800, 780, "车位占用 parking_occupancy"),
        chen_attr("a_occ_id", 1800, 930, "occupancy_id", pk=True),
        chen_attr("a_occ_at", 1800, 1030, "occupied_at"),
        chen_attr("a_release", 1980, 930, "released_at"),
        chen_rel("r_space_occ", 2040, 780, "占用"),
        chen_entity("space", 2270, 780, "车位 parking_space"),
        chen_attr("a_space_id", 2270, 930, "parking_space_id", pk=True),
        # 现场排队、场站
        chen_entity("station", 160, 220, "场站 station"), chen_attr("a_station_id", 160, 70, "station_id", pk=True),
        chen_rel("r_station_queue", 410, 220, "排队"),
        chen_entity("queue", 750, 220, "现场排队 queue_record"),
        chen_attr("a_queue_id", 640, 70, "queue_id", pk=True),
        chen_attr("a_ticket", 760, 70, "ticket_no"),
        chen_attr("a_q_status", 880, 70, "status"),
        chen_attr("a_call_exp", 1010, 70, "call_expires_at"),
        # 状态历史
        chen_entity("reslog", 200, 780, "预约状态历史\nreservation_status_log"),
        chen_attr("a_reslog_id", 200, 640, "log_id", pk=True),
        chen_attr("a_reslog_new", 200, 920, "new_status"),
        chen_rel("r_res_log", 570, 780, "状态留痕"),
        chen_entity("queuelog", 1420, 220, "排队状态历史\nqueue_status_log"),
        chen_attr("a_qlog_id", 1420, 360, "log_id", pk=True),
        chen_attr("a_qlog_new", 1420, 80, "new_status"),
        chen_rel("r_queue_log", 1090, 220, "状态留痕"),
        chen_rel("r_checkin_q", 1050, 500, "到站核验"),
    ]
    parts += chen_edges("user", "r_create", "reservation", "1", "m")
    parts += chen_edges("vehicle", "r_use", "reservation", "1", "m")
    parts += chen_edges("gun", "r_gun_res", "reservation", "1", "m")
    parts += chen_edges("reservation", "r_checkin_res", "checkin", "1", "1")
    parts += chen_edges("checkin", "r_make_occ", "occupancy", "1", "1")
    parts += chen_edges("space", "r_space_occ", "occupancy", "1", "m")
    parts += chen_edges("station", "r_station_queue", "queue", "1", "m")
    parts += chen_edges("reslog", "r_res_log", "reservation", "1", "m")
    parts += chen_edges("queue", "r_checkin_q", "checkin", "1", "1")
    parts += chen_edges("queue", "r_queue_log", "queuelog", "1", "m")
    attr_links = {
        "user": ["a_user_id"], "vehicle": ["a_vehicle_id"], "gun": ["a_gun_id"],
        "reservation": ["a_res_id", "a_starts", "a_ends", "a_status"],
        "checkin": ["a_checkin_id", "a_checked_at", "a_method"],
        "occupancy": ["a_occ_id", "a_occ_at", "a_release"],
        "space": ["a_space_id"], "station": ["a_station_id"],
        "queue": ["a_queue_id", "a_ticket", "a_q_status", "a_call_exp"],
        "reslog": ["a_reslog_id", "a_reslog_new"], "queuelog": ["a_qlog_id", "a_qlog_new"],
    }
    for ent, attrs in attr_links.items():
        for attr in attrs:
            parts.append(f"  {ent} -- {attr};")
    parts.append('  note [shape=plaintext, pos="1450,-140!", fontsize=8.5, label="注：现场排队还引用用户 user / 车辆 vehicle / 充电枪 charging_gun；预约与排队的 consumed_order_id 引用 B 的充电订单 charging_order 并消费资格（逻辑外键）。"];')
    comment = """  // 字段完整映射（用于数据字典/材料核对，图中按 Chen 规范仅展示主要属性）：
  // charging_reservation: reservation_id,user_id,vehicle_id,gun_id,station_id,starts_at,ends_at,late_grace_minutes,status,consumed_order_id
  // reservation_status_log: log_id,reservation_id,old_status,new_status,changed_at
  // queue_record: queue_id,station_id,user_id,vehicle_id,gun_id,ticket_no,queue_date,priority_class,priority_score,status,call_expires_at,consumed_order_id
  // queue_status_log: log_id,queue_id,old_status,new_status,changed_at
  // arrival_checkin: checkin_id,reservation_id,queue_id,user_id,vehicle_id,station_id,gun_id,parking_space_id,checked_in_at,checkin_method
  // parking_occupancy: occupancy_id,checkin_id,parking_space_id,station_id,gun_id,user_id,vehicle_id,occupied_at,released_at,release_reason,active_space_id,active_vehicle_id
  // charging_order: order_id,channel,admission_id,user_id,vehicle_id,gun_id,state
  // equipment_outage_plan: outage_plan_id,station_id,gun_id,starts_at,ends_at,reason,status"""
    return write_dot("05_⑥预约排队_局部ER图.dot", "er_reservation", "\n".join(parts + [comment]), kind="graph")


# ---------------------------------------------------------------------------
# 06 ⑧ 局部 E-R 图（Chen 表示法）
# ---------------------------------------------------------------------------
def diagram_06():
    parts = [
        chen_entity("station", 160, 850, "场站 station"), chen_attr("a_station_id", 160, 990, "station_id", pk=True),
        chen_entity("outage", 160, 1150, "停运计划 equipment_outage_plan"), chen_attr("a_outage_id", 160, 1290, "outage_plan_id", pk=True),
        chen_rel("r_link_outage", 460, 900, "关联停运"), chen_rel("r_pub", 460, 750, "发布"),
        chen_entity("notice", 800, 650, "公告 station_notice"),
        chen_attr("a_notice_id", 620, 820, "notice_id", pk=True),
        chen_attr("a_notice_type", 740, 930, "notice_type"),
        chen_attr("a_notice_status", 860, 820, "status"),
        chen_attr("a_recovery", 980, 930, "recovery_of_notice_id"),
        chen_rel("r_rev", 1100, 875, "版本留痕"),
        chen_entity("revision", 1400, 1100, "版本快照 notice_revision"),
        chen_attr("a_rev_id", 1290, 1240, "revision_id", pk=True),
        chen_attr("a_rev_no", 1400, 1270, "revision_no"),
        chen_attr("a_rev_action", 1510, 1240, "action"),
        chen_rel("r_rec", 1100, 650, "生成接收人"),
        chen_entity("recipient", 1400, 650, "接收对象 notice_recipient"),
        chen_attr("a_recip_id", 1300, 800, "recipient_id", pk=True),
        chen_attr("a_recip_reason", 1400, 820, "recipient_reason"),
        chen_attr("a_recip_created", 1510, 800, "created_at"),
        chen_rel("r_notify", 1675, 650, "投递"),
        chen_entity("notification", 1950, 650, "通知记录 notification_record"),
        chen_attr("a_notif_id", 1850, 800, "notification_id", pk=True),
        chen_attr("a_notif_chan", 1950, 820, "channel"),
        chen_attr("a_notif_status", 2060, 800, "status"),
        chen_entity("user", 120, 350, "用户 user"), chen_attr("a_user_id", 120, 490, "user_id", pk=True),
        chen_rel("r_user_rec", 760, 500, "接收"),
        chen_entity("reservation", 1050, 100, "预约 charging_reservation"), chen_attr("a_res_id", 920, 100, "reservation_id", pk=True),
        chen_rel("r_res_rec", 1225, 375, "关联预约"),
        chen_entity("queue", 1550, 100, "排队 queue_record"), chen_attr("a_queue_id", 1680, 100, "queue_id", pk=True),
        chen_rel("r_queue_rec", 1475, 375, "关联排队"),
    ]
    parts += chen_edges("station", "r_pub", "notice", "1", "m")
    parts += chen_edges("outage", "r_link_outage", "notice", "1", "m")
    parts += chen_edges("notice", "r_rev", "revision", "1", "m")
    parts += chen_edges("notice", "r_rec", "recipient", "1", "m")
    parts += chen_edges("recipient", "r_notify", "notification", "1", "n")
    parts += chen_edges("user", "r_user_rec", "recipient", "1", "m")
    parts += chen_edges("reservation", "r_res_rec", "recipient", "1", "m")
    parts += chen_edges("queue", "r_queue_rec", "recipient", "1", "m")
    attr_links = {
        "station": ["a_station_id"], "outage": ["a_outage_id"],
        "notice": ["a_notice_id", "a_notice_type", "a_notice_status", "a_recovery"],
        "revision": ["a_rev_id", "a_rev_no", "a_rev_action"],
        "recipient": ["a_recip_id", "a_recip_reason", "a_recip_created"],
        "notification": ["a_notif_id", "a_notif_chan", "a_notif_status"],
        "user": ["a_user_id"], "reservation": ["a_res_id"], "queue": ["a_queue_id"],
    }
    for ent, attrs in attr_links.items():
        for attr in attrs:
            parts.append(f"  {ent} -- {attr};")
    parts.append('  note [shape=plaintext, pos="1200,-80!", fontsize=8.5, label="注：接收对象还可快照关联车辆 vehicle；station_notice.recovery_of_notice_id 为自参照外码，同一原公告最多恢复一次。"];')
    comment = """  // 字段完整映射（用于数据字典/材料核对，图中按 Chen 规范仅展示主要属性）：
  // station_notice: notice_id,station_id,notice_type,severity,title,content,status,effective_from,effective_to,published_at,withdrawn_at,created_by,updated_by,related_outage_plan_id,recovery_of_notice_id,created_at,updated_at
  // notice_revision: revision_id,notice_id,revision_no,action,title,content,changed_at,changed_by
  // notice_recipient: recipient_id,notice_id,user_id,vehicle_id,reservation_id,queue_id,recipient_reason,created_at
  // notification_record: notification_id,recipient_id,channel,status,sent_at,read_at,failure_reason,retry_count,provider_message_id,created_at,updated_at
  // station: station_id,name,status,opens_minute,closes_minute
  // equipment_outage_plan: outage_plan_id,station_id,gun_id,starts_at,ends_at,reason,status
  // user: user_id; vehicle: vehicle_id,user_id; charging_reservation: reservation_id; queue_record: queue_id"""
    return write_dot("06_⑧公告通知_局部ER图.dot", "er_notice", "\n".join(parts + [comment]), kind="graph")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graphviz-dir", type=Path, default=None)
    parser.add_argument("--dpi", type=int, default=160)
    args = parser.parse_args()
    if args.graphviz_dir:
        neato = args.graphviz_dir / ("neato.exe" if (args.graphviz_dir / "neato.exe").exists() else "neato")
    else:
        neato = shutil.which("neato") or r"D:/Database2026/tools/Graphviz-10.0.1-win64/bin/neato.exe"
    make_icons()
    for fn, renderer in [(diagram_01, True), (diagram_02, True), (diagram_03, True), (diagram_04, True),
                         (diagram_05, False), (diagram_06, False)]:
        path = fn()
        render(path, str(neato), args.dpi)
        # ER 图用 neato -n2 固定坐标渲染（写的是 graph 无向图，neato 支持）


if __name__ == "__main__":
    main()

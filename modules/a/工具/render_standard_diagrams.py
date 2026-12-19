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
GRAPH_ATTR = 'graph [splines=line, outputorder=edgesfirst, bgcolor=white, pad=0.32, fontname="Microsoft YaHei", fontsize=11];'
NODE_ATTR = 'node [fontname="Microsoft YaHei", fontsize=10, color=black, fontcolor=black];'
EDGE_ATTR = 'edge [fontname="Microsoft YaHei", fontsize=13, color=black, fontcolor=black];'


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
# 01 ⑥ 用例图（标准 UML：小人参与者、系统边界矩形、椭圆用例、全部直线）
# ---------------------------------------------------------------------------
def diagram_01():
    parts = [
        '  title [shape=plaintext, pos="405,628!", fontsize=14, label="⑥ 预约、排队与到站管理系统"];',
        '  boundary [shape=box, style=dashed, color=black, label="", width=4.4, height=6.7, fixedsize=true, pos="405,360!"];',
        icon_n("driver", "actor", 132, 465, "车主用户", width=0.78, height=1.45, fontsize=13.5),
        icon_n("ops", "actor", 132, 285, "场站运维人员", width=0.78, height=1.45, fontsize=13.5),
        icon_n("admin", "actor", 668, 225, "平台运营管理员", width=0.78, height=1.45, fontsize=13.5),
        icon_n("tx", "actor", 668, 95, "B 充电订单模块", width=0.78, height=1.45, fontsize=13.5),
    ]
    use_cases = {
        "uc_create": (405, 565, "创建预约"), "uc_reschedule": (405, 515, "改约"),
        "uc_cancel": (405, 465, "取消预约"), "uc_queue": (405, 415, "现场排队入队"),
        "uc_arrive": (405, 365, "到站核验"), "uc_occupy": (405, 305, "车位占用/释放"),
        "uc_call": (405, 255, "叫下一号"), "uc_query": (405, 205, "查询预约/排队/占用"),
        "uc_consume": (405, 155, "消费预约/排队资格"),
    }
    for key, (x, y, label) in use_cases.items():
        parts.append(n(key, "ellipse", x, y, label, style="filled", fillcolor="white", fontsize="14"))
    for uc in ["uc_create", "uc_reschedule", "uc_cancel", "uc_queue", "uc_arrive"]:
        parts.append(e_dir("driver", uc, dir="none", arrowhead=None))
    for uc in ["uc_arrive", "uc_occupy", "uc_call", "uc_query"]:
        parts.append(e_dir("ops", uc, dir="none", arrowhead=None))
    parts.append(e_dir("admin", "uc_query", dir="none", arrowhead=None))
    parts.append(e_dir("tx", "uc_consume", dir="none", arrowhead=None))
    parts.append('  uc_arrive -> uc_occupy [style=dashed, arrowhead=open];')
    parts.append(n("inc_label", "plaintext", 470, 335, "«include»", fontsize="11.5"))
    return write_dot("01_⑥预约排队_用例图.dot", "use_case_reservation", "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# 02 ⑧ 用例图
# ---------------------------------------------------------------------------
def diagram_02():
    parts = [
        '  title [shape=plaintext, pos="405,652!", fontsize=14, label="⑧ 场站服务公告与通知系统"];',
        '  boundary [shape=box, style=dashed, color=black, label="", width=4.4, height=7.15, fixedsize=true, pos="405,368!"];',
        icon_n("ops", "actor", 132, 560, "场站运维人员", width=0.78, height=1.45, fontsize=13.5),
        icon_n("admin", "actor", 132, 385, "平台运营管理员", width=0.78, height=1.45, fontsize=13.5),
        icon_n("driver", "actor", 132, 150, "车主用户", width=0.78, height=1.45, fontsize=13.5),
        icon_n("plan", "actor", 668, 320, "共享停运计划\n（B/C）", width=0.78, height=1.45, fontsize=13.5),
        icon_n("channel", "actor", 668, 185, "通知渠道", width=0.78, height=1.45, fontsize=13.5),
        icon_n("timer", "actor", 668, 55, "系统定时任务", width=0.78, height=1.45, fontsize=13.5),
    ]
    use_cases = {
        "uc_create": (405, 590, "创建公告草稿"), "uc_edit": (405, 542, "修改公告"),
        "uc_publish": (405, 494, "发布公告"), "uc_revision": (405, 430, "保留版本快照"),
        "uc_withdraw": (405, 382, "撤回公告"), "uc_stats": (405, 334, "查看送达/阅读统计"),
        "uc_recipient": (405, 286, "生成定向接收人"), "uc_send": (405, 238, "发送通知"),
        "uc_view": (405, 190, "查看公开公告"), "uc_expire": (405, 142, "公告自动过期"),
    }
    for key, (x, y, label) in use_cases.items():
        parts.append(n(key, "ellipse", x, y, label, style="filled", fillcolor="white", fontsize="14"))
    parts.append(e_dir("ops", "uc_create", dir="none", arrowhead=None))
    for uc in ["uc_edit", "uc_publish", "uc_withdraw", "uc_stats"]:
        parts.append(e_dir("admin", uc, dir="none", arrowhead=None))
    parts.append(e_dir("driver", "uc_view", dir="none", arrowhead=None))
    parts.append(e_dir("plan", "uc_recipient", dir="none", arrowhead=None))
    parts.append(e_dir("uc_send", "channel", dir="none", arrowhead=None))
    parts.append(e_dir("timer", "uc_expire", dir="none", arrowhead=None))
    parts.append('  uc_publish -> uc_revision [style=dashed, arrowhead=open];')
    parts.append(n("inc_label", "plaintext", 470, 462, "«include»", fontsize="11.5"))
    return write_dot("02_⑧公告通知_用例图.dot", "use_case_notice", "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# 03 ⑥ 鲁棒图（四行对齐、紧凑、全部直线、无箭头关联）
# ---------------------------------------------------------------------------
def diagram_03():
    parts = []
    rows = [
        ("b_booking", "c_res", "e_res", 450, "车主预约界面", "预约控制器\n创建/取消/改约", "预约"),
        ("b_checkin", "c_checkin", "e_checkin", 330, "到站核验界面", "到站核验控制器\n窗口/设备/车位", "到站核验"),
        ("b_board", "c_queue", "e_queue", 210, "场站叫号看板", "叫号控制器\n优先级/超时", "现场排队"),
        ("b_release", "c_occ", "e_occ", 90, "车位释放界面", "车位占用控制器\n入位/释放", "车位占用"),
    ]
    for b, c, e, y, bl, cl, el in rows:
        parts.append(icon_n(b, "boundary", 70, y, bl, width=1.0, height=1.35, fontsize=12))
        parts.append(icon_n(c, "control", 280, y, cl, width=1.1, height=1.35, fontsize=12))
        parts.append(icon_n(e, "entity", 500, y, el, width=1.25, height=1.35, fontsize=11.5))
        parts.append(e_dir(b, c, dir="none", arrowhead=None))
        parts.append(e_dir(c, e, dir="none", arrowhead=None))
    parts.append(e_dir("c_checkin", "e_res", dir="none", arrowhead=None))
    parts.append(e_dir("c_checkin", "e_queue", dir="none", arrowhead=None))
    parts.append('  note [shape=plaintext, pos="290,10!", fontsize=10.5, label="说明：边界对象接收输入；控制对象完成校验与业务规则；\n实体对象持久化业务数据。控制对象另校验外部实体（见设计说明）。"];')
    return write_dot("03_⑥预约到站_鲁棒图.dot", "robustness_reservation", "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# 04 ⑧ 鲁棒图（紧凑、全部直线、无箭头关联）
# ---------------------------------------------------------------------------
def diagram_04():
    parts = [
        icon_n("b_admin", "boundary", 70, 450, "公告管理界面", width=1.0, height=1.35, fontsize=12),
        icon_n("c_notice", "control", 280, 450, "公告控制器\n创建/修改/发布/撤回", width=1.15, height=1.35, fontsize=12),
        icon_n("e_notice", "entity", 500, 450, "公告", width=1.25, height=1.35, fontsize=11.5),
        icon_n("c_expire", "control", 360, 330, "过期批处理控制器", width=1.2, height=1.35, fontsize=12),
        icon_n("e_revision", "entity", 500, 330, "版本快照", width=1.25, height=1.35, fontsize=11.5),
        icon_n("c_recipient", "control", 280, 210, "接收人生成器\n按停运范围筛选", width=1.15, height=1.35, fontsize=12),
        icon_n("e_recipient", "entity", 500, 210, "接收对象", width=1.25, height=1.35, fontsize=11.5),
        icon_n("b_channel", "boundary", 70, 90, "通知渠道适配器", width=1.0, height=1.35, fontsize=12),
        icon_n("c_notify", "control", 280, 90, "通知控制器\n发送/失败/阅读", width=1.15, height=1.35, fontsize=12),
        icon_n("e_notification", "entity", 500, 90, "通知记录", width=1.25, height=1.35, fontsize=11.5),
    ]
    pairs = [
        ("b_admin", "c_notice"), ("c_notice", "e_notice"), ("c_notice", "e_revision"),
        ("c_expire", "e_revision"), ("c_notice", "c_recipient"), ("c_recipient", "e_recipient"),
        ("c_recipient", "c_notify"), ("c_notify", "e_notification"), ("c_notify", "b_channel"),
    ]
    for a, b in pairs:
        parts.append(e_dir(a, b, dir="none", arrowhead=None))
    parts.append('  note [shape=plaintext, pos="290,10!", fontsize=10.5, label="说明：公告控制器维护状态机并留版本；过期批处理置过期并留版本；\n接收人生成器按停运范围筛选；通知控制器更新发送/失败/阅读状态。"];')
    return write_dot("04_⑧公告通知_鲁棒图.dot", "robustness_notice", "\n".join(parts), kind="digraph")


# ---------------------------------------------------------------------------
# Chen ER helpers
# ---------------------------------------------------------------------------
def chen_attr(name, x, y, label, pk=False):
    if pk:
        return html_n(name, "ellipse", x, y, f"<U>{label}</U>", style="filled", fillcolor="white", fontsize="14", margin="0.02,0.02")
    return n(name, "ellipse", x, y, label, style="filled", fillcolor="white", fontsize="14", margin="0.02,0.02")


def chen_entity(name, x, y, label):
    if "\n" in label:
        zh, en = label.split("\n", 1)
        zh_h = html.escape(zh)
        en_h = html.escape(en)
        markup = (f'<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1">'
                  f'<TR><TD><FONT POINT-SIZE="15.5">{zh_h}</FONT></TD></TR>'
                  f'<TR><TD><FONT POINT-SIZE="9">{en_h}</FONT></TD></TR></TABLE>')
        return html_n(name, "box", x, y, markup, style="filled", fillcolor="white", margin="0.04,0.04")
    return n(name, "box", x, y, label, style="filled", fillcolor="white", fontsize="15.5", margin="0.04,0.04")


def chen_rel(name, x, y, label):
    return n(name, "diamond", x, y, label, style="filled", fillcolor="white", fontsize="14", margin="0.02,0.02", height="0.6")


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


# ---------------------------------------------------------------------------
# 05 ⑥ 局部 E-R 图（Chen 表示法，紧凑画布 + 大字号）
# ---------------------------------------------------------------------------
def diagram_05():
    parts = [
        # 左侧外部实体
        chen_entity("user", 80, 715, "用户"), chen_attr("a_user_id", 80, 800, "用户编号", pk=True),
        chen_entity("vehicle", 80, 580, "车辆"), chen_attr("a_vehicle_id", 80, 665, "车辆编号", pk=True),
        chen_entity("gun", 80, 445, "充电枪"), chen_attr("a_gun_id", 80, 530, "充电枪编号", pk=True),
        chen_entity("station", 450, 320, "场站"), chen_attr("a_station_id", 430, 210, "场站编号", pk=True),
        chen_rel("r_create", 205, 630, "创建"), chen_rel("r_use", 205, 570, "使用"), chen_rel("r_gun_res", 205, 490, "指定"),
        chen_rel("r_station_queue", 550, 320, "排队"),
        # 预约及状态历史
        chen_rel("r_res_log", 360, 665, "预约留痕"),
        chen_entity("reslog", 360, 775, "预约状态历史"),
        chen_attr("a_reslog_id", 220, 775, "日志编号", pk=True),
        chen_attr("a_reslog_new", 500, 775, "新状态"),
        chen_entity("reservation", 360, 560, "预约"),
        chen_attr("a_res_id", 255, 452, "预约编号", pk=True),
        chen_attr("a_starts", 362, 445, "开始时间"),
        chen_attr("a_status", 470, 452, "预约状态"),
        # 到站核验
        chen_rel("r_checkin_res", 510, 560, "预约核验"),
        chen_entity("checkin", 665, 560, "到站核验"),
        chen_attr("a_checkin_id", 585, 665, "核验编号", pk=True),
        chen_attr("a_method", 760, 665, "核验方式"),
        # 占用与车位
        chen_rel("r_make_occ", 772, 560, "生成占用"),
        chen_entity("occupancy", 880, 560, "车位占用"),
        chen_attr("a_occ_id", 800, 450, "占用编号", pk=True),
        chen_attr("a_release", 965, 450, "释放时间"),
        chen_rel("r_space_occ", 1000, 560, "占用"),
        chen_entity("space", 1110, 560, "车位"),
        chen_attr("a_space_id", 1110, 450, "车位编号", pk=True),
        # 底部排队与状态历史
        chen_entity("queue", 665, 320, "现场排队"),
        chen_attr("a_queue_id", 550, 210, "排队编号", pk=True),
        chen_attr("a_ticket", 655, 210, "排队号"),
        chen_attr("a_q_status", 745, 210, "排队状态"),
        chen_rel("r_queue_log", 790, 320, "排队留痕"),
        chen_entity("queuelog", 920, 320, "排队状态历史"),
        chen_attr("a_qlog_id", 845, 210, "日志编号", pk=True),
        chen_attr("a_qlog_new", 980, 210, "新状态"),
        chen_rel("r_checkin_q", 665, 440, "排队核验"),
    ]
    parts += chen_edges("user", "r_create", "reservation", "1", None)
    parts += chen_edges("vehicle", "r_use", "reservation", "1", None)
    parts += chen_edges("gun", "r_gun_res", "reservation", "1", None)
    parts += [n("m_create", "plaintext", 305, 600, "m", fontsize="13"),
              n("m_use", "plaintext", 300, 548, "m", fontsize="13"),
              n("m_gun", "plaintext", 310, 518, "m", fontsize="13")]
    parts += chen_edges("reservation", "r_res_log", "reslog", "1", "m")
    parts += chen_edges("reservation", "r_checkin_res", "checkin", "1", "1")
    parts += chen_edges("checkin", "r_make_occ", "occupancy", "1", "1")
    parts += chen_edges("space", "r_space_occ", "occupancy", "1", "m")
    parts += chen_edges("station", "r_station_queue", "queue", "1", "m")
    parts += chen_edges("queue", "r_queue_log", "queuelog", "1", "m")
    parts += chen_edges("queue", "r_checkin_q", "checkin", "1", "1")
    attr_links = {
        "user": ["a_user_id"], "vehicle": ["a_vehicle_id"], "gun": ["a_gun_id"],
        "reslog": ["a_reslog_id", "a_reslog_new"],
        "reservation": ["a_res_id", "a_starts", "a_status"],
        "checkin": ["a_checkin_id", "a_method"],
        "occupancy": ["a_occ_id", "a_release"],
        "space": ["a_space_id"], "station": ["a_station_id"],
        "queue": ["a_queue_id", "a_ticket", "a_q_status"],
        "queuelog": ["a_qlog_id", "a_qlog_new"],
    }
    for ent, attrs in attr_links.items():
        for attr in attrs:
            parts.append(f"  {ent} -- {attr};")
    parts.append('  note [shape=plaintext, pos="480,140!", fontsize=11.5, label="注：其余属性见数据字典；现场排队还引用用户/车辆/充电枪；预约与排队的\n已消费订单编号引用 B 模块充电订单并消费资格（逻辑外码）；局部 E-R 图仅展示主要属性。"];')
    comment = """  // 字段完整映射：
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
# 06 ⑧ 局部 E-R 图（Chen 表示法，紧凑画布 + 大字号）
# ---------------------------------------------------------------------------
def diagram_06():
    parts = [
        chen_entity("station", 75, 700, "场站"), chen_attr("a_station_id", 75, 615, "场站编号", pk=True),
        chen_entity("outage", 75, 825, "停运计划"), chen_attr("a_outage_id", 75, 910, "停运计划编号", pk=True),
        chen_rel("r_pub", 195, 630, "发布"), chen_rel("r_link_outage", 198, 692, "关联停运"),
        chen_entity("notice", 320, 560, "公告"),
        chen_attr("a_notice_id", 130, 475, "公告编号", pk=True),
        chen_attr("a_notice_type", 250, 475, "公告类型"),
        chen_attr("a_notice_status", 370, 475, "公告状态"),
        chen_attr("a_recovery", 520, 475, "恢复原公告编号"),
        chen_rel("r_rev", 320, 675, "版本留痕"),
        chen_entity("revision", 320, 790, "版本快照"),
        chen_attr("a_rev_id", 215, 895, "版本编号", pk=True),
        chen_attr("a_rev_no", 330, 895, "版本号"),
        chen_attr("a_rev_action", 435, 895, "操作"),
        chen_rel("r_rec", 470, 560, "生成接收人"),
        chen_entity("recipient", 630, 560, "接收对象"),
        chen_attr("a_recip_id", 545, 670, "接收对象编号", pk=True),
        chen_attr("a_recip_reason", 710, 670, "接收原因"),
        chen_rel("r_notify", 775, 560, "投递"),
        chen_entity("notification", 920, 560, "通知记录"),
        chen_attr("a_notif_id", 845, 460, "通知编号", pk=True),
        chen_attr("a_notif_chan", 945, 460, "通知渠道"),
        chen_attr("a_notif_status", 1045, 460, "发送状态"),
        chen_entity("user", 630, 330, "用户"), chen_attr("a_user_id", 630, 230, "用户编号", pk=True),
        chen_rel("r_user_rec", 630, 445, "接收"),
        chen_entity("reservation", 460, 240, "预约"), chen_attr("a_res_id", 460, 150, "预约编号", pk=True),
        chen_rel("r_res_rec", 535, 385, "关联预约"),
        chen_entity("queue", 850, 240, "排队"), chen_attr("a_queue_id", 850, 150, "排队编号", pk=True),
        chen_rel("r_queue_rec", 740, 390, "关联排队"),
    ]
    parts += chen_edges("station", "r_pub", "notice", "1", None)
    parts += chen_edges("outage", "r_link_outage", "notice", "1", None)
    parts += chen_edges("notice", "r_rev", "revision", "1", "m")
    parts += chen_edges("notice", "r_rec", "recipient", "1", "m")
    parts += chen_edges("recipient", "r_notify", "notification", "1", "n")
    parts += chen_edges("user", "r_user_rec", "recipient", "1", None)
    parts += chen_edges("reservation", "r_res_rec", "recipient", "1", None)
    parts += chen_edges("queue", "r_queue_rec", "recipient", "1", None)
    parts += [n("m_pub", "plaintext", 270, 575, "m", fontsize="13"),
              n("m_outage", "plaintext", 282, 622, "m", fontsize="13"),
              n("m_user_rec", "plaintext", 642, 505, "m", fontsize="13"),
              n("m_res_rec", "plaintext", 589, 505, "m", fontsize="13"),
              n("m_queue_rec", "plaintext", 677, 505, "m", fontsize="13")]
    attr_links = {
        "station": ["a_station_id"], "outage": ["a_outage_id"],
        "notice": ["a_notice_id", "a_notice_type", "a_notice_status", "a_recovery"],
        "revision": ["a_rev_id", "a_rev_no", "a_rev_action"],
        "recipient": ["a_recip_id", "a_recip_reason"],
        "notification": ["a_notif_id", "a_notif_chan", "a_notif_status"],
        "user": ["a_user_id"], "reservation": ["a_res_id"], "queue": ["a_queue_id"],
    }
    for ent, attrs in attr_links.items():
        for attr in attrs:
            parts.append(f"  {ent} -- {attr};")
    parts.append('  note [shape=plaintext, pos="520,80!", fontsize=11.5, label="注：其余属性见数据字典；接收对象还可快照关联车辆；公告表的恢复原公告编号为\n自参照外码，同一原公告最多恢复一次。"];')
    comment = """  // 字段完整映射：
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
    for fn in (diagram_01, diagram_02, diagram_03, diagram_04):
        path = fn()
        render(path, str(neato), args.dpi)
    # 局部 E-R 图（63 表口径）统一由仓库根目录 tools/render_er_diagrams.py 生成，避免旧版式覆盖
    repo_root = Path(__file__).resolve().parents[3]
    import sys
    if str(repo_root / "tools") not in sys.path:
        sys.path.insert(0, str(repo_root / "tools"))
    import render_er_diagrams as er63
    for key in ("a-reservation", "a-notice"):
        diag = er63.DIAGRAMS[key]()
        er63.render_diagram(diag, str(neato), args.dpi)


if __name__ == "__main__":
    main()

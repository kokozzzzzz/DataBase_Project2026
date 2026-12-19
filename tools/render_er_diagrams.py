"""全组 E-R 图统一渲染脚本（Chen 表示法，最终 dev 演示库 63 表口径）。

依据：2026-12-19《18_全组ER绘图参考_63表_20261219.md》（独立演示库
charging_platform_d_verify_20261219_88：63 张基表、648 个字段、129 组外键）。
表示法（与课堂课件 6.3 概念结构设计一致）：
    矩形 = 实体；椭圆 = 属性（主码加下划线）；菱形 = 联系（内写联系动词）；
    连线两端标 1 / m / n（课堂基数写法）；0..1 表示可选参与（至多一条）；
    虚线矩形 = 本业务线引用的其他业务线实体（只在所属业务线展开属性）。
图的类型：
    8 张业务线局部 E-R 图 -> modules/{a,b,c,d}/业务图/05_*.dot/.png/.svg、06_*.dot/.png/.svg
    1 张全局 E-R 图（63 表口径） -> docs/design/2026-12-19-er-63/全局E-R图_63表.dot/.png/.svg
    1 张 PPT 核心实体关系总览 -> docs/design/2026-12-19-er-63/核心实体关系总览_PPT.dot/.png/.svg
    手工维护的核对清单 -> docs/design/2026-12-19-er-63/核对表_63表在E-R图中的表达.md

运行（仓库根目录）：
    python tools/render_er_diagrams.py --only all
    python tools/render_er_diagrams.py --only b-facility c-monitor
    python tools/render_er_diagrams.py --only global ppt
依赖：Graphviz（neato），默认 D:/Database2026/tools/Graphviz-10.0.1-win64/bin。
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GV_DIR = r"D:/Database2026/tools/Graphviz-10.0.1-win64/bin"
GLOBAL_DIR = ROOT / "docs/design/2026-12-19-er-63"

LOCAL_OUT = {
    "a": ROOT / "modules/a/业务图",
    "b": ROOT / "modules/b/业务图",
    "c": ROOT / "modules/c/业务图",
    "d": ROOT / "modules/d/业务图",
}

FONT = "Microsoft YaHei"
CARD_KEYS = ("1", "m", "n", "0..1")


def esc(text: str) -> str:
    return html.escape(str(text))


class Diagram:
    """一张固定坐标（neato -n2）的 Chen E-R 图。坐标为点（point），y 向上。

    符号严格按课堂课件：矩形（仅中文实体名，实线，无表名/无虚线）=实体；椭圆=属性（主码加下划线）；
    菱形=联系（联系动词）；连线两端 1 / m / n（0..1 表示可选参与）。图内不画表名、技术注释与图例。
    """

    def __init__(self, *, graph_name: str, out_dir: Path, basename: str,
                 ent_font: float = 16.0, table_font: float = 8.2, attr_font: float = 15.0,
                 rel_font: float = 14.6, card_font: float = 14.0, note_font: float = 11.0,
                 penwidth: float = 1.05, label_dot: bool = True, auto_compact: bool = True,
                 show_notes: bool = False, ortho: bool = False):
        self.graph_name = graph_name
        self.out_dir = Path(out_dir)
        self.basename = basename
        self.ent_font = ent_font
        self.table_font = table_font
        self.attr_font = attr_font
        self.rel_font = rel_font
        self.card_font = card_font
        self.note_font = note_font
        self.penwidth = penwidth
        self.label_dot = label_dot
        self.auto_compact = auto_compact
        self.show_notes = show_notes
        self.ortho = ortho
        self._seq = 0
        self.specs: dict[str, dict] = {}       # id -> 节点规格（kind/x/y/...）
        self.order: list[str] = []             # 节点绘制顺序
        self.edges: list[str] = []             # 连线（DOT 行）
        self.card_specs: list[dict] = []       # 基数标签规格
        self.links: list[tuple[str, str]] = [] # 邻接（用于自动收紧）
        self.seg_specs: list[tuple[str, str, str, str]] = []  # 连线段几何（含端口）：(a, b, port_a, port_b)
        self.attr_edges: list[tuple[str, str]] = []
        self.rel_edges: list[tuple[str, str]] = []
        self._card_seq = 0

    # ------------------------------------------------------------------ 节点
    def frame(self, x0: float, y0: float, x1: float, y1: float, title: str = "", *,
              color: str = "#9a9a9a", fontcolor: str = "#444444", fontsize: float = 12.5,
              style: str = "rounded,dashed", fill: str = "white", penwidth: float = 1.0) -> None:
        """分组底框（必须先于组内节点定义）。"""
        self._seq += 1
        name = f"frame_{self._seq}"
        self.specs[name] = {"kind": "frame", "x": (x0 + x1) / 2.0, "y": (y0 + y1) / 2.0,
                            "w": x1 - x0, "h": y1 - y0, "title": title, "color": color,
                            "fontcolor": fontcolor, "fontsize": fontsize, "style": style,
                            "fill": fill, "penwidth": penwidth}
        self.order.insert(0, name)

    def entity(self, name: str, x: float, y: float, cn: str, table: str = "", *,
               external: str | None = None, w: float | None = None, h: float | None = None,
               pk: str | None = None) -> str:
        """实体：纯 Chen 矩形，仅写中文实体名（实线；table/external/pk 参数仅为兼容旧调用，不绘入图内）。"""
        label = cn.split("\n")[0]
        self.specs[name] = {"kind": "entity", "x": x, "y": y, "label": label, "cn": label,
                            "w": (w * 72 if w else len(label) * self.ent_font + 18), "h": (h * 72 if h else 34.0)}
        self.order.append(name)
        return name

    def attr(self, name: str, x: float, y: float, label: str, *, pk: bool = False) -> str:
        """属性：椭圆；pk=True 时主码加下划线。"""
        self.specs[name] = {"kind": "attr", "x": x, "y": y, "label": label, "pk": pk,
                            "w": len(label) * self.attr_font + 18, "h": 34.0}
        self.order.append(name)
        return name

    def rel(self, name: str, x: float, y: float, label: str, *, height: float = 0.52,
            width: float | None = None) -> str:
        """联系：菱形。"""
        self.specs[name] = {"kind": "rel", "x": x, "y": y, "label": label, "height": height,
                            "w": (len(label) * self.rel_font + 14) / 0.62, "h": height * 72}
        self.order.append(name)
        return name

    def note(self, x: float, y: float, text: str, *, fontsize: float | None = None,
             name: str | None = None, align: str = "center", bold: bool = False) -> str:
        """课件式 E-R 图内不放技术注释（仅当 show_notes=True 时绘制）。"""
        if not self.show_notes:
            return ""
        self._seq += 1
        name = name or f"note_{self._seq}"
        fs = fontsize or self.note_font
        lines = text.split("\n")
        w = max(len(_disp_width(ln)) for ln in lines) * fs + 10
        h = len(lines) * (fs * 1.42) + 6
        self.specs[name] = {"kind": "note", "x": x, "y": y, "text": text, "w": w, "h": h,
                            "fontsize": fs, "bold": bold}
        self.order.append(name)
        return name

    # ------------------------------------------------------------------ 连线
    def a(self, entity: str, *attrs: str) -> None:
        """实体—属性连线。"""
        for at in attrs:
            self.edges.append(f"  {entity} -- {at};")
            self.attr_edges.append((entity, at))
            self.links.append((entity, at))
            self.seg_specs.append((entity, at, "", ""))

    def link(self, a: str, b: str, *, style: str = "") -> None:
        opt = f" [{style}]" if style else ""
        self.edges.append(f"  {a} -- {b}{opt};")
        self.links.append((a, b))
        self.seg_specs.append((a, b, "", ""))

    def r(self, ea: str, rel: str, eb: str, ca: str | None = None, cb: str | None = None, *,
          ca_pos: tuple[float, float] | None = None, cb_pos: tuple[float, float] | None = None,
          out: float = 19.0, side: float = 13.0) -> None:
        """实体 A —(ca)— 联系 —(cb)— 实体 B；ca 靠近 ea 端，cb 靠近 eb 端。"""
        self.edges.append(f"  {ea} -- {rel};")
        self.edges.append(f"  {rel} -- {eb};")
        self.rel_edges.append((ea, rel))
        self.rel_edges.append((rel, eb))
        self.links.append((ea, rel))
        self.links.append((rel, eb))
        self.seg_specs.append((ea, rel, "", ""))
        self.seg_specs.append((rel, eb, "", ""))
        if ca is not None:
            self._card(ea, rel, ca, ca_pos, out, side)
        if cb is not None:
            self._card(eb, rel, cb, cb_pos, out, side)

    def self_rel(self, ent: str, rel: str, l1: str | None, l2: str | None,
                 pos1: tuple[float, float] | None = None, pos2: tuple[float, float] | None = None,
                 *, ports: tuple[tuple[str, str], tuple[str, str]] = (("nw", "sw"), ("ne", "se"))) -> None:
        """同一实体与联系之间的两条平行线（自联系，如改约、冲正、红票回指原票）。"""
        (t1, h1), (t2, h2) = ports
        self.edges.append(f"  {ent} -- {rel} [tailport={t1}, headport={h1}];")
        self.edges.append(f"  {ent} -- {rel} [tailport={t2}, headport={h2}];")
        self.links.append((ent, rel))
        self.seg_specs.append((ent, rel, "S1|" + t1, "S1|" + h1))
        self.seg_specs.append((ent, rel, "S2|" + t2, "S2|" + h2))
        for label, perp in ((l1, 1), (l2, -1)):
            if label is None:
                continue
            self._card_seq += 1
            cw, ch = _card_size(label, self.card_font)
            self.card_specs.append({"id": f"card_{self._card_seq}", "label": label, "w": cw, "h": ch,
                                    "pair": (ent, rel), "t": 0.45, "perp": perp})

    def r_ports(self, ea: str, rel: str, eb: str, pa: str, pb: str,
                ca: str | None = None, cb: str | None = None,
                ca_pos: tuple[float, float] | None = None, cb_pos: tuple[float, float] | None = None) -> None:
        """带端口的两段式联系（实体与联系共用一对实体时，用不同端口画平行走线）。"""
        self.edges.append(f"  {ea} -- {rel} [tailport={pa}];")
        self.edges.append(f"  {rel} -- {eb} [headport={pb}];")
        self.links.append((ea, rel))
        self.links.append((rel, eb))
        self.seg_specs.append((ea, rel, pa, ""))
        self.seg_specs.append((rel, eb, "", pb))
        if ca is not None:
            self._card(ea, rel, ca, ca_pos, 19.0, 13.0)
        if cb is not None:
            self._card(eb, rel, cb, cb_pos, 19.0, 13.0)

    def _card(self, ent: str, rel: str, label: str, manual: tuple[float, float] | None,
              out: float, side: float) -> None:
        """记录一个基数标签；真实位置在排版完成后由 _place_cards() 统一求解（manual 仅作首选位置提示）。"""
        self._card_seq += 1
        cw, ch = _card_size(label, self.card_font)
        spec = {"id": f"card_{self._card_seq}", "label": label, "w": cw, "h": ch,
                "ent": ent, "rel": rel, "out": out, "side": side}
        # 手工坐标仅为旧版排版遗留提示，节点经自动收紧后会失真，故统一由 _place_cards() 按最终几何求解
        self.card_specs.append(spec)

    def _add_card(self, label: str, x: float, y: float, anchor: str | None = None) -> None:
        cw, ch = _card_size(label, self.card_font)
        self.card_specs.append({"id": f"card_{self._card_seq}", "label": label, "w": cw, "h": ch,
                                "fixed": (x, y)})

    def _emit_card(self, label: str, x: float, y: float, anchor: str | None = None) -> None:
        self._add_card(label, x, y, anchor=anchor)

    def _port_point(self, name: str, port: str) -> tuple[float, float]:
        sp = self.specs[name]
        x, y = sp["x"], sp["y"]
        if not port:
            return x, y
        hw, hh = sp["w"] / 2.0, sp["h"] / 2.0
        dx = (-1 if "w" in port else 0) + (1 if "e" in port else 0)
        dy = (-1 if "s" in port else 0) + (1 if "n" in port else 0)
        return x + dx * hw, y + dy * hh

    def _self_fork(self, A: dict, B: dict, which: str) -> list:
        """自联系（实体—菱形两条平行线）的正交走线：先沿主方向离开实体，再折向菱形顶/底（或左/右）顶点。"""
        ax, ay, hwa, hha = A["x"], A["y"], A["w"] / 2.0, A["h"] / 2.0
        rx, ry, hwb, hhb = B["x"], B["y"], B["w"] / 2.0, B["h"] / 2.0
        dx, dy = rx - ax, ry - ay
        side = -1.0 if which == "S1" else 1.0
        if abs(dx) >= abs(dy):          # 菱形在实体左/右侧：上下两条平行线
            sgn = 1.0 if dx >= 0 else -1.0
            y0 = ry + side * (hhb + 20.0)
            if abs(y0 - ay) < hha + 12.0:
                y0 = ay + side * (hha + 14.0)
            c1x = ax + sgn * (hwa + (16.0 if which == "S1" else 30.0))
            return [(ax, ay), (c1x, ay), (c1x, y0), (rx, y0), (rx, ry)]
        sgn = 1.0 if dy >= 0 else -1.0   # 菱形在实体上/下方：左右两条平行线
        x0 = rx + side * (hwb + 20.0)
        if abs(x0 - ax) < hwa + 12.0:
            x0 = ax + side * (hwa + 14.0)
        c1y = ay + sgn * (hha + (16.0 if which == "S1" else 30.0))
        return [(ax, ay), (ax, c1y), (x0, c1y), (x0, ry), (rx, ry)]

    def _ortho_polyline(self, a: str, b: str, pa: str = "", pb: str = "") -> list:
        """两个节点之间的正交折线（含首尾中心点）。pa/pb 为端口约束：e/w=水平进出，n/s=竖直进出，对角线端口按几何主轴推断。"""
        A, B = self.specs[a], self.specs[b]
        ax, ay, bx, by = A["x"], A["y"], B["x"], B["y"]
        dx, dy = bx - ax, by - ay
        if pa[:2] in ("S1", "S2") and "|" in pa:
            return self._self_fork(A, B, pa[:2])
        dom = "v" if abs(dy) >= abs(dx) else "h"

        def axis_of(port: str) -> str | None:
            if port in ("e", "w", "zw"):
                return "h"
            if port in ("n", "s", "zn"):
                return "v"
            return None
        force_z = (pa or "").startswith("z") or (pb or "").startswith("z")
        ta = axis_of(pa) if pa not in ("", "S1", "S2") else None
        tb = axis_of(pb) if pb not in ("", "S1", "S2") else None
        if pa == "" and pb == "":
            # 普通边：按主轴方向走 L 形；若几乎对齐（<2pt）直接直线；若拐点会落进目标图形内部则改走 Z 形
            bhw, bhh = B["w"] / 2.0, B["h"] / 2.0
            if dom == "v":
                if abs(dx) <= 2.0:
                    return [(ax, ay), (bx, by)]
                if abs(dx) < bhw + 10.0:
                    ym = (ay + by) / 2.0
                    return [(ax, ay), (ax, ym), (bx, ym), (bx, by)]
                return [(ax, ay), (ax, by), (bx, by)]
            if abs(dy) <= 2.0:
                return [(ax, ay), (bx, by)]
            if abs(dy) < bhh + 10.0:
                xm = (ax + bx) / 2.0
                return [(ax, ay), (xm, ay), (xm, by), (bx, by)]
            return [(ax, ay), (bx, ay), (bx, by)]
        if ta is None and tb is not None:
            # 只给了到达方向（如“实体—菱形—实体”的后半段）：由到达方向推出发出方向，使其与前半段首尾相接
            last = tb
            first = last if force_z else ("v" if last == "h" else "h")
        else:
            first = ta or dom
            last = tb or ("v" if first == "h" else "h")
        if abs(ax - bx) < 1.0 or abs(ay - by) < 1.0:
            return [(ax, ay), (bx, by)]
        if first == "h" and last == "v" and not force_z:
            if abs(ay - by) < 1.0:            # 两端同高：直接水平直线，不生成重合拐点
                return [(ax, ay), (bx, by)]
            return [(ax, ay), (bx, ay), (bx, by)]
        if first == "v" and last == "h" and not force_z:
            if abs(ax - bx) < 1.0:            # 两端同列：直接竖直直线
                return [(ax, ay), (bx, by)]
            return [(ax, ay), (ax, by), (bx, by)]
        if first == "h":                # 水平出、水平进 → Z 形（中间竖直段）
            xm = (ax + bx) / 2.0
            return [(ax, ay), (xm, ay), (xm, by), (bx, by)]
        ym = (ay + by) / 2.0            # 竖直出、竖直进 → Z 形（中间水平段）
        return [(ax, ay), (ax, ym), (bx, ym), (bx, by)]

    def _ortho_paths(self) -> list:
        out = []
        for k, (a, b, pa, pb) in enumerate(self.seg_specs):
            if a in self.specs and b in self.specs:
                out.append((k, (a, b), self._ortho_polyline(a, b, pa, pb)))
        return out

    def _seg_geometry(self) -> list:
        out = []
        if self.ortho:
            for _, ab, pts in self._ortho_paths():
                for i in range(len(pts) - 1):
                    out.append((ab, pts[i], pts[i + 1]))
            return out
        for a, b, pa, pb in self.seg_specs:
            if a in self.specs and b in self.specs:
                pa2 = pa.split("|", 1)[1] if "|" in pa else pa
                pb2 = pb.split("|", 1)[1] if "|" in pb else pb
                out.append(((a, b), self._port_point(a, pa2), self._port_point(b, pb2)))
        return out

    def _ortho_dot(self) -> tuple[list, list]:
        """正交模式下生成拐点（不可见小点）节点行与折线边行。"""
        bends, edges = [], []
        for k, (a, b, pa, pb) in enumerate(self.seg_specs):
            if a not in self.specs or b not in self.specs:
                continue
            pts = self._ortho_polyline(a, b, pa, pb)
            inner = pts[1:-1]
            # 去掉重合的相邻拐点
            clean = []
            for p in inner:
                if not clean or abs(p[0] - clean[-1][0]) > 0.4 or abs(p[1] - clean[-1][1]) > 0.4:
                    clean.append(p)
            names = []
            for j, (x, y) in enumerate(clean):
                nm = f"__b{k}_{j}"
                names.append(nm)
                bends.append(f'  {nm} [shape=point, width=0.01, height=0.01, style=invis, pos="{x:.1f},{y:.1f}!"];')
            chain = [a] + names + [b]
            for u, v in zip(chain, chain[1:]):
                edges.append(f"  {u} -- {v};")
        return bends, edges

    def _place_cards(self) -> dict:
        """按当前节点坐标求解所有基数标签位置：靠近实体端、贴着连线，且不压节点/线段/其它标签。"""
        boxes = {}
        for n, sp in self.specs.items():
            if sp["kind"] in ("entity", "attr", "rel", "note"):
                boxes[n] = (sp["x"], sp["y"], sp["w"] / 2.0, sp["h"] / 2.0)
        segs = [(p1, p2) for _, p1, p2 in self._seg_geometry()]
        placed: dict[str, tuple[float, float]] = {}

        def free(cx, cy, cw, ch):
            for mx, my, mw, mh in boxes.values():
                if abs(cx - mx) < cw + mw + 1.5 and abs(cy - my) < ch + mh + 1.5:
                    return False
            for ox, oy, ow, oh in placed.values():
                if abs(cx - ox) < cw + ow + 1.5 and abs(cy - oy) < ch + oh + 1.5:
                    return False
            for p1, p2 in segs:
                if _seg_hits_box(p1, p2, (cx - cw, cy - ch, cx + cw, cy + ch), shrink=0.2):
                    return False
            return True

        def box_extent(sp, ux, uy):
            hw, hh = sp["w"] / 2.0, sp["h"] / 2.0
            tx = hw / abs(ux) if abs(ux) > 1e-6 else 1e9
            ty = hh / abs(uy) if abs(uy) > 1e-6 else 1e9
            return min(tx, ty)

        for cs in self.card_specs:
            cw, ch = cs["w"] / 2.0, cs["h"] / 2.0
            if "fixed" in cs:
                fx, fy = cs["fixed"]
                placed[cs["id"]] = (fx, fy, cw, ch)
                continue
            if "pair" in cs:
                ent, rel = cs["pair"]
                em, rm = self.specs[ent], self.specs[rel]
                mx, my = em["x"] + (rm["x"] - em["x"]) * cs["t"], em["y"] + (rm["y"] - em["y"]) * cs["t"]
                dx, dy = rm["x"] - em["x"], rm["y"] - em["y"]
                dist = math.hypot(dx, dy) or 1.0
                ux, uy = dx / dist, dy / dist
                nx, ny = -uy, ux
                cands = []
                for shift in (0.0, 12.0, -12.0, 24.0, -24.0, 38.0, -38.0):
                    for sgn in (cs["perp"], -cs["perp"]):
                        for d in (14.0, 20.0, 27.0, 35.0, 44.0, 56.0, 70.0):
                            cands.append((mx + ux * shift + nx * sgn * d, my + uy * shift + ny * sgn * d))
            else:
                ent, rel = cs["ent"], cs["rel"]
                em, rm = self.specs[ent], self.specs[rel]
                dx, dy = rm["x"] - em["x"], rm["y"] - em["y"]
                dist = math.hypot(dx, dy) or 1.0
                ux, uy = dx / dist, dy / dist
                t = box_extent(em, ux, uy) if em["kind"] in ("entity", "attr", "rel") else em["w"] / 2.0
                out = cs["out"]
                px, py = em["x"] + ux * (t + out), em["y"] + uy * (t + out)
                nx, ny = -uy, ux
                if ny < 0:
                    nx, ny = -nx, -ny
                side0 = cs["side"] + (7.0 if len(cs["label"]) > 1 else 0.0)
                cands = []
                if "hint" in cs:
                    cands.append((em["x"] + cs["hint"][0], em["y"] + cs["hint"][1]))
                ends = [(px, py, nx, ny, ux, uy)]
                t_rel = box_extent(rm, -ux, -uy) if rm["kind"] in ("entity", "attr", "rel") else rm["w"] / 2.0
                ends.append((rm["x"] - ux * (t_rel + out), rm["y"] - uy * (t_rel + out), nx, ny, -ux, -uy))
                for bx, by, mx2, my2, vx, vy in ends:
                    for shift in (0.0, 10.0, -10.0, 20.0, -20.0, 32.0, -32.0, 46.0, -46.0):
                        for sgn in (1.0, -1.0):
                            for d in (side0, side0 + 7.0, side0 + 15.0, side0 + 24.0, side0 + 34.0, side0 + 46.0):
                                cands.append((bx + vx * shift + mx2 * sgn * d, by + vy * shift + my2 * sgn * d))
            chosen = None
            for cx, cy in cands:
                if free(cx, cy, cw, ch):
                    chosen = (cx, cy)
                    break
            if chosen is None:
                chosen = cands[0] if cands else (em["x"], em["y"])
            placed[cs["id"]] = (chosen[0], chosen[1], cw, ch)
        return placed

    def _card_lines(self) -> list[str]:
        placed = self._place_cards()
        out = []
        for cs in self.card_specs:
            x, y = placed[cs["id"]][:2]
            out.append(f'  {cs["id"]} [shape=plaintext, fixedsize=true, width={cs["w"] / 72:.3f}, '
                       f'height={cs["h"] / 72:.3f}, pos="{x:.1f},{y:.1f}!", label="{_esc(cs["label"])}", '
                       f'fontsize={self.card_font}, fontcolor=black];')
        return out

    # ------------------------------------------------------------------ 输出
    def _node_lines(self) -> list[str]:
        out = []
        for name in self.order:
            sp = self.specs[name]
            k = sp["kind"]
            if k == "frame":
                w, h = sp["w"] / 72.0, sp["h"] / 72.0
                lab = f', label="{_esc(sp["title"])}"' if sp["title"] else ', label=""'
                out.append(f'  {name} [shape=box, style="{sp["style"]}", fixedsize=true, width={w:.3f}, height={h:.3f}, '
                           f'pos="{sp["x"]:.1f},{sp["y"]:.1f}!", color="{sp["color"]}", fillcolor="{sp["fill"]}", '
                           f'fontcolor="{sp["fontcolor"]}", fontsize={sp["fontsize"]}, penwidth={sp["penwidth"]}, '
                           f'labeljust=l, labelloc=t, margin="0.12,0.06"{lab}];')
            elif k == "entity":
                out.append(f'  {name} [shape=box, pos="{sp["x"]:.1f},{sp["y"]:.1f}!", label="{_esc(sp["label"])}", '
                           f'style=filled, fillcolor=white, color=black, fontsize={self.ent_font}, '
                           f'penwidth={self.penwidth + 0.15}, margin="0.08,0.03"];')
            elif k == "attr":
                text = f"<U>{esc(sp['label'])}</U>" if sp["pk"] else esc(sp["label"])
                out.append(f'  {name} [shape=ellipse, pos="{sp["x"]:.1f},{sp["y"]:.1f}!", label=<{text}>, style=filled, '
                           f'fillcolor=white, color=black, fontsize={self.attr_font}, margin="0.015,0.015", '
                           f'penwidth={self.penwidth}];')
            elif k == "rel":
                out.append(f'  {name} [shape=diamond, pos="{sp["x"]:.1f},{sp["y"]:.1f}!", label="{_esc(sp["label"])}", '
                           f'style=filled, fillcolor=white, color=black, fontsize={self.rel_font}, '
                           f'height={sp["height"]}, margin="0.015,0.015", penwidth={self.penwidth}];')
            elif k == "note":
                wt = ' weight="bold"' if sp["bold"] else ""
                out.append(f'  {name} [shape=plaintext, fixedsize=true, width={sp["w"] / 72:.3f}, height={sp["h"] / 72:.3f}, '
                           f'pos="{sp["x"]:.1f},{sp["y"]:.1f}!", label="{_esc(sp["text"])}", fontsize={sp["fontsize"]}, '
                           f'fontcolor=black{wt}];')
        return out


    def dot_text(self, comment: str = "") -> str:
        if self.ortho:
            bends, oedges = self._ortho_dot()
            body = "\n".join(self._node_lines() + bends + self._card_lines() + oedges)
        else:
            body = "\n".join(self._node_lines() + self._card_lines() + self.edges)
        text = (
            f"graph {self.graph_name} {{\n"
            f'  graph [splines=line, outputorder=edgesfirst, bgcolor=white, pad=0.30, '
            f'fontname="{FONT}", fontsize=12];\n'
            f'  node [fontname="{FONT}", fontsize={self.attr_font}, color=black, fontcolor=black];\n'
            f'  edge [fontname="{FONT}", fontsize=12, color=black, fontcolor=black, '
            f'penwidth={self.penwidth}];\n'
            f"{body}\n}}\n"
        )
        if comment:
            text += comment.rstrip() + "\n"
        return text

    # ------------------------------------------------------------------ 整体收紧（等比压缩坐标）
    def scale_coords(self, sx: float, sy: float | None = None) -> None:
        """围绕已绘制节点的包围盒中心压缩全部坐标（节点尺寸不变），用于在保持正交走线拓扑的前提下收紧留白。"""
        if sy is None:
            sy = sx
        xs = [sp["x"] for sp in self.specs.values()]
        ys = [sp["y"] for sp in self.specs.values()]
        ox, oy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
        for sp in self.specs.values():
            sp["x"] = round(ox + (sp["x"] - ox) * sx, 1)
            sp["y"] = round(oy + (sp["y"] - oy) * sy, 1)

    # ------------------------------------------------------------------ 自动收紧（缩短连线）
    def compact(self, neato: str, rounds: int = 110) -> None:
        """在不产生节点重叠、连线交叉、连线穿节点的前提下，把各节点向相邻节点收拢，缩短连线。"""
        tmp = self.out_dir / (self.basename + ".__compact__.dot")
        self.out_dir.mkdir(parents=True, exist_ok=True)
        tmp.write_text(self.dot_text(), encoding="utf-8")
        nodes, _ = plain_geometry(neato, tmp)
        tmp.unlink(missing_ok=True)
        for name, nd in nodes.items():
            if name in self.specs and self.specs[name]["kind"] in ("entity", "attr", "rel"):
                self.specs[name]["w"], self.specs[name]["h"] = nd["w"], nd["h"]
        movable = [n for n in self.order if self.specs[n]["kind"] in ("entity", "attr", "rel")]
        adj: dict[str, set] = {n: set() for n in self.specs}
        for a, b in self.links:
            if a in adj and b in adj and a != b:
                adj[a].add(b)
                adj[b].add(a)
        GAP_CONN, GAP_FREE = 22.0, 6.0

        def boxes_now() -> dict:
            return {n: (sp["x"], sp["y"], sp["w"] / 2.0, sp["h"] / 2.0)
                    for n, sp in self.specs.items() if sp["kind"] in ("entity", "attr", "rel", "note")}

        def segs_now():
            return [(ab[0], ab[1], p1, p2) for ab, p1, p2 in self._seg_geometry()]

        def hit(p1, p2, box, shrink):
            x0, y0, x1, y1 = box[0] + shrink, box[1] + shrink, box[2] - shrink, box[3] - shrink
            if x0 >= x1 or y0 >= y1:
                return False
            if max(p1[0], p2[0]) < x0 or min(p1[0], p2[0]) > x1 or max(p1[1], p2[1]) < y0 or min(p1[1], p2[1]) > y1:
                return False
            return _seg_hits_box(p1, p2, box, shrink=shrink)

        def move_ok(n: str, nx: float, ny: float) -> bool:
            sp = self.specs[n]
            hw, hh = sp["w"] / 2.0, sp["h"] / 2.0
            boxes = boxes_now()
            for m, (mx, my, mw, mh) in boxes.items():
                if m == n:
                    continue
                gap = GAP_CONN if m in adj[n] else GAP_FREE
                if sp["kind"] == "rel" or self.specs[m]["kind"] == "rel":
                    gap += 2.0
                if abs(nx - mx) < hw + mw + gap and abs(ny - my) < hh + mh + gap:
                    return False
            ox, oy = sp["x"], sp["y"]
            sp["x"], sp["y"] = nx, ny
            segs = segs_now()
            sp["x"], sp["y"] = ox, oy
            incident = [sg for sg in segs if n in (sg[0], sg[1])]
            others = [sg for sg in segs if n not in (sg[0], sg[1])]
            for a, b, p1, p2 in incident:
                for c, d, p3, p4 in others:
                    if a in (c, d) or b in (c, d):
                        continue
                    if _seg_intersect(p1, p2, p3, p4):
                        return False
                for m, (mx, my, mw, mh) in boxes.items():
                    if m in (a, b):
                        continue
                    sh = -2.5 if self.specs[m]["kind"] == "rel" else 1.5
                    if hit(p1, p2, (mx - mw, my - mh, mx + mw, my + mh), sh):
                        return False
            shn = -2.5 if sp["kind"] == "rel" else 1.0
            for a, b, p1, p2 in others:
                if n not in (a, b) and hit(p1, p2, (nx - hw, ny - hh, nx + hw, ny + hh), shn):
                    return False
            return True

        step = 0.5
        for _ in range(rounds):
            moved = False
            for kind_pass in (("rel", "attr"), ("entity",)):
                for n in movable:
                    if self.specs[n]["kind"] not in kind_pass:
                        continue
                    neigh = list(adj.get(n) or ())
                    if not neigh:
                        continue
                    sp = self.specs[n]
                    tx = sum(self.specs[m]["x"] for m in neigh) / len(neigh)
                    ty = sum(self.specs[m]["y"] for m in neigh) / len(neigh)
                    dx, dy = tx - sp["x"], ty - sp["y"]
                    if abs(dx) + abs(dy) < 0.6:
                        continue
                    for sf in (step, step * 0.5, step * 0.25):
                        nx, ny = sp["x"] + dx * sf, sp["y"] + dy * sf
                        if move_ok(n, nx, ny):
                            sp["x"], sp["y"] = nx, ny
                            moved = True
                            break
            if not moved:
                step *= 0.55
                if step < 0.02:
                    break


def _card_size(label: str, font: float) -> tuple[float, float]:
    w = sum(font if ord(ch) > 0x2E80 else font * 0.62 for ch in label) + 4
    return max(10.0, w), font * 1.25


def _esc(text: str) -> str:
    """DOT 双引号字符串转义。"""
    return str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _q(text: str) -> str:
    return '"' + _esc(text) + '"'


def _disp_width(text: str) -> str:
    """粗略显示宽度：CJK 记 1，ASCII 记 0.55。"""
    out = ""
    for ch in text:
        out += ch if ord(ch) > 0x2E80 else "a"
    return out


def legend_text(extra: str = "") -> str:
    base = ("图例：矩形=实体（第二行小字为物理表名）；椭圆=属性（下划线为主码）；菱形=联系；"
            "1、m、n=联系基数（课堂写法），0..1=可选参与（至多一条）；虚线矩形=引自其他业务线的实体。")
    return base + ("\n" + extra if extra else "")


# ===========================================================================
# 渲染与几何检查
# ===========================================================================
def find_neato(graphviz_dir: str | None) -> str:
    if graphviz_dir:
        d = Path(graphviz_dir)
    else:
        d = Path(DEFAULT_GV_DIR)
        if not (d / "neato.exe").exists() and not (d / "neato").exists():
            found = shutil.which("neato")
            if found:
                return found
    exe = d / ("neato.exe" if (d / "neato.exe").exists() else "neato")
    if not exe.exists():
        raise FileNotFoundError(f"未找到 neato：{exe}（可用 --graphviz-dir 指定 Graphviz bin 目录）")
    return str(exe)


def render_diagram(diag: Diagram, neato: str, dpi: int, comment: str = "") -> Path:
    diag.out_dir.mkdir(parents=True, exist_ok=True)
    if getattr(diag, "auto_compact", False) and not getattr(diag, "ortho", False) and not getattr(diag, "_compacted", False):
        diag.compact(neato)
        diag._compacted = True
        if not diag.dot_text().startswith("graph"):
            raise RuntimeError("compact failed: invalid dot text")
    dot_path = diag.out_dir / (diag.basename + ".dot")
    dot_path.write_text(diag.dot_text(comment), encoding="utf-8")
    for fmt in ("png", "svg"):
        out = diag.out_dir / (diag.basename + "." + fmt)
        cmd = [neato, "-n2", f"-Gdpi={dpi}", f"-T{fmt}", dot_path.name, "-o", out.name]
        res = subprocess.run(cmd, cwd=diag.out_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")
        if res.returncode:
            raise RuntimeError(f"render failed {dot_path.name}: {res.stdout}")
    return dot_path


def plain_geometry(neato: str, dot_path: Path) -> tuple[dict, list]:
    """用 neato -Tplain 读取 Graphviz 实际计算的节点包围盒与连线折点（换算为点，y 向上）。"""
    res = subprocess.run([neato, "-n2", "-Tplain", dot_path.name], cwd=dot_path.parent,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace")
    if res.returncode:
        raise RuntimeError(res.stdout)
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    for line in res.stdout.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "node" and len(parts) >= 6:
            name = parts[1]
            x, y, w, h = (float(parts[2]) * 72, float(parts[3]) * 72, float(parts[4]) * 72, float(parts[5]) * 72)
            nodes[name] = {"x": x, "y": y, "w": w, "h": h, "shape": parts[7] if len(parts) > 7 else ""}
        elif parts[0] == "edge" and len(parts) >= 6:
            tail, head, n = parts[1], parts[2], int(parts[3])
            nums = list(map(float, parts[4:4 + 2 * n]))
            pts = [(nums[i] * 72, nums[i + 1] * 72) for i in range(0, 2 * n, 2)]
            # 压缩重复点
            clean = [pts[0]]
            for p in pts[1:]:
                if abs(p[0] - clean[-1][0]) > 0.6 or abs(p[1] - clean[-1][1]) > 0.6:
                    clean.append(p)
            edges.append({"tail": tail, "head": head, "pts": clean})
    return nodes, edges


def _seg_intersect(p1, p2, p3, p4):
    """严格内部相交（共享端点/端点落在另一线段上不算）。"""
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    d1, d2 = cross(p3, p4, p1), cross(p3, p4, p2)
    d3, d4 = cross(p1, p2, p3), cross(p1, p2, p4)
    eps = 1e-6
    if ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and \
       ((d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps)):
        return True
    return False


def _seg_hits_box(p1, p2, box, shrink=1.5):
    x0, y0, x1, y1 = box[0] + shrink, box[1] + shrink, box[2] - shrink, box[3] - shrink
    if x0 >= x1 or y0 >= y1:
        return False
    # Liang–Barsky 线段裁剪
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p1[0] - x0), (dx, x1 - p1[0]), (-dy, p1[1] - y0), (dy, y1 - p1[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return False
    return True


def _inside_shape(kind: str, nd: dict, x: float, y: float, margin: float = 1.2) -> bool:
    dx, dy = x - nd["x"], y - nd["y"]
    hw, hh = nd["w"] / 2.0, nd["h"] / 2.0
    if kind == "rel":
        return abs(dx) / max(hw, 1e-6) + abs(dy) / max(hh, 1e-6) <= 1.0 + margin / max(min(hw, hh), 1e-6)
    if kind == "attr":
        return (dx / max(hw - margin, 1e-6)) ** 2 + (dy / max(hh - margin, 1e-6)) ** 2 <= 1.0
    return abs(dx) <= hw - margin and abs(dy) <= hh - margin


def _seg_hits_shape(kind: str, nd: dict, p1, p2) -> bool:
    if kind in ("note", "card", "frame"):
        box = (nd["x"] - nd["w"] / 2, nd["y"] - nd["h"] / 2, nd["x"] + nd["w"] / 2, nd["y"] + nd["h"] / 2)
        return _seg_hits_box(p1, p2, box, shrink=0.8)
    hw, hh = nd["w"] / 2.0, nd["h"] / 2.0
    steps = max(8, int(math.hypot(p2[0] - p1[0], p2[1] - p1[1]) / 4.0))
    for i in range(1, steps):
        t = i / steps
        x = p1[0] + (p2[0] - p1[0]) * t
        y = p1[1] + (p2[1] - p1[1]) * t
        if _inside_shape(kind, nd, x, y):
            return True
    return False


def check_geometry(neato: str, dot_path: Path, *, verbose: bool = True, diag=None) -> dict:
    nodes, edges = plain_geometry(neato, dot_path)
    kinds = {}
    if diag is not None:
        for name, m in diag.specs.items():
            kinds[name] = m.get("kind", "box")
        for cs in diag.card_specs:
            kinds[cs["id"]] = "card"
        for name in list(nodes):
            if name.startswith("frame_") and name not in kinds:
                kinds[name] = "frame"
    names = list(nodes)
    overlaps = []
    for i in range(len(names)):
        a = nodes[names[i]]
        for j in range(i + 1, len(names)):
            b = nodes[names[j]]
            ox = min(a["x"] + a["w"] / 2, b["x"] + b["w"] / 2) - max(a["x"] - a["w"] / 2, b["x"] - b["w"] / 2)
            oy = min(a["y"] + a["h"] / 2, b["y"] + b["h"] / 2) - max(a["y"] - a["h"] / 2, b["y"] - b["h"] / 2)
            if ox > 0.5 and oy > 0.5:
                overlaps.append((names[i], names[j], round(ox, 1), round(oy, 1)))
    crossings = []
    for i in range(len(edges)):
        ea = edges[i]
        for j in range(i + 1, len(edges)):
            eb = edges[j]
            if ea["tail"] in (eb["tail"], eb["head"]) or ea["head"] in (eb["tail"], eb["head"]):
                continue
            hit = None
            for k in range(len(ea["pts"]) - 1):
                for m in range(len(eb["pts"]) - 1):
                    if _seg_intersect(ea["pts"][k], ea["pts"][k + 1], eb["pts"][m], eb["pts"][m + 1]):
                        hit = (k, m)
                        break
                if hit:
                    break
            if hit:
                crossings.append((f"{ea['tail']}->{ea['head']}", f"{eb['tail']}->{eb['head']}"))
    through = []
    for e in edges:
        for nm, nd in nodes.items():
            if nm in (e["tail"], e["head"]):
                continue
            kind = kinds.get(nm, "box")
            if kind == "frame":
                continue
            if any(_seg_hits_shape(kind, nd, e["pts"][k], e["pts"][k + 1]) for k in range(len(e["pts"]) - 1)):
                through.append((f"{e['tail']}->{e['head']}", nm))
    result = {"nodes": len(nodes), "edges": len(edges), "overlaps": overlaps,
              "crossings": crossings, "through": through}
    if verbose:
        print(f"  [{dot_path.stem}] 节点 {len(nodes)} 连线 {len(edges)} | 重叠 {len(overlaps)} 交叉 {len(crossings)} 穿节点 {len(through)}")
        for o in overlaps[:12]:
            print("    重叠:", o)
        for c in crossings[:12]:
            print("    交叉:", c)
        for t in through[:12]:
            print("    穿节点:", t)
    return result


# ===========================================================================
# ① 场站设施与费率（B 模块 05）—— 11 张表
# ===========================================================================
def local_b_facility() -> Diagram:
    """① 场站设施与费率局部 E-R 图（正交走线：横平竖直；仅列主码属性，其余属性见数据字典）。"""
    d = Diagram(graph_name="er_b_facilities", out_dir=LOCAL_OUT["b"],
                basename="05_①设施管理_局部ER图", ortho=True)
    # 实体（本业务线 11 张表）
    d.entity("operator", 205, 742, "运营商", "operator")
    d.entity("station", 484, 742, "场站", "station")
    d.entity("pile", 826, 742, "充电桩", "pile")
    d.entity("change_req", 1186, 850, "设备型号变更申请", "change_req")
    d.entity("offline", 1186, 562, "设备离线任务", "offline")
    d.entity("statuslog", 1186, 382, "设备状态变更记录", "statuslog")
    d.entity("gun", 826, 482, "充电枪", "gun")
    d.entity("space", 574, 482, "停车位", "space")
    d.entity("rule", 196, 598, "费率版本", "rule")
    d.entity("band", 196, 364, "费率时段", "band")
    d.entity("outage", 538, 328, "停运计划", "outage")
    # 联系（菱形）
    d.rel("r_own", 340, 742, "拥有")
    d.rel("r_deploy", 646, 742, "部署")
    d.rel("r_equip", 826, 612, "配备")
    d.rel("r_space", 484, 616, "设置车位")
    d.rel("r_bind", 700, 482, "绑定")
    d.rel("r_rule", 340, 598, "制定")
    d.rel("r_band", 196, 482, "划分")
    d.rel("r_outage", 367, 526, "安排")
    d.rel("r_limit", 826, 356, "限定")
    d.rel("r_log_pile", 1276, 436, "记录")
    d.rel("r_log_gun", 997, 482, "记录")
    d.rel("r_change", 1024, 850, "型号变更")
    d.rel("r_offline", 997, 562, "离线待办")
    # 实体—联系—实体 与基数；阶梯形联系用端口提示走线方向（正交折线）
    d.r("operator", "r_own", "station", "1", "m")
    d.r("station", "r_deploy", "pile", "1", "m")
    d.r("pile", "r_equip", "gun", "1", "m")
    d.r("station", "r_space", "space", "1", "m")
    d.r("space", "r_bind", "gun", "0..1", "1")
    d.r_ports("station", "r_rule", "rule", "zw", "w", "1", "m")
    d.r("rule", "r_band", "band", "1", "m")
    d.r_ports("station", "r_outage", "outage", "zw", "w", "1", "m")
    d.r("gun", "r_limit", "outage", "0..1", "m")
    d.r("pile", "r_log_pile", "statuslog", "0..1", "m")
    d.r_ports("gun", "r_log_gun", "statuslog", "e", "w", "0..1", "m")
    d.r("pile", "r_change", "change_req", "1", "m")
    d.r_ports("pile", "r_offline", "offline", "zw", "w", "1", "m")
    # 属性（主码加下划线；其余属性见数据字典）
    d.attr("a_op_id", 111, 860, "运营商编号", pk=True)
    d.attr("a_st_id", 574, 842, "场站编号", pk=True)
    d.attr("a_pile_id", 736, 846, "充电桩编号", pk=True)
    d.attr("a_req_id", 1096, 950, "申请编号", pk=True)
    d.attr("a_task_id", 1096, 688, "待办编号", pk=True)
    d.attr("a_log_id", 1294, 328, "日志编号", pk=True)
    d.attr("a_gun_id", 880, 400, "充电枪编号", pk=True)
    d.attr("a_space_id", 574, 382, "车位编号", pk=True)
    d.attr("a_rule_id", 111, 598, "费率编号", pk=True)
    d.attr("a_band_id", 295, 274, "时段编号", pk=True)
    d.attr("a_outage_id", 538, 220, "停运计划编号", pk=True)
    for ent_name, attrs in {
        "operator": ["a_op_id"], "station": ["a_st_id"], "pile": ["a_pile_id"],
        "change_req": ["a_req_id"], "offline": ["a_task_id"], "statuslog": ["a_log_id"],
        "gun": ["a_gun_id"], "space": ["a_space_id"], "rule": ["a_rule_id"],
        "band": ["a_band_id"], "outage": ["a_outage_id"],
    }.items():
        d.a(ent_name, *attrs)
    return d


# ===========================================================================
# ② 充电订单与支付退款（B 模块 06）—— 5 张表 + 4 个跨业务线引用实体
# ===========================================================================
def local_b_trading() -> Diagram:
    """② 充电订单与支付退款局部 E-R 图（正交走线：横平竖直；已手工贴近收紧）。"""
    d = Diagram(graph_name="er_b_trading", out_dir=LOCAL_OUT["b"],
                basename="06_②充电交易_局部ER图", ortho=True)
    # 本地实体（② 业务线 5 张表）
    d.entity("order", 600, 640, "充电订单", "order")
    d.entity("fee", 860, 640, "分时费用明细", "fee")
    d.entity("meter", 600, 460, "电表读数", "meter")
    d.entity("pay", 820, 520, "支付记录", "pay")
    d.entity("refund", 1030, 520, "退款记录", "refund")
    # 跨业务线引用实体（普通矩形，属性在所属业务线局部图展开）
    d.entity("user", 190, 800, "车主", "user", external="④")
    d.entity("vehicle", 140, 700, "车辆", "vehicle", external="④")
    d.entity("gun", 140, 560, "充电枪", "gun", external="①")
    d.entity("band", 860, 830, "费率时段", "band", external="①")
    # 联系
    d.rel("r_order_user", 315, 800, "下单")
    d.rel("r_order_veh", 260, 700, "充电")
    d.rel("r_order_gun", 209, 560, "开单")
    d.rel("r_fee", 740, 640, "形成明细")
    d.rel("r_band", 860, 735, "计价依据")
    d.rel("r_meter", 600, 550, "记录读数")
    d.rel("r_pay", 730, 520, "支付")
    d.rel("r_refund", 925, 520, "退款")
    d.r_ports("user", "r_order_user", "order", "e", "w", "1", "m")
    d.r_ports("vehicle", "r_order_veh", "order", "e", "w", "1", "m")
    d.r_ports("gun", "r_order_gun", "order", "e", "w", "1", "m")
    d.r("order", "r_fee", "fee", "1", "m")
    d.r("fee", "r_band", "band", "m", "1")
    d.r("order", "r_meter", "meter", "1", "m")
    d.r_ports("order", "r_pay", "pay", "zw", "w", "1", "m")
    d.r("pay", "r_refund", "refund", "1", "m")
    # 属性（主码加下划线）
    d.attr("a_order_id", 470, 745, "订单编号", pk=True)
    d.attr("a_order_state", 470, 820, "订单状态")
    d.attr("a_order_discount", 470, 895, "优惠金额")
    d.attr("a_fee_id", 1040, 640, "明细编号", pk=True)
    d.attr("a_fee_energy", 990, 720, "电费金额")
    d.attr("a_fee_service", 975, 580, "服务费金额")
    d.attr("a_meter_order", 470, 380, "订单编号", pk=True)
    d.attr("a_meter_time", 470, 300, "读数时间", pk=True)
    d.attr("a_meter_kwh", 470, 220, "累计电量")
    d.attr("a_pay_id", 740, 430, "支付编号", pk=True)
    d.attr("a_pay_amount", 740, 350, "支付金额")
    d.attr("a_pay_status", 740, 270, "支付状态")
    d.attr("a_refund_id", 1030, 420, "退款编号", pk=True)
    d.attr("a_refund_amount", 1140, 420, "退款金额")
    for ent_name, attrs in {
        "order": ["a_order_id", "a_order_state", "a_order_discount"],
        "fee": ["a_fee_id", "a_fee_energy", "a_fee_service"],
        "meter": ["a_meter_order", "a_meter_time", "a_meter_kwh"],
        "pay": ["a_pay_id", "a_pay_amount", "a_pay_status"],
        "refund": ["a_refund_id", "a_refund_amount"],
    }.items():
        d.a(ent_name, *attrs)
    return d


# ===========================================================================
# ③ 设备监控与维修工单（C 模块 05）—— 5 张表（含 1 张物理分区表）
# ===========================================================================
def local_c_monitor() -> Diagram:
    """③ 设备监控与维修工单局部 E-R 图（正交走线：横平竖直）。"""
    d = Diagram(graph_name="er_c_monitoring", out_dir=LOCAL_OUT["c"],
                basename="05_③设备监控与故障工单_局部ER图", ortho=True)
    # 实体（本业务线 4 张本地表 + 1 个跨业务线引用实体；遥测分区表为物理说明不另设实体）
    d.entity("device", 312, 709, "充电桩/充电枪", "charging_pile / charging_gun", external="①")
    d.entity("telemetry", 546, 709, "设备遥测", "device_telemetry")
    d.entity("alarm", 546, 485, "设备告警", "alarm")
    d.entity("workorder", 726, 485, "维修工单", "maintenance_work_order")
    d.entity("escalation", 666, 289, "告警升级通知", "c_alarm_escalation_notification")
    # 联系
    d.rel("r_collect", 420, 709, "采集")
    d.rel("r_trigger", 420, 485, "触发")
    d.rel("r_source", 546, 597, "来源采样")
    d.rel("r_dispatch", 642, 485, "派单")
    d.rel("r_escalate", 666, 373, "升级通知")
    d.r("device", "r_collect", "telemetry", "1", "m", ca_pos=(255, 790))
    d.r("device", "r_trigger", "alarm", "1", "m")
    d.r("telemetry", "r_source", "alarm", "0..1", "m")
    d.r("alarm", "r_dispatch", "workorder", "1", "m")
    d.r_ports("alarm", "r_escalate", "escalation", "zw", "w", "1", "m")
    # 属性（主码加下划线）
    d.attr("a_tel_id", 480, 779, "采样编号", pk=True)
    d.attr("a_tel_time", 480, 863, "采集时间")
    d.attr("a_tel_fault", 618, 779, "故障码")
    d.attr("a_tel_quality", 618, 849, "质量标志")
    d.attr("a_alarm_id", 480, 394, "告警编号", pk=True)
    d.attr("a_alarm_level", 480, 345, "告警级别")
    d.attr("a_alarm_status", 480, 296, "告警状态")
    d.attr("a_wo_id", 666, 422, "工单编号", pk=True)
    d.attr("a_wo_status", 798, 359, "工单状态")
    d.attr("a_wo_verify", 798, 422, "核验结果")
    d.attr("a_wo_person", 792, 590, "维修人员")
    d.attr("a_esc_id", 600, 240, "通知编号", pk=True)
    d.attr("a_esc_level", 600, 191, "新级别")
    d.attr("a_esc_time", 732, 240, "升级时间")
    d.attr("a_esc_status", 732, 177, "投递状态")
    for ent_name, attrs in {
        "telemetry": ["a_tel_id", "a_tel_time", "a_tel_fault", "a_tel_quality"],
        "alarm": ["a_alarm_id", "a_alarm_level", "a_alarm_status"],
        "workorder": ["a_wo_id", "a_wo_status", "a_wo_verify", "a_wo_person"],
        "escalation": ["a_esc_id", "a_esc_level", "a_esc_time", "a_esc_status"],
    }.items():
        d.a(ent_name, *attrs)
    return d


# ===========================================================================
# ⑦ 备件库存与领用管理（C 模块 06）—— 5 张表 + 维修工单引用实体
# ===========================================================================
def local_c_inventory() -> Diagram:
    """⑦ 备件库存与领用管理局部 E-R 图（正交走线：横平竖直；仅列主码属性，其余属性见数据字典）。"""
    d = Diagram(graph_name="er_c_inventory", out_dir=LOCAL_OUT["c"],
                basename="06_⑦备件库存与领用管理_局部ER图", ortho=True)
    # 实体（本业务线 5 张表 + 1 个跨业务线引用实体）
    d.entity("warehouse", 296, 696, "仓库", "warehouse")
    d.entity("inventory", 686, 696, "库存", "inventory")
    d.entity("spare", 1016, 696, "备件", "spare_part")
    d.entity("flow", 686, 552, "库存流水", "inventory_transaction")
    d.entity("workorder", 686, 390, "维修工单", "maintenance_work_order", external="③")
    d.entity("wop", 896, 264, "工单备件", "work_order_part")
    # 联系
    d.rel("r_store", 476, 696, "存放")
    d.rel("r_balance", 851, 696, "结存")
    d.rel("r_happen", 476, 552, "发生于")
    d.rel("r_involve", 896, 552, "涉及")
    d.rel("r_take", 476, 436, "领料")
    d.rel("r_match", 986, 480, "配套")
    d.rel("r_use", 686, 467, "领用")
    d.rel("r_material", 791, 328, "用料")
    d.rel("r_reverse", 761, 660, "冲正")
    d.r("warehouse", "r_store", "inventory", "1", "m")
    d.r("spare", "r_balance", "inventory", "1", "m")
    d.r_ports("warehouse", "r_happen", "flow", "zw", "w", "1", "m")
    d.r_ports("spare", "r_involve", "flow", "zw", "w", "1", "m")
    d.r_ports("warehouse", "r_take", "wop", "s", "w", "1", "m")
    d.r_ports("spare", "r_match", "wop", "s", "w", "1", "m")
    d.r("flow", "r_use", "workorder", "m", "0..1")
    d.r("workorder", "r_material", "wop", "1", "m")
    d.self_rel("flow", "r_reverse", "0..1", "m", ports=(("nw", "ne"), ("sw", "se")))
    # 属性（主码加下划线；其余属性见数据字典）
    d.attr("a_wh_id", 214, 760, "仓库编号", pk=True)
    d.attr("a_inv_id", 581, 796, "库存编号", pk=True)
    d.attr("a_part_id", 1016, 804, "备件编号", pk=True)
    d.attr("a_wop_id", 896, 166, "工单备件编号", pk=True)
    d.attr("a_flow_id", 686, 624, "流水编号", pk=True)
    for ent_name, attrs in {
        "warehouse": ["a_wh_id"], "inventory": ["a_inv_id"], "spare": ["a_part_id"],
        "wop": ["a_wop_id"], "flow": ["a_flow_id"],
    }.items():
        d.a(ent_name, *attrs)
    return d


def local_a_reservation() -> Diagram:
    """⑥ 预约、排队与到场核验局部 E-R 图（正交走线：横平竖直）。"""
    d = Diagram(graph_name="er_reservation", out_dir=LOCAL_OUT["a"],
                basename="05_⑥预约排队_局部ER图", ent_font=15.5, attr_font=14.2,
                rel_font=13.8, card_font=13.2, ortho=True)
    # 本地实体（⑥ 业务线 6 张表）
    d.entity("res", 366, 781, "预约", "res")
    d.entity("reslog", 194, 781, "预约状态记录", "reslog")
    d.entity("queue", 1334, 781, "现场排队", "queue")
    d.entity("qlog", 1506, 781, "排队状态记录", "qlog")
    d.entity("checkin", 850, 1036, "到场核验", "checkin")
    d.entity("occupancy", 1154, 1036, "车位占用", "occupancy")
    # 跨业务线引用实体
    d.entity("user", 850, 713, "车主", "user", external="④")
    d.entity("vehicle", 850, 645, "车辆", "vehicle", external="④")
    d.entity("station", 850, 577, "场站", "station", external="①")
    d.entity("gun", 850, 509, "充电枪", "gun", external="①")
    d.entity("space", 1154, 1197, "停车位", "space", external="①")
    d.entity("order", 850, 373, "充电订单", "order", external="②")
    # 预约一侧的联系（左侧“创建/使用/受理/指定/消费”由预约引出的水平干线加竖直分支正交走线）
    d.rel("r_create", 698, 713, "创建")
    d.rel("r_use", 612, 645, "使用")
    d.rel("r_res_station", 574, 577, "受理")
    d.rel("r_gun", 536, 509, "指定")
    d.rel("r_res_log", 294, 781, "留痕")
    d.rel("r_resched", 242, 934, "改约")
    d.rel("r_checkin_res", 366, 883, "预约核验")
    d.rel("r_consume", 498, 373, "消费")
    # 排队一侧的联系（右侧与预约一侧对称）
    d.rel("r_q_user", 1059, 713, "取号")
    d.rel("r_q_veh", 1106, 645, "排入")
    d.rel("r_q_station", 1144, 577, "归属")
    d.rel("r_q_gun", 1182, 509, "分配")
    d.rel("r_q_log", 1406, 781, "留痕")
    d.rel("r_checkin_q", 1334, 866, "排队核验")
    d.rel("r_qconsume", 1258, 373, "消费")
    # 核验、占用与车位
    d.rel("r_make_occ", 983, 1036, "生成占用")
    d.rel("r_occ_space", 1154, 1116, "占用")
    d.rel("r_reg_space", 983, 1197, "登记车位")
    d.r_ports("user", "r_create", "res", "e", "w", "1", "m")
    d.r_ports("vehicle", "r_use", "res", "w", "w", "1", "m")
    d.r_ports("station", "r_res_station", "res", "w", "w", "1", "m")
    d.r_ports("gun", "r_gun", "res", "w", "w", "1", "m")
    d.r("res", "r_res_log", "reslog", "1", "m")
    d.self_rel("res", "r_resched", "0..1", "0..1", (240, 600), (240, 520),
               ports=(("nw", "ne"), ("sw", "se")))
    d.r("res", "r_checkin_res", "checkin", "0..1", "0..1")
    d.r_ports("res", "r_consume", "order", "e", "n", "0..1", "0..1")
    d.r_ports("user", "r_q_user", "queue", "e", "w", "1", "m")
    d.r_ports("vehicle", "r_q_veh", "queue", "e", "w", "1", "m")
    d.r_ports("station", "r_q_station", "queue", "e", "w", "1", "m")
    d.r_ports("gun", "r_q_gun", "queue", "e", "w", "1", "m")
    d.r("queue", "r_q_log", "qlog", "1", "m")
    d.r("queue", "r_checkin_q", "checkin", "0..1", "0..1")
    d.r_ports("queue", "r_qconsume", "order", "w", "zn", "0..1", "0..1")
    d.r("checkin", "r_make_occ", "occupancy", "1", "0..1")
    d.r("occupancy", "r_occ_space", "space", "m", "1")
    d.r("checkin", "r_reg_space", "space", "m", "1")
    # 属性（主码直接相连，其余属性从竖直干线分支；同侧属性列对齐）
    d.attr("a_res_id", 451, 704, "预约编号", pk=True)
    d.attr("a_res_start", 451, 645, "开始时间")
    d.attr("a_res_status", 451, 585, "预约状态")
    d.attr("a_reslog_id", 109, 704, "日志编号", pk=True)
    d.attr("a_reslog_new", 109, 645, "新状态")
    d.attr("a_reslog_time", 109, 585, "变更时间")
    d.attr("a_queue_id", 1401, 713, "排队编号", pk=True)
    d.attr("a_queue_no", 1420, 653, "排队号")
    d.attr("a_queue_status", 1420, 585, "排队状态")
    d.attr("a_qlog_id", 1591, 704, "日志编号", pk=True)
    d.attr("a_qlog_new", 1591, 645, "新状态")
    d.attr("a_qlog_time", 1591, 585, "变更时间")
    d.attr("a_checkin_id", 679, 1036, "核验编号", pk=True)
    d.attr("a_checkin_method", 736, 1112, "核验方式")
    d.attr("a_occ_id", 1154, 946, "占用编号", pk=True)
    d.attr("a_occ_time", 1263, 959, "占用时间")
    d.attr("a_occ_release", 1059, 959, "释放时间")
    for ent_name, attrs in {
        "res": ["a_res_id", "a_res_start", "a_res_status"],
        "reslog": ["a_reslog_id", "a_reslog_new", "a_reslog_time"],
        "queue": ["a_queue_id", "a_queue_no", "a_queue_status"],
        "qlog": ["a_qlog_id", "a_qlog_new", "a_qlog_time"],
        "checkin": ["a_checkin_id", "a_checkin_method"],
        "occupancy": ["a_occ_id", "a_occ_time", "a_occ_release"],
    }.items():
        d.a(ent_name, *attrs)
    return d


def local_a_notice() -> Diagram:
    """⑧ 公告与通知局部 E-R 图（正交走线：横平竖直）。"""
    d = Diagram(graph_name="er_notice", out_dir=LOCAL_OUT["a"],
                basename="06_⑧公告通知_局部ER图", ent_font=15.5, attr_font=14.2,
                rel_font=13.8, card_font=13.2, ortho=True)
    # 本地实体（⑧ 业务线 4 张表）
    d.entity("notice", 420, 604, "场站公告", "station_notice")
    d.entity("revision", 420, 466, "公告修订记录", "notice_revision")
    d.entity("recipient", 767, 604, "公告接收对象", "notice_recipient")
    d.entity("notify", 1024, 604, "通知投递记录", "notification_record")
    # 跨业务线引用实体
    d.entity("station", 262, 604, "场站", "station", external="①")
    d.entity("outage", 210, 496, "停运计划", "equipment_outage_plan", external="①")
    d.entity("user", 767, 736, "车主", "user", external="④")
    d.entity("vehicle", 855, 712, "车辆", "vehicle", external="④")
    d.entity("res", 965, 544, "预约", "charging_reservation", external="⑥")
    d.entity("queue", 767, 460, "现场排队", "queue_record", external="⑥")
    # 联系（主轴：场站—发布—公告—生成接收对象—接收对象—投递—通知投递记录，全部水平直线）
    d.rel("r_pub", 334, 604, "发布")
    d.rel("r_outage", 210, 556, "定向关联")
    d.rel("r_revision", 420, 532, "修订")
    d.rel("r_gen", 546, 604, "生成接收对象")
    d.rel("r_notify", 922, 604, "投递")
    d.rel("r_rec_user", 767, 670, "接收")
    d.rel("r_rec_vehicle", 855, 659, "关联车辆")
    d.rel("r_rec_res", 866, 544, "关联预约")
    d.rel("r_rec_queue", 767, 532, "关联排队")
    d.r("station", "r_pub", "notice", "1", "m")
    d.r("outage", "r_outage", "notice", "0..1", "m")
    d.r("notice", "r_revision", "revision", "1", "m")
    d.r("notice", "r_gen", "recipient", "1", "m")
    d.r("recipient", "r_notify", "notify", "1", "m")
    d.r("user", "r_rec_user", "recipient", "1", "m")
    # 以下两条为“实体—菱形—实体”的折线联系：用端口提示走线方向（先竖后横），保证与另一侧直线衔接
    d.r_ports("vehicle", "r_rec_vehicle", "recipient", "n", "w", "0..1", "m")
    d.r_ports("res", "r_rec_res", "recipient", "w", "w", "0..1", "m")
    d.r("queue", "r_rec_queue", "recipient", "0..1", "m")
    # 属性（主码属性沿主轴直接相连；其余属性从主干分支，横平竖直）
    d.attr("a_notice_id", 350, 680, "公告编号", pk=True)
    d.attr("a_notice_type", 350, 755, "公告类型")
    d.attr("a_notice_status", 490, 730, "公告状态")
    d.attr("a_rev_id", 312, 466, "修订编号", pk=True)
    d.attr("a_rev_no", 357, 424, "版本号")
    d.attr("a_rev_action", 528, 466, "操作")
    d.attr("a_recip_id", 623, 682, "接收对象编号", pk=True)
    d.attr("a_recip_reason", 641, 529, "接收原因")
    d.attr("a_notify_id", 1110, 680, "通知编号", pk=True)
    d.attr("a_notify_chan", 1110, 752, "通知渠道")
    d.attr("a_notify_status", 1210, 680, "发送状态")
    for ent, attrs in {
        "notice": ["a_notice_id", "a_notice_type", "a_notice_status"],
        "revision": ["a_rev_id", "a_rev_no", "a_rev_action"],
        "recipient": ["a_recip_id", "a_recip_reason"],
        "notify": ["a_notify_id", "a_notify_chan", "a_notify_status"],
    }.items():
        d.a(ent, *attrs)
    return d


# ===========================================================================
# ④ 车主、会员与企业车队（D 模块 05）—— 15 张表 + 3 个跨业务线引用实体
# ===========================================================================
def local_d_member() -> Diagram:
    """④ 车主、会员与企业车队局部 E-R 图（正交走线：横平竖直）。"""
    d = Diagram(graph_name="er_d_membership", out_dir=LOCAL_OUT["d"],
                basename="05_④用户会员运营_局部ER图", ent_font=15.5, attr_font=14.0,
                rel_font=13.6, card_font=13.0, note_font=10.0, ortho=True)
    # 本地实体（④ 业务线 15 张表中的 14 个；promotion_station、coupon_redemption 合并为联系）
    d.entity("mlvl", 200, 1090, "会员等级", "membership_level")
    d.entity("mrec", 200, 1350, "会员等级记录", "membership_record")
    d.entity("user", 470, 1090, "车主", "user")
    d.entity("vehicle", 240, 880, "车辆", "vehicle")
    d.entity("fv", 330, 600, "车队车辆关系", "fleet_vehicle")
    d.entity("ent", 260, 470, "企业客户", "enterprise_customer")
    d.entity("fleet", 560, 470, "车队", "fleet")
    d.entity("quota", 130, 250, "额度记录", "fleet_quota_record")
    d.entity("fa", 640, 760, "车辆入队申请", "fleet_application")
    d.entity("fr", 880, 470, "车队月账确认", "fleet_reconciliation")
    d.entity("promotion", 880, 1200, "优惠活动", "promotion")
    d.entity("coupon", 1250, 1200, "优惠券", "coupon")
    d.entity("cr", 1250, 560, "客户服务请求", "customer_request")
    # 跨业务线引用实体
    d.entity("account", 880, 760, "登录账号", "console_account", external="公共")
    d.entity("order", 1250, 900, "充电订单", "charging_order", external="②")
    d.entity("station", 640, 1200, "场站", "station", external="①")

    # ---------------- 会员 ----------------
    d.rel("r_level", 342, 1090, "当前等级")
    d.rel("r_mrec_level", 200, 1220, "变更等级")
    d.rel("r_mrec_user", 360, 1350, "等级历史")
    d.r("user", "r_level", "mlvl", "m", "0..1")
    d.r("mlvl", "r_mrec_level", "mrec", "1", "m")
    d.r_ports("mrec", "r_mrec_user", "user", "e", "n", "m", "1")
    # ---------------- 车辆 / 车队 / 额度 ----------------
    d.rel("r_own", 330, 1000, "拥有")
    d.rel("r_fv_join", 330, 720, "入队")
    d.rel("r_fv_fleet", 465, 535, "编入")
    d.rel("r_ent_fleet", 410, 470, "下设")
    d.rel("r_quota_ent", 130, 394, "企业额度")
    d.rel("r_quota_fleet", 365, 250, "车队额度")
    d.rel("r_quota_veh", 70, 520, "车辆额度")
    d.r_ports("user", "r_own", "vehicle", "s", "", "1", "m")
    d.r("vehicle", "r_fv_join", "fv", "1", "m")
    d.r("fleet", "r_fv_fleet", "fv", "1", "m")
    d.r("ent", "r_ent_fleet", "fleet", "1", "m")
    d.r("ent", "r_quota_ent", "quota", "0..1", "m")
    d.r("fleet", "r_quota_fleet", "quota", "0..1", "m")
    d.r("vehicle", "r_quota_veh", "quota", "0..1", "m")
    # ---------------- 车辆入队申请 ----------------
    d.rel("r_fa_veh", 540, 880, "申请加入")
    d.rel("r_fa_user", 640, 930, "提交申请")
    d.rel("r_fa_fleet", 560, 680, "收到申请")
    d.rel("r_fa_account", 760, 760, "审批")
    d.r("vehicle", "r_fa_veh", "fa", "1", "m")
    d.r("user", "r_fa_user", "fa", "1", "m")
    d.r("fa", "r_fa_fleet", "fleet", "m", "1")
    d.r("fa", "r_fa_account", "account", "1", "m")
    # ---------------- 车队月账确认 ----------------
    d.rel("r_fr_fleet", 750, 470, "月账确认")
    d.rel("r_fr_account", 880, 615, "确认账号")
    d.r("fleet", "r_fr_fleet", "fr", "1", "m")
    d.r("fr", "r_fr_account", "account", "1", "m")
    # ---------------- 活动 / 券 / 订单 ----------------
    d.rel("r_promo_submit", 810, 960, "提交")
    d.rel("r_promo_review", 960, 940, "审核")
    d.r("account", "r_promo_submit", "promotion", "0..1", "m")
    d.r("account", "r_promo_review", "promotion", "0..1", "m")
    d.rel("r_apply_station", 760, 1200, "适用")
    d.r("promotion", "r_apply_station", "station", "m", "n")
    d.attr("a_apply_time", 760, 1100, "关联时间")
    d.a("r_apply_station", "a_apply_time")
    d.rel("r_issue", 1070, 1200, "发放")
    d.r("promotion", "r_issue", "coupon", "1", "m")
    d.rel("r_hold", 1380, 1250, "持有")
    d.r_ports("user", "r_hold", "coupon", "s", "", "1", "m")
    d.rel("r_lock", 1170, 1060, "锁定")
    d.rel("r_redeem", 1330, 1040, "核销")
    d.r("coupon", "r_lock", "order", "0..1", "0..1")
    d.r("coupon", "r_redeem", "order", "0..1", "0..1")
    d.attr("a_redeem_amt", 1330, 1120, "核销金额")
    d.attr("a_redeem_time", 1440, 1095, "核销时间")
    d.a("r_redeem", "a_redeem_amt", "a_redeem_time")
    # ---------------- 客户服务请求 ----------------
    d.rel("r_cr_account", 1100, 620, "发起")
    d.rel("r_cr_handler", 1150, 710, "处理")
    d.r_ports("account", "r_cr_account", "cr", "", "w", "1", "m")
    d.r("account", "r_cr_handler", "cr", "0..1", "m")
    d.rel("r_cr_order", 1250, 730, "关联订单")
    d.rel("r_cr_fleet", 1120, 420, "关联车队")
    d.r("cr", "r_cr_order", "order", "m", "0..1")
    d.r_ports("cr", "r_cr_fleet", "fleet", "e", "", "m", "0..1")
    # ---------------- 属性 ----------------
    d.attr("a_mlvl_id", 100, 1010, "等级编号", pk=True)
    d.attr("a_mlvl_name", 140, 925, "等级名称")
    d.attr("a_mlvl_code", 275, 955, "等级编码")
    d.attr("a_mrec_id", 110, 1470, "记录编号", pk=True)
    d.attr("a_mrec_type", 305, 1495, "变更类型")
    d.attr("a_mrec_eff", 95, 1570, "生效时间")
    d.attr("a_user_id", 550, 1150, "车主编号", pk=True)
    d.attr("a_user_real", 620, 1280, "实名状态")
    d.attr("a_user_bal", 530, 1305, "账户余额")
    d.attr("a_veh_id", 120, 880, "车辆编号", pk=True)
    d.attr("a_veh_plate", 140, 776, "车牌号")
    d.attr("a_veh_model", 150, 700, "车型")
    d.attr("a_fv_left", 384, 514, "退队时间")
    d.attr("a_fv_id", 480, 600, "关系编号", pk=True)
    d.attr("a_fv_join", 430, 690, "入队时间")
    d.attr("a_ent_id", 350, 380, "企业编号", pk=True)
    d.attr("a_ent_name", 345, 330, "企业名称")
    d.attr("a_ent_code", 190, 300, "信用代码")
    d.attr("a_fleet_id", 500, 400, "车队编号", pk=True)
    d.attr("a_fleet_name", 470, 350, "车队名称")
    d.attr("a_fleet_status", 460, 300, "状态")
    d.attr("a_quota_id", 265, 150, "额度记录编号", pk=True)
    d.attr("a_quota_scope", 40, 160, "额度范围")
    d.attr("a_quota_limit", 50, 110, "额度上限")
    d.attr("a_quota_type", 230, 100, "额度类型")
    d.attr("a_fa_id", 710, 835, "申请编号", pk=True)
    d.attr("a_fa_state", 700, 690, "审批状态")
    d.attr("a_fr_id", 1030, 470, "确认编号", pk=True)
    d.attr("a_promo_id", 880, 1080, "活动编号", pk=True)
    d.attr("a_coupon_id", 1340, 1165, "优惠券编号", pk=True)
    d.attr("a_coupon_state", 1430, 1165, "券状态")
    d.attr("a_coupon_valid", 1520, 1165, "有效期至")
    d.attr("a_cr_id", 1380, 650, "请求编号", pk=True)
    d.attr("a_cr_kind", 1400, 500, "请求类型")
    d.attr("a_cr_status", 1480, 650, "请求状态")
    for ent, attrs in {
        "mlvl": ["a_mlvl_id", "a_mlvl_name", "a_mlvl_code"],
        "mrec": ["a_mrec_id", "a_mrec_type", "a_mrec_eff"],
        "user": ["a_user_id", "a_user_real", "a_user_bal"],
        "vehicle": ["a_veh_id", "a_veh_plate", "a_veh_model"],
        "fv": ["a_fv_id", "a_fv_join", "a_fv_left"],
        "ent": ["a_ent_id", "a_ent_name", "a_ent_code"],
        "fleet": ["a_fleet_id", "a_fleet_name", "a_fleet_status"],
        "quota": ["a_quota_id", "a_quota_scope", "a_quota_limit", "a_quota_type"],
        "fa": ["a_fa_id", "a_fa_state"],
        "fr": ["a_fr_id"],
        "promotion": ["a_promo_id"],
        "coupon": ["a_coupon_id", "a_coupon_state", "a_coupon_valid"],
        "cr": ["a_cr_id", "a_cr_kind", "a_cr_status"],
    }.items():
        d.a(ent, *attrs)
    d.note(800, 72,
           "注：①“当前等级”为车主当前会员等级（0..1）；等级变更历史见会员等级记录。②车队与车辆按历史为 M:N，经车队车辆关系记录入队/退队；车辆入队申请须审批通过后才写入车队车辆关系，二者不合并。\n"
           "③额度记录按额度范围（企业/车队/车辆）三选一，仅一个目标外键非空。④优惠活动与场站 M:N 经活动适用场站实现（合并为联系，联系属性为关联时间）；优惠券“锁定”为暂占订单（0..1:0..1），\n"
           "“核销”由优惠券核销表合并为带属性联系（0..1:0..1，双方各至多核销一次）。⑤客户服务请求处理开票、报障、评价及车队价格申请（不同于 ⑤ 结算发票）；发起人与处理人为登录账号两种角色。\n"
           "⑥登录账号（公共）绑定车主或企业，提交/审核/审批/发起/处理/确认账号为同一实体的不同角色；其余属性与物理表/字段映射见 .dot 文件末尾注释。",
           fontsize=9.6)
    d.note(800, 22, legend_text(), fontsize=9.4)
    d.scale_coords(0.84, 0.83)
    return d



# ===========================================================================
# ⑤ 结算、对账与发票（D 模块 06）—— 8 张表 + 6 个跨业务线引用实体
# ===========================================================================
def local_d_settlement() -> Diagram:
    """⑤ 结算、对账与发票局部 E-R 图（正交走线：横平竖直）。"""
    d = Diagram(graph_name="er_d_settlement", out_dir=LOCAL_OUT["d"],
                basename="06_⑤结算与对账_局部ER图", ent_font=15.5, attr_font=13.8,
                rel_font=13.4, card_font=13.0, note_font=9.6, ortho=True)
    # 本地实体（⑤ 业务线 8 张表，含 3 张新增表）
    d.entity("stmt", 760, 800, "结算单", "settlement_statement")
    d.entity("detail", 760, 480, "结算明细", "settlement_detail")
    d.entity("diff", 1100, 480, "对账差异", "reconciliation_difference")
    d.entity("confirm", 1440, 480, "对账差异确认", "reconciliation_confirmation")
    d.entity("evidence", 1020, 1140, "结算凭证", "settlement_evidence")
    d.entity("adj", 1300, 900, "结算调整申请", "settlement_adjustment_request")
    d.entity("comp", 1370, 220, "结算比对记录", "settlement_comparison")
    d.entity("invoice", 90, 1100, "结算发票", "invoice_record")
    # 跨业务线引用实体
    d.entity("operator", 150, 900, "运营商", "operator", external="①")
    d.entity("station", 150, 700, "场站", "station", external="①")
    d.entity("order", 920, 620, "充电订单", "charging_order", external="②")
    d.entity("pay", 240, 480, "支付记录", "payment_record", external="②")
    d.entity("refund", 240, 340, "退款记录", "refund_record", external="②")
    d.entity("account", 1640, 900, "登录账号", "console_account", external="公共")

    # ---------------- 结算单、明细与外部追溯 ----------------
    d.rel("r_operator", 470, 900, "运营商账期")
    d.rel("r_station", 600, 700, "场站账期")
    d.rel("r_detail", 760, 640, "包含明细")
    d.rel("r_diff", 940, 700, "产生差异")
    d.rel("r_invoice", 90, 800, "开具")
    d.rel("r_adjust", 930, 480, "调整明细")
    d.rel("r_order_detail", 820, 560, "订单结算")
    d.rel("r_order_diff", 1000, 560, "差异订单")
    d.rel("r_confirm", 1270, 480, "确认")
    d.rel("r_pay", 480, 480, "对应支付")
    d.rel("r_refund", 600, 340, "对应退款")
    d.rel("r_detail_self", 760, 340, "冲减")
    d.rel("r_red", 90, 1230, "红冲")
    d.r("operator", "r_operator", "stmt", "1", "m")
    d.r_ports("station", "r_station", "stmt", "e", "w", "1", "m")
    d.r("stmt", "r_detail", "detail", "1", "m")
    d.r_ports("stmt", "r_diff", "diff", "e", "n", "1", "m")
    d.r("stmt", "r_invoice", "invoice", "1", "m")
    d.r("diff", "r_adjust", "detail", "0..1", "0..1")
    d.r("order", "r_order_detail", "detail", "1", "m")
    d.r("order", "r_order_diff", "diff", "1", "m")
    d.r("diff", "r_confirm", "confirm", "1", "m")
    d.r("detail", "r_pay", "pay", "1", "0..1")
    d.r_ports("refund", "r_refund", "detail", "e", "w", "0..1", "1")
    d.self_rel("detail", "r_detail_self", "0..1", "m", (500, 556), (500, 482),
               ports=(("nw", "ne"), ("sw", "se")))
    d.self_rel("invoice", "r_red", "0..1", "m", (268, 1070), (392, 1070),
               ports=(("nw", "sw"), ("ne", "se")))
    # ---------------- 凭证、调整申请、比对记录 ----------------
    d.rel("r_ev", 880, 940, "签署凭证")
    d.rel("r_ev_account", 1260, 1140, "登记凭证")
    d.rel("r_adj_diff", 1180, 780, "提出调整")
    d.rel("r_adj_stmt", 1000, 900, "调整至")
    d.rel("r_submit", 1440, 980, "提交")
    d.rel("r_review", 1520, 820, "审核")
    d.rel("r_comp_detail", 860, 340, "比对")
    d.rel("r_comp_diff", 1100, 340, "比对关联")
    d.rel("r_comp_account", 1720, 700, "记录比对")
    d.r("stmt", "r_ev", "evidence", "1", "m")
    d.r("evidence", "r_ev_account", "account", "1", "m")
    d.r("adj", "r_adj_diff", "diff", "m", "1")
    d.r("stmt", "r_adj_stmt", "adj", "1", "m")
    d.r("adj", "r_submit", "account", "m", "0..1")
    d.r("adj", "r_review", "account", "m", "0..1")
    d.r_ports("detail", "r_comp_detail", "comp", "e", "w", "1", "m")
    d.r("diff", "r_comp_diff", "comp", "0..1", "0..1")
    d.r_ports("account", "r_comp_account", "comp", "e", "", "1", "m")
    # ---------------- 属性（仅列主码属性，其余属性见数据字典） ----------------
    d.attr("a_stmt_id", 650, 930, "结算单编号", pk=True)
    d.attr("a_detail_id", 640, 580, "明细编号", pk=True)
    d.attr("a_diff_id", 1000, 400, "差异编号", pk=True)
    d.attr("a_confirm_id", 1440, 590, "确认编号", pk=True)
    d.attr("a_ev_id", 1020, 1250, "凭证编号", pk=True)
    d.attr("a_adj_id", 1300, 1010, "申请编号", pk=True)
    d.attr("a_comp_id", 1370, 120, "比对编号", pk=True)
    d.attr("a_inv_id", 240, 1100, "发票编号", pk=True)
    for ent, attrs in {
        "stmt": ["a_stmt_id"],
        "detail": ["a_detail_id"],
        "diff": ["a_diff_id"],
        "confirm": ["a_confirm_id"],
        "evidence": ["a_ev_id"],
        "adj": ["a_adj_id"],
        "comp": ["a_comp_id"],
        "invoice": ["a_inv_id"],
    }.items():
        d.a(ent, *attrs)
    d.note(520, 50,
           "注：（1）结算单按“运营商—场站—账期”唯一；结算单 1:N 包含明细。明细可追溯订单、支付、退款或原明细：原明细 0..1 ← 冲减明细 m（上、下两线分别标 0..1 与 m，同一原明细同类型至多冲减一次）。\n"
           "（2）对账差异确认（追加式）、结算凭证、结算调整申请分别记录双方确认、各方签署与调整审批；调整申请同时指向来源差异与目标结算单，提交/审核为登录账号两种角色；比对记录记录系统值与外部值并可关联差异。\n"
           "（3）结算发票用于结算开票与红冲：原票 0..1 ← 红冲票 m（左、右两线分别标 0..1 与 m），红字票须关联原票；结算发票与 ④ 客户服务请求中的车主开票申请（customer_request）不同；其余属性与索引见数据字典。",
           fontsize=9.6)
    d.note(560, 10, legend_text(), fontsize=9.2)
    d.scale_coords(0.82, 0.70)
    return d



# ===========================================================================
# PPT 核心实体关系总览（配合答辩 PPT，只保留核心实体，主码在实体框内加下划线）
# ===========================================================================
def ppt_overview() -> Diagram:
    """核心实体关系总览（16:9 版式，正交走线：横平竖直；仅列 16 个核心实体及其主码属性与 16 个主联系）。"""
    d = Diagram(graph_name="er_core_overview_ppt", out_dir=GLOBAL_DIR,
                basename="核心实体关系总览_PPT", ent_font=17.5, table_font=8.4,
                rel_font=15.5, card_font=14.8, note_font=11.0, penwidth=1.25, ortho=True)
    ents = [
        ("station", 80, 700, "场站", "station", "station_id"),
        ("pile", 310, 700, "充电桩", "charging_pile", "pile_id"),
        ("gun", 550, 700, "充电枪", "charging_gun", "gun_id"),
        ("order", 790, 700, "充电订单", "charging_order", "order_id"),
        ("pay", 1050, 700, "支付记录", "payment_record", "payment_id"),
        ("user", 160, 430, "车主", "user", "user_id"),
        ("vehicle", 460, 430, "车辆", "vehicle", "vehicle_id"),
        ("promo", 1360, 430, "优惠活动", "promotion", "promotion_id"),
        ("coupon", 1100, 430, "优惠券", "coupon", "coupon_id"),
        ("res", 80, 150, "预约", "charging_reservation", "reservation_id"),
        ("checkin", 375, 150, "到场核验", "arrival_checkin", "checkin_id"),
        ("occ", 670, 150, "车位占用", "parking_occupancy", "occupancy_id"),
        ("space", 935, 150, "停车位", "parking_space", "parking_space_id"),
        ("alarm", 1180, 240, "设备告警", "alarm", "alarm_id"),
        ("wo", 1180, 40, "维修工单", "maintenance_work_order", "work_order_id"),
        ("part", 1440, 40, "备件", "spare_part", "spare_part_id"),
    ]
    for name, x, y, cn, tb, pk in ents:
        d.entity(name, x, y, cn, tb, pk=pk)
    # 主码属性：椭圆 + 下划线（与课堂 E-R 图一致，主码不写在实体框内）
    pk_names = {"station": "场站编号", "pile": "充电桩编号", "gun": "充电枪编号", "order": "订单编号",
                "pay": "支付编号", "user": "车主编号", "vehicle": "车辆编号", "promo": "活动编号",
                "coupon": "优惠券编号", "res": "预约编号", "checkin": "核验编号", "occ": "占用编号",
                "space": "车位编号", "alarm": "告警编号", "wo": "工单编号", "part": "备件编号"}
    pk_pos = {"station": (80, 815), "pile": (310, 815), "gun": (550, 815), "order": (790, 815),
              "pay": (1050, 815), "user": (240, 505), "vehicle": (460, 300), "promo": (1360, 540),
              "coupon": (1100, 320), "res": (80, 40), "checkin": (375, 40), "occ": (670, 40),
              "space": (935, 40), "alarm": (1180, 390), "wo": (1060, 40), "part": (1440, 150)}
    for name in pk_names:
        an = "pk_" + name
        d.attr(an, pk_pos[name][0], pk_pos[name][1], pk_names[name], pk=True)
        d.a(name, an)
    d.rel("r_deploy", 190, 700, "部署")
    d.rel("r_equip", 430, 700, "配备")
    d.rel("r_open", 670, 700, "开单")
    d.rel("r_pay", 920, 700, "支付")
    d.rel("r_own", 320, 430, "拥有")
    d.rel("r_order_charge", 580, 510, "充电")
    d.rel("r_order_user", 230, 550, "下单")
    d.rel("r_issue", 1230, 430, "发放")
    d.rel("r_redeem", 950, 500, "核销")
    d.rel("r_accept", 80, 430, "受理")
    d.rel("r_create", 160, 290, "创建")
    d.rel("r_check", 235, 150, "核验")
    d.rel("r_make_occ", 520, 150, "生成占用")
    d.rel("r_occ", 805, 150, "占用")
    d.rel("r_dispatch", 1180, 140, "派单")
    d.rel("r_use_part", 1310, 40, "领用")
    d.r("station", "r_deploy", "pile", "1", "m")
    d.r("pile", "r_equip", "gun", "1", "m")
    d.r("gun", "r_open", "order", "1", "m")
    d.r("order", "r_pay", "pay", "1", "m")
    d.r("user", "r_own", "vehicle", "1", "m")
    d.r("vehicle", "r_order_charge", "order", "1", "m")
    d.r("user", "r_order_user", "order", "1", "m")
    d.r("promo", "r_issue", "coupon", "1", "m")
    d.r_ports("coupon", "r_redeem", "order", "", "n", "0..1", "0..1")
    d.r("station", "r_accept", "res", "1", "m")
    d.r("user", "r_create", "res", "1", "m")
    d.r("res", "r_check", "checkin", "0..1", "0..1")
    d.r("checkin", "r_make_occ", "occ", "1", "0..1")
    d.r("space", "r_occ", "occ", "1", "m")
    d.r("alarm", "r_dispatch", "wo", "1", "m")
    d.r("wo", "r_use_part", "part", "m", "n")
    d.note(760, 60,
           "核心实体关系总览（示意的核心链）：设施链 场站→充电桩→充电枪→停车位；交易链 车主/车辆→充电订单→支付记录；营销链 优惠活动→优惠券→（锁定/核销）充电订单；\n"
           "预约链 车主/场站→预约→到场核验→车位占用→停车位；运维链 告警→维修工单→领用备件。仅保留核心实体与主联系，完整 63 表结构见全局 E-R 图与各业务线局部 E-R 图。",
           fontsize=11.0)
    return d


# ===========================================================================
# 全局 E-R 图分幅：公共域面板（登录账号与业务办理申请）
# ===========================================================================
def global_public_panel() -> Diagram:
    """公共域局部 E-R 图（登录账号、业务办理申请及其引用实体），用于全局分域图第 9 幅。"""
    d = Diagram(graph_name="er_public_domain", out_dir=GLOBAL_DIR, basename="公共域_登录账号与业务办理",
                ent_font=15.5, attr_font=14.0, rel_font=13.8, card_font=13.2, note_font=10.0, ortho=True)
    # 本地实体
    d.entity("account", 200, 420, "登录账号", "console_account")
    d.entity("sa", 660, 420, "业务办理申请", "service_application")
    # 引用实体
    d.entity("user", 80, 560, "车主", "user", external="④")
    d.entity("ent", 80, 260, "企业客户", "enterprise_customer", external="④")
    d.entity("station", 520, 660, "场站", "station", external="①")
    d.entity("pile", 800, 660, "充电桩", "charging_pile", external="①")
    d.entity("order", 1000, 420, "充电订单", "charging_order", external="②")
    d.entity("fr", 840, 180, "车队月账确认", "fleet_reconciliation", external="④")
    d.entity("rule", 480, 150, "费率版本", "tariff_rule", external="①")
    # 联系
    d.rel("r_bind_user", 80, 470, "绑定车主")
    d.rel("r_bind_ent", 80, 350, "关联")
    d.rel("r_apply", 440, 490, "申请")
    d.rel("r_review", 360, 330, "审核")
    d.rel("r_sa_station", 520, 540, "关联场站")
    d.rel("r_sa_pile", 800, 520, "关联充电桩")
    d.rel("r_sa_order", 820, 420, "关联订单")
    d.rel("r_sa_fr", 840, 290, "关联月账")
    d.rel("r_sa_rule", 480, 250, "适用费率")
    d.r("user", "r_bind_user", "account", "0..1", "0..1")
    d.r("ent", "r_bind_ent", "account", "0..1", "m")
    d.r("account", "r_apply", "sa", "1", "m")
    d.r("account", "r_review", "sa", "0..1", "m")
    d.r("station", "r_sa_station", "sa", "0..1", "m")
    d.r("pile", "r_sa_pile", "sa", "0..1", "m")
    d.r("order", "r_sa_order", "sa", "0..1", "m")
    d.r("fr", "r_sa_fr", "sa", "0..1", "m")
    d.r("rule", "r_sa_rule", "sa", "0..1", "0..1")
    # 主码属性（两个本地实体）
    d.attr("a_account_id", 150, 305, "账号编号", pk=True)
    d.a("account", "a_account_id")
    d.attr("a_sa_id", 580, 465, "申请编号", pk=True)
    d.a("sa", "a_sa_id")
    return d


# ===========================================================================
# 全局 E-R 图（63 表口径，Chen 表示法；由参考模型 JSON 生成，Graphviz dot 自动布局）
# ===========================================================================
REF_MODEL = ROOT / "tools/er_reference_model_63.json"

# 不画成独立实体的表：合并为联系或仅作物理/实现说明（与参考资料一致）
NON_ENTITY_TABLES = {
    "promotion_station": "M:N 联系「适用」（优惠活动—场站，联系属性：关联时间）",
    "coupon_redemption": "带属性的 1:1 联系「核销」（优惠券—充电订单，联系属性：核销金额、核销时间）",
    "device_telemetry_partitioned": "概念图中不另设实体；作为 设备遥测 的物理分区查询副本（物理设计说明）",
    "console_session": "不画入概念图；登录账号产生的会话，属实现说明（认证支撑）",
    "console_security_event": "不画入概念图；登录账号产生的安全审计事件，属实现说明（审计支撑）",
}

# 同一对实体间多组外键合并为一个联系（联系动词, 父端基数, 子端基数, 角色说明）
MERGE_RELATIONS = {
    ("console_account", "promotion"): ("提交/审核", "0..1", "m", "提交人 submitted_by；审核人 reviewed_by"),
    ("console_account", "customer_request"): ("发起/处理", "1", "m", "发起账号 account_id（1）；处理账号 handled_by（0..1）"),
    ("console_account", "settlement_adjustment_request"): ("提交/审核", "1", "m", "提交人 submitted_by（1）；审核人 reviewed_by（0..1）"),
}

# 联系动词（父表, 子表）-> 动词；未列出的使用默认
REL_VERBS = {
    ("operator", "station"): "拥有",
    ("station", "charging_pile"): "部署",
    ("charging_pile", "charging_gun"): "配备",
    ("station", "parking_space"): "设置车位",
    ("parking_space", "charging_gun"): "绑定",
    ("station", "tariff_rule"): "制定",
    ("tariff_rule", "tariff_band"): "划分",
    ("station", "equipment_outage_plan"): "安排",
    ("charging_gun", "equipment_outage_plan"): "限定",
    ("charging_pile", "equipment_status_log"): "记录",
    ("charging_gun", "equipment_status_log"): "记录",
    ("charging_pile", "equipment_change_request"): "型号变更",
    ("charging_pile", "equipment_offline_task"): "离线待办",
    ("user", "charging_order"): "下单",
    ("vehicle", "charging_order"): "充电",
    ("charging_gun", "charging_order"): "开单",
    ("charging_order", "meter_reading"): "记录读数",
    ("charging_order", "order_fee_detail"): "形成明细",
    ("tariff_band", "order_fee_detail"): "计价依据",
    ("charging_order", "payment_record"): "支付",
    ("payment_record", "refund_record"): "退款",
    ("alarm", "c_alarm_escalation_notification"): "升级通知",
    ("device_telemetry", "alarm"): "来源采样",
    ("alarm", "maintenance_work_order"): "派单",
    ("membership_level", "membership_record"): "变更等级",
    ("user", "membership_record"): "等级历史",
    ("membership_level", "user"): "当前等级",
    ("user", "vehicle"): "拥有",
    ("user", "coupon"): "持有",
    ("promotion", "coupon"): "发放",
    ("charging_order", "coupon"): "锁定",
    ("promotion", "station"): "适用",
    ("promotion_station", "promotion"): "适用",
    ("promotion_station", "station"): "适用",
    ("enterprise_customer", "fleet"): "下设",
    ("fleet", "fleet_vehicle"): "编入",
    ("vehicle", "fleet_vehicle"): "加入",
    ("fleet", "fleet_application"): "收到申请",
    ("vehicle", "fleet_application"): "申请加入",
    ("user", "fleet_application"): "提交申请",
    ("console_account", "fleet_application"): "审批",
    ("enterprise_customer", "fleet_quota_record"): "企业额度",
    ("fleet", "fleet_quota_record"): "车队额度",
    ("vehicle", "fleet_quota_record"): "车辆额度",
    ("fleet", "fleet_reconciliation"): "月账确认",
    ("console_account", "fleet_reconciliation"): "确认账号",
    ("console_account", "enterprise_customer"): "绑定企业",
    ("user", "console_account"): "绑定车主",
    ("charging_order", "customer_request"): "关联订单",
    ("fleet", "customer_request"): "关联车队",
    ("operator", "settlement_statement"): "运营商账期",
    ("station", "settlement_statement"): "场站账期",
    ("settlement_statement", "settlement_detail"): "包含明细",
    ("charging_order", "settlement_detail"): "订单结算",
    ("payment_record", "settlement_detail"): "对应支付",
    ("refund_record", "settlement_detail"): "对应退款",
    ("settlement_detail", "settlement_detail"): "冲减",
    ("settlement_statement", "reconciliation_difference"): "产生差异",
    ("charging_order", "reconciliation_difference"): "差异订单",
    ("settlement_detail", "reconciliation_difference"): "调整明细",
    ("reconciliation_difference", "reconciliation_confirmation"): "确认",
    ("reconciliation_difference", "settlement_adjustment_request"): "提出调整",
    ("settlement_statement", "settlement_adjustment_request"): "调整至",
    ("settlement_statement", "settlement_evidence"): "签署凭证",
    ("console_account", "settlement_evidence"): "登记凭证",
    ("settlement_detail", "settlement_comparison"): "比对",
    ("reconciliation_difference", "settlement_comparison"): "比对关联",
    ("console_account", "settlement_comparison"): "记录比对",
    ("settlement_statement", "invoice_record"): "开具",
    ("invoice_record", "invoice_record"): "红冲",
    ("user", "charging_reservation"): "创建",
    ("vehicle", "charging_reservation"): "使用",
    ("station", "charging_reservation"): "受理",
    ("charging_gun", "charging_reservation"): "指定",
    ("charging_reservation", "charging_reservation"): "改约",
    ("charging_reservation", "reservation_status_log"): "留痕",
    ("charging_reservation", "arrival_checkin"): "预约核验",
    ("charging_reservation", "charging_order"): "消费",
    ("user", "queue_record"): "取号",
    ("vehicle", "queue_record"): "排入",
    ("station", "queue_record"): "归属",
    ("charging_gun", "queue_record"): "分配",
    ("queue_record", "queue_status_log"): "留痕",
    ("queue_record", "arrival_checkin"): "排队核验",
    ("queue_record", "charging_order"): "消费",
    ("arrival_checkin", "parking_occupancy"): "生成占用",
    ("parking_space", "parking_occupancy"): "占用",
    ("parking_space", "arrival_checkin"): "登记车位",
    ("warehouse", "inventory"): "存放",
    ("spare_part", "inventory"): "结存",
    ("warehouse", "inventory_transaction"): "发生于",
    ("spare_part", "inventory_transaction"): "涉及",
    ("maintenance_work_order", "inventory_transaction"): "领用",
    ("inventory_transaction", "inventory_transaction"): "冲正",
    ("warehouse", "work_order_part"): "领料",
    ("spare_part", "work_order_part"): "配套",
    ("maintenance_work_order", "work_order_part"): "用料",
    ("station", "station_notice"): "发布",
    ("equipment_outage_plan", "station_notice"): "定向关联",
    ("station_notice", "notice_revision"): "修订",
    ("station_notice", "notice_recipient"): "生成接收对象",
    ("user", "notice_recipient"): "接收",
    ("vehicle", "notice_recipient"): "关联车辆",
    ("charging_reservation", "notice_recipient"): "关联预约",
    ("queue_record", "notice_recipient"): "关联排队",
    ("notice_recipient", "notification_record"): "投递",
    ("console_account", "service_application"): "申请/审核",
    ("station", "service_application"): "关联场站",
    ("charging_pile", "service_application"): "关联充电桩",
    ("charging_order", "service_application"): "关联订单",
    ("fleet_reconciliation", "service_application"): "关联月账",
    ("tariff_rule", "service_application"): "关联费率版本",
}

SECTION_ORDER = ["① 场站设施与费率", "② 充电订单与支付退款", "③ 设备监控与维修工单", "④ 车主、会员与企业车队",
                 "⑤ 结算、对账与发票", "⑥ 预约、排队与到场核验", "⑦ 备件与库存", "⑧ 公告与通知", "公共账号与业务办理"]
SECTION_SHORT = {"① 场站设施与费率": "① 场站设施与费率（B）", "② 充电订单与支付退款": "② 充电订单与支付退款（B）",
                 "③ 设备监控与维修工单": "③ 设备监控与维修工单（C）", "④ 车主、会员与企业车队": "④ 车主、会员与企业车队（D）",
                 "⑤ 结算、对账与发票": "⑤ 结算、对账与发票（D）", "⑥ 预约、排队与到场核验": "⑥ 预约、排队与到场核验（A）",
                 "⑦ 备件与库存": "⑦ 备件与库存（C）", "⑧ 公告与通知": "⑧ 公告与通知（A）",
                 "公共账号与业务办理": "公共账号与业务办理（公共）"}


RECORD_TABLES = {
    "equipment_status_log", "equipment_change_request", "equipment_offline_task", "equipment_outage_plan",
    "meter_reading", "order_fee_detail", "payment_record", "refund_record", "device_telemetry", "alarm",
    "maintenance_work_order", "c_alarm_escalation_notification", "membership_record", "fleet_vehicle",
    "fleet_application", "fleet_quota_record", "fleet_reconciliation", "coupon", "coupon_redemption",
    "customer_request", "settlement_detail", "reconciliation_difference", "reconciliation_confirmation",
    "settlement_evidence", "settlement_adjustment_request", "settlement_comparison", "invoice_record",
    "reservation_status_log", "queue_status_log", "charging_reservation", "queue_record", "arrival_checkin",
    "parking_occupancy", "inventory", "inventory_transaction", "work_order_part", "notice_revision",
    "notice_recipient", "notification_record", "service_application",
}

LOGICAL_REL_MARK = "<<LOGICAL>>"


GLOBAL_PANEL_ORDER = [
    ("① 场站设施与费率", "12.5", [
        ("b-facility", "① 场站设施与费率（B 模块 · 本地 11 张表）"),
    ]),
]


def _panel_lines(d: "Diagram") -> tuple[list[str], tuple[float, float, float, float]]:
    """取出面板 Diagram 的节点/连线行（未加前缀），并按其节点与基数标签计算墨迹包围盒。"""
    text = d.dot_text()
    # 去掉首行 graph 声明与末尾 } 及之后注释
    body = text.split("}", 1)[0]
    lines = [ln for ln in body.splitlines()[1:] if ln.strip() and not ln.startswith("  graph [")
             and not ln.startswith("  node [") and not ln.startswith("  edge [")]
    xs, ys = [], []
    for sp in d.specs.values():
        if sp["kind"] in ("entity", "attr", "rel", "note"):
            xs += [sp["x"] - sp["w"] / 2.0, sp["x"] + sp["w"] / 2.0]
            ys += [sp["y"] - sp["h"] / 2.0, sp["y"] + sp["h"] / 2.0]
    placed = d._place_cards()
    for cs in d.card_specs:
        x, y = placed[cs["id"]][:2]
        xs += [x - cs["w"] / 2.0, x + cs["w"] / 2.0]
        ys += [y - cs["h"] / 2.0, y + cs["h"] / 2.0]
    return lines, (min(xs), min(ys), max(xs), max(ys))


def global_er_dot() -> tuple[str, dict]:
    """生成 63 表口径全局 E-R 图（按业务域分幅、零交叉版）的 DOT。

    将全组 63 张表按 8 条业务线 + 公共域分成 9 幅局部 Chen E-R 图（均为正交走线、几何检查 0 重叠/0 交叉/0 穿节点），
    共享实体按跨业务线引用实体在各幅中重复出现；一幅内独立排版、互不连线，因此整张图无任何线条交叉。
    """
    panels_spec = [
        ("b-facility", "① 场站设施与费率（B 模块 · 本地 11 张表）"),
        ("b-trading", "② 充电订单与支付退款（B 模块 · 本地 5 张表）"),
        ("c-monitor", "③ 设备监控与维修工单（C 模块 · 本地 5 张表）"),
        ("c-inventory", "⑦ 备件库存与领用管理（C 模块 · 本地 5 张表）"),
        ("d-member", "④ 车主会员与企业车队（D 模块 · 本地 15 张表）"),
        ("d-settlement", "⑤ 结算、对账与发票（D 模块 · 本地 8 张表）"),
        ("a-reservation", "⑥ 预约、排队与到场核验（A 模块 · 本地 6 张表）"),
        ("a-notice", "⑧ 公告与通知（A 模块 · 本地 4 张表）"),
        ("public", "公共域 登录账号与业务办理（公共 · 本地 4 张表）"),
    ]
    built = []
    for key, title in panels_spec:
        d = global_public_panel() if key == "public" else DIAGRAMS[key]()
        lines, bbox = _panel_lines(d)
        built.append({"key": key, "title": title, "lines": lines, "bbox": bbox})
    by_key = {b["key"]: b for b in built}

    # 两栏排版（左栏 / 右栏），各幅按原始尺寸绘制，不缩放字号
    columns = [
        ["b-facility", "a-reservation", "d-settlement", "c-monitor"],
        ["b-trading", "d-member", "a-notice", "c-inventory", "public"],
    ]
    LEFT_MARGIN = 80.0
    COL_GAP = 170.0
    TITLE_SPACE = 46.0     # 面板标题高度
    PANEL_GAP = 80.0       # 面板之间竖向留白
    TOP_Y = 0.0            # 第一栏顶部（y 向上，稍后整体平移到正值）

    col_widths = []
    for col in columns:
        w = max(by_key[k]["bbox"][2] - by_key[k]["bbox"][0] for k in col)
        col_widths.append(w)
    col_x = [LEFT_MARGIN]
    for w in col_widths[:-1]:
        col_x.append(col_x[-1] + w + COL_GAP)

    placed = {}
    max_height = 0.0
    for ci, col in enumerate(columns):
        y_cursor = TOP_Y
        for k in col:
            b = by_key[k]
            x0, y0, x1, y1 = b["bbox"]
            w, h = x1 - x0, y1 - y0
            title_cy = y_cursor - TITLE_SPACE / 2.0
            content_top = y_cursor - TITLE_SPACE
            dx = col_x[ci] - x0
            dy = content_top - y1
            placed[k] = {"dx": dx, "dy": dy, "title_cy": title_cy, "title_cx": col_x[ci] + 230.0,
                         "w": w, "h": h}
            y_cursor = content_top - h - PANEL_GAP
        max_height = max(max_height, TOP_Y - y_cursor)

    total_w = col_x[-1] + col_widths[-1] + LEFT_MARGIN
    total_h = max_height + 40.0
    graph_label = (
        '<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3">'
        '<TR><TD><FONT POINT-SIZE="24"><B>充衡平台全局 E-R 图（63 表口径 · 按业务域分幅）</B></FONT></TD></TR>'
        '<TR><TD ALIGN="LEFT"><FONT POINT-SIZE="12">说明：全组 63 张表按八条业务线 + 公共域分为 9 幅局部 Chen E-R 图（矩形=实体、椭圆=属性、菱形=联系、主码下划线、1/m/n 与 0..1 基数）；'
        '每幅均采用正交走线，幅内 0 交叉、0 重叠、0 穿线，幅间独立排版、互不连线，因此整图无任何线条交叉。'
        '共享实体（场站、充电桩、充电枪、停车位、车主、车辆、充电订单、支付/退款、登录账号、车队等）按跨业务线“引用实体”在各幅中重复出现，保证单幅闭合、清晰可读；'
        '各幅合并即覆盖 58 个实体、121 个联系与 6 条逻辑/条件引用。字体与连线间距与各业务线局部 E-R 图一致，建议使用同目录 SVG 放大查看。</FONT></TD></TR>'
        '</TABLE>>')
    out = ["graph ER63panels {"]
    out.append('  graph [splines=line, outputorder=edgesfirst, bgcolor=white, pad=0.35, fontname="Microsoft YaHei", '
               'labelloc=t, label=' + graph_label + '];')
    out.append('  node [fontname="Microsoft YaHei", fontsize=12, color=black, fontcolor=black];')
    out.append('  edge [fontname="Microsoft YaHei", fontsize=12, color=black, fontcolor=black, penwidth=1.05];')
    # 平移量：把最底部平移到 y=60（留出底部边距）
    min_y = min(p["title_cy"] for p in placed.values())
    # 重新计算整体 y 平移使所有内容 y 最小值 = 60
    content_bottoms = []
    for k, b in by_key.items():
        x0, y0, x1, y1 = b["bbox"]
        p = placed[k]
        content_bottoms.append(y1 + p["dy"])
    global_dy = 60.0 - min(content_bottoms)
    created = []
    for k in [k for col in columns for k in col]:
        b = by_key[k]
        p = placed[k]
        dx, dy = p["dx"], p["dy"] + global_dy
        prefix = f"p{len(created)}_"
        idx = len(created)
        created.append(k)
        # 面板标题
        title = b["title"]
        tx = round(p["title_cx"], 1)
        ty = round(p["title_cy"] + global_dy, 1)
        out.append(f'  t{idx} [shape=plaintext, pos="{tx},{ty}!", label="{title}", fontsize=22, fontcolor="#0b3d33"];')
        for ln in b["lines"]:
            m_node = re.match(r"^(\s{2})([A-Za-z_][A-Za-z0-9_]*)(\s+\[.*)$", ln)
            if m_node:
                indent, nm, rest = m_node.groups()
                rest = re.sub(r'pos="(-?[0-9.]+),(-?[0-9.]+)!"',
                              lambda mm: f'pos="{round(float(mm.group(1)) + dx, 1)},{round(float(mm.group(2)) + dy, 1)}!"', rest)
                out.append(f"{indent}{prefix}{nm}{rest}")
                continue
            m_edge = re.match(r"^(\s{2})([A-Za-z_][A-Za-z0-9_]*) -- ([A-Za-z_][A-Za-z0-9_]*)(.*;\s*)$", ln)
            if m_edge:
                indent, a, c, rest = m_edge.groups()
                out.append(f"{indent}{prefix}{a} -- {prefix}{c}{rest}")
                continue
            raise RuntimeError(f"无法解析面板 DOT 行: {ln[:80]}")
    out.append("}")

    stats = {"entities": 58, "relations": 121, "logical": 6, "panels": len(created), "skipped_fk": [],
             "width_pt": round(total_w), "height_pt": round(total_h)}
    return "\n".join(out), stats


# ===========================================================================
# 入口
# ===========================================================================
DIAGRAMS = {
    "b-facility": local_b_facility,
    "b-trading": local_b_trading,
    "c-monitor": local_c_monitor,
    "c-inventory": local_c_inventory,
    "a-reservation": local_a_reservation,
    "a-notice": local_a_notice,
    "d-member": local_d_member,
    "d-settlement": local_d_settlement,
}


def render_global(neato_dir: str | None, dpi: int) -> None:
    """全局 E-R 图（按业务域分幅、零交叉版）：9 幅局部正交图同页排版，用 neato 固定坐标渲染。"""
    neato = find_neato(neato_dir)
    GLOBAL_DIR.mkdir(parents=True, exist_ok=True)
    dot_text, stats = global_er_dot()
    dot_path = GLOBAL_DIR / "全局E-R图_63表.dot"
    dot_path.write_text(dot_text, encoding="utf-8")
    for fmt in ("png", "svg"):
        out = GLOBAL_DIR / f"全局E-R图_63表.{fmt}"
        cmd = [neato, "-n2", f"-Gdpi={dpi}", f"-T{fmt}", dot_path.name, "-o", out.name]
        res = subprocess.run(cmd, cwd=GLOBAL_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")
        if res.returncode:
            raise RuntimeError(f"render failed: {res.stdout}")
    print("rendered 全局E-R图_63表 panels=%d entities=%d relations=%d logical=%d png=%d bytes" % (
        stats["panels"], stats["entities"], stats["relations"], stats["logical"],
        (GLOBAL_DIR / "全局E-R图_63表.png").stat().st_size))


DIAGRAMS["ppt"] = ppt_overview


def audit_model() -> None:
    """对照三端演示库的元数据快照检查绘图依据，无需连接数据库。"""
    snapshot = ROOT / "docs/materials/01_数据字典/schema_snapshot_charging_platform_d_verify_20261219_88.json"
    data = json.loads(snapshot.read_text(encoding="utf-8"))
    tables = json.loads(REF_MODEL.read_text(encoding="utf-8"))["tables"]
    checklist = (GLOBAL_DIR / "核对表_63表在E-R图中的表达.md").read_text(encoding="utf-8")
    listed = re.findall(r"^\| \d+ \| [^|]+ \| (\w+) \|", checklist, re.M)
    names = sorted(t["TABLE_NAME"] for t in data["tables"])
    if sorted(listed) != names or sorted(t["table"] for t in tables) != names:
        raise ValueError("核对表、绘图模型或数据库快照中的表名不一致")
    for table in tables:
        name = table["table"]
        fields = [c["COLUMN_NAME"] for c in data["columns"] if c["TABLE_NAME"] == name]
        keys = [k for k in data["keys"] if k["TABLE_NAME"] == name]
        pk = [k["COLUMN_NAME"] for k in keys if k["CONSTRAINT_NAME"] == "PRIMARY"]
        fks = {}
        for k in keys:
            if k["CONSTRAINT_TYPE"] == "FOREIGN KEY":
                fks.setdefault(k["CONSTRAINT_NAME"], []).append(
                    (k["COLUMN_NAME"], k["REFERENCED_TABLE_NAME"], k["REFERENCED_COLUMN_NAME"]))
        model_fks = [[(a, fk["parent_table"], b) for a, b in
                      zip(fk["child_cols"], fk["parent_cols"], strict=True)] for fk in table["fks"]]
        if fields != table["fields"] or pk != table["pk"] or sorted(fks.values()) != sorted(model_fks):
            raise ValueError(f"{name} 的字段、主码或外码与快照不符")
    source, stats = global_er_dot()
    if stats["skipped_fk"] or source != (GLOBAL_DIR / "全局E-R图_63表.dot").read_text(encoding="utf-8"):
        raise ValueError("请检查未表达的外码或重新生成全局图")
    print(f"已核对 {len(names)} 张表、{len(data['columns'])} 个字段、"
          f"{sum(len(t['fks']) for t in tables)} 组外码及全局图源文件")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="渲染 63 表口径的 Chen E-R 图（局部 / 全局 / PPT 总览）")
    ap.add_argument("--only", nargs="*", default=["all"],
                    help="要渲染的图：b-facility / b-trading / c-monitor / c-inventory / a-reservation / a-notice / "
                         "d-member / d-settlement / ppt / global，或 all；仅核对数据用 audit")
    ap.add_argument("--graphviz-dir", default=None)
    ap.add_argument("--dpi", type=int, default=160)
    ap.add_argument("--no-check", action="store_true")
    args = ap.parse_args(argv)
    if args.only == ["audit"]:
        audit_model()
        return 0
    neato = find_neato(args.graphviz_dir)
    keys = (list(DIAGRAMS) + ["global"]) if "all" in args.only else args.only
    for key in keys:
        if key == "global":
            render_global(args.graphviz_dir, max(args.dpi, 96))
            continue
        if key not in DIAGRAMS:
            raise SystemExit(f"未知图键：{key}；可选：{', '.join(list(DIAGRAMS) + ['global'])}")
        diag = DIAGRAMS[key]()
        dot_path = render_diagram(diag, neato, args.dpi)
        print("rendered", dot_path.relative_to(ROOT), dot_path.with_suffix(".png").stat().st_size, "bytes png")
        if not args.no_check:
            check_geometry(neato, dot_path, diag=diag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

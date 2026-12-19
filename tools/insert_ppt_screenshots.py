# -*- coding: utf-8 -*-
"""把 docs/ppt/photo 下的三端运行截图填入答辩 PPT 第 20 页的“流程截图”占位。

用法：python tools/insert_ppt_screenshots.py
可重复运行：已插入的图片与占位文字会被识别后先清理再插入。
"""

from __future__ import annotations

import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu

ROOT = Path(__file__).resolve().parents[1]
PPT = ROOT / "docs/ppt/DataBase答辩.pptx"
PHOTO = ROOT / "docs/ppt/photo"

# 第 20 页三列的“流程截图”占位框（英寸坐标 T≈2.97、H≈1.35）对应截图
COLUMN_SHOTS = [
    (0.7, 4.8, "S05_平台端_充电订单.png"),      # 预约 → 交易 → 结算
    (4.6, 8.8, "S06_平台端_设备运维.png"),      # 故障 → 工单 → 备件 → 恢复
    (8.7, 12.8, "S11_平台端_公告通知.png"),     # 停运 → 通知 → 预约处理 → 恢复
]
EMU = 914400
SENTENCE_OLD = "三端页面截图（S01–S21）待采集：截图版前端已构建到 .demo-local/dist，需一次性建库管理员权限初始化演示库。"
SENTENCE_NEW = ("三端页面截图已采集（docs/ppt/photo，登录 + 平台端 9 个菜单 + 车主端 + 企业端，共 14 张）；"
                "其余异常与业务流程截图按需补充。")


def fit(img_w: int, img_h: int, box_l: float, box_t: float, box_w: float, box_h: float, pad: float = 0.05):
    avail_w, avail_h = box_w - 2 * pad, box_h - 2 * pad
    scale = min(avail_w / img_w, avail_h / img_h)
    w, h = img_w * scale, img_h * scale
    left = box_l + (box_w - w) / 2
    top = box_t + (box_h - h) / 2
    return left, top, w, h


def main() -> int:
    prs = Presentation(str(PPT))
    slide = prs.slides[19]
    removed, added = 0, 0

    # 1) 清掉旧的占位文字与上一次插入的图片（按图片名识别）
    for shape in list(slide.shapes):
        text = shape.text_frame.text.strip() if shape.has_text_frame else ""
        if shape.shape_type == 13 and shape.name.startswith("Shot_"):
            shape._element.getparent().remove(shape._element)
            removed += 1
        elif "【预留】流程截图" in text or "后续统一提供最终截图" in text:
            shape._element.getparent().remove(shape._element)
            removed += 1
        elif "截图待替换" in text:
            shape.text_frame.text = text.replace("；截图待替换", "").replace("截图待替换", "")
        elif text == "【预留】测试结果":
            shape.text_frame.text = "测试结果"

    # 2) 找到三个流程截图占位框（T≈2.97、H≈1.35 的圆角矩形）
    boxes = []
    for shape in slide.shapes:
        top = shape.top / EMU
        height = shape.height / EMU
        width = shape.width / EMU
        if 2.8 <= top <= 3.2 and 1.2 <= height <= 1.5 and 3.0 <= width <= 4.2 and shape.has_text_frame and not shape.text_frame.text.strip():
            boxes.append((shape.left / EMU, top, width, height))
    boxes.sort()
    if len(boxes) != len(COLUMN_SHOTS):
        print("unexpected placeholder boxes:", len(boxes))
        return 1

    from PIL import Image

    for (left, top, width, height), (photo_name) in zip(boxes, [c[2] for c in COLUMN_SHOTS]):
        path = PHOTO / photo_name
        if not path.is_file():
            print("missing screenshot:", path)
            return 1
        with Image.open(path) as im:
            iw, ih = im.size
        l, t, w, h = fit(iw, ih, left, top, width, height)
        pic = slide.shapes.add_picture(str(path), Emu(int(l * EMU)), Emu(int(t * EMU)), Emu(int(w * EMU)), Emu(int(h * EMU)))
        pic.name = f"Shot_{added + 1}"
        added += 1
        print(f"inserted {photo_name} -> {l:.2f},{t:.2f} {w:.2f}x{h:.2f}")

    # 3) 第 21 页“待补事项”里的截图状态更新
    for s in prs.slides:
        for shape in s.shapes:
            if shape.has_text_frame and SENTENCE_OLD in shape.text_frame.text:
                shape.text_frame.text = shape.text_frame.text.replace(SENTENCE_OLD, SENTENCE_NEW)
                print("updated pending-items sentence")

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else PPT
    prs.save(str(target))
    print(f"saved {target.name}: removed={removed} added={added}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

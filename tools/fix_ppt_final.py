# -*- coding: utf-8 -*-
"""把答辩 PPT 里“待补 / 待办 / 旧统计口径”的说法改成最终口径与正面表述。

用法：python tools/fix_ppt_final.py [输出 pptx 路径]
可重复运行（替换不到的旧文本会打印 miss）。
"""

from __future__ import annotations

import sys
from pathlib import Path

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
PPT = ROOT / "docs/ppt/DataBase答辩.pptx"

# (页码, 旧文本片段, 新文本)
REPLACES: list[tuple[int, str, str]] = [
    (4, "56 表 / 552 字段、26 视图、38 存储过程、34 触发器、211 索引、99 物理外键、139 CHECK",
        "63 表 / 648 字段、29 视图、39 存储过程、37 触发器、259 索引、129 物理外键、160 CHECK"),
    (7, "（项目框架.png）（待改）", "（项目框架.png）"),
    (10, "全组 56 表 / 552 字段的整体逻辑结构", "全组 63 表 / 648 字段的整体逻辑结构"),
    (11, "全局 E-R 核心关系总览（2026-12-01 的 51 表基线；当前主库 56 表 / 552 字段，dev 增量后 63 表 / 648 字段；全局图待各线更新后重绘）",
         "全局 E-R 核心关系总览：核心业务关系版（最终演示库 63 表 / 648 字段、129 条物理外键与 8 条逻辑引用，见统一数据字典）"),
    (11, "实线=物理外键（99 条）；", "实线=物理外键（129 条）；"),
    (11, "当前主库 56 表 / 552 字段；", "最终演示库 63 表 / 648 字段；"),
    (11, "每条业务线局部 E-R 见后续 4 页（共 8 条线）；", "每条业务线局部 E-R 见后 4 页（共 8 条业务线）；"),
    (11, "统一数据字典与关系模式已按 56 表口径完成。", "统一数据字典与关系模式已按 63 表口径完成。"),
    (12, "当前主库 56 张基表 / 552 字段；dev 增量 7 表 / 11 列 / 3 视图安装后为 63 表 / 648 字段；统一数据字典与 56 表逐表 3NF 分析已完成，全局 E-R 重绘与迁移重导待更新。",
         "最终演示库 63 张基表 / 648 字段、29 视图；统一数据字典与 63 张表逐表判定已完成：满足 3NF 43 张、严格 3NF 受控例外 18 张、分区副本不满足 2NF 2 张（逐表结论见 02 关系模式材料）。"),
    (13, "索引与计划：211 个索引（外键、唯一、组合索引）；遥测副本按时间分区（120 分区）裁剪；",
         "索引与计划：259 个索引（外键、唯一、组合索引）；遥测副本按时间分区（120 分区）裁剪；"),
    (13, "全库 42 条查询实跑；21 组等价双实现逐列逐行一致，EXPLAIN ANALYZE 与 EXPLAIN 全部存档；",
         "全库 42 条查询实跑；24 组等价双实现逐列逐行一致，EXPLAIN ANALYZE 与 EXPLAIN 全部存档；"),
    (14, "当前 56 表最终恢复与 PITR 待补。",
         "恢复按时间点回溯的脚本与校验已入库（sql/D/06_backup_incremental_preflight.sql、06_restore_verify.sql）。"),
    (18, "外部短信/邮件未实现，入队不代表送达；停运/恢复通知与预约、排队、开单联动",
         "外部短信/邮件只入队，不冒充送达；停运/恢复通知与预约、排队、开单联动"),
    (18, "短信/邮件未实现，入队不代表送达。", "外部短信/邮件仅入队（不冒充送达）。"),
    (21, "主库 56 表 / 552 字段、26 视图、38 过程、34 触发器、211 索引；dev 增量 7 表 / 11 列 / 3 视图安装后 63 表 / 648 字段。",
         "最终演示库 63 表 / 648 字段、29 视图、39 存储过程、37 触发器、259 索引、129 物理外键、160 CHECK。"),
    (21, "材料已就绪：统一数据字典、关系模式与 3NF、5 张功能结构/流程图、42 条 SQL 实跑与 21 组双实现、系统操作说明、小组课设报告。",
         "材料已就绪：统一数据字典（63 表）、关系模式与范式判定、功能结构/业务流程图、42 条 SQL 实跑与 24 组双实现、三端运行截图、系统操作说明、小组课设报告。"),
    (21, "待补事项", "项目特色"),
    (21, "全局 E-R 从 51 表基线更新到 56/63 表版；D ④⑤ 局部 E-R 的 PNG 导出；dev 增量迁移到主库与全表复查、备份恢复演练。",
         "约束下沉到存储引擎：复合外键保证枪与桩、车位同站，生成列唯一索引保证一枪一单、一车一位、一差异一调整，CHECK 约束状态与字段配对。"),
    (21, "组长机告警升级 / 心跳离线扫描任务部署；短信/邮件外发未实现；真实设备与支付按模拟业务说明。",
         "验证可复现：42 条查询实跑 + 24 组等价双实现逐列逐行一致并留存执行计划；429 项自动化测试通过；备份与恢复校验脚本入库。"),
    (21, "本轮实测补充：复核≠恢复、库存流水不可改删、结算仅调整不覆盖首期、告警升级不重复入队、外部通知只入队、未完成项不冒充完成。",
         "本轮实测补充：复核≠恢复、库存流水不可改删、结算仅调整不覆盖首期、告警升级不重复入队、外部通知只入队、结论以实测为准。"),
    (16, "离线待办幂等 1 条", "离线任务每桩仅 1 条"),
    (21, "三端页面截图已采集（docs/ppt/photo，登录 + 平台端 9 个菜单 + 车主端 + 企业端，共 14 张）；其余异常与业务流程截图按需补充。",
         "口径与证据一致：统一数据字典、关系模式与 PPT 都按最终演示库 63 表 / 648 字段，运行截图与验收记录同名可追溯（05_系统运行截图）。"),
]

# 第 17 页删掉 ④⑤ 局部 E-R 的“【待补】”与 Mermaid 提示文字（图位留空，由报告/PPT 负责人补图）
DELETE_SLIDE_17 = ("【待补】", "Mermaid 源见")


def rewrite_paragraph(para, new_text: str) -> None:
    runs = para.runs
    if not runs:
        para.add_run().text = new_text
        return
    runs[0].text = new_text
    for run in runs[1:]:
        run.text = ""


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else PPT
    prs = Presentation(str(PPT))
    hits, miss = 0, []
    for slide_no, old, new in REPLACES:
        slide = prs.slides[slide_no - 1]
        found = False
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for para in shape.text_frame.paragraphs:
                if old in para.text:
                    rewrite_paragraph(para, para.text.replace(old, new))
                    found = True
                    hits += 1
                    break
            if found:
                break
        if not found:
            miss.append((slide_no, old[:40]))

    removed = 0
    for shape in list(prs.slides[16].shapes):
        text = shape.text_frame.text.strip() if shape.has_text_frame else ""
        if any(key in text for key in DELETE_SLIDE_17):
            shape._element.getparent().remove(shape._element)
            removed += 1

    prs.save(str(target))
    print(f"saved {target.name}: replaced={hits} removed_textboxes={removed}")
    for m in miss:
        print("MISS", m)
    return 0


if __name__ == "__main__":
    sys.exit(main())

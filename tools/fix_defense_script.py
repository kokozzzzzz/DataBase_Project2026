# -*- coding: utf-8 -*-
"""把答辩逐字稿（DataBase答辩稿.docx）同步到最终 PPT 与最终演示库口径。

用法：python tools/fix_defense_script.py
可重复运行；替换不到的旧文本会打印 MISS。
"""

from __future__ import annotations

import sys
from pathlib import Path

import docx

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "docs/ppt/DataBase答辩稿.docx"

FULL = [
    # (旧片段, 新文本) —— 整段替换用 FULL，段内替换用 PART
]
PART: list[tuple[str, str]] = [
    ("（共 23 页：4 页目录 + 17 页正文 + 材料索引 + 致谢，无附录）",
     "（共 22 页：封面 1 页 + 4 页目录 + 16 页正文 + 致谢 1 页，无附录）"),
    ("数据层是 56 表 552 字段、26 视图、38 个存储过程、34 个触发器、211 个索引",
     "数据层是 63 表 648 字段、29 视图、39 个存储过程、37 个触发器、259 个索引"),
    ("实线是 99 条物理外键，虚线是 8 条逻辑引用；图件是 12 月 1 日的 51 表基线，当前主库已到 56 表 552 字段，含 dev 增量后为 63 表 648 字段，全局图待各线更新后重绘。",
     "实线是 129 条物理外键，虚线是 8 条逻辑引用；图件按核心业务关系绘制，完整 63 表 / 648 字段的关系与约束见统一数据字典。"),
    ("物理设计采用 InnoDB、utf8mb4、211 个索引与 120 分区的遥测副本；全库 42 条查询实跑，八条业务线 21 组等价双实现逐列逐行一致并保存执行计划；",
     "物理设计采用 InnoDB、utf8mb4、259 个索引与 120 分区的遥测副本；全库 42 条查询实跑，八条业务线 24 组等价双实现逐列逐行一致并保存执行计划；"),
    ("本页两条局部 E-R 区域已预留，源文件在 modules/d 设计文档中。",
     "本页给出这两条业务线的局部 E-R 与业务规则。"),
    ("每列已预留截图区和测试结果区，后续统一替换。",
     "每列上半是流程截图、下半是测试结果。"),
    ("【B｜4:23–4:49｜第 22 页｜验收结果与总结】", "【B｜4:15–4:47｜第 21 页｜验收结果与总结】"),
    ("【B｜4:49–4:55｜第 23 页｜结束页】", "【B｜4:47–4:55｜第 22 页｜结束页】"),
    ("④⑤当前为占位，导出 modules/d/design/D_ER_DIAGRAM.md 的 PNG 后替换，不要删除占位说明。",
     "第 17 页是 ④⑤ 两条线。"),
    ("3. 全局 E-R 在第 11 页，为 51 表基线；56 表 / 552 字段的字典与关系模式已完成，dev 增量 7 表安装后为 63 表 / 648 字段，全局图与局部图需同步重绘。",
     "3. 全局 E-R 在第 11 页，按核心业务关系展示；统一的 63 表 / 648 字段数据字典与逐表范式判定见 01、02 材料。"),
    ("4. 第 8 页为新增的系统功能结构图与三端入口；第 21 页为新增的答辩演示流程与材料索引（材料 01–08 状态一览），如时间紧张可只在第 21 页停留 3–5 秒。",
     "4. 第 8 页为系统功能结构图与三端入口；第 21 页为验收结果与总结，其中“材料已就绪”一行即交付材料索引。"),
    ("5. 演示采用第 20 页整体演示：三列分别保留流程截图和测试结果区域；后续直接替换各列占位，不必拆成三页。",
     "5. 演示采用第 20 页整体演示：三列分别为流程截图与测试结果，不必拆成三页。"),
    ("确认演示截图/测试结果版本与页数（当前 23 页）。", "确认演示截图/测试结果版本与页数（当前 22 页）。"),
    ("9. 三端截图（S01–S21）待采集：截图版前端已构建到 .demo-local/dist，首次需用建库管理员权限初始化演示库 charging_platform_d_verify_20261219_88；截图后替换第 20 页三列占位并补入报告第 8 章。",
     "9. 三端截图已按指南采集并归档（docs/materials/05_系统运行截图 与 docs/ppt/photo），第 20 页三列已使用 1920×1080 截图。"),
    ("口径提醒：①–⑤为任务书原有业务，⑥⑦⑧为小组新增；外部通知只入队、不代表短信/邮件送达；复核通过不等于设备恢复；当前主库 56 表 / 552 字段，dev 全量安装 63 表 / 648 字段。",
     "口径提醒：①–⑤为任务书原有业务，⑥⑦⑧为小组新增；外部通知只入队、不代表短信/邮件送达；复核通过不等于设备恢复；全组统一按最终演示库 63 表 / 648 字段口径。"),
    ("整体顺序：先项目整体背景 → 再团队分工与八条业务线（含系统功能结构图）→ 再进入数据库与各业务线项目细节 → 最后整体演示、材料索引与总结。PPT 每节前放置“目录”页（第 2、5、9、19 页），高亮当前章节。本轮已按最新材料更新：统一数据字典与 56 表逐表 3NF、5 张功能结构与业务流程图、42 条查询实跑与 21 组等价双实现（A 3 组、B 6 组、C 6 组、D 6 组）、系统操作说明与小组课设报告已完成；三端页面截图序号 S01–S21 待采集。",
     "整体顺序：先项目整体背景 → 再团队分工与八条业务线（含系统功能结构图）→ 再进入数据库与各业务线项目细节 → 最后整体演示与总结。PPT 每节前放置“目录”页（第 2、5、9、19 页），高亮当前章节。本轮已按最终演示库更新：统一数据字典（63 表 / 648 字段）、63 张表逐表范式判定、功能结构与业务流程图、42 条查询实跑与 24 组等价双实现（八条业务线各 3 组）、三端运行截图、系统操作说明与小组课设报告均已完成。"),
    ("全局 E-R：第 11 页展示全局核心关系总览，标注 51 表基线与 56 表 / 552 字段（dev 后 63 表 / 648 字段）口径。每条业务线局部 E-R：第 15–18 页按 B/C/D/A 四条汇报线展示，每页两条业务线，共 8 个局部 E-R 展示区域。其中 ①②③⑥⑦⑧已有局部 E-R 图片；④⑤的图片区域已预留，源文件为 modules/d/design/D_ER_DIAGRAM.md 中的 Mermaid，导出 PNG 后替换占位即可。",
     "全局 E-R：第 11 页展示全局核心关系总览（最终演示库 63 表 / 648 字段、129 条物理外键与 8 条逻辑引用）。每条业务线局部 E-R：第 15–18 页按 ①②、③⑦、④⑤、⑥⑧ 的顺序展示，每页两条业务线，共 8 个局部 E-R 展示区域。"),
    ("选择“整体演示”：第 20 页把三条跨业务主线放在同一页，按三列连续串讲，每列分别预留流程截图区和测试结果区。理由：①5 分钟内三个独立演示会增加页面切换和重复交代；②三条主线本身共享预约、交易、设备状态、库存和通知数据，连续串讲更能体现平台一体化；③仍保留三条流程各自的截图与测试结果位置，后续统一替换即可；老师追问某条流程时可直接展开对应列说明。",
     "选择“整体演示”：第 20 页把三条跨业务主线放在同一页，按三列连续串讲，每列上半为流程截图、下半为测试结果。理由：①5 分钟内三个独立演示会增加页面切换和重复交代；②三条主线本身共享预约、交易、设备状态、库存和通知数据，连续串讲更能体现平台一体化；③三列各自保留截图与测试结果，老师追问某条流程时可直接展开对应列说明。"),
    ("验收结果：主库 56 表 552 字段，dev 增量后 63 表 648 字段；429 项 Python 自动化通过，三条主线分别完成 9 项联验、18 项联调加 4 项完整证明、以及停运通知状态机检查。待补的是全局 E-R 重绘、dev 增量迁移与备份演练、三端页面截图和组长机定时任务部署；外部通知只入队、复核不等于恢复，未完成项不冒充完成。",
     "验收结果：最终演示库 63 表 648 字段、29 视图、39 个存储过程、37 个触发器、259 个索引、129 条物理外键、160 个 CHECK；429 项 Python 自动化通过，三条主线分别完成 9 项联验、18 项联调加 4 项完整证明、以及停运通知状态机检查；外部通知只入队、复核不等于恢复，结论以实测为准。"),
    ("第 19–22 页", "第 19–21 页"),
    ("整体演示（三条跨业务主线同页）、材料索引与演示流程、验收结果与总结",
     "整体演示（三条跨业务主线同页）、验收结果与总结"),
]

DELETE_PARAS = ("答辩演示流程与材料索引", "这是交付材料索引")
TABLE_ROWS_DELETE = ("答辩演示流程与材料索引",)


def set_text(para, text: str) -> None:
    runs = para.runs
    if not runs:
        para.add_run().text = text
        return
    runs[0].text = text
    for run in runs[1:]:
        run.text = ""


def main() -> int:
    d = docx.Document(str(SCRIPT))
    hits, miss = 0, []

    def scan_paras(paras, tag):
        nonlocal hits
        for old, new in PART:
            found = False
            for para in paras:
                if old in para.text:
                    set_text(para, para.text.replace(old, new))
                    hits += 1
                    found = True
                    break
            if not found:
                miss.append((tag, old[:36]))

    scan_paras(d.paragraphs, "para")

    # 删除“材料索引”整段（标题行 + 讲稿行）
    removed = 0
    for para in list(d.paragraphs):
        if any(k in para.text for k in DELETE_PARAS):
            para._element.getparent().remove(para._element)
            removed += 1

    # 表格里的页码/行调整
    for table in d.tables:
        for old, new in PART:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        if old in para.text:
                            set_text(para, para.text.replace(old, new))
                            hits += 1
        for row in list(table.rows):
            joined = " ".join(c.text for c in row.cells)
            if any(k in joined for k in TABLE_ROWS_DELETE):
                row._element.getparent().remove(row._element)
                removed += 1

    def fix_row(match_text, values):
        for table in d.tables:
            for row in table.rows:
                if any(c.text.strip() == match_text for c in row.cells):
                    for cell, val in zip(row.cells, values):
                        set_text(cell.paragraphs[0], val)
                    return True
        return False

    fix_row("验收结果与总结", ["4:15–4:47", "21", "验收结果与总结", "B", "32 s"])
    fix_row("结束页与致谢", ["4:47–4:55", "22", "结束页与致谢", "B", "8 s"])

    d.save(str(SCRIPT))
    print(f"saved: replaced={hits} removed={removed} miss={len(miss)}")
    for m in miss:
        print("MISS", m)
    return 0


if __name__ == "__main__":
    sys.exit(main())

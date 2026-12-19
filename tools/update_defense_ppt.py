"""更新 docs/ppt/DataBase答辩.pptx：刷新最新口径与材料状态，并插入系统功能结构图、答辩演示流程与材料索引两页。"""

import copy
import os
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

ROOT = Path(__file__).resolve().parents[1]
PPT = next((ROOT / "docs/ppt").glob("DataBase答辩*.pptx"))
DIAGRAM = ROOT / "docs/materials/03_功能结构图与业务流程图/01_系统功能结构图.png"
FONT = "微软雅黑"
KEEP = {"Rectangle 1", "Rectangle 2", "TextBox 3", "Picture 4", "Rectangle 5", "Rectangle 6", "TextBox 7", "TextBox 8"}


def set_text(shape_or_frame, lines):
    tf = getattr(shape_or_frame, "text_frame", shape_or_frame)
    first = tf.paragraphs[0]
    rpr = copy.deepcopy(first.runs[0]._r.get_or_add_rPr()) if first.runs else None
    ppr = copy.deepcopy(first._p.pPr) if first._p.pPr is not None else None
    for extra in list(tf.paragraphs)[1:]:
        extra._p.getparent().remove(extra._p)
    for run in list(first.runs):
        run._r.getparent().remove(run._r)
    for index, line in enumerate(lines):
        para = first if index == 0 else tf.add_paragraph()
        if index and ppr is not None:
            para._p.insert(0, copy.deepcopy(ppr))
        run = para.add_run()
        run.text = line
        if rpr is not None:
            run._r.insert(0, copy.deepcopy(rpr))


def shape_by_name(slide, name):
    for shape in slide.shapes:
        if shape.name == name:
            return shape
    raise KeyError(f"{name} not in slide")


def set_paragraph(shape, index, line):
    tf = shape.text_frame
    para = tf.paragraphs[index]
    rpr = copy.deepcopy(para.runs[0]._r.get_or_add_rPr()) if para.runs else None
    for run in list(para.runs):
        run._r.getparent().remove(run._r)
    run = para.add_run()
    run.text = line
    if rpr is not None:
        run._r.insert(0, copy.deepcopy(rpr))


def clone_slide(prs, source):
    new = prs.slides.add_slide(source.slide_layout)
    for shape in list(new.shapes):
        shape._element.getparent().remove(shape._element)
    for shape in source.shapes:
        new.shapes._spTree.append(copy.deepcopy(shape._element))
    for shape in new.shapes:
        for blip in shape._element.findall(".//" + qn("a:blip")):
            old_rid = blip.get(qn("r:embed"))
            if old_rid:
                image_part = source.part.related_part(old_rid)
                blip.set(qn("r:embed"), new.part.relate_to(image_part, RT.IMAGE))
    return new


def prune(slide, keep=KEEP):
    for shape in list(slide.shapes):
        if shape.name not in keep:
            shape._element.getparent().remove(shape._element)


def move_slide(prs, old_index, new_index):
    slides = prs.slides._sldIdLst
    items = list(slides)
    slides.remove(items[old_index])
    slides.insert(new_index, items[old_index])


def style_run(run, size=12, bold=False, color=RGBColor(0x33, 0x33, 0x33)):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = FONT
    rpr = run._r.get_or_add_rPr()
    ea = rpr.find(qn("a:ea"))
    if ea is None:
        ea = rpr.makeelement(qn("a:ea"), {})
        rpr.append(ea)
    ea.set("typeface", FONT)


def add_lines(slide, left, top, width, height, lines, sizes):
    box = slide.shapes.add_textbox(Emu(left), Emu(top), Emu(width), Emu(height))
    tf = box.text_frame
    tf.word_wrap = True
    for index, line in enumerate(lines):
        para = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        run = para.add_run()
        run.text = line
        style_run(run, size=sizes[index] if isinstance(sizes, list) else sizes, bold=index == 0)
    return box


def set_cell(cell, text, size=10.5, bold=False):
    tf = cell.text_frame
    first = tf.paragraphs[0]
    for extra in list(tf.paragraphs)[1:]:
        extra._p.getparent().remove(extra._p)
    for run in list(first.runs):
        run._r.getparent().remove(run._r)
    run = first.add_run()
    run.text = text
    style_run(run, size=size, bold=bold)


def rebuild_rows(table, rows):
    while len(table.rows) > len(rows):
        tr = table.rows[-1]._tr
        tr.getparent().remove(tr)
    while len(table.rows) < len(rows):
        table._tbl.append(copy.deepcopy(table.rows[-1]._tr))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            set_cell(table.cell(r, c), value, size=10.5 if r else 11, bold=r == 0)


def apply_text_updates(prs):
    slides = list(prs.slides)
    set_paragraph(
        shape_by_name(slides[3], "TextBox 11"), 0,
        "平台端 8 个岗位：管理员 / 只读 / 场站 / 运维 / 库管 / 会员 / 财务 / 公告　·　车主端（我的充电）　·　企业端（车辆与月账）",
    )
    set_paragraph(
        shape_by_name(slides[3], "TextBox 20"), 0,
        "MySQL 8.4.13 / InnoDB / utf8mb4：56 表 / 552 字段、26 视图、38 存储过程、34 触发器、211 索引、99 物理外键、139 CHECK、1 张分区表（120 分区）、备份恢复",
    )

    set_paragraph(
        shape_by_name(slides[9], "TextBox 10"), 0,
        "全局 E-R 核心关系总览（2026-12-01 的 51 表基线；当前主库 56 表 / 552 字段，dev 增量后 63 表 / 648 字段；全局图待各线更新后重绘）",
    )
    set_text(
        shape_by_name(slides[9], "TextBox 13"),
        [
            "实线=物理外键（99 条）；虚线=逻辑/条件引用（8 条）；PK/REF 分开标注，不把 REF 全部当物理外键。",
            "图件为 12-01 的 51 表基线；当前主库 56 表 / 552 字段（已含 C 支持表与运营认证表）；dev 增量 7 表（客户申请、企业申请、企业月结、业务申请、结算证据、结算调整申请、结算对比）安装后为 63 表 / 648 字段。",
            "每条业务线局部 E-R 见后续 4 页（B/C/D/A 各一页，共 8 条线）；统一数据字典与关系模式已按 56 表口径完成。",
        ],
    )

    set_paragraph(
        shape_by_name(slides[10], "TextBox 11"), 2,
        "当前主库 56 张基表 / 552 字段；dev 增量 7 表 / 11 列 / 3 视图安装后为 63 表 / 648 字段；统一数据字典与 56 表逐表 3NF 分析已完成，全局 E-R 重绘与迁移重导待更新。",
    )

    slide12 = slides[11]
    set_text(
        shape_by_name(slide12, "TextBox 10"),
        [
            "索引与计划：211 个索引（外键、唯一、组合索引）；遥测副本按时间分区（120 分区）裁剪；",
            "全库 42 条查询实跑；21 组等价双实现逐列逐行一致，EXPLAIN ANALYZE 与 EXPLAIN 全部存档；",
            "改写不一定更快（B F2 相关子查询 0.0066ms 优于 0.0958ms，F3 的 UNION ALL 反而 0.24ms），以实测为准。",
        ],
    )
    set_text(
        shape_by_name(slide12, "TextBox 13"),
        [
            "InnoDB / utf8mb4 / REPEATABLE-READ / 会话时区 +08:00；",
            "主键聚簇 + 外键索引 + 唯一索引（一枪一活动订单、资格一次消费）+ 组合索引；",
            "金额 DECIMAL(12,2)/(14,2)、电量 DECIMAL(12,3)；EXPLAIN 核对访问路径。",
        ],
    )
    table12 = next(shape for shape in slide12.shapes if shape.has_table).table
    rebuild_rows(
        table12,
        [
            ["业务线组", "双实现组", "查询内容", "结果行数", "结果 / 证据"],
            ["⑥⑧ 预约与公告（A）", "3 组 A1–A3", "预约压力与履约率 / 停运公告送达 / 排队转化", "8 / 10 / 8", "PASS · 2026-12-19-sql-materials"],
            ["① 场站设施（B）", "3 组 F1–F3", "质保设备 / 场站设施数量 / 状态变更历史", "44 / 40 / 114", "PASS · 12-04-b-database"],
            ["② 充电订单（B）", "3 组 T1–T3", "分时电量 / 净额防放大 / 最后可信读数", "40 / 46 / 57", "PASS · 12-04-b-database"],
            ["③ 设备监控（C）", "3 组 C1–C3", "告警压力 / 工单响应与维修耗时 / 异常遥测", "6 / 34 / 36", "PASS · 12-18-c-query-alternatives"],
            ["⑦ 备件库存（C）", "3 组 C4–C6", "未闭合备件 / 库存流水审计 / 维修消耗", "10 / 30 / 27", "PASS · 12-18-c-query-alternatives"],
            ["④⑤ 会员与结算（D）", "6 组 Q1–Q6", "车辆数 / 发券核销 / 账期明细 / 差异 / 净开票", "41/20/22/42/42/42", "PASS · 12-18-d-closeout"],
        ],
    )

    slide13 = slides[12]
    table13 = next(shape for shape in slide13.shapes if shape.has_table).table
    for row in table13.rows:
        if row.cells[1].text.strip().startswith("8 个视图"):
            set_cell(row.cells[1], "6 个视图（会员 3 + 结算 3）", size=10.5)

    set_text(
        shape_by_name(slides[15], "TextBox 28"),
        ["证据：9 轮并发审批；9 项联验；14 项新接口 HTTP；6 组 SQL 双实现 / 12 计划；12-18 已完成浏览器检查（4 张截图留证）。"],
    )
    set_text(
        shape_by_name(slides[16], "TextBox 24"),
        ["已接入：预约/公告运营写接口与操作页（12-18 运营台证据）；09 实测通知记录按阶段 0/20/20/20/40/60/60、共 61 条；短信/邮件未实现，入队不代表送达。"],
    )

    slide19 = slides[18]
    set_paragraph(
        shape_by_name(slide19, "TextBox 19"), 0,
        "已验：9 项联验；订单 8980 应付 10.00、退款 3.00、首期 7.84、次期 -2.85、净开票 1.50；截图待替换",
    )
    set_paragraph(
        shape_by_name(slide19, "TextBox 29"), 0,
        "已验：verify_c_operations 18 项、C01–C10；第 7/12 分钟不可用、第 17 分钟 3 条/10 分钟恢复；库存 5、流水 8；截图待替换",
    )
    set_paragraph(
        shape_by_name(slide19, "TextBox 39"), 0,
        "已验：两轮扫描各 41 超时桩；通知 61 条分阶段统计；短信/邮件未发送，只入队",
    )
    set_paragraph(
        shape_by_name(slide19, "TextBox 41"), 0,
        "已验结果：预约→交易→结算 9 项联验（含差异审批与发票红冲）；故障→工单→备件→恢复 18 项 + 4 项完整证明；停运→通知→预约处理的状态机、接收快照与恢复通知均通过。",
    )

    slide20 = slides[19]
    set_text(
        shape_by_name(slide20, "TextBox 12"),
        [
            "主库 56 表 / 552 字段、26 视图、38 过程、34 触发器、211 索引；dev 增量 7 表 / 11 列 / 3 视图安装后 63 表 / 648 字段。",
            "材料已就绪：统一数据字典、关系模式与 3NF、5 张功能结构/流程图、42 条 SQL 实跑与 21 组双实现、系统操作说明、小组课设报告。",
            "最新全量 Python 自动化 429 项通过；真实库 SQL/HTTP、回滚、越权与浏览器检查留有证据。",
        ],
    )
    set_text(
        shape_by_name(slide20, "TextBox 20"),
        [
            "全局 E-R 从 51 表基线更新到 56/63 表版；D ④⑤ 局部 E-R 的 PNG 导出；dev 增量迁移到主库与全表复查、备份恢复演练。",
            "三端页面截图（S01–S21）待采集：截图版前端已构建到 .demo-local/dist，需一次性建库管理员权限初始化演示库。",
            "组长机告警升级 / 心跳离线扫描任务部署；短信/邮件外发未实现；真实设备与支付按模拟业务说明。",
        ],
    )


def build_diagram_slide(prs):
    source = list(prs.slides)[12]
    slide = clone_slide(prs, source)
    prune(slide)
    set_paragraph(shape_by_name(slide, "TextBox 3"), 0, "02 分工与业务线-系统功能结构图与三端入口")
    width = 6_800_000
    with Image.open(DIAGRAM) as image:
        ratio = image.height / image.width
    height = int(width * ratio)
    slide.shapes.add_picture(str(DIAGRAM), Emu(640080), Emu(1_050_000), width=Emu(width), height=Emu(height))
    add_lines(
        slide, 640080, 1_050_000 + height + 120_000, width, 470_000,
        ["图：系统功能结构图（docs/materials/03_功能结构图与业务流程图/01_系统功能结构图.png，同目录可编辑 SVG）"],
        sizes=10.5,
    )
    add_lines(
        slide, 7_760_000, 1_050_000, 4_040_000, 4_950_000,
        [
            "三类用户、两个工作台",
            "平台管理端：8 个岗位按权限显示 9 个菜单——运营概览、场站设施、充电订单、设备运维、备件库存、用户会员、结算对账、预约排队、公告通知；ADMIN 另有客户账号与服务。",
            "车主端：找站预约、预约排队、订单、车辆、优惠券、公告（可按需显示订单申诉）。",
            "企业端：车辆与用车人、月结对账、额度与价格（可按需显示对公结算）。",
            "登录身份由服务端会话判定，菜单由权限列表过滤；写操作走 CSRF + 服务端角色校验 + 事务与审计。",
        ],
        sizes=[15, 11.5, 11.5, 11.5, 11.5],
    )
    return slide


def build_flow_slide(prs):
    source = list(prs.slides)[19]
    slide = clone_slide(prs, source)
    prune(slide)
    set_paragraph(shape_by_name(slide, "TextBox 3"), 0, "04 演示与总结-答辩演示流程与材料索引")
    rows = [
        ["编号", "交付材料", "状态与位置（docs/materials/）"],
        ["01", "统一物理数据字典（56 表 / 552 字段）", "已完成 · 01_数据字典"],
        ["02", "关系模式及范式分析（56 表逐表 3NF）", "已完成 · 02_关系模式及范式分析"],
        ["03", "功能结构图与流程图（5 张 PNG + SVG）", "已完成 · 03_功能结构图与业务流程图"],
        ["04", "SQL 与执行计划（42 条实跑 + 21 组双实现）", "已完成 · 04_SQL及运行结果"],
        ["05", "三端运行截图 S01–S21", "待采集 · 需初始化演示库（.demo-local/dist 已构建）"],
        ["06", "系统操作说明（md + docx）", "已完成 · 06_系统操作说明"],
        ["07", "小组课设报告（九章，md + docx）", "已完成 · 07_小组课设报告"],
        ["08", "答辩 PPT 与答辩稿", "已完成 · docs/ppt"],
    ]
    frame = slide.shapes.add_table(len(rows), 3, Emu(640080), Emu(1_010_000), Emu(6_600_000), Emu(4_400_000))
    table = frame.table
    table.columns[0].width = Emu(550_000)
    table.columns[1].width = Emu(3_250_000)
    table.columns[2].width = Emu(2_800_000)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            set_cell(table.cell(r, c), value, size=10.5 if r else 11, bold=r == 0)
    add_lines(
        slide, 7_480_000, 1_010_000, 4_160_000, 4_900_000,
        [
            "答辩演示流程（5 分钟，23 页）",
            "B：开场 → 背景与目标 → 架构与技术栈 → 分工与八条业务线 → 功能结构图",
            "B：数据库方法 → 全局 E-R → 3NF → 物理与 SQL → 对象与安全",
            "B（① ②）→ C（③ ⑦）→ D（④ ⑤）→ A（⑥ ⑧）",
            "A 交接 → B 整体演示（三条主线）→ 材料索引 → 验收与总结 → 致谢",
            "占位替换：整体演示三列预留截图与测试结果区；④⑤ 局部 E-R 仍为占位（Mermaid 源在 modules/d/design）。",
            "口径：主库 56 表 / 552 字段（dev 63 表 / 648 字段）；外部通知只入队；复核≠恢复；未完成项不冒充完成。",
        ],
        sizes=[15, 11, 11, 11, 11, 11, 11],
    )
    return slide


def main():
    prs = Presentation(str(PPT))
    apply_text_updates(prs)
    build_diagram_slide(prs)
    move_slide(prs, len(prs.slides._sldIdLst) - 1, 7)
    build_flow_slide(prs)
    move_slide(prs, len(prs.slides._sldIdLst) - 1, len(prs.slides._sldIdLst) - 2)
    temp = PPT.with_name("DataBase答辩_new.pptx")
    prs.save(str(temp))
    try:
        os.replace(temp, PPT)
        print("saved", PPT.name, len(prs.slides._sldIdLst), "slides")
    except PermissionError:
        print("目标被占用，已保存为", temp, "请关闭 WPS/PowerPoint 后重命名为", PPT.name)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

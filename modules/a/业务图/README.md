# A 模块业务图（黑白规范形式）

本目录的 6 张图均按课内规范重绘为**黑白、直线、标准图元**版本，用于课程设计报告与答辩材料。

| 编号 | 图名 | 形式 | 源文件 |
| --- | --- | --- | --- |
| 01 | ⑥ 预约排队用例图 | 标准 UML 用例图：小人参与者、系统边界矩形、椭圆用例、实线关联与虚线 `«include»/«extend»` 箭头（全部直线） | `01_⑥预约排队_用例图.dot/.png` |
| 02 | ⑧ 公告通知用例图 | 标准 UML 用例图（同上） | `02_⑧公告通知_用例图.dot/.png` |
| 03 | ⑥ 预约到站鲁棒图 | 标准鲁棒图：Boundary（边界对象）、Control（控制对象）、Entity（实体对象）图标；全部直线箭头 | `03_⑥预约到站_鲁棒图.dot/.png` |
| 04 | ⑧ 公告通知鲁棒图 | 标准鲁棒图（同上） | `04_⑧公告通知_鲁棒图.dot/.png` |
| 05 | ⑥ 预约排队局部 ER 图 | Chen 表示法：矩形=实体、椭圆=属性（主码加下划线）、菱形=联系、直线连接并标注 1/m/n | `05_⑥预约排队_局部ER图.dot/.png` |
| 06 | ⑧ 公告通知局部 ER 图 | Chen 表示法（同上）；`recovery_of_notice_id` 为自参照外码 | `06_⑧公告通知_局部ER图.dot/.png` |

## 规范说明

- 颜色：仅黑色线条/文字、白色背景（无彩色填充）。
- 连线：统一 `splines=line`，全部为直线段；不使用曲线、折线绕行或贝塞尔曲线。
- ER 图按课内概念结构设计课件采用 Chen 图元：实体用矩形、属性用椭圆、联系用菱形，联系两端标注基数 `1` / `m` / `n`；主码属性加下划线（图中省略了部分非主属性，完整字段映射写在 `.dot` 文件末尾的注释中，供数据字典/材料核对使用）。
- 用例图参与者使用标准小人符号，系统边界用虚线矩形，用例用椭圆；关联为实线，`«include»`/`«extend»` 为带开放箭头的虚线。
- 鲁棒图使用标准 Boundary/Control/Entity 图标与直线箭头；标签采用白底 HTML 文本，避免直线压住文字。
- 图标资源在 `icons/` 目录（`actor.png`、`boundary.png`、`control.png`、`entity.png`）。

## 重新生成

```powershell
python modules/a/工具/render_standard_diagrams.py
# 如 Graphviz 不在 PATH，可指定目录：
python modules/a/工具/render_standard_diagrams.py --graphviz-dir "D:/Database2026/tools/Graphviz-10.0.1-win64/bin"
```

脚本使用 Pillow 生成标准黑白图标，并用 Graphviz `neato -n2` 以固定坐标渲染全部 6 张图（保证直线与布局可复现）。

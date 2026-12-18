# B 模块业务图（黑白规范形式）

本目录提供 ①设施管理、②充电交易两条业务线的 6 张黑白规范业务图，图元形式与 A、C、D 模块统一，全部使用中文业务名称、直线连接和白色背景。

| 编号 | 业务线 | 图类型 | 源文件 |
|---|---|---|---|
| 01 | ①设施管理 | 标准 UML 用例图 | `01_①设施管理_用例图.dot/.png` |
| 02 | ②充电交易 | 标准 UML 用例图 | `02_②充电交易_用例图.dot/.png` |
| 03 | ①设施管理 | 标准鲁棒图（Boundary–Control–Entity） | `03_①设施管理_鲁棒图.dot/.png` |
| 04 | ②充电交易 | 标准鲁棒图（Boundary–Control–Entity） | `04_②充电交易_鲁棒图.dot/.png` |
| 05 | ①设施管理 | Chen 局部 E-R 图（主码下划线、1/m/n） | `05_①设施管理_局部ER图.dot/.png` |
| 06 | ②充电交易 | Chen 局部 E-R 图（主码下划线、1/m/n） | `06_②充电交易_局部ER图.dot/.png` |

## 规范说明

- 颜色：仅黑色线条/文字、白色背景，无彩色填充。
- 连线：全部为直线段；用例图使用标准小人、系统边界虚线矩形、椭圆用例及 `«include»/«extend»` 虚线箭头；鲁棒图使用 Boundary/Control/Entity 图标与无箭头直线关联；E-R 图使用矩形实体、椭圆属性、菱形联系，主码加下划线。
- 图中可见标签统一为中文业务名称；英文表名与字段名见 B 模块设计文档与数据字典，完整字段映射保留在 E-R 图 `.dot` 文件末尾注释中。
- 设施维护、费率发布、交易操作等历史设计图仍保存在 `modules/b/design/diagrams/`，本目录为统一的规范汇报版本。

## 重新生成

```powershell
python tools/render_bcd_standard_diagrams.py --module b
# 如 Graphviz 不在 PATH：
python tools/render_bcd_standard_diagrams.py --module b --graphviz-dir "D:/Database2026/tools/Graphviz-10.0.1-win64/bin"
```

脚本使用 Pillow 生成标准黑白图标，并用 Graphviz `neato -n2` 按固定坐标渲染，保证直线与布局可复现。

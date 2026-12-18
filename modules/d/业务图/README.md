# D 模块业务图（黑白规范形式）

本目录提供 ④用户会员运营、⑤结算与对账两条业务线的 6 张黑白规范业务图，图元形式与 A、B、C 模块统一，全部使用中文业务名称、直线连接和白色背景。

| 编号 | 业务线 | 图类型 | 源文件 |
|---|---|---|---|
| 01 | ④用户会员运营 | 标准 UML 用例图 | `01_④用户会员运营_用例图.dot/.png` |
| 02 | ⑤结算与对账 | 标准 UML 用例图 | `02_⑤结算与对账_用例图.dot/.png` |
| 03 | ④用户会员运营 | 标准鲁棒图（Boundary–Control–Entity） | `03_④用户会员运营_鲁棒图.dot/.png` |
| 04 | ⑤结算与对账 | 标准鲁棒图（Boundary–Control–Entity） | `04_⑤结算与对账_鲁棒图.dot/.png` |
| 05 | ④用户会员运营 | Chen 局部 E-R 图（主码下划线、1/m/n） | `05_④用户会员运营_局部ER图.dot/.png` |
| 06 | ⑤结算与对账 | Chen 局部 E-R 图（主码下划线、1/m/n） | `06_⑤结算与对账_局部ER图.dot/.png` |

## 规范说明

- 颜色：仅黑色线条/文字、白色背景，无彩色填充。
- 连线：全部为直线段；用例图使用标准小人、系统边界虚线矩形、椭圆用例及 `«include»/«extend»` 虚线箭头；鲁棒图使用 Boundary/Control/Entity 图标与无箭头直线关联；E-R 图使用矩形实体、椭圆属性、菱形联系，主码加下划线。
- 图中可见标签统一为中文业务名称；英文表名与字段名见 D 模块数据字典、`modules/d/design/D_ER_DIAGRAM.md` 与 `sql/D/`，完整字段映射保留在 E-R 图 `.dot` 文件末尾注释中。
- ④ E-R 图将优惠活动与场站的多对多关联、优惠券与订单的锁定/核销分别以联系表示，对应 `promotion_station` 与 `coupon_redemption` 两张关联表；⑤ E-R 图将支付流水、退款流水作为 B 模块外部实体引用，在注释中说明其与结算明细的追溯关系。

## 重新生成

```powershell
python tools/render_bcd_standard_diagrams.py --module d
# 如 Graphviz 不在 PATH：
python tools/render_bcd_standard_diagrams.py --module d --graphviz-dir "D:/Database2026/tools/Graphviz-10.0.1-win64/bin"
```

脚本使用 Pillow 生成标准黑白图标，并用 Graphviz `neato -n2` 按固定坐标渲染，保证直线与布局可复现。

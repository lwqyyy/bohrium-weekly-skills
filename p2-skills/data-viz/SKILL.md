---
name: research-data-visualization
description: 科研数据可视化：建立图件任务卡和数据—视觉映射，真实导出 SVG/PDF/PNG，独立复算聚合值、显著性与轴/色标范围，并直接核验 SVG 内的轴标目、单位、图例和面板编号。用于可复跑、可投稿的科研图件。Use when producing publication-ready scientific figures with source-faithful aggregates, independently recomputed significance and ranges, and actual SVG-content verification.
---

# 科研数据可视化（规格与实际图稿一致 · 显著性可复算 · 最终尺寸可读）

**Quick start (EN)**: read `/input/case.json` + `task.md` → write a figure brief and `figure_spec.json` → render real SVG/PDF/PNG → verify aggregates, actual SVG text, significance and ranges with `viz_check.py` → inspect final-size previews → write captions + `result.json` → `finalize.py`.

## 1. 原则

每个视觉元素必须能追溯到源数据或真实检验。只有截图而无源数据时只给样式规格或标注 demo，不声称恢复数据。图注、统计方法与来源默认放图外；画布内保留轴标目、刻度、图例、面板编号、比例尺和必要标注。

## 2. Workflow

1. **读契约**：确认 `output_contract`、图件清单、导出格式与必须要素。
2. **图件任务卡**：每图记录结论、源字段、单位、实验单位、聚合、排除、变换、误差和显著性来源。
3. **固定 `figure_spec.json`**：除图型、字段映射、聚合和导出规格外，加入：
   - `required_text`：轴标目、单位、图例系列、面板编号和必须数值；
   - `significance`：方法、比较组、方向、p 值、alpha、校正与标记；
   - `ranges`：轴/色标的源字段、变换、min/max；
   - 多面板的单位、共享尺度与来源关系。
4. **实际绘图与导出**：从源数据生成真实 SVG（可编辑文本）、PDF（嵌字体）与 PNG（≥300 dpi）。显著性只能来自实际检验；无检验不标星。
5. **独立复算与实际内容核验**：`viz_check.py` 重算聚合值、$n$/SD/SEM/CI、显著性 p 值和轴/色标范围，并直接解析 SVG 文本，检查 required_text 是否真实出现。规格声明但图内缺失仍判不完整。
6. **最终尺寸视觉检查**：逐图查看栅格预览，检查字体、CJK/特殊符号、线宽、溢出、裁切、遮挡与面板对齐；自动报告不能替代看图。
7. **图注与复跑**：图注含对象、$n$、误差定义、显著性和单位；保存源码、输入哈希、版本、种子和逐图来源。
8. **交付**：按契约写 `result.json`，绑定图稿、spec、caption、复算与视觉检查结论；`finalize.py` 收尾。

## 3. 状态语义

`case_status=complete` 仅当 契约齐全、图稿真实、规格与实际 SVG 一致、聚合/显著性/范围复算通过、最终尺寸检查通过。源数据缺列、单位不明或统计依据缺失时写 `missing_information`，不编数值或显著性。

## 4. Validation（至少 8 项）

1. 契约字段与图件清单齐全（finalize.py）；
2. 图型与研究问题匹配，任务卡和映射完整；
3. 聚合值、$n$、误差与范围经源数据独立复算；
4. SVG 实际包含轴标目、单位、图例、面板编号和必要数值；
5. 显著性方法适用、p 值与标记经复算一致；
6. SVG/PDF/PNG 真实存在，分辨率、字体与可编辑文本合规；
7. 多面板尺度与图例关系正确，最终尺寸无缺字、溢出、裁切或遮挡；
8. 图注完整，代码、版本、种子与输入哈希可复跑。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| spec 正确但图内缺轴单位/图例 | 修改真实图稿，不仅改 spec |
| 显著性 p 值或星号不符 | 重跑检验并修正图稿与图注 |
| 轴/色标截断或与源数据不符 | 重算范围并重新导出 |
| 多面板同单位却尺度漂移 | 统一声明范围；不同单位保留局部轴 |
| 中文/特殊符号缺失 | 修字体链后重新导出并复看 |
| 最终尺寸文字被裁 | 调画布/边距后重新做视觉检查 |
| 预算将尽 | 保存图件、spec 和复算报告，status=partial |

## 6. 预算

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤14 次：读契约与数据 2 → 任务卡/spec 2 → 绘图导出 3 → 独立复算与 SVG 核验 2 → 最终尺寸检查 2 → 图注与收尾 2。图像通过工具查看，不粘贴 base64。

## 7. 最小调用示例（示意，非正式案例结果）

`figure_spec.json` 要求 SVG 含 `Value (a.u.)` 并声明 A/B 的 Welch p 值。若 SVG 缺该轴标目或 p 值被篡改，`viz_check.py` 均报错；修正图稿并复算通过后，再做最终尺寸视觉检查，才标 complete。

---
name: research-data-visualization
description: 科研数据可视化：先建立图件任务卡与机器可读数据—视觉映射，按研究问题选图，实际导出 SVG/PDF/300dpi PNG，并从源数据独立复算聚合值、误差、样本量与范围，最终尺寸逐图检查。用于可复跑、可投稿的科研图件。Use when producing publication-ready scientific figures with explicit data-to-visual mappings, real SVG/PDF/PNG exports and independent numerical verification against source data.
---

# 科研数据可视化（映射可核验 · 导出真实 · 最终尺寸可读）

**Quick start (EN)**: read `/input/case.json` + `task.md` → write a figure brief and `figure_spec.json` → render real SVG/PDF/PNG from source data → independently recompute aggregates and error bars with `viz_check.py` → inspect the final-size preview → write captions + `result.json` → `finalize.py`.

## 1. 用途与边界

图表选择、数据—视觉编码、标注、图注和发表级导出。不做实验设计、统计方法创新或图像后期美化。只有截图而无源数据时，只能给样式规格或明确标注的 demo，不声称恢复数据。

## 2. Workflow

1. **读契约**：确认 `output_contract`、图件清单、交付文件名与格式。
2. **写图件任务卡**：每图记录要支持的结论、源字段、单位、因子顺序、实验单位、聚合、排除规则、变换、误差定义和显著性来源。
3. **选图并固定映射** `figure_spec.json`：按问题选图（分布→直方/箱线/小提琴；组间→点估计+CI 或箱线；关系→散点；时间→折线；避免 3D/饼图）。每图记录 图型、源数据、字段映射、分组/分面、面板编号、聚合值、$n$、误差、轴/色标范围、比例尺和导出规格。
4. **实际绘图与导出**：一个可复跑脚本从源数据成图；导出真实 SVG（保留文本）、PDF（嵌字体）和 PNG（≥300 dpi），按栏宽设置物理尺寸。显著性只能来自实际检验，没有检验不标星。
5. **独立复算**：`viz_check.py` 从源数据重算每组 $n$/均值/SD/SEM/95%CI，核对 spec 中的聚合值、误差和范围，检查导出文件与分辨率。数字不一致不得 complete。
6. **最终尺寸视觉检查**：实际查看最终尺寸栅格预览，检查文字、线宽、面板编号、CJK/特殊符号、溢出、裁切与遮挡；自动报告不能替代看图。
7. **图注与复跑材料**：图注自成一体，含对象、$n$、误差定义、显著性和单位；图注/统计方法/来源默认放图外。保存源码、输入哈希、版本、种子与逐图来源。
8. **交付**：`result.json` 按契约列出图稿、spec、caption、复算与视觉检查结论；`finalize.py` 收尾。

## 3. 状态语义与证据

`case_status=complete` 仅当 契约齐全、图稿真实生成、全部要求要素覆盖、独立复算一致且最终尺寸检查通过。源数据缺列、单位不明或统计依据缺失时写 `missing_information`，不编数值或显著性。`evidence.quote` 取源数据说明、图注或复算报告逐字行。

## 4. Validation（至少 8 项）

1. 契约字段齐全（finalize.py）；
2. 图型与研究问题匹配，任务卡与映射完整；
3. 聚合值、$n$、误差和范围经源数据独立复算（viz_check.py）；
4. 轴标目、单位、刻度、图例、面板编号、比例尺与色标完整；
5. 显著性标记有实际检验依据；
6. SVG/PDF/PNG 真实存在，PNG ≥300 dpi、SVG 文本可编辑、PDF 字体嵌入；
7. 最终尺寸下无字体缺失、溢出、裁切、重叠或遮挡；
8. 图注完整，代码、版本、种子和输入哈希可复跑。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 图中数字与源数据不符 | 回源数据重算并重新成图，禁止手改报告 |
| 误差线含义不清 | 在 spec 与图注同时写明 SD/SEM/95%CI |
| 显著性无检验依据 | 移除标记并说明，不编造 p 值 |
| 中文/特殊符号缺失 | 修正字体链并重新导出后复看 |
| 导出后文字被裁 | 调整画布/边距，重新做最终尺寸检查 |
| 多面板未对齐或编号错位 | 修正面板映射与标签后逐面复核 |
| 预算将尽 | 保存已导出图件、spec 和复算报告，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读契约与数据 2 → 任务卡/spec 2 → 绘图导出 3 → 独立复算 1 → 最终尺寸检查 2 → 图注与收尾 2。图像通过工具查看，不粘贴 base64。

## 7. 最小调用示例（示意，非正式案例结果）

两组各 4 个单位级观测，选均值点+95%CI。`figure_spec.json` 声明两组 $n$、均值与 CI，导出 `fig1.svg/pdf/png`。`viz_check.py` 从源 CSV 重算全部一致且 PNG 为 300 dpi；Agent 查看最终尺寸预览确认文字清晰后，才将状态标为 complete。

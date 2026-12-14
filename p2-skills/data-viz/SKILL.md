---
name: research-data-visualization
description: 科研数据可视化：按数据类型选择图表与编码方式，保证坐标轴、单位、图例、误差线、显著性标记与源数据一一对应，交付图注、可复跑代码与发表级导出文件。用于把科研数据做成可直接投稿的图件。Use when producing publication-ready scientific figures with source-faithful encodings, captions and reproducible plotting code.
---

# 科研数据可视化（元素对得上 · 图注讲得清 · 导出能投稿）

**Quick start (EN)**: read `/input/case.json` + `task.md` → profile the data → choose chart type and encodings explicitly → render with one script → verify with `figure_check.py` → write caption + `result.json` → `finalize.py`.

## 1. 用途与边界

图表选择、视觉编码、标注、可读性与发表级导出。不做实验设计、统计方法创新或图像美化修饰。

## 2. Workflow

1. **读契约**：确认 `output_contract` 字段、要求的图件清单与导出格式。
2. **数据画像**：变量类型（连续/分类/时间）、组数、样本量、误差来源；据此决定图型（分布→直方/箱线/小提琴；组间比较→点估计+CI 而非仅柱状；两变量关系→散点；组成→堆叠；避免 3D 与饼图）。
3. **编码表**：在 `figure_plan.md` 写明 每根轴的字段与单位、刻度类型（线性/对数）、图例系列与源列的对应、误差线含义（SD/SEM/95%CI）、显著性标记来源、色标范围。**图上每个元素都要能指回源列。**
4. **绘图**：`plot.py` 一次成图；字体包含中文与特殊符号，最小字号 ≥6pt、线宽 ≥0.5pt；按栏宽设置物理尺寸。
5. **导出**：矢量（PDF/SVG）优先，位图 PNG ≥300 dpi；同时保留代码与源数据路径。
6. **图注**：自成一体——研究对象、样本量、误差线定义、显著性标记含义、单位与缩写。
7. **核验**：`figure_check.py` 检查图稿存在、PNG 尺寸/DPI、图注与代码引用；`result.json` 的 `evidence` 用图注或计划表中的逐字行支撑关键数字。

## 3. 状态语义与证据

`case_status` 由校验决定：契约字段齐全、图件真实生成、编码表与图注一致、导出合规才为 `complete`。源数据缺列或单位不明时写 `missing_information`，不得凭印象编数值或刻度。任何"按印象取整"的标注都视为错误。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. 图型与数据类型匹配，理由已写；
3. 轴标目含单位、刻度与源数据范围一致；
4. 图例系列与源列一一对应，误差线/显著性标记含义明确；
5. 导出为矢量或 ≥300 dpi，字体无缺失；
6. 图注含样本量、误差定义、单位与缩写；
7. `plot.py` 可重跑得到同一图件。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 中文/特殊符号变方框 | 切换可用字体并在导出后复查 |
| 误差线含义不清 | 在编码表与图注同时写明 SD/SEM/CI |
| 显著性标记无依据 | 未做检验则不标星，写入 uncertainty |
| 导出后文字被裁 | 调整画布/边距，用 bbox_inches 并复查 |
| 多面板编号错位 | 面板字母与图注逐一核对 |
| 预算将尽 | 先保存已导出图件与代码，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤12 次：读输入 2 → 数据画像 1 → 编码表 1 → 绘图与迭代 4 → 图注 1 → 校验收尾 2。图像不读入上下文，用脚本读元数据核验。

## 7. 最小调用示例（示意，非正式案例结果）

三组样本量 12/12/11 的连续变量 → 选"均值点 + 95%CI 误差线"而非柱状图。`figure_plan.md` 写"y 轴 conductivity (mS/cm)，误差线为 95%CI"；`plot.py` 导出 `fig1.pdf` 与 `fig1.png`（300 dpi），图注含 n 与 CI 定义；`figure_check.py` 通过。

---
name: research-data-visualization
description: 科研数据可视化：用规格驱动脚本真实绘制散点、折线、直方图、箱线图、分组柱状图与相关热图，导出 SVG/PDF/300dpi PNG，生成逐元素 figure_map，并独立复算数据、误差、显著性、轴与色标。Use when executing reproducible publication figures with long/wide tables, cleaning accountability, source-bound plot elements and final-size visual inspection.
---

# 科研数据可视化（真实出图 · 元素可追踪 · 数值与视觉双重验收）

**Quick start (EN)**: read `/input/case.json` + `task.md` → freeze `figure_spec.json` → run `visualize.py` → verify `figure_map.json` against source data with `viz_check.py` → inspect final-size PNGs → mark visual review passed → complete the dynamic contract and `finalize.py`.

## 1. 图件任务与数据边界

每图先写清研究问题、源字段、单位、实验单位、聚合、排除、变换、误差和显著性来源。只有截图而无源数据时只能给样式规格或标注 demo，不声称恢复数据。图注、统计方法与来源默认放图外；画布内保留必要轴标目、单位、图例、面板编号和标注。

## 2. 规格与实际运行

`figure_spec.json` 声明：

- 全局 `data`、`data_policy.missing`（`exclude/fail`）、`data_policy.duplicates`（`keep/fail/exclude_exact`）、`export` 和随机种子；
- 每图 `id/type/path/required_text`；支持 `scatter`、`line`、`histogram`、`box`、`grouped_bar`、`correlation_heatmap`；
- 长表用 `x/y`、`group_column/value_column`；分组柱状图和箱线图可用 `wide_value_columns={组名:列名}`；相关热图用 `fields`；
- `error=ci95/sd/sem/none`、显著性方法/比较组/方向/alpha、坐标变换和范围；
- 散点/折线可用 `facet`、`panel_labels` 和 `share_scales`；散点颜色用 `color/color_range/cmap`。

```bash
python scripts/visualize.py --spec /app/work/figure_spec.json --outdir /app/output
```

运行器真实生成每图 SVG（可编辑文本）、PDF（Type-42 字体）和 PNG（默认至少 300 dpi），同时输出图注、`figure_map.json`、`run.json` 和基础 `result.json`。默认采用 Okabe–Ito 色板，并用点形/线型提供冗余编码；检测到本机 CJK 字体时优先使用。

## 3. figure_map：核对实际图，而非只核对规格

每图记录实际源行号、缺失排除数、点坐标、线系列、直方图计数、箱线图原始值、柱高、误差线、组级 $n$/均值/SD/SEM/CI、显著性 p 值与标记、实际轴范围、共享尺度、色标和导出文件哈希。图注由这些实际结果生成。

对数轴含非正值必须失败；缺失和重复按预声明策略处理，不补零或静默去重。类别超过 `max_categories`、CI 组样本不足、不支持的分面/图型或字体缺失时明确报告，不靠缩小字号或省略数据掩盖。

## 4. 独立复核与视觉检查

```bash
python scripts/viz_check.py --result /app/output/result.json --outdir /app/output
```

检查器不导入运行器计算函数，直接读取原始数据、规格、映射和导出文件，复算清洗账、点/柱/箱/直方图/相关矩阵、误差、显著性、轴和色标，并核对 SVG 实际文本、PNG 尺寸/DPI 和文件哈希。规格声明但图内缺失、map 与源数据或文件不一致均判违规。

自动检查通过后逐图查看最终尺寸 PNG：字体、CJK/特殊符号、刻度、线宽、溢出、裁切、遮挡、面板对齐及灰度可区分性。只有实际复看后，才将 `visual_check.status` 改为 `passed` 并将 `case_status` 改为 `complete`；否则保持 `partial`。

## 5. 图注与解释

图注写对象、$n$、单位和误差定义；显著性写方法、比较、p 值/阈值和标记，不把 ns 解释为无效。只有源数据包含真实检验或预声明方法时才标星。按动态契约补齐 `result.json`，保存源码、输入/规格哈希、版本和种子，`finalize.py` 收尾。

## 6. Validation

1. 契约字段与图件清单齐全；
2. 图型、长/宽表映射和研究问题匹配；
3. 缺失、非数值、非有限值和重复记录账闭合；
4. 实际点、柱、误差、CI、直方图、箱线图和相关矩阵与源数据一致；
5. 显著性方法、p 值和标记独立复算一致；
6. SVG 轴标目/单位/图例/面板文本真实存在，轴和色标范围正确；
7. PNG/PDF/SVG 真实可读，DPI、字体、文件哈希和图注完整；
8. 最终尺寸视觉检查实际完成，完整状态与检查结果一致。

## 7. 预算与自测

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤14 次：读契约与数据 2 → 任务卡/spec 2 → 出图导出 3 → 数值与 SVG 核验 2 → 最终尺寸检查 2 → 图注与收尾 2。大表由脚本处理，图像通过工具查看，不粘贴 base64。

`python scripts/visualize.py --self-test` 用合成数据覆盖六类图、长/宽表、缺失/重复、分面共享尺度、真实三格式导出、中文文本、显著性/柱高/色标篡改拦截及非正对数轴。技术自测不冒充平台案例结果，也不自动宣称视觉通过。

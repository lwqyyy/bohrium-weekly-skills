---
name: slide-template-format-adaptation
description: 学术 PPT 模板与格式适配：把源论文与图表真正套入指定模板，继承母版与版式，统一字体颜色与图表比例，批量覆盖全部页面并交付可编辑 pptx 与渲染一致的导出件。用于单位或会议统一版式改造。Use when adapting a deck to a required template with real master/layout inheritance, consistent fonts and colours, undistorted figures, full-deck coverage and matching rendered exports.
---

# 学术 PPT 模板与格式适配（真继承母版 · 全册一致 · 导出一致）

**Quick start (EN)**: read `/input/case.json` + `task.md` → inspect the template's masters/layouts → map every page to a layout → rebuild content inside those layouts → export and verify → `ppt_check.py` + `finalize.py`.

## 1. 用途与边界

模板套用、版式约束、字体颜色、图表适配与批量一致性。不靠压小字号硬塞、不拉伸图片、不只修前几页。

## 2. Workflow

依赖：生成/编辑 pptx 使用 python-pptx（若环境未安装，先 `python -m pip install python-pptx`）；`scripts/ppt_check.py` 仅用标准库解析 OOXML，无需该库。


1. **读契约**：确认 `output_contract` 字段、模板文件与需覆盖的页类型（封面/目录/方法/结果/结论等）。
2. **解析模板**：列出母版、版式、字体、配色、页脚与占位符；形成 `template_map.md`，把每种页类型映射到具体版式。
3. **内容重排**：在模板版式内放置标题、正文、图表与页脚；正文超长时拆页或提炼要点，**不把字号压到不可读**。
4. **图表适配**：按图表框等比缩放，保持图号与正文引用一致；图表与数据对应。
5. **全册一致性**：批量检查每页所用版式、字体、字号、颜色与页脚，输出 `format_report.md`，确保不只修封面和前几页。
6. **导出核验**：导出 PDF/PNG，与 pptx 渲染对比字体替换、图片丢失与溢出。
7. **交付**：可编辑 pptx + 导出件 + 模板映射与偏差记录；`result.json` 含逐页格式信息，`ppt_check.py` 复核。

## 3. 状态语义与证据

`case_status=complete` 仅当 所有主要页类型都套入模板、母版继承真实发生、全册格式一致、导出件一致。模板缺少所需版式时写 `missing_information` 并说明替代方案，不假装已继承。每页格式结论必须来自 `format_report.md` 的实测值。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. 每页使用模板中的真实版式，母版继承可验证；
3. 封面到结论的主要页类型全部覆盖；
4. 字体、字号、颜色、页脚全册一致；
5. 图表未拉伸，图号与引用一致；
6. 无文字溢出或 <10pt 字号；
7. 导出件与 pptx 渲染一致，偏差记录完整。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 母版未真正继承 | 改用模板版式新建页面，而不是在空白页手摆 |
| 文本框溢出 | 拆页/提炼要点，保持最小字号 |
| 图片变形 | 等比缩放并居中，保持纵横比 |
| 只修前几页 | 全册批量套用并逐页检查 |
| 导出字体被替换 | 使用模板可用字体或嵌入后复查 |
| 预算将尽 | 保存当前 pptx 与格式报告，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤12 次：读输入 2 → 模板解析 1 → 映射与重排 4 → 全册检查 1 → 导出核验 2 → 收尾 1。

## 7. 最小调用示例（示意，非正式案例结果）

模板含 "Title Slide"、"Section Header"、"Title and Content" 版式。`template_map.md` 将封面映射到 Title Slide、结果页映射到 Title and Content；重排 12 页后 `format_report.md` 显示全部页使用模板版式、正文字体 18pt、图表等比；导出 PDF 与 pptx 一致。

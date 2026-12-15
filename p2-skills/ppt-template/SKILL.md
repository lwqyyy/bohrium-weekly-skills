---
name: slide-template-format-adaptation
description: 学术 PPT 模板与格式适配：从模板 XML 提取真实母版、版式、占位符和主题设计参数，将每种页类型映射到真实 layout，核验全册格式、图片等比与导出一致性，交付可编辑 pptx 和 PDF。Use when adapting research content to a PowerPoint template with verified slide-layout-master inheritance, measured design tokens, undistorted figures, full-deck format audits and rendered-export consistency.
---

# 学术 PPT 模板与格式适配（真实继承链 · 全册审计 · 导出一致）

**Quick start (EN)**: read `/input/case.json` + `task.md` → inspect the template package into `design_tokens.json` → map page types to real layouts/placeholders → build the editable deck → audit every page and image aspect ratio → render and inspect the export → run `ppt_check.py` + `finalize.py`.

## 1. 原则

把源论文与图表真正套进指定模板，交付可打开、可继续编辑的 pptx 与导出件。页内文字、数字、图号与源材料一致；不覆盖母版，不拉伸图片，不靠压小字号硬塞，不只修封面和前几页。

## 2. Workflow

1. **读契约**：确认 `output_contract`、页数、主要页类型、模板、字体与导出要求。
2. **提取 `design_tokens.json`**：解析模板的 master/layout part 名称、placeholder 类型与几何、主题字体与配色、页脚/页码、页面尺寸和纵横比。版式用实际 part 名称，不用可能变化的序号。
3. **页类型映射**：封面、目录、方法、结果、结论等映射到真实 layout 与 placeholder；没有合适版式时选最接近的真实版式并记录偏差，不把内容拆到空白页手摆。
4. **模板内生成**：通过真实 layout 对象创建页面，在占位符和安全区内排内容；文本过长先拆页或提炼，图片按原始比例等比缩放，图号与正文引用一致。
5. **全册 `format_report.json`**：逐页记录实际 layout、母版继承、字体/字号/颜色、页脚、关键数字与图号、图片比例、溢出风险和页类型；所有页面均须覆盖。
6. **机械核验**：`ppt_check.py` 检查每页 slide→layout 关系、版式是否来自模板、format_report 覆盖、图片显示比例与导出件。
7. **真实渲染验收**：用环境可用转换器导出 PDF，逐页检查字体替换、溢出、图片裁切与渲染一致性；无工具时明确标“渲染一致性未验证”，不凭 pptx 成功就声称通过。
8. **交付**：保存源文件、模板、pptx、导出件、design_tokens、format_report 和逐页偏差记录；按契约写 `result.json`，`finalize.py` 收尾。

## 3. 状态语义与证据

`case_status=complete` 仅当 主要页类型齐全、继承链真实、全册格式一致、图片未变形、数字图号与源材料一致且导出检查通过。模板缺版式/占位符、字体缺失、图表源文件失效或导出失败时，写明影响与替代方案，不伪造继承或渲染结果。证据 quote 取源材料或模板要求的逐字行。

## 4. Validation（至少 8 项）

1. 契约字段、页数与文件名符合要求（finalize.py）；
2. 每页 slide→layout 关系真实存在，layout 属于模板（ppt_check.py）；
3. 封面到结论的主要页类型全部覆盖；
4. 字体、字号、颜色、页脚和占位符使用与模板一致；
5. 图片显示纵横比与原始图片一致，无拉伸；
6. 页内文字、数字、图号与源材料一致；
7. format_report 覆盖全册，导出 PDF 与 pptx 页数一致；
8. 真实渲染逐页检查，或明确标注未验证，偏差记录完整。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 母版未真正继承 | 改用模板真实 layout 重建该页，不手摆空白页 |
| 模板缺所需版式 | 选最近真实版式并记录偏差，不伪造继承 |
| 文本框溢出 | 拆页/提炼要点，保持字号下限与安全区 |
| 图片变形 | 按原始比例重设 shape 尺寸后复查 |
| 只修前几页 | 用 format_report 全册审计并补齐其余页 |
| 字体缺失/导出失败 | 记录替代与影响，标渲染未验证或 partial |
| 预算将尽 | 保存当前 pptx、tokens 与格式报告，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读输入与模板 3 → tokens/页型映射 2 → 生成 3 → 全册审计 1 → 渲染检查 2 → 收尾 1。图像通过工具查看，不粘贴 base64。

## 7. 最小调用示例（示意，非正式案例结果）

模板检查得到结果页使用 `slideLayout3.xml`。生成后该页关系确实指向此版式，format_report 记录其字体和页脚；若某图片原始为 4:3 而页面被拉成 16:9，`ppt_check.py` 必须报错，恢复等比后才允许 complete。

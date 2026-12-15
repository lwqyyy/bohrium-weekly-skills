---
name: slide-template-format-adaptation
description: 学术 PPT 模板与格式适配：用可执行流程提取模板设计参数、按真实 layout part 构建可编辑稿，比较源模板与输出的 master/layout/theme，自动审计全册格式并真实导出 PDF 回读。Use when adapting research content to a PowerPoint template with verified inheritance, measured formatting, undistorted figures and rendered-export consistency.
---

# 学术 PPT 模板与格式适配（可执行适配 · 完整继承链 · 输出实测审计）

**Quick start (EN)**: read `/input/case.json` + `task.md` → `template_deck.py inspect` → freeze `adapt_plan.json` with exact layout parts and page evidence → `build` → `audit` → `render` → inspect every page → run `ppt_check.py` + `finalize.py`.

## 1. 原则

把源论文与图表真正套进指定模板，交付可打开、可继续编辑的 pptx 与导出件。页内文字、数字、图号与源材料一致；不覆盖母版，不拉伸图片，不靠压小字号硬塞，不只修封面和前几页。

## 2. 可执行流程

1. **读契约与模板**：确认 `output_contract`、页数、主要页类型、字体与导出要求。运行：

   ```bash
   python scripts/template_deck.py inspect /input/template.pptx /app/output
   ```

   自动生成 `design_tokens.json`，记录真实 master/layout part、占位符类型与几何、主题字体配色和页面尺寸。版式使用 part 名称，不使用可能变化的序号。
2. **冻结 `adapt_plan.json`**：每页声明 `page_type / layout_part / title / claim / expected_values / evidence / notes`，可选 `fill / images`。封面、方法、结果、结论等映射到真实版式；缺合适版式时记录偏差，不把内容拆到空白页手摆。
3. **模板内构建**：`python scripts/template_deck.py build adapt_plan.json /app/output`。脚本只从模板实际 layout 创建页面，在占位符和安全区排内容，图片按原比例放入，关键值未进入可编辑文本时失败，且不覆盖输入模板。
4. **自动全册审计**：`python scripts/template_deck.py audit adapt_plan.json /app/output`。从实际输出生成 `format_report.json`，逐页记录 layout、页类型、字体字号、关键值、图片比例、越界和重叠；同时比较源模板与输出的 `slideMasters/slideLayouts/theme` 核心 XML 哈希，生成继承记录。
5. **真实渲染**：`python scripts/template_deck.py render adapt_plan.json /app/output`。使用实际 LibreOffice/soffice 导出 PDF，回读页数、页序和逐页文本，写 `render_audit.json`。无转换器时标 `render_unverified`，只能交付 partial，不使用模拟预览。
6. **视觉检查与交付**：逐页查看渲染图，检查字体替换、溢出、裁切、遮挡和模板风格。保存源模板、pptx、PDF、design_tokens、adapt_plan、format_report 和 render_audit；`ppt_check.py` 独立复核，`finalize.py` 对照契约。

## 3. 状态语义与证据

`case_status=complete` 仅当 主要页类型齐全、源模板核心部分保持不变、每页使用计划版式、全册格式报告与当前 pptx 哈希一致、图片未变形、关键数字图号存在且真实 PDF 回读通过。模板缺版式/占位符、字体缺失、图表源文件失效或导出失败时，写明影响与替代方案，不伪造继承或渲染结果。证据 quote 取源材料或模板要求逐字行。

python-pptx 可为备注页合法新增主题；核验重点是源模板已有 master/layout/theme 不得被改变或丢失，而不是机械禁止任何新增关系。

## 4. Validation（至少 8 项）

1. 契约字段、页数与文件名符合要求（finalize.py）；
2. 每页 slide→layout 关系真实存在且等于计划 layout part；
3. 源模板 master/layout/theme 核心部分在输出中保持不变；
4. 封面到结论的主要页类型全部覆盖；
5. format_report 由输出实测生成，覆盖全册且 output_sha256 与当前 pptx 一致；
6. 图片显示纵横比与原始图片一致，无拉伸；
7. 页内关键数字、图号与源材料一致，备注齐全，无 <10pt 字号；
8. 真实 PDF 页数与逐页文本回读通过，逐页视觉检查和偏差记录完整。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 母版/theme 被替换 | 回源模板重新构建，比较核心 part 哈希 |
| 页面脱离计划版式 | 改用指定真实 layout 重建该页 |
| 模板缺所需版式 | 选最近真实版式并记录偏差，不伪造继承 |
| 格式报告与当前稿不一致 | 重新 audit，不手工修改实测值 |
| 图片变形 | 按原始比例重设尺寸后复查 |
| 字体缺失/导出失败 | 记录替代与影响，标 render_unverified 或 partial |
| 预算将尽 | 保存当前 pptx、tokens、格式报告与状态，status=partial |

## 6. 预算

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读输入与模板 2 → inspect/plan 2 → build 2 → audit 1 → render 与逐页检查 3 → 收尾 1。图像通过工具查看，不粘贴 base64。

## 7. 自测（合成样例，非正式案例结果）

`python scripts/template_deck.py --self-test` 使用封面、方法、结果、结论四类页面验证：正确继承、自动格式审计和真实 PDF 导出通过；错误计划版式、theme 篡改、图片拉伸、关键值缺失和 PDF 页数不符分别被拒绝。依赖 `python-pptx`；真实渲染另需 LibreOffice/soffice 与 pdftotext。

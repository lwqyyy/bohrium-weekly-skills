---
name: slide-template-format-adaptation
description: 学术 PPT 模板与格式适配：解析 slide→layout→master→theme 完整继承链，以真实源证据构建可编辑稿，审计文本溢出、图片/文本交叠和批量一致性，绑定当前稿导出 PDF/逐页 PNG，并在逐页视觉复看后才完成。Use when adapting research papers and figures to PowerPoint templates with source verification, actionable layout checks and rendered visual QA.
---

# 学术 PPT 模板与格式适配（证据可解析 · 完整继承链 · 全册格式 · 渲染验收）

**Quick start (EN)**: read `/input/case.json` + `task.md` → `template_deck.py inspect` → freeze `adapt_plan.json` with source/evidence records, real layout parts and required page types → `build` → `audit` → `render` → inspect every PNG → set `visual_review=passed` and `case_status=complete` → run `ppt_check.py` + `finalize.py`.

## 1. 源证据与页级主张

`adapt_plan.json` 声明 `sources={ID:文件路径}`、`evidence={ID:记录}`。记录含 `src/page/loc/quote/values`，图片增加 `asset_sha256`。运行器回查源文件物理页，计算源文件和图像哈希；每页用 `evidence:[ID]` 绑定记录，`expected_values` 必须能在所引证据中找到并进入实际可编辑文本。quote、值、来源或图像哈希不符即失败。

页面必须给出具体 `notes`，说明读图、强调或转场，不能只复述 claim 或使用统一泛化备注。按任务页数与 `required_page_types` 覆盖封面、方法、结果、结论及任务要求的限制等页型。

## 2. 模板检查与构建

```bash
python scripts/template_deck.py inspect /input/template.pptx /app/output
python scripts/template_deck.py build adapt_plan.json /app/output
python scripts/template_deck.py audit adapt_plan.json /app/output
python scripts/template_deck.py render adapt_plan.json /app/output
```

`inspect` 生成 `design_tokens.json`：每个真实 layout part 对应 master part、theme part、占位符类型/索引/几何、安全区，以及各 theme 的字体和配色。不得只取第一个 theme 代表多母版模板。

`build` 按 `layout_part` 添加真实版式，按占位符索引或对象 ID 填充标题、正文与备注；缺版式、占位符或关键证据时失败并记录影响，不拿默认模板冒充。图像按原比例放入容器，核对 `evidence_ref` 和资产哈希。不得覆盖输入模板。文本过长优先删冗文、换真实版式或重排，不以 `<10pt` 字号硬塞。

## 3. 全册格式与批量一致性

`audit` 直接读取当前 PPTX，生成与 `output_sha256` 绑定的 `format_report.json`：

- 源模板已有 slideMasters、slideLayouts、theme 核心部件保持不变；
- 每页实际 layout、页型、显式字号/字体、段落间距、文本边距、标题几何、页脚和备注可回读；
- 继承字号无法确定时标 `theme-inherited-unresolved`，风险估算明确标记假设，不伪称实测；
- 检查越界、文本溢出风险、非空文本对象交叠、图片与估算文本行的交叠、图片拉伸；
- 同版式页面比较标题几何与字号层级，记录批量一致性偏差。

模板装饰或有意叠放须通过页面级显式白名单处理。未处置风险使 `format_report.status=failed`，不能标 complete。自动几何检查不能替代实际视觉复看。

## 4. 当前稿渲染与视觉门控

`render` 使用真实 LibreOffice/soffice 导出 PDF，pdftotext 回读页数和逐页文本，pdftoppm 生成全册 PNG。`render_audit.json` 保存当前 PPTX 哈希、PDF 哈希、每页预览路径和哈希；修改 PPT 后必须重新 audit/render，旧渲染不能复用。

技术通过仍写 `case_status=partial / visual_review=pending`。实际查看所有页面，确认字体替换、方框字、断行、裁切、遮挡、图片比例、图例和母版风格后，才写 `visual_review.status=passed` 与 `case_status=complete`。无转换器时只能 `render_unverified + partial`。

## 5. 独立复核与交付

```bash
python scripts/ppt_check.py --result /app/output/result.json --outdir /app/output
```

检查器独立解析源材料和 OOXML，核对证据、必需页型、slide→layout、核心模板部件、备注、关键值、图片资产及比例、格式风险、批量一致性、当前稿与渲染哈希、PDF 页数、预览哈希和视觉状态。交付 pptx、PDF、design_tokens、adapt_plan、evidence/image map、format/inheritance/render reports 和逐页 PNG。

## 6. 异常与预算

缺真实模板/材料、版式不存在、字体或图片失效、导出失败分别记录，不以文字自述替代文件。64 请求 / 900 秒 / 16384 tokens；每案例目标 ≤13 次：读输入 2 → inspect/plan 2 → build 2 → audit 1 → render 与逐页复看 4 → 契约收尾 2。图像通过工具查看，不粘贴 base64。

## 7. 自测

`python scripts/template_deck.py --self-test` 使用合成材料验证完整继承、源证据、必需页型、真实 PDF/PNG、视觉门控，以及伪造 quote、错误图片哈希、错误版式、theme 篡改、图片拉伸、关键值缺失、旧渲染、文本溢出、图片—文本交叠和文本—文本交叠的拒绝路径。合成结果不冒充平台正式案例成绩。

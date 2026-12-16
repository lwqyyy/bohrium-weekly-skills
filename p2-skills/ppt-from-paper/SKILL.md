---
name: paper-to-academic-slides
description: 论文转学术 PPT：冻结页级金标准、论文证据和证据类型，真实裁剪论文图表并携带来源/坐标/哈希，回读关键数字，推导值独立复算，主线角色齐全，模板母版/版式/主题保留，真实渲染逐页 PNG 预览并目视验收。Use when converting a research paper into an editable narrative deck with cropped source figures, evidence-kind semantics, recomputed derived values, preserved template parts and inspected rendered previews.
---

# 论文转学术 PPT（裁剪溯源 · 证据分型 · 主线齐全 · 渲染目视验收）

**Quick start (EN)**: read `/input/case.json` + `task.md` → `deck.py inspect` the template and `extract` the paper → `deck.py crop` paper figures → freeze `slide_plan.json` with evidence kinds and derived values → `deck.py build` → `deck.py render` → inspect every rendered page → mark `visual_review` passed → `ppt_check.py` + `finalize.py`.

## 1. 原则

每页一个能独立读懂的主张，页序围绕研究问题→方法→关键结果→结论展开。数字、单位、方法名和结论与论文一致；不把示意图当实验数据，不把他人结果当本文结果，不把段落切块贴进页面。

## 2. 抽取与裁剪

1. `python scripts/deck.py extract paper.pdf /app/work/pages.json` 输出物理页文本、页数、`print_offset`（印刷页与物理页偏移）和待填 `assets` 清单。长文逐章列出问题、干预、对照、指标、证据、例外和限制；扫描件先渲染再 OCR，逐字符核对负号、指数、小数、希腊字母和单位。
2. `python scripts/deck.py crop paper.pdf PAGE 'x0,y0,x1,y1' out.png [DPI]` 按 PDF 原生点坐标（左下原点）高分辨率裁剪单页。输出并返回 `{source, page, bbox, dpi, sha256}` 来源记录。保留轴、图例、单位、标尺和子图字母，按原比例放入；取不出时用可核正文与精确引用并说明损失，不生成替代假图。

## 3. 冻结 slide_plan.json

声明 `base / sources / count / budget_seconds / required_roles`；每页写 `title / claim / role / seconds / bullets或fill / values / evidence / notes / images / derived`。

- **evidence**：`src / page / loc / quote`，并写 `kind`（`own_experiment / own_method / derived / background / cited_work / schematic / author_interpretation`）与 `supports`（该证据支撑哪句主张/数值）。`loc` 精确到章节、图号、子图和表格行列。result 角色页必须至少有本文实验/方法/推导证据；全部为 schematic 或 cited_work 时构建失败。
- **values**：可写字符串或 `{raw, unit, group, condition, n, denominator}`；正文引用时带单位、组别和适用条件。
- **derived**：`{expression, inputs, value, unit, rounding}`；构建时用受限算术安全复算，与原值不一致即失败。
- **required_roles**：声明主线必需角色，缺任一即失败；每页标题/主张非空且不重复。

## 4. 构建与模板

`python scripts/deck.py build slide_plan.json /app/output` 生成可编辑 pptx，构建前回查 quote/关键值，构建后回读页面文本与备注。图片声明 `provenance` 时核对 sha256。保存后逐项比对源模板的 slideMasters/slideLayouts/theme 部件，母版、版式、主题字体、页脚必须保留，否则失败。越界和重叠记入 audit warnings 供逐页复核。

## 5. 渲染与目视验收

`python scripts/deck.py render /app/output` 调用真实 LibreOffice/soffice 导出 PDF，核对页数与逐页文本，并用 pdftoppm 生成每页 1440px PNG 预览。逐页实际查看字体替换、溢出、裁切、遮挡、母版继承和图片质量；确认后把 `result.json` 的 `visual_review.status` 置 `passed`。未实际查看时只能标 `partial`。无转换器时 audit 标 `render=unverified`，不使用模拟截图。

## 6. 独立复核与交付

保存可编辑 pptx、真实 PDF、逐页预览、slide_plan、evidence、audit 和源文件哈希；`ppt_check.py` 独立复算 quote、关键值、derived、required_roles、模板部件、渲染状态和 visual_review，`finalize.py` 对照动态契约。

`case_status=complete` 仅当主线必需页齐全、页级证据与数字回读一致、图表来源与类型正确、模板核心部件保留且逐页目视验收通过。PDF 加密、缺页、图表无法提取、占位符不足或字体缺失时写明影响，不猜数、不伪造预览。

## 7. Validation

1. 契约字段、页数、文件名与主线角色齐全；
2. 标题串独立呈现问题、方法、发现与结论边界；
3. 每页有证据、证据类型和演讲备注，quote/关键值在原文页；
4. derived 复算一致，篡改输入或结果失败；
5. 图表真实裁剪自论文，坐标/页/哈希可溯源，示意图或前人结果不冒充本文结果；
6. 母版、版式、主题与页脚真实继承；
7. PDF 与逐页 PNG 页数一致，目视检查实际完成；
8. 源文件、导出件、页级金标准与版本可复核。

## 8. 预算与自测

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤14 次：读契约与论文 3 → 提取/裁剪 2 → slide_plan 2 → 生成 pptx 3 → 渲染与逐页修订 2 → 收尾 2。图表用脚本提取，图像通过工具查看。

`python scripts/deck.py --self-test` 用合成论文、真实模板和 matplotlib 生成的 PDF 验证裁剪溯源、证据分型、derived 复算、主线角色、模板部件保留、逐页预览与 visual_review 门控，以及伪造证据、示意图/前人结果、篡改 derived 和图片哈希的拦截。合成测试不冒充平台案例结果。

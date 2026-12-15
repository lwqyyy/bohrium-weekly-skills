---
name: paper-to-academic-slides
description: 论文转学术 PPT：先冻结页级金标准和论文证据，再在目标模板中生成可编辑 pptx，图表真实来自论文，生成后回读关键数字并用真实渲染逐页检查，交付页级证据、演讲备注与导出件。Use when converting a research paper into an editable narrative slide deck with page-level gold standards, source-faithful figures, speaker notes and verified rendered exports.
---

# 论文转学术 PPT（页级金标准 · 图表真实 · 渲染后验收）

**Quick start (EN)**: read `/input/case.json` + `task.md` → extract the storyline and physical-page evidence → freeze `slide_plan.json` → build the deck inside the supplied template → read back slide text and render the actual export → run `ppt_check.py` + `finalize.py`.

## 1. 原则

每页一个能独立读懂的主张，页序围绕研究问题→方法→关键结果→结论展开。数字、单位、方法名称和结论与论文一致；不把示意图当实验数据，不把他人结果当本文结果，不把段落切块贴进页面。

## 2. Workflow

1. **读契约**：确认 `output_contract`、页数/上限、模板、语言、受众和导出要求；文件名与字段以案例为准。
2. **抽主线与证据**：按论文物理页、章节、图表定位问题、方法、结果、限制和结论；核对正文、图注、表注与附录，不只读摘要。
3. **冻结 `slide_plan.json`**：每页记录 `title / claim / role / expected_text / values / evidence / figure_source / notes`。证据精确到物理页、章节、图表与子图；values 保留原文数字串与单位。
4. **模板内生成**：使用真实母版、版式和占位符，保留主题字体、配色和页脚；正文只放最短必要解释与紧邻证据，避免溢出。
5. **图表处理**：从论文对应页真实提取或裁剪，保留轴、图例、单位、标尺和子图字母，注明原图号与裁剪范围。无法提取时使用可核正文和精确引用并说明损失，不生成替代假图。
6. **写演讲备注**：说明读图路径、结论成立条件、易误读点、可能提问与转场，不复述页面文字。
7. **回读与真实渲染**：从 pptx 回读每页文本，对照 expected values；用环境真实可用的转换器导出 PDF，并逐页渲染检查页数、页序、字体替换、溢出、裁切、遮挡和母版继承。无转换器时明确标“渲染未验证”，不使用模拟截图。
8. **交付**：保存可编辑 pptx、真实导出件、slide_plan、源文件与版本记录；`result.json` 按契约填写，`ppt_check.py` 与 `finalize.py` 核验。

## 3. 状态语义与证据

`case_status=complete` 仅当 主线必需页齐全、页级证据与关键数字回读一致、图表来源正确、模板合规且真实渲染检查通过。PDF 加密、缺页、图表无法提取、模板占位符不足或字体缺失时，写明影响与已完成部分，不猜数、不伪造预览。每页证据的 quote 取论文逐字短句或图表题注。

## 4. Validation（至少 8 项）

1. 契约字段、页数与文件名符合要求（finalize.py）；
2. 标题串能独立呈现研究问题、方法、发现与结论边界；
3. 每页有物理页/章节/图表证据和演讲备注；
4. 页面数字、单位、方法名和结论与论文一致，关键值回读通过（ppt_check.py）；
5. 图表真实来自论文，图号与正文引用一致，证据归属正确；
6. 母版、版式、字体、配色与页脚真实继承；
7. 实际导出件存在，逐页渲染无溢出、裁切、遮挡或字体替换；
8. 源文件、导出件、页级金标准与版本记录可复核。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 摘要整段贴入页面 | 回主线提炼，每页只保留一个主张 |
| 页面数字与原文不符 | 回物理页/原表核对并修正，重新回读 |
| 图表无法提取 | 用精确引用与可核正文替代，说明损失 |
| 示意图被当实验结果 | 更正证据类型与表述，必要时移除 |
| 模板被覆盖 | 在真实版式与占位符内重建，不新建主题 |
| 无真实渲染工具 | 标渲染未验证，不伪造预览或声称通过 |
| 预算将尽 | 保存当前 pptx、slide_plan 与已核页记录，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤14 次：读契约与论文 3 → 主线/slide_plan 2 → 生成 pptx 3 → 回读与渲染 3 → 逐页修订 1 → 收尾 2。长文分段读，图表用脚本提取，图像通过工具查看。

## 7. 最小调用示例（示意，非正式案例结果）

`slide_plan.json` 第 4 页规定必须出现“82%”及论文 Fig. 2b 证据。生成后若 pptx 第 4 页没有该数字，`ppt_check.py` 报错；补正并真实导出后，逐页预览确认图号、备注与排版，再标 complete。

---
name: paper-to-academic-slides
description: 论文转学术 PPT：先冻结页级金标准和论文证据，再在目标模板中生成可编辑 pptx，图表真实来自论文，生成后回读关键数字并用真实渲染逐页检查，交付页级证据、演讲备注与导出件。Use when converting a research paper into an editable narrative slide deck with page-level gold standards, source-faithful figures, speaker notes and verified rendered exports.
---

# 论文转学术 PPT（计划驱动构建 · 原页证据回查 · 真实渲染验收）

**Quick start (EN)**: read `/input/case.json` + `task.md` → `deck.py inspect` the template and `extract` paper pages → freeze `slide_plan.json` → `deck.py build` the editable deck → `deck.py render` with real LibreOffice/soffice → inspect every rendered page → run `ppt_check.py` + `finalize.py`.

## 1. 原则

每页一个能独立读懂的主张，页序围绕研究问题→方法→关键结果→结论展开。数字、单位、方法名称和结论与论文一致；不把示意图当实验数据，不把他人结果当本文结果，不把段落切块贴进页面。

## 2. Workflow

1. **读契约与模板**：确认 `output_contract`、页数/上限、语言、受众和导出要求。运行 `python scripts/deck.py inspect /input/template.pptx`，读取真实尺寸、版式、占位符和已有对象；文件名以案例为准。
2. **抽取论文物理页**：`python scripts/deck.py extract paper.pdf /app/work/pages.json`，按章节、图表和附录定位问题、方法、结果、限制和结论，不只读摘要。
3. **冻结 `slide_plan.json`**：声明 `base / sources / count / budget_seconds`；每页记录 `title / claim / role / layout或layout_name / seconds / bullets或fill / values / evidence / notes`。每条 evidence 含 `src / page / loc / quote / values`，quote 为该物理页逐字短句。
4. **实际构建**：`python scripts/deck.py build slide_plan.json /app/output`。`deck.py` 使用真实母版和占位符生成可编辑 pptx，保留主题与页脚；构建前回查 quote 和关键值所在论文页，构建后回读页面文本和备注。缺证据、值未进入页面或备注只复述 claim 时直接失败。
5. **图表处理**：从论文对应页真实提取或裁剪，在 `images` 中声明文件、边界和来源；保留轴、图例、单位、标尺和子图字母，按原比例放入。无法提取时使用可核正文和精确引用并说明损失，不生成替代假图。
6. **演讲备注**：写读图路径、结论成立条件、易误读点、可能提问与转场，不复述页面文字；构建器自动附加证据引用。
7. **真实渲染**：`python scripts/deck.py render /app/output` 调用实际 LibreOffice/soffice 导出 PDF，核对页数和逐页文本。随后渲染逐页图片并实际查看字体替换、溢出、裁切、遮挡和母版继承。无转换器时 audit 标 `render=unverified`，只能交付 partial，不使用模拟截图。
8. **独立复核与交付**：保存可编辑 pptx、真实 PDF、slide_plan、evidence、audit 和源文件哈希；`ppt_check.py` 再查原页证据、关键值、pptx 哈希、导出件和渲染状态，`finalize.py` 对照契约。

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

## 7. 最小调用与自测（合成样例，非正式案例结果）

```bash
python scripts/deck.py inspect /input/template.pptx
python scripts/deck.py extract /input/paper.pdf /app/work/pages.json
python scripts/deck.py build /app/work/slide_plan.json /app/output
python scripts/deck.py render /app/output
python scripts/deck.py --self-test
```

依赖 `python-pptx` 与 `pdftotext`；真实渲染另需 LibreOffice/soffice。自测覆盖可编辑构建、原页证据、独立检查、伪造 quote、页面缺关键值和备注复述拦截；有 LibreOffice 时实际导出 PDF，没有时必须通过 `render_unverified + partial` 如实交付。

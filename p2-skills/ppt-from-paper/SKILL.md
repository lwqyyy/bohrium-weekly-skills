---
name: paper-to-academic-slides
description: 论文转学术 PPT：围绕论文主线组织页序与每页主张，数字、图表编号与引用与原文严格一致，每页给出证据映射与演讲备注，套用目标模板并交付可编辑 pptx 与导出件。用于把论文变成可讲、可复核的学术演示。Use when converting a paper into a narrative slide deck with page-level evidence mapping, speaker notes, template compliance and an editable pptx plus rendered export.
---

# 论文转学术 PPT（主线成立 · 页页有证据 · 导出可复核）

**Quick start (EN)**: read `/input/case.json` + `task.md` → outline the paper's storyline → build slides with one claim per page and source mapping → generate pptx + notes → render export → run `ppt_check.py` + `finalize.py`.

## 1. 用途与边界

把论文转为主线清晰的学术 PPT。不编造数据、不把示意图当实验数据、不把他人结果当本文结果。

## 2. Workflow

依赖：生成/编辑 pptx 使用 python-pptx（若环境未安装，先 `python -m pip install python-pptx`）；`scripts/ppt_check.py` 仅用标准库解析 OOXML，无需该库。


1. **读契约**：确认 `output_contract` 字段、页数/页序要求与模板文件。
2. **抽主线**：从论文提取 研究问题→方法→关键结果→结论 的最小叙事链；每页只承担一个叙事角色（背景/问题/方法/结果/讨论/结论）。
3. **页级设计表** `deck_plan.md`：每页记录 标题、主张、要点（≤5 条短句）、引用图表编号、证据位置（论文章节/页码/图表）、演讲备注要点。数字与单位必须逐字来自原文。
4. **生成 pptx**：用 python-pptx 在指定模板中新建页面，继承母版与版式；插入真实图表文件，禁止占位图或凭空曲线；写演讲备注。
5. **导出与渲染**：导出 PDF/PNG，检查字体替换、文字溢出与图片裁切。
6. **核验**：`ppt_check.py` 检查页数一致、备注齐全、字号 ≥10pt、无过密页面、证据映射完整；`result.json` 列出每页与证据映射。
7. **版本记录**：保存源文件、导出件与修改记录，标明交付版。

## 3. 状态语义与证据

`case_status=complete` 仅当 主线必需页齐全、每页有证据映射与备注、pptx 可打开且导出件一致。论文中找不到对应图表或数字时写 `missing_information`，不得编造。每页 `evidence` 的 quote 取原文相应句子或图表题注的逐字片段。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. 页数与页序符合任务要求；
3. 每页有标题、主张、证据映射与演讲备注；
4. 数字、单位、图表编号与原文一致；
5. 图表为真实文件且与数据对应，无占位图；
6. 模板母版/配色/页脚未被覆盖，字号 ≥10pt 且无溢出；
7. pptx 与导出件均可打开，版本记录完整。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 把摘要整段贴进页面 | 回到第 2 步提炼主线，每页一个主张 |
| 图表编号错位 | 按原文图表清单重新核对引用 |
| 长句溢出 | 拆为要点或分页，不压小字号硬塞 |
| 模板被覆盖 | 在模板版式内编辑，不重建母版 |
| 导出字体被替换 | 嵌入/更换字体后重新导出复查 |
| 预算将尽 | 保存当前 pptx 与计划表，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤14 次：读输入 2 → 主线与页表 2 → 生成 pptx 4 → 导出渲染 2 → 核验与收尾 2。论文长文分段读，图表用脚本处理。

## 7. 最小调用示例（示意，非正式案例结果）

页表第 4 页写"主张：催化剂 B 使产率提升至 82%；证据：原文 Fig. 2b 与第 3 节"。生成 pptx 后该页含 Fig. 2b 真实图片与备注"强调 82% 为三次重复均值"；`ppt_check.py` 显示页数一致、备注齐全、无 <10pt 字号。

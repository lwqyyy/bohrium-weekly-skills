---
name: paper-structured-notes
description: 文献总结与结构化笔记：按论文原有章节提炼目的、方法、结果与结论，用统一字段卡片记录研究问题、数据、方法、发现与局限，每条笔记挂章节/页码/段落锚点并机器核对数值保真。用于把真实论文转成可检索、可比较的结构化笔记。Use when converting a paper into section-aligned structured notes with verifiable anchors.
---

# 文献总结与结构化笔记（章节对齐 · 锚点回链 · 数值保真）

解决四类失败：通用模板摘要、前提条件丢失、无锚点无法回查、数字与原文不符。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/notes_check.py --result /app/output/result.json` (sanity check: `--self-test`) → finally run `python3 scripts/finalize.py` to confirm result.json parses and covers every field in the case output_contract.

## 1. 输入与输出

读 `/input/case.json`、`/input/task.md` 与论文（PDF 用环境 pdf-text-tool 提取）；环境契约优先。输出到 `/app/output/`：`result.json`、`notes.md`（章节对齐笔记）、`cards.md`（字段卡片）。

## 2. 预算与流程

预算 64 请求/900 秒：references 非必读；先写 result.json 骨架增量保存；`notes_check.py` 最后跑一次（须带 source_text）。

流程：**提取全文识别章节** → **按原文章节逐节提炼**（每节四问：解决什么/怎么做/得到什么/意味着什么）→ **字段卡片** → **锚点回链** → **知识点条目**（同义归并去重）→ 机器核验 → 输出。

## 3. 规则

- **章节对齐**：笔记骨架=原文章节顺序与层级，不套通用模板；合并/拆分时注明原文对应关系；
- **五必填字段**：`research_question / data（含版本）/ methods（含条件）/ findings（含数值与前提）/ limitations（具体失效场景）`；推荐 contributions、setup、future_work；**结论必带前提条件**（“在 X 条件下成立”）；
- **锚点必填**：每条关键笔记 `{section, page, para, figure?}`；数值类必须锚到具体段落或图表；
- **保真**：笔记数字/单位/符号与原文一致（机器核验）；无法从原文确认的表述标 `〔原文未见，需复核〕`，不写成事实。

## 4. result.json（最小契约）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "source_text": "原文提取文本（供保真核验）",
  "paper_sections": ["Introduction", "…"],
  "section_notes": [{"section": "Introduction", "summary": "…", "anchors": [{"page": 1, "para": "P2"}]}],
  "cards": [{"field": "research_question|data|methods|findings|limitations", "content": "…", "anchor": {"section": "…", "page": 3, "para": "P7"}}],
  "knowledge_items": [{"term": "…", "definition": "…", "anchor": {"page": 2}}],
  "verification": {"metrics": {"field_coverage_rate": 1.0, "anchor_valid_rate": 1.0, "number_fidelity_rate": 1.0, "section_coverage_rate": 1.0}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/notes_check.py` 真实运行生成；能 success 就写 success。

## 5. 异常速查

扫描件→OCR 并标 `〔识别不确定〕`；双栏错序→先归位再笔记；图片型图表→引用编号并标未解析；超长论文→分章处理、卡片共享字段字典；预算将尽→立即保存。

## 状态语义与证据（由校验决定，不由乐观决定）

**双状态**：解析/抽取是否顺利与本题合同是否答完是两件事，分开记录。`case_status` 取值 `complete / incomplete / blocked / failed`：骨架阶段一律 `incomplete`；只有**全部合同必填字段有值、且每条答案的证据通过机检**，才允许写 `complete`；确实答不出的字段写入 `missing_information`（原因：`对象不存在 / 原文未报告 / 解析失败`），`case_status` 记 `blocked`。**字段为空却标 complete，比承认未完成更失分。**

**证据回查**：`evidence` 数组中每条答案记 `{"field": "<合同字段名>", "page": 页码, "quote": "原文逐字片段"}`，quote 取支撑该条笔记的原文句子；笔记中的数字与结论须能在 quote 中找到。

**合同字段根级镜像**：案例 `output_contract` 要求的字段在 result 根上再写一份，使评委按 `result["<field>"]` 即可取值。

**机检**：`python3 scripts/evidence_check.py --result /app/output/result.json` 输出 `evidence_quote_hit_rate`、`number_trace_rate`、`status_consistent`，违规逐条定位；收尾仍跑 `finalize.py` 核对合同字段覆盖。

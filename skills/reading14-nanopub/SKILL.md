---
name: nanopub-builder
description: Nanopublication 构建：把论文段落拆成可独立判断真假的原子断言，为每条断言绑定最小充分证据片段与原文位置，使用受控谓词词表并记录来源元数据，导出可机读结构。用于从真实论文生成可回溯的科研知识单元。Use when decomposing paper text into atomic, evidence-bound, machine-readable assertions.
---

# Nanopublication 构建（原子断言 · 受控谓词 · 证据绑定）

解决四类失败：整段塞进一条断言、证据只有笼统出处、谓词随意方向错、来源元数据不全。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/nanopub_check.py --result /app/output/result.json` (sanity check: `--self-test`) → finally run `python3 scripts/finalize.py` to confirm result.json parses and covers every field in the case output_contract.

## 1. 输入与输出

读 `/input/case.json`、`/input/task.md` 与论文；环境契约优先。输出到 `/app/output/`：`result.json`（断言集合）、`nanopubs.md`（断言—证据—来源对照）。

## 2. 预算与流程

预算 64 请求/900 秒：references 非必读；先写 result.json 骨架增量保存；`nanopub_check.py` 最后跑一次。

流程：**定位结论性段落**（结果/讨论/结论/摘要）→ **拆原子断言** → **谓词归一** → **证据绑定** → **来源元数据** → 机器核验 → 输出。

## 3. 规则

- **原子化**：一条断言 = 单主语+单谓词+单宾语+限定条件；并列与因果拆成多条；限定（温度/浓度/体系）写入 `qualifiers` 不得删；拆不开的复合句标 `〔复合句，需人工拆解〕`；
- **受控谓词**：`hasProperty/uses/improves/outperforms/supports/contradicts/causes/correlatesWith/measuredIn/reports`；方向必须与原文一致；词表外用 `custom:xxx` 并在 note 说明；
- **证据绑定**：每条断言给**最小充分**原文片段 + 位置（页+段/图）；`evidence_type: direct（原文直接陈述）| indirect（由原文数据推论，须写推论链）`；**找不到证据的断言不输出**，禁止先断言后找补；
- **来源**：`provenance: {paper_id,title,authors,year,version,doi_or_arxiv}`，断言 id 稳定（A1,A2,…）；
- 断言与证据冲突→不输出该断言，冲突写入 uncertainty。

## 4. result.json（最小契约）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "assertions": [{
    "id": "A1", "subject": "…", "predicate": "hasProperty", "object": "…",
    "qualifiers": {"temperature": "25 °C"},
    "evidence": {"text": "原文句段", "location": {"page": 4, "para": "P9"}, "evidence_type": "direct"},
    "provenance": {"paper_id": "p1", "title": "…", "authors": ["…"], "year": 2023, "version": "v1", "doi_or_arxiv": "…"},
    "confidence": "high", "confidence_basis": "原文直接陈述"
  }],
  "verification": {"metrics": {"atomicity_rate": 1.0, "evidence_bound_rate": 1.0, "evidence_support_rate": 1.0, "provenance_complete_rate": 1.0, "vocab_compliance_rate": 1.0}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/nanopub_check.py` 真实运行生成；能 success 就写 success。

## 5. 异常速查

证据跨图表→指向图表编号并标 `〔证据为图表〕`；来源字段缺失→保留可见字段缺项标〔缺〕；扫描件→OCR 后降级置信度并标注；预算将尽→立即保存。

## 状态语义与证据（由校验决定，不由乐观决定）

**双状态**：解析/抽取是否顺利与本题合同是否答完是两件事，分开记录。`case_status` 取值 `complete / incomplete / blocked / failed`：骨架阶段一律 `incomplete`；只有**全部合同必填字段有值、且每条答案的证据通过机检**，才允许写 `complete`；确实答不出的字段写入 `missing_information`（原因：`对象不存在 / 原文未报告 / 解析失败`），`case_status` 记 `blocked`。**字段为空却标 complete，比承认未完成更失分。**

**证据回查**：`evidence` 数组中每条答案记 `{"field": "<合同字段名>", "page": 页码, "quote": "原文逐字片段"}`，quote 取支撑该条断言的原文句子；断言中的数字与实体须能在 quote 中找到。

**合同字段根级镜像**：案例 `output_contract` 要求的字段在 result 根上再写一份，使评委按 `result["<field>"]` 即可取值。

**机检**：`python3 scripts/evidence_check.py --result /app/output/result.json` 输出 `evidence_quote_hit_rate`、`number_trace_rate`、`status_consistent`，违规逐条定位；收尾仍跑 `finalize.py` 核对合同字段覆盖。

---
name: academic-polish
description: 学术语言润色（保守修订型）：在不改变作者科学主张的前提下修正语法、术语、风格与清晰度，逐句保留修改痕迹，机器核验数字/引用/限定强度守恒。用于论文段落与摘要的语言抛光。Use when polishing academic prose with minimal, traceable edits that preserve claims, numbers, and citations.
---

# 学术语言润色（保守修订 · 逐句留痕 · 强度守恒）

解决四类失败：限定强度被改（may→demonstrates）、顺手改数字/引用、整段重写无痕迹、术语漂移。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/polish_guard.py --result /app/output/result.json` (sanity check: `--self-test`) → finally run `python3 scripts/finalize.py` to confirm result.json parses and covers every field in the case output_contract.

## 1. 输入与输出

读 `/input/case.json`、`/input/task.md` 与待润色文本；环境契约优先。输出到 `/app/output/`：`result.json`、`polished.md`（成稿）、`edit_log.md`（逐句修改日志）。

## 2. 预算与流程

预算 64 请求/900 秒：references 非必读；开工先写 result.json 骨架增量保存；`polish_guard.py` 最后跑一次。

流程：**逐句对齐**（原句/改文/类型/理由）→ **分类修订**（grammar/term/style/clarity/concision/keep）→ **红线核对** → **全篇回扫** → **机器核验** → 输出。

## 3. 规则

- **最小编辑**：能改一词不改一句；`keep` 占多数属正常；不改科学内容、结构顺序、作者结论；
- **限定强度守恒（红线）**：`may/might/suggest/indicate/possibly/大约/约/左右/初步` 等情态与程度词不得加强或削弱；`up to/at least/no more than` 的边界含义必须保留；
- **原样保留**：数字、单位、公式、`[n]` 引用、`Fig./Table/Eq.` 编号、缩写定义、专名；
- **术语**：沿用原文与领域惯例；改术语必须全篇一致并在日志说明；
- **留痕**：`edit_log.md` 每句一行 `id | 原文 | 改文 | type | reason`，无改动的句子标 `keep`；
- 拿不准的改动不做，写入 `uncertainty`。

## 4. result.json（最小契约）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "pairs": [{"id": "S1", "original": "…", "polished": "…", "type": ["grammar"], "reason": "…"}],
  "terminology": [{"term": "…", "locked": "…", "note": ""}],
  "verification": {"metrics": {"number_preservation_rate": 1.0, "citation_preservation_rate": 1.0, "qualifier_preservation_rate": 1.0, "term_lock_rate": 1.0}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/polish_guard.py` 真实运行生成；能 success 就写 success。

## 5. 异常速查

非英语原文→按案例要求语言；专有名词无通行译名→保留原文并注；作者风格强烈处→保守处理并说明；预算将尽→立即保存当前结果。

## 状态语义与证据（由校验决定，不由乐观决定）

**双状态**：素材读取是否顺利与本题合同是否答完是两件事，分开记录。`case_status` 取值 `complete / incomplete / blocked / failed`：骨架阶段一律 `incomplete`；只有**全部合同必填字段有值、且每条答案的证据通过机检**，才允许写 `complete`；确实答不出的字段写入 `missing_information`（原因：`对象不存在 / 原文未报告 / 解析失败`），`case_status` 记 `blocked`。**字段为空却标 complete，比承认未完成更失分。**

**证据回查**：`evidence` 数组中每条答案记 `{"field": "<合同字段名>", "page": 页码或 "file": 文件名, "quote": "原文逐字片段"}`，quote 取被润色的原句；润色后句中的每个数字、单位、引用编号都必须能在该 quote 中找到，不得新增或改动。

**合同字段根级镜像**：案例 `output_contract` 要求的字段在 result 根上再写一份，使评委按 `result["<field>"]` 即可取值。

**机检**：`python3 scripts/evidence_check.py --result /app/output/result.json` 输出 `evidence_quote_hit_rate`、`number_trace_rate`、`status_consistent`，违规逐条定位；收尾仍跑 `finalize.py` 核对合同字段覆盖。

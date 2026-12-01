---
name: academic-polish
description: 学术语言润色（保守修订型）：在不改变作者科学主张的前提下修正语法、术语、风格与清晰度，逐句保留修改痕迹，机器核验数字/引用/限定强度守恒。用于论文段落与摘要的语言抛光。Use when polishing academic prose with minimal, traceable edits that preserve claims, numbers, and citations.
---

# 学术语言润色（保守修订 · 逐句留痕 · 强度守恒）

解决四类失败：限定强度被改（may→demonstrates）、顺手改数字/引用、整段重写无痕迹、术语漂移。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/polish_guard.py --result /app/output/result.json` (sanity check: `--self-test`).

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

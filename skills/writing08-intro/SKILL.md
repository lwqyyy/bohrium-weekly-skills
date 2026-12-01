---
name: intro-related-work-writer
description: 引言与相关工作写作：按背景—相关工作—研究空白—贡献四要素成稿，相关工作论断句逐句挂引用，空白由已引文献缺口推出，每条贡献挂证据锚点，机器核验要素完整性与引用绑定率。用于论文引言与相关工作章节写作。Use when writing introductions with claim-level citations and evidence-anchored contributions.
---

# 引言与相关工作写作（四要素 · 论断挂引用 · 空白可推导）

解决四类失败：空转铺垫、相关工作逐篇罗列、空白无据、贡献在正文找不到证据。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/intro_check.py --result /app/output/result.json` (sanity check: `--self-test`) → finally run `python3 scripts/finalize.py` to confirm result.json parses and covers every field in the case output_contract.

## 1. 输入与输出

读 `/input/case.json`、`/input/task.md` 与素材（论文/笔记/文献库）；环境契约优先。输出到 `/app/output/`：`result.json`、`intro.md`（引言）、`related_work.md`（相关工作）。

## 2. 预算与流程

预算 64 请求/900 秒：references 非必读；先写 result.json 骨架增量保存；`intro_check.py` 最后跑一次。

流程：**背景三层**（脉络→问题→约束）→ **分组比较** → **空白推导** → **贡献锚定** → 机器核验 → 输出。

## 3. 规则

- **背景**：禁用空转套话（“近年来受到广泛关注”“随着…的快速发展”“has attracted much attention”）；三句内落到具体问题与技术约束；
- **相关工作分组**：按问题设定/方法路线/评价维度分组，每组内比较各工作的结论+适用条件+局限，禁止逐篇摘要拼接；**每个论断句必须挂 `[n]`**；
- **空白推导**：格式「尽管 [a,b] 在 X 上取得进展，但它们在 Y（场景/条件）下仍…；本文通过 Z 填补这一缺口」——空白必须被所引文献的局限支撑，支撑不足标 `〔空白依据不足，需作者确认〕`；
- **贡献**：每条贡献挂证据锚点（`Sec./Fig./Table`），与正文可互查；禁止无据的“首次/最优/革命性”；
- 保守表述：方法类用“本文提出/设计了…”，效果类按素材证据强度选词（表明/初步表明/有望）。

## 4. result.json（最小契约）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "intro": {
    "background": "…",
    "related_work": [{"group": "…", "text": "…论断[n]…", "works": [1, 2]}],
    "gap": "尽管 [1,2]…但…；本文…",
    "contributions": [{"id": "C1", "text": "…", "evidence_anchor": "Fig. 3"}]
  },
  "verification": {"metrics": {"element_completeness": 1.0, "claim_citation_rate": 1.0, "contribution_evidence_rate": 1.0, "gap_grounded": true, "boilerplate_count": 0}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/intro_check.py` 真实运行生成；能 success 就写 success。

## 5. 异常速查

素材无文献库→相关工作按可得材料写并在 sources 说明；贡献与素材对不上→保守改写并列入 uncertainty；领域惯例不明→采用通用四段式；预算将尽→立即保存。

## 状态语义与证据（由校验决定，不由乐观决定）

**双状态**：素材读取是否顺利与本题合同是否答完是两件事，分开记录。`case_status` 取值 `complete / incomplete / blocked / failed`：骨架阶段一律 `incomplete`；只有**全部合同必填字段有值、且每条答案的证据通过机检**，才允许写 `complete`；确实答不出的字段写入 `missing_information`（原因：`对象不存在 / 原文未报告 / 解析失败`），`case_status` 记 `blocked`。**字段为空却标 complete，比承认未完成更失分。**

**证据回查**：`evidence` 数组中每条答案记 `{"field": "<合同字段名>", "page": 页码或 "file": 文件名, "quote": "原文逐字片段"}`，quote 取支撑该论断的被引文献原文句或本研究素材句；引言中的数据性论断须能在 quote 中找到出处。

**合同字段根级镜像**：案例 `output_contract` 要求的字段在 result 根上再写一份，使评委按 `result["<field>"]` 即可取值。

**机检**：`python3 scripts/evidence_check.py --result /app/output/result.json` 输出 `evidence_quote_hit_rate`、`number_trace_rate`、`status_consistent`，违规逐条定位；收尾仍跑 `finalize.py` 核对合同字段覆盖。

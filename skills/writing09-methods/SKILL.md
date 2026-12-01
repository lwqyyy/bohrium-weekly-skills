---
name: methods-experiments-writer
description: 方法与实验章节写作：把散落的实验记录、配置与日志整理为覆盖步骤、设置、参数、数据集、对照、复现六要素的章节，生成带来源的参数表并对齐正文数值，显式标注材料缺口。用于从实验材料产出可复现的方法与实验章节。Use when writing reproducible methods sections with sourced parameter tables and text-table alignment checks.
---

# 方法与实验章节写作（六要素 · 参数溯源 · 正文表对齐）

解决四类失败：只留主干漏复现要素、数值无源、条件串台、缺口含糊带过。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/methods_check.py --result /app/output/result.json` (sanity check: `--self-test`) → finally run `python3 scripts/finalize.py` to confirm result.json parses and covers every field in the case output_contract.

## 1. 输入与输出

读 `/input/case.json`、`/input/task.md` 与实验材料（配置/日志/记录）；环境契约优先。输出到 `/app/output/`：`result.json`、`methods.md`（章节成稿）、`parameters.md`（参数溯源表）、`questions.md`（缺口追问清单）。

## 2. 预算与流程

预算 64 请求/900 秒：references 非必读；先写 result.json 骨架增量保存；`methods_check.py` 最后跑一次。

流程：**读材料盘点来源** → **六要素抽取**（各标来源文件）→ **参数溯源表** → **按六要素成稿** → **缺口写入 questions.md** → 机器核验 → 输出。

## 3. 规则

- **六要素**：①方法步骤（有序，每步含输入/操作/输出/判断条件）②实验设置（硬件/版本/环境/种子/重复次数，训练/验证/测试分开）③参数 ④数据集（名称/版本/规模/预处理/划分/子集用途）⑤对照（基线及版本/同预算条件/指标与统计方式）⑥复现与限制（代码版本/环境/命令/数据获取；限制落到具体失效场景，禁套话）；
- **参数溯源铁律**：表五列 `name,value,unit,scope,source`；**正文数值必在表中、表值必有来源**；找不到来源标 `〔来源缺失，待确认〕`；为通顺“估一个数”一律禁止；
- **缺口不编造**：材料缺失处留 `〔待补：…〕` 并进 questions.md 与 uncertainty；配置与日志冲突时两处都记录并标注，不任选其一；
- 数据集版本不明写“版本未在材料中给出”，不猜测。

## 4. result.json（最小契约）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "sections": {"steps": "…", "setup": "…", "parameters_text": "…", "dataset": "…", "baselines": "…", "reproducibility": "…"},
  "parameters": [{"name": "lr", "value": "3e-4", "unit": "", "scope": "optimizer", "source": "config.yaml", "location": "Sec.2.1"}],
  "verification": {"metrics": {"element_coverage_rate": 1.0, "parameter_sourced_rate": 1.0, "text_table_alignment_rate": 1.0, "repro_field_coverage": 1.0}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/methods_check.py` 真实运行生成；能 success 就写 success。

## 5. 异常速查

材料权限不足→说明可访问范围；超长记录→先抽参数与设置再写步骤；基线信息不全→写明缺失维度；预算将尽→立即保存。

## 状态语义与证据（由校验决定，不由乐观决定）

**双状态**：素材读取是否顺利与本题合同是否答完是两件事，分开记录。`case_status` 取值 `complete / incomplete / blocked / failed`：骨架阶段一律 `incomplete`；只有**全部合同必填字段有值、且每条答案的证据通过机检**，才允许写 `complete`；确实答不出的字段写入 `missing_information`（原因：`对象不存在 / 原文未报告 / 解析失败`），`case_status` 记 `blocked`。**字段为空却标 complete，比承认未完成更失分。**

**证据回查**：`evidence` 数组中每条答案记 `{"field": "<合同字段名>", "page": 页码或 "file": 文件名, "quote": "原文逐字片段"}`，quote 取报告该参数或步骤的原文句；参数值、设备型号、样本量须能在 quote 中找到，查不到的写入 missing_information。

**合同字段根级镜像**：案例 `output_contract` 要求的字段在 result 根上再写一份，使评委按 `result["<field>"]` 即可取值。

**机检**：`python3 scripts/evidence_check.py --result /app/output/result.json` 输出 `evidence_quote_hit_rate`、`number_trace_rate`、`status_consistent`，违规逐条定位；收尾仍跑 `finalize.py` 核对合同字段覆盖。

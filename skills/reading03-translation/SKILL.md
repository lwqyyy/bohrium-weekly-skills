---
name: sci-lit-translation
description: 术语表驱动的科研文献双语翻译：先从原文抽取领域术语并锁定统一译名，再按段落产出可回溯的双语对照，最后用核验清单检查数字、单位、公式、引用、否定与限定关系。用于把一篇英文科研论文（或指定段落区间）翻译成术语一致、段落完整、关系准确、可逐段复核的中文译文。Use when translating scientific papers into Chinese with terminology consistency, paragraph-level alignment, and a verifiable self-check.
---

# 科研文献双语翻译（术语表驱动 · 段落对齐 · 可核验）

## 1. 用途与适用场景

把英文科研论文翻译成中文。本 Skill 解决基础 Agent 翻译时的四类高频失败：

1. **术语不稳**——同一术语在标题、摘要、正文、图注、结论中译法不同；
2. **段落不全**——跨页、跨栏、跨章节时漏段、重复、错位；
3. **关系不准**——数字、单位、公式、文献编号、否定词、限定词、指代对象翻错；
4. **不可核验**——译文看不出对应原文哪一段、译不准处不标注。

本 Skill 的**唯一核心方法**：术语表驱动 + 段落级双语对齐 + 翻译后自检。适用于科技论文全文、摘要、指定章节或段落区间的英译中；不适用于文学翻译、营销文案或需要“再创作”的文本。

## 2. 输入与输出

**输入**（执行时由平台提供，实际路径以环境为准）：
- `/input/case.json`——案例标识与任务要求；
- `/input/task.md`——题面（含本题固定的输出契约说明）；
- 科研材料（PDF 或文本文件），由 `case.json` / `task.md` 指明位置。

**输出**（写入 `/app/output/`，工作文件写在 `/app/work/`）：
- `result.json`——结构化结果（见 §6）；
- `translation.md`——人类可读的双语对照稿（段落级对齐，见 §6.2）；
- `terminology.csv`——术语表（`term,translation,locations,note`，见 §4.2）。

先阅读 `case.json` 与 `task.md`，确认案例 id、材料路径、要求的翻译范围（全文 / 摘要 / 指定章节）。若环境里有 `execution-contract` 或 `interface-example` 资源，**先读它们**并以其中的输出契约字段为准；本 Skill 的字段与之不冲突时同时保留。

## 3. 工作流总览（严格按序）

1. **读输入** → 2. **解析原文并分段** → 3. **抽取并锁定术语** → 4. **逐段翻译** → 5. **写双语对照** → 6. **自检核验** → 7. **输出 result.json**。

每一步都要保留证据（页码/段落号/句子边界）。任何一步失败，都按 §7 的异常规则降级并如实记录，不得编造材料内容。

第 3 步可先用 `python3 scripts/extract_terms.py <原文.txt>` 生成带频次的术语候选草稿，再按 §4 的规则审定入表——避免凭临场记忆漏术语；候选只是草稿，入表与译名必须人工/Agent 审定。

写完 result.json 后运行 `python3 scripts/finalize.py` 校验 JSON 合法性与 output_contract 字段覆盖，缺失项按提示补齐。

## 4. 术语规则（本 Skill 的核心）

### 4.1 抽取
- 覆盖：标题、摘要、正文、图注/表头、结论、关键词中的**领域术语**（学科概念、方法名、专有名词、缩写、命名实体）。
- 术语判定：在文中反复出现、且译错会造成歧义或前后不一致的词；一般名词、虚词、可直译的动词不入表。
- 缩写：首次出现处记 `全称 (缩写)`，表中同时锁定全称译名与缩写写法；缩写本身（如 NMR、DFT、SEM）**保留不译**。

### 4.2 锁定（术语表格式）
术语表 `terminology.csv` 四列：`term`（原词）、`translation`（锁定译名）、`locations`（出现位置，如 `P1,P4,Fig2`）、`note`（选译理由或易混说明）。

**一条铁律：一个原文术语 = 一个锁定译名。** 标题、摘要、正文、图注、结论必须用同一译名；首次出现后不得再换。若某术语确实存在学科内两种通行译法，在 `note` 说明并**只选其一**，全篇一致。

### 4.3 执行方式
翻译每一段前，先查术语表；未收录的新术语先补入表再使用。**术语表是“执行约束”而不是“参考提示”**：发现译名与表不一致时，以表为准并回改译文，不得在正文里用另一种译法。

## 5. 分段与翻译规则

### 5.1 分段
- 以**段落**为最小对齐单位，每段分配稳定 id：`P1,P2,…`（按原文顺序）；段内句子用 `S{段号}.{句号}`，如 `P3.S2`。
- 跨页/跨栏/跨章节：把同一段落的碎片**拼接回一个完整段落**再翻译；禁止按页硬切导致漏段或错位。页脚、页眉、页码不译，但在 `sources` 里标注被略过的版式元素。
- 输出时必须保证 `id` 与原文段落**一一对应、无遗漏、无重复**。

### 5.2 翻译
- **数字、单位、公式、文献编号、图表编号、专名缩写原样保留**，不得改写或“换算”。例如 `3.5 wt%`、`298 K`、`Eq. (2)`、`[12]`、`Fig. 3` 保持原样。
- **否定与限定**：`not / no / only / except / unless / without / in the absence of / at most / at least / exclusively` 等必须准确落到译文中对应成分，不得因顺句而丢失或错位。
- **指代与关系**：`it / they / this / the former / the latter` 先回指到具体对象，译文里补出明确指代或用中文指代词但保证不产生歧义；因果（because/thus）、让步（although）、对比（whereas）关系词保留。
- **图表题注与表头**：必须翻译，且与正文术语一致；图表内容若为图片（无文字层），在题注下标注 `[图/表为图片，内容未解析]`，不猜测其数据。
- **长句**：可切分中文句，但不得改变逻辑层级；保留原句顺序以利逐句核对。
- **译不准/存疑处**：用 `〔译注：…〕` 在译文中就地标注，并写入该段 `uncertain` 与全局 `uncertainty`，**不得含混带过**。

## 6. 输出格式

### 6.1 result.json（结构化，必写）
`result.json` 至少含以下字段（若环境 `interface-example` 给出了 `output_contract`，以它为准并补齐这些字段）：

```json
{
  "case_id": "由 case.json 取",
  "status": "success | partial | failed",
  "title_translation": "标题译名",
  "terminology": [ {"term": "…", "translation": "…", "locations": ["P1"], "note": ""} ],
  "blocks": [
    {
      "id": "P1",
      "source_location": "page 1, para 1",
      "source": "原文段落",
      "translation": "译文段落",
      "uncertain": ["存疑点…"],
      "note": ""
    }
  ],
  "verification": {
    "terminology_consistency": {"checked": 0, "violations": []},
    "paragraph_completeness": {"source_count": 0, "translated_count": 0, "missing": [], "duplicated": []},
    "number_unit_formula_citation": {"violations": []},
    "negation_quantifier": {"violations": []}
  },
  "uncertainty": ["全局未决事项…"],
  "sources": ["材料路径与页码…"],
  "change_log": ["本轮做了什么…"]
}
```

`status`：全部要素完成且无未决事实问题 → `success`；有缺段/存疑但主体完成 → `partial`；无法完成主体 → `failed`（并写原因）。

### 6.2 translation.md（人类可读双语对照）
对每个 `block` 输出：
```
### P1　〔page 1, para 1〕
**原文**：…
**译文**：…
```
未译/存疑处保留 `〔译注：…〕`。

### 6.3 可核验性要求
每个 `block` 必须能通过 `source_location` + `id` 回指原文具体段落与句子；`verification` 里记录核验结论；无法判断的项写进 `uncertainty`，不得写成事实。

### 6.4 量化指标与公平对照（增益可验证性）
`scripts/verify.py` 输出四项可复算指标，写进 `result.json` 的 `verification.metrics`：

- `term_lock_rate`——术语锁定率：术语出现的段落中、译文使用锁定译名的比例；
- `number_preservation_rate`——数字保留率（多重集口径）；
- `citation_preservation_rate`——引用标记 `[n]` 保留率；
- `ref_preservation_rate`——图表/公式编号保留率。

**公平对照协议**：若要证明“加载 Skill 后的增益”，用**同一份案例输入**分别产出基础 Agent 结果与 Skill Agent 结果，对两份 `result.json` 跑同一条 `verify.py` 命令，比较指标差值并连同两份报告一起给出。**只报告实际跑过的对照**：没有真实运行基础 Agent 时，不得虚构其指标；示意数据必须标注为示例。完整演示见 `examples/worked-example.md`。

## 7. 自检清单（翻译完成后逐项执行）

1. **术语一致性**：标题/摘要/正文/图注/结论中同一术语是否全部同一译名（对照 `terminology.csv` 逐处核对）；缩写是否保留。
2. **段落完整性**：`blocks` 的 id 是否与原文段落一一对应，无漏、无重、无错位（跨页段落是否已拼接）。
3. **数字/单位/公式/编号**：逐一比对原文与译文中的数字、单位、公式、`[n]`、`Fig./Table/Eq.` 编号是否一致。
4. **否定/限定/指代**：每个否定词、限定词是否落到正确成分；每个代词回指是否明确。
5. **图注/表头**：是否已译且术语一致；图片内容是否如实标注未解析。
6. **存疑标注**：所有译不准处是否已用 `〔译注：…〕` 标注并进 `uncertainty`。

若环境提供 `scripts/verify.py`（见 §8），先跑脚本生成机器核验报告，再人工核对脚本无法覆盖的语义项。脚本结论只是辅助，不得用它掩盖语义错误。

## 8. 异常处理（遇到就降级，不编造）

- **无文字层 / 扫描件**：用 OCR 工具（环境提供 `ocr-tool`）识别；仍不清晰处按 §5.2 标注，不猜。
- **公式、表格为图片**：原样引用编号并标注 `[公式/表格为图片，未解析]`。
- **参考文献无法解析**：只保留可见的引用标记 `[n]`，不虚构文献条目。
- **原文残缺 / 语言混杂**：译可译部分，缺处在 `uncertainty` 说明。
- **术语表未覆盖的新术语**：按 §4.2 补录后再译。
- **预算受限**：先保存已完成的 `partial` 结果再逐步补齐；诚实标注完成度。
- **超长文档（上下文装不下）**：按章节分块处理，但**全篇共用同一份 `terminology.csv`**——每处理下一块前重读术语表，新术语即时补录；段落 id 全篇连续编号，不得每块从 `P1` 重起。

## 9. 执行要点（预算 · 自检 · 失败对策）

**预算纪律**：执行预算 64 次模型请求 / 900 秒 / 单次 16384 tokens。按 §3 工作流执行；references/ 按需读取，不必全读。开工后先在 `/app/output/result.json` 写骨架（`case_id`、`status:"partial"`、必需字段置空值）并逐步填充保存，核心产物（术语表、blocks、metrics）优先于措辞润色。

**开工自检**：先用 §10 的最小示例走一遍“输入→翻译→`verify.py`”流程，确认输出契约与脚本可用，再处理正式案例。

**常见失败与对策**：

| 失败 | 对策 |
|-|-|
| 术语前后不一 | §4 锁定后全篇回扫；`verify.py` 漂移译名检测 |
| 跨页/跨栏漏段错位 | §5.1 先拼接再译，id 连续，自检 B 项强制过 |
| 数字/单位/编号漂移 | `verify.py` 多重集比对，逐条定位回改 |
| 存疑处含混带过 | `〔译注：…〕` 就地标注并进 `uncertainty` |

## 10. 最小调用示例（示意，非正式案例结果）

输入：一段英文摘要（示例）。
```text
Polymer electrolytes with high ionic conductivity are desirable for solid-state batteries.
```
步骤：抽取术语 `polymer electrolyte→聚合物电解质`、`ionic conductivity→离子电导率`、`solid-state battery→固态电池` → 翻译：
```text
**译文**：具有高离子电导率的聚合物电解质是固态电池所期望的材料。
```
术语表中锁定后，全文其他位置出现 `ionic conductivity` 一律译“离子电导率”。

**完整实操演示**（候选抽取→锁定→翻译→机器核验的真实运行输出，含与“基础 Agent 典型失败”的指标对照）见 `examples/worked-example.md`；示例数据为人工构造，非正式案例结果。

---

本 Skill 的落地步骤、脚本用法与复用说明见同目录 `README.md`；术语表模板见 `templates/terminology-table.md`；自检清单展开版见 `references/verification-checklist.md`。

## 状态语义与证据（由校验决定，不由乐观决定）

**双状态**：解析/抽取是否顺利与本题合同是否答完是两件事，分开记录。`case_status` 取值 `complete / incomplete / blocked / failed`：骨架阶段一律 `incomplete`；只有**全部合同必填字段有值、且每条答案的证据通过机检**，才允许写 `complete`；确实答不出的字段写入 `missing_information`（原因：`对象不存在 / 原文未报告 / 解析失败`），`case_status` 记 `blocked`。**字段为空却标 complete，比承认未完成更失分。**

**证据回查**：`evidence` 数组中每条答案记 `{"field": "<合同字段名>", "page": 页码, "quote": "原文逐字片段"}`，quote 取译文对应的英文原文段落；译文中的每个数字、单位、编号都必须能在该 quote 中找到。

**合同字段根级镜像**：案例 `output_contract` 要求的字段在 result 根上再写一份，使评委按 `result["<field>"]` 即可取值。

**机检**：`python3 scripts/evidence_check.py --result /app/output/result.json` 输出 `evidence_quote_hit_rate`、`number_trace_rate`、`status_consistent`，违规逐条定位；收尾仍跑 `finalize.py` 核对合同字段覆盖。

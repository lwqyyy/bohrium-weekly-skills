---
name: sci-lit-translation
description: 术语表驱动的科研文献双语翻译：先锁定术语统一译名，再按段落产出可回溯的双语对照，最后机器核验数字、引用与术语一致性。用于把英文科研论文（或指定段落）翻译成术语一致、段落完整、可逐段复核的中文译文。Use when translating scientific papers into Chinese with terminology consistency, paragraph alignment, and verifiable self-check.
---

# 科研文献双语翻译（精简执行版）

把英文科研论文译成中文，解决四类高频失败：术语前后不一、跨页漏段错位、数字/编号翻错、存疑含混带过。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/verify.py --result /app/output/result.json` (sanity check: `--self-test`).

## 1. 输入与输出

读 `/input/case.json`、`/input/task.md` 确认案例与翻译范围；若环境有 execution-contract / interface-example，以其输出契约为准。

输出到 `/app/output/`：`result.json`（结构化结果）、`translation.md`（双语对照）、`terminology.csv`（术语表）。

## 2. 预算分配（最重要，先读）

预算 64 次请求 / 900 秒 / 单次 16384 tokens，通常 3 个案例：

- **每案例 ≤20 次请求**；先让全部案例都有完整 `result.json`，再回头提升质量；
- **增量落盘**：开工先写 result.json 骨架（case_id、status、空 blocks），每译 1–2 段就追加保存，绝不留到最后一次性输出；
- references/、examples/ **非必读**，只有遇到对应异常情况才查；本文件之外不需要读任何文件即可完成全流程；
- `verify.py` 每个案例只在最后跑一次，不逐段跑。

## 3. 核心流程（每案例 6 步）

1. **解析分段**：以段落为最小单位，稳定编号 `P1,P2,…`；跨页/跨栏碎片先拼回完整段落再译；页眉页脚页码不译；
2. **术语锁定**：抽出领域术语（反复出现、译错会歧义的词；缩写保留不译），写入 `terminology.csv`（term,translation,locations,note）。**铁律：一个原文术语 = 一个锁定译名**，标题/摘要/正文/图注全篇一致；可选 `python3 scripts/extract_terms.py <原文.txt>` 生成候选草稿再审定；
3. **逐段翻译**：译每段前先查术语表；新术语先补表再用；
4. **写双语对照**：`translation.md` 每段 `### Pn〔page, para〕` + 原文 + 译文；
5. **机器核验**：`python3 scripts/verify.py --result /app/output/result.json`，按报告回改违规；
6. **写 result.json**：status 判定见 §5。

## 4. 翻译规则

**保真（机器核验项）**：
- 数字、单位、公式、`[n]` 引用、`Fig./Table/Eq.` 编号**原样保留**，不改写不换算；
- 否定与限定词（not/only/except/unless/at most/…）必须落到译文对应成分；
- 代词（it/this/the former/…）先回指具体对象，译文不得产生歧义。

**译文质量（人工评分项）**：
- 长句切分为中文短句，但保留原句顺序与逻辑层级；
- 英文被动尽量转中文主动（"被测得"→"测得"），主语缺失时补出；
- 因果/让步/对比连接词显化译出（because→由于/although→尽管/whereas→而）；
- 术语首次出现括注英文：固态电解质（solid-state electrolyte）；
- 图注表头必译且术语一致；图片型图表标 `[图/表为图片，内容未解析]`，不猜数据；
- 存疑处用 `〔译注：…〕` 就地标注并进 uncertainty，不含混带过。

## 5. result.json（最小契约）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "title_translation": "…",
  "terminology": [{"term": "…", "translation": "…", "locations": ["P1"], "note": ""}],
  "blocks": [{"id": "P1", "source_location": "page 1, para 1", "source": "…", "translation": "…", "uncertain": [], "note": ""}],
  "verification": {"metrics": {"term_lock_rate": 1.0, "number_preservation_rate": 1.0, "citation_preservation_rate": 1.0, "ref_preservation_rate": 1.0}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

- `verification.metrics` 由 `scripts/verify.py` 真实运行生成，不手填；
- `status`：3 个要素（术语表、blocks、metrics）齐全且无未决事实问题 → **success**；有缺段/存疑但主体完成 → partial；无法完成主体 → failed 并写原因。**能 success 就写 success**。

## 6. 异常速查（遇到才处理，不编造）

- 扫描件/无文字层 → OCR，不识处标 `〔识别不确定〕`；
- 图片型公式/表格 → 引用编号并标注未解析；
- 参考文献无法解析 → 只保留 `[n]`；
- 超长文档 → 按章分块，全篇共用一份术语表，段落 id 连续不重起；
- 预算将尽 → 立即保存当前 result.json（status 如实标注）。

---
name: citation-manager
description: 参考文献与引用管理：把引用精确定位到论断句，按首次出现顺序重排编号并连锁更新全文，用可解释判据合并重复条目，机器核验引用覆盖、文献利用与编号连续性。用于整理论文手稿的引用与文献列表。Use when fixing citation placement, renumbering references, and deduplicating bibliographies with verifiable checks.
---

# 参考文献与引用管理（论断级定位 · 编号连锁 · 可解释去重）

解决四类失败：引用挂在段尾而非论断句、增删后编号不重排、同文献多条重复、编造或错配条目。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/cite_check.py --result /app/output/result.json` (sanity check: `--self-test`).

## 1. 输入与输出

读 `/input/case.json`、`/input/task.md`、手稿与文献库；环境契约优先。输出到 `/app/output/`：`result.json`、`manuscript_fixed.md`（修订稿）、`references.md`（整理后文献表）、`citation_report.md`（修改清单）。

## 2. 预算与流程

预算 64 请求/900 秒：references 非必读；先写 result.json 骨架增量保存；`cite_check.py` 最后跑一次。

流程：**定位论断句** → **建立引用映射** → **去重合并** → **重排编号** → **连锁更新全文** → **元数据核验** → 机器核验 → 输出。

## 3. 规则

- **论断级定位**：引用挂在含论断的句末（“X 达到 3.5 mS/cm[3]”），禁止“段末打包”与装饰性引用；
- **编号连锁**：按正文首次出现顺序重排 `[1..N]`；正文、图表题注、文献列表三处同步更新，旧编号不得残留；
- **可解释去重**：满足任一即合并并写明依据——规范化题名相同 / DOI 相同 / 作者姓+年份+题名词元重叠 ≥0.8；不确定不合并，列入 uncertainty；
- **不编造**：文献元数据只取材料中可见字段；未核验的 DOI/卷期页标 `〔未核验〕`；手稿引用了库里没有的文献，标 `〔文献缺失，待作者补充〕`；
- 引用与文献必须双射：每个 `[n]` 有条目，每条目至少被引一次（未引用条目列入 suspects 报告作者决定）。

## 4. result.json（最小契约）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "manuscript_text": "修订后全文（含新编号）",
  "references": [{"id": 1, "title": "…", "authors": ["…"], "year": 2021, "doi": "…", "note": ""}],
  "citation_actions": [{"type": "move|renumber|merge|flag", "detail": "…"}],
  "verification": {"metrics": {"citation_coverage_rate": 1.0, "reference_utilization_rate": 1.0, "numbering_continuous": true, "duplicate_suspects": 0, "doi_valid_rate": 1.0}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/cite_check.py` 真实运行生成；能 success 就写 success。

## 5. 异常速查

引用格式混杂→统一为顺序编码制并说明；条目字段不全→保留可见字段缺项标〔缺〕；编号样式非数字（作者-年）→按案例要求转换或保留并说明；预算将尽→立即保存。

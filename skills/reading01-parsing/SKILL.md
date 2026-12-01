---
name: pdf-structure-parser
description: 科研 PDF 文档解析：按版面结构提取标题、作者、摘要、章节、段落、图表题注、公式与参考文献，修正多栏阅读顺序，逐块绑定页码并机器核对逐字保真。用于把真实论文 PDF 解析为可继续处理的结构化结果。Use when parsing scientific PDFs into ordered, page-anchored, verbatim-fidelity structured blocks.
---

# 文献文档解析（结构分块 · 顺序还原 · 逐字保真）

解决四类失败：漏段混页眉、双栏串序、结构压平、读不出就猜字。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/parse_check.py --result /app/output/result.json` (sanity check: `--self-test`).

## 1. 输入与输出

读 `/input/case.json`、`/input/task.md` 与 PDF（用环境 pdf-text-tool 提取文字层，无文字层用 ocr-tool）；环境契约优先。输出到 `/app/output/`：`result.json`、`document.md`（按阅读顺序的全文）。

## 2. 预算与流程（本题关键：先保完成）

预算 64 请求/900 秒：**分块机械工作交给脚本，Agent 只做语义审核**。references 非必读；**开工先跑 `python3 scripts/chunk_pdf.py <论文.pdf> --out /app/work/blocks_draft.json`**（无 pdftotext 时用 pdf-text-tool 出文字层再 `--text` 喂入；脚本已按同口径生成 source_text，块带页码/order/类型，含 agent_todo 清单）→ **只审核不改写**：填 document 五要素、修正 heading/caption 误判、双栏页核对块顺序、合并被拆散的表格 → 逐页增量写 result.json 骨架并保存 → 最后跑 `parse_check.py` 一次。

## 3. 规则

- **块类型**：`heading（保留层级编号）/ paragraph / figure_caption / table_caption / table / formula（保留编号，上下标用 LaTeX）/ footnote / reference_entry / other`；
- **阅读顺序**：双栏按"左栏到底→右栏"归位；跨页段落拼接；跨栏元素按版面位置插入；块按 `order` 连续编号、页码非降序；
- **逐字保真**：每块文本必须与原文逐字一致（空白归一化比对，机器核验）；改字/补字/猜字一律禁止；不可读处标 `〔不可读〕` 并给页码；
- **锚定**：每块记录 `page` + `order`；
- 必备结构：title、authors、abstract、章节（heading 块）、参考文献（reference_entry 块）。

## 4. result.json（最小契约）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "source_text": "提取的原始文字层（供保真核验）",
  "document": {"title": "…", "authors": ["…"], "affiliations": ["…"], "abstract": "…"},
  "blocks": [{"id": "B1", "type": "paragraph", "page": 1, "order": 1, "section": "1 Introduction", "text": "…"}],
  "verification": {"metrics": {"structure_coverage": 1.0, "verbatim_fidelity_rate": 1.0, "anchor_rate": 1.0, "order_inversions": 0}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/parse_check.py` 真实运行生成；能 success 就写 success。

## 5. 异常速查

无文字层/扫描件→OCR，低置信处标 `〔识别不确定〕`；图片型表格/公式→保留编号标 `〔图片型内容，未解析〕`；乱码块（CID 缺失）→标 `〔乱码块〕` 并试渲染后 OCR；超长文档→分章处理、块 id 全篇连续；预算将尽→立即保存。

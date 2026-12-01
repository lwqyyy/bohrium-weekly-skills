---
name: pdf-structure-parser
description: 科研 PDF 文档解析与证据绑定：按版面结构提取标题、作者、摘要、章节、图表题注、公式与参考文献并逐块绑定页码；每条答案附逐字引用与页码，由脚本回原文校验；解析状态与合同完成状态分离。用于把真实论文 PDF 解析为完整、可回溯、可机检的结构化结果。Use when parsing scientific PDFs into page-anchored structured blocks with verbatim evidence and validation-driven completion status.
---

# 文献文档解析（结构完整 · 证据可回查 · 状态由校验决定）

## Workflow

1. **逐条读 output contract**：从 `/input/task.md` 与 `/input/case.json` 抠出确切的文件名、JSON key、必填字段，列成清单；后续每一步都对着这张清单做，不凭字段名猜语义。
2. **解析原文**：提取文字层（无文字层用 OCR）→ 剔除页眉/页脚/页码/水印 → 分块 → 双栏按"左栏到底再右栏"还原阅读顺序，跨页段落拼接。
3. **产出结构化结果**：写 `blocks`（含页码、order、类型）与 `document_structure`（见下），逐块绑定页码。
4. **逐条回答合同字段**：每个答案字段都附 `evidence: {page, quote}`，`quote` 必须是原文中逐字存在的一段；答案中出现的每个数字都要能在该 quote 里找到。表格类答案须同时给出 `table / row / column / value` 且四者一致。
5. **写盘**：`/app/output/result.json` 增量写入；**合同要求的字段在 result 根上再镜像一份**，使评委按 `result["<field>"]` 即可取值，不必猜嵌套。
6. **机器校验**：`python3 scripts/parse_check.py --result /app/output/result.json`，再 `python3 scripts/finalize.py`（核验合同字段覆盖与 JSON 合法性）。按报告逐条回改，直到通过或如实标注未完成。
7. **生成阅读稿**：`python3 scripts/render_document.py` 从 blocks 自动生成 `document.md`，不要手工重写全文。

## 状态语义（本题最容易丢分的地方）

两个状态**互相独立**，都由校验结果决定，不由乐观程度决定：

- `parse.status`：`ok / partial / failed`——文档本身能不能读出来；
- `case_status`：`complete / incomplete / blocked / failed`——合同答没答完。

规则：

- 生成骨架时一律 `incomplete`，哪怕解析完美；
- 每个必填字段必须有值；确实答不出来时，写入 `missing_information`（`对象不存在 / 原文未报告 / 解析失败`），`case_status` 记 `blocked`；
- **只有全部必填字段通过证据校验，才允许写 `complete`**；出现 `status=ok` 而答案为 null 的自相矛盾产物，比承认未完成更失分。

## document_structure（完整性的可见形态）

显式列出并全部带页码：标题、作者、单位、摘要、**章节树**（含层级）、图题注、表格（**表头、行数、是否跨页**）、公式编号、参考文献条目、页眉页脚。缺哪一类就写明原因，不要静默省略。

## Validation（7 项，逐条记 pass/fail）

1. 合同必填字段全部有值（finalize.py 核验）；
2. 合同字段在 result 根上可直取；
3. 页码均在文档页数范围内，order 单调；
4. 每条答案的 quote 在原文中逐字命中；
5. 答案中的数字都能在对应 quote 中找到；
6. 表格答案的 table/row/column/value 四者一致；
7. 缺失项已写入 `missing_information`，且 `case_status` 与之自洽。

`verification.checks` 逐项记录这 7 条的真实结果，`verification.metrics` 由脚本生成。

## Failure modes

| 症状 | 动作 |
|-|-|
| 扫描件/无文字层 | OCR；低置信处标 `〔识别不确定〕` 并给页码 |
| 图片型表格、公式 | 保留编号，标 `〔图片型内容，未解析〕`，不猜数据 |
| 乱码块（CID 缺失） | 标 `〔乱码块〕`，渲染后 OCR 重试 |
| 某字段原文确实没有 | 写 `missing_information`，`case_status=blocked`，不编造 |
| 双栏串序、跨页断段 | 重排 order 并拼接，复检页码与顺序 |
| 预算将尽 | 立即保存合法 JSON 与已完成证据，状态如实标注 |

## 预算与输出经济学

64 次模型请求 / 900 秒 / 单次 16384 tokens（含推理），三案例分摊后每案约 20 次请求，长生成一次约 30–60 秒——**调用次数与墙钟比 token 更早耗尽**。

每案例 ≤12 次：读合同与素材 2 → 提取文字层 1 → 分块写盘 4–6 → 校验 1 → 回改 1 → render + finalize 1。全文只写进 result.json 一次；不重读自己刚写的文件，局部修改不整文件重写。

（可选辅助：`scripts/chunk_pdf.py <pdf> --out /app/work/blocks_draft.json` 生成带页码的分块草稿与同口径 source_text，非强制。）

## result.json 最小骨架

```json
{
  "case_id": "…",
  "parse": {"status": "ok", "pages": 12},
  "case_status": "incomplete",
  "document_structure": {"title": {"text": "…", "page": 1}, "authors": [], "abstract": {}, "sections": [{"title": "1 Introduction", "level": 1, "page": 1}], "figures": [], "tables": [{"caption": "…", "page": 4, "headers": [], "row_count": 0, "spans_pages": [4]}], "equations": [], "references": [], "headers_footers": []},
  "blocks": [{"id": "B1", "type": "paragraph", "page": 1, "order": 1, "section": "1 Introduction", "text": "…"}],
  "evidence": [{"field": "<合同字段名>", "page": 3, "quote": "原文逐字片段"}],
  "missing_information": [],
  "verification": {"checks": [{"name": "quote_verbatim", "pass": true}], "metrics": {}},
  "uncertainty": [], "sources": [], "change_log": []
}
```

块类型：`heading / paragraph / figure_caption / table_caption / table / formula / footnote / reference_entry / other`；块文本与原文逐字一致，不可读处标 `〔不可读〕`。

## 最小调用示例（示意，非正式案例结果）

某字段答案为 `0.5 C 下容量保持率 92%`，其 `evidence.quote` 取原文 `Fig. 3 Capacity retention of 92% at 0.5 C.`（page 5）。脚本校验：quote 在原文逐字命中 → pass；答案数字 `92`、`0.5` 均出现在 quote 中 → pass。若把 quote 改写成 `0.5C`（丢空格），第 4 项立即报 fail 并定位该字段。

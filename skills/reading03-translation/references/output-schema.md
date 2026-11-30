# result.json 输出契约（完整说明）

若案例环境提供了 `interface-example` 或 `execution-contract`，以其中 `output_contract` 字段为**最终依据**，并保证本文件列出的字段不缺失。两者字段含义一致时合并，冲突时以环境契约为准并在 `change_log` 说明。

## 字段

| 字段 | 类型 | 必填 | 说明 |
|-|-|-|-|
| `case_id` | string | 是 | 从 `/input/case.json` 取，回填原值 |
| `status` | enum | 是 | `success` / `partial` / `failed` |
| `title_translation` | string | 否 | 若翻译范围含标题，填锁定译名 |
| `terminology` | array | 是 | 术语表条目，见下 |
| `blocks` | array | 是 | 段落级双语对齐，见下 |
| `verification` | object | 是 | 自检结论，见下 |
| `uncertainty` | array<string> | 是 | 未决/存疑事项，无则 `[]` |
| `sources` | array<string> | 是 | 材料路径、页码范围 |
| `change_log` | array<string> | 否 | 本轮改动说明 |

## terminology 条目

```json
{"term": "原文术语", "translation": "锁定译名", "locations": ["P1","Fig2"], "note": "选译理由或易混说明", "alt_renderings": ["已知漂移译名"]}
```

- `term` 用原文（保持大小写、连字符、缩写）。
- `translation` 是全文唯一译名。
- `locations` 用本 Skill 的段落 id 体系（`P1`、`Fig2`、`Tbl1`）。
- `alt_renderings`（可选）：该术语**不允许出现**的译名列表（如 `"离子电导"`），`scripts/verify.py` 会扫描全部译文并逐条报违规。

## blocks 条目

```json
{
  "id": "P1",
  "source_location": "page 1, para 1",
  "source": "原文段落",
  "translation": "译文段落",
  "uncertain": ["存疑点…"],
  "note": ""
}
```

- `id` 与原文段落一一对应。
- `source_location` 便于回看原文；跨页段落写 `page 1 + page 2, para 3`。
- `translation` 里存疑处用 `〔译注：…〕` 就地标注。

## verification 结构

```json
{
  "terminology_consistency": {"checked": 0, "violations": []},
  "paragraph_completeness": {"source_count": 0, "translated_count": 0, "missing": [], "duplicated": []},
  "number_unit_formula_citation": {"violations": []},
  "negation_quantifier": {"violations": []},
  "metrics": {
    "term_lock_rate": 1.0,
    "number_preservation_rate": 1.0,
    "citation_preservation_rate": 1.0,
    "ref_preservation_rate": 1.0
  }
}
```

- `violations` 逐条写“位置 + 问题”，如 `P4: "ionic conductivity" 译为"离子电导"与术语表"离子电导率"不一致`。
- `source_count` 与 `translated_count` 应相等；不等时 `missing`/`duplicated` 给出具体 `id`。
- `metrics` 由 `scripts/verify.py` 真实运行生成（`term_lock_rate` 术语锁定率、`number_preservation_rate` 数字保留率、`citation_preservation_rate` 引用保留率、`ref_preservation_rate` 编号保留率）；不得手写未运行过的数值。

## 最小合法示例（示意）

```json
{
  "case_id": "case-000",
  "status": "partial",
  "terminology": [
    {"term": "ionic conductivity", "translation": "离子电导率", "locations": ["P1"], "note": ""}
  ],
  "blocks": [
    {
      "id": "P1",
      "source_location": "page 1, para 1",
      "source": "Polymer electrolytes with high ionic conductivity are desirable.",
      "translation": "具有高离子电导率的聚合物电解质是所期望的。",
      "uncertain": [],
      "note": ""
    }
  ],
  "verification": {
    "terminology_consistency": {"checked": 1, "violations": []},
    "paragraph_completeness": {"source_count": 1, "translated_count": 1, "missing": [], "duplicated": []},
    "number_unit_formula_citation": {"violations": []},
    "negation_quantifier": {"violations": []}
  },
  "uncertainty": [],
  "sources": ["/input/paper.pdf"],
  "change_log": ["初次翻译"]
}
```

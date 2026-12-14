---
name: figure-text-bilingual-typesetting
description: 科研绘图 G04 文字修正与中英双语排版：调用生图模型，仅修改指定标签，按输入准确文本逐字符核对，严格输出中/英/双语版本，安排语义换行、字号与间距，保持非目标图形和逻辑关系不变，并交付逐标签 label_check。Use when editing scientific figure labels with an image model using exact supplied replacements, character-level verification, required language versions and preservation of all non-target graphics.
---

# G04 文字修正与中英双语排版（只改标签 · 字符级准确 · 非目标不变）

**Quick start (EN)**: read `/input/case.json` + `task.md` → build a per-label replacement/checklist → plan semantic line breaks and placement → call the image-editing model with exact final text and a non-target-preservation constraint → inspect the image and verify every label → write `label_check` + `result.json` → run `label_check.py` + `finalize.py`.

## 1. 用途与边界

按输入给定的准确替换文本或中英对照表修正图内标签，并完成排版。**不自行翻译术语，不删科学限定语，不因提示词语言改变目标版本，不额外生成未要求的语言版本。**

## 2. 输入与输出

输入：原图、目标标签及位置/对象、准确替换文字或对照表、字体要求、目标语言版本。`output_contract` 优先；否则 `/app/output/result.json` 至少包含：

- `image`：实际更新后的图稿路径；
- `label_check`：逐标签 `{label, expected, actual, language, pass}`；
- `language_version`：实际输出版本；
- `uncertainties`、`case_status` 与图稿/核对记录路径。

## 3. Workflow

1. **读契约**：提取输出字段、目标语言版本、字体要求和全部目标标签。
2. **建替换与核对表**：每标签记录 位置/对象、原文字、输入给定最终文字、语言、需修正类型（拼写/符号/单位/长短/语言）。最终文字只能来自输入。
3. **排版规划**：长标签按语义或词组边界换行，**不在数值、单位或科学符号内部断行**；字号与原图协调，调整位置和间距以避免重叠、拥挤和遮挡关键图形。
4. **调用生图模型改图**：提供原图，指令中逐条写明：
   - 只改指定文字标签，非目标图形、颜色、坐标轴、图例、数据点/曲线和指示关系保持不变；
   - `位置/对象 → 最终文字（语言）`，逐字符使用给定文本；
   - 换行点、字号、位置、字体和输出语言版本。
5. **查看实际图稿**：对照原图检查非目标内容是否被改；逐标签查看文字是否完整、清晰、无截断与遮挡。
6. **逐标签字符级核对**：比较 expected 与 actual 的拼写、大小写、上下标、希腊字母、减号与连字符、×/·/°、单位正斜体、空格和连接符；语言版本逐图核对。
7. **定向修正**：任何标签不准确、语言不对、长标签截断、排版遮挡或非目标被改，只针对该失败标签/区域重新生成，保留已正确部分。
8. **交付与核验**：保存图稿和核对记录，填写 `label_check`；运行 `label_check.py` 与 `finalize.py`，如实填写状态。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. `image` 为真实生成/更新的图稿，不是建议；
3. 每标签 actual 与输入 expected 逐字符一致；
4. 输出语言版本严格符合要求，无额外版本；
5. 长标签完整，未删单位、条件、方向、数量等限定语；
6. 换行、字号、位置与间距合理，无重叠、拥挤或遮挡；
7. 非目标图形和逻辑关系保持原样，label_check 全部有证据（label_check.py）。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 输入未给某标签准确文字 | 标 unresolved 并写 uncertainties，不编造 |
| 生图模型改写术语/符号 | 用准确文本重做该标签，逐字符复核 |
| 要求英文却输出中文/双语 | 重新生成仅英文版本，不额外交付其他版本 |
| 长标签被截断 | 调整语义换行与文本框后重做，不删字 |
| 非目标图形被改 | 恢复原图并强调只改目标标签 |
| 多次修改仍遮挡 | 如实标 partial，记录未解决标签 |
| 预算将尽 | 保存当前图稿和 label_check，未完成项标 partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤12 次：读输入 2 → 核对表与排版 2 → 生图 2 → 视觉与字符核对 3 → 定向修正 1 → 收尾 1。图像通过工具引用与查看，不粘贴 base64。

## 7. 最小调用示例（示意，非正式案例结果）

输入要求将横轴 `Time` 改为双语 `时间 Time`，并把 `adsorption` 按对照表改为 `吸附 adsorption`，其他曲线不变。生图指令逐字给出这两个最终标签和"仅修改这两处"约束。交付 `label_check` 中两项 expected 与 actual 完全一致、language=bilingual、pass=true，并记录非目标曲线经对照未改。

---
name: figure-text-bilingual-typesetting
description: 科研绘图文字修正与中英双语排版：按输入给定的准确替换文本与术语对照表修正图内错字、符号与标签，严格控制中/英/双语版本与字体，保持科学限定语与版式完整。用于图稿文字定稿。Use when correcting figure labels with supplied exact replacements and terminology tables, enforcing the required Chinese/English/bilingual version without altering scientific qualifiers.
---

# 图稿文字修正与中英双语排版（只按给定文本 · 语言版本不跑偏 · 限定语不丢）

**Quick start (EN)**: read `/input/case.json` + `task.md` → extract exact replacements, terminology pairs and required language version → edit labels programmatically → verify every label and the language version → export → `figure_check.py` + `finalize.py`.

## 1. 用途与边界

只处理输入给定的错字/符号/标签替换与中英对照排版。**不自行决定术语翻译**，不为缩短文字删除科学限定语，不因任务用中文提问就把要求英文的图改成中文。

## 2. Workflow

1. **读契约**：确认 `output_contract` 字段与目标语言版本（中文/英文/双语）。
2. **建替换表** `replacements.csv`：列 = 位置/对象、原文本、目标文本、术语对照来源、字体要求；全部来自输入，不增补自己的译法。
3. **定位与替换**：用脚本按位置或原文本精确替换；矢量图直接改文本对象，位图按输入提供的作图脚本重绘文本层。
4. **语言版本核查**：逐标签统计中英文本，确认与要求版本一致；双语图按"中文 + 英文"成对出现且顺序一致。
5. **排版检查**：标签变长后检查溢出、重叠、对齐与字号下限；需要时调整文本框尺寸而不是删字。
6. **导出与核验**：按输入格式导出；`labels_report.md` 列出每处替换的前后对照与实测语言；`result.json` 的 `evidence` 绑定替换表逐字行；跑 `figure_check.py` 与 `finalize.py`。

## 3. 状态语义与证据

`case_status=complete` 仅当 替换表全部落实、语言版本实测符合、无溢出/缺字。输入未给出某标签的目标文本时，保留原文并写入 `missing_information`，不得自行翻译。报告中的每处修改必须能在替换表中定位。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. 替换表中的每一处都已在图稿中生效；
3. 术语与输入对照表逐字一致；
4. 语言版本严格符合要求（中/英/双语）；
5. 科学限定语、数字与单位未被改动；
6. 无文字溢出、重叠或缺字体方块；
7. 导出文件真实存在且可读取。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 输入只给中文但要求英文图 | 保留英文，使用给定对照表；不擅自中文化 |
| 标签变长溢出 | 调整布局/换行，不删限定语 |
| 字体缺中文 | 指定可用中文字体并复测 |
| 位图文字难改 | 用输入作图脚本重绘文本层，或说明限制 |
| 某术语无对照 | 保留原术语并写 missing_information |
| 预算将尽 | 保存当前图稿与替换报告，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤10 次：读输入 2 → 替换表 1 → 替换与重绘 3 → 语言与排版核查 2 → 校验收尾 1。

## 7. 最小调用示例（示意，非正式案例结果）

输入要求"将横轴 'Time' 改为 '时间 Time'，术语 'adsorption' 固定译 '吸附'，输出双语版"。替换表记录两处规则，重绘后 `labels_report.md` 列出前后文本，实测所有标签均为中英成对，无限定语删除，`case_status=complete`。

# 译文自检清单（展开版）

执行顺序：先跑机器核验（`scripts/verify.py`），再逐项人工核对语义。机器核验只覆盖“可机械比对”的项，语义项必须人工过。

## A. 术语一致性（对应“术语稳”）

对 `terminology.csv` 中的每个术语，在标题、摘要、正文、图注/表头、结论中逐处核对译名：

- [ ] 每个术语在全文只出现一种译名（允许同一译名的不同语法形态，如“离子电导率/离子电导率的”）。
- [ ] 缩写保留且全篇写法一致（首次出现处有“全称 (缩写)”）。
- [ ] 图注、表头、公式注记中的术语与正文一致。
- [ ] 检查方式：把译文里出现的每个术语候选词高亮，与表对照；发现第二种译名 → 记入 `verification.terminology_consistency.violations` 并回改。

## B. 段落完整性（对应“段落全”）

- [ ] `blocks` 的 `id` 连续且与原文段落一一对应：无漏段、无重复、无错位。
- [ ] 跨页/跨栏/跨章节的段落已拼接为完整一段（`source_location` 应写出“page X + page X+1”）。
- [ ] 页眉/页脚/页码未混入译文，但在 `sources` 里标注了被略过的版式元素。
- [ ] 图表题注、表头、脚注是否在翻译范围内（按 case 要求）并已覆盖。

## C. 数字 / 单位 / 公式 / 编号（对应“关系准”）

- [ ] 数字逐位一致：`3.5`、`0.98`、`1.5×10⁻³` 等不被改写、不被四舍五入、不被换算。
- [ ] 单位一致：`wt%`、`K`、`nm`、`MPa`、`mol/L` 等不换算、不改写。
- [ ] 公式与编号一致：`Eq. (2)`、`Fig. 3`、`Table 1` 等编号不漂移。
- [ ] 文献引用标记一致：`[12]`、`(Smith et al., 2020)` 等标记不丢、不串。
- [ ] 范围与上下限一致：`at most / at least / < / ≤ / between X and Y` 不改变边界。

## D. 否定 / 限定 / 指代 / 逻辑关系

- [ ] 每个否定词（not/no/without/unless/absence）落到正确成分，未被顺句吞掉。
- [ ] 限定词（only/except/at most/exclusively）范围正确。
- [ ] 代词（it/they/this/the former/the latter）回指明确、无歧义。
- [ ] 因果、让步、对比、条件关系词保留，逻辑方向不变。

## E. 可核验与存疑标注

- [ ] 每个 `block` 可经 `id` + `source_location` 回指原文具体段落/句子。
- [ ] 所有译不准/未解析处用 `〔译注：…〕` 标注，并进入 `uncertainty`。
- [ ] “未报告 / 无法判断 / 材料冲突”分别写清，不把推断写成事实。

## F. 输出与状态

- [ ] `result.json` 字段齐全（`case_id`、`status`、`blocks`、`verification`、`uncertainty`、`sources`、`change_log`）。
- [ ] `status` 取值 `success / partial / failed` 与完成度一致。
- [ ] 有 `translation.md` 与 `terminology.csv`，且与 `result.json` 内容一致。

## G. 量化指标（增益可验证性）

- [ ] 已对最终 `result.json` 跑过 `scripts/verify.py`，`metrics`（`term_lock_rate`、`number_preservation_rate`、`citation_preservation_rate`、`ref_preservation_rate`）已写入 `verification.metrics`。
- [ ] 指标来自真实运行，不是手填；违规项已逐条处理或在 `uncertainty` 说明。
- [ ] 如做基础 Agent / Skill Agent 对照：两份输出用**同一案例、同一术语表口径**跑同一命令，报告一并留存；未真实运行的对照不得写入。

# 科研文献双语翻译 Skill（阅读03｜文献翻译）

术语表驱动 + 段落级双语对齐 + 译文自检的科研文献英译中 Skill。目标是把一篇真实科研论文翻译成**术语一致、段落完整、关系准确、可逐段复核**的中文双语对照稿。

## 要解决的失败

基础 Agent 直翻科研论文时的四类高频错误：

1. **术语不稳**——同一术语在标题/摘要/正文/图注/结论译法不一（如 `ionic conductivity` 时而“离子电导率”时而“离子电导”）；
2. **段落不全**——跨页、跨栏、跨章节时漏段、重复、错位；
3. **关系不准**——数字、单位、公式、图表/文献编号、否定词、限定词、代词回指翻错；
4. **不可核验**——看不出译文对应原文哪一段，译不准处不标注。

## 方法

**核心方法：先锁术语，再对齐段落，最后机器+人工双重核验。**

1. **术语表驱动（术语稳）**：翻译前先从原文抽取领域术语，逐条锁定唯一译名并写进 `terminology.csv`；翻译全程查表，标题到结论统一译名，缩写保留。术语表是“执行约束”，不是“参考提示”。
2. **段落级双语对齐（段落全/可核验）**：以段落为最小对齐单位，分配稳定 id（`P1,P2,…`），跨页/跨栏/跨章节段落先拼接再译；每个 block 带 `source_location`，译文可逐段回指原文。
3. **关系保护（关系准）**：数字、单位、公式、`[n]`、`Fig./Table/Eq.` 编号原样保留；否定词、限定词、代词回指、因果/让步关系逐项核对。
4. **双重核验（可核验/增益可验证）**：`scripts/verify.py` 做可机械比对的检查（术语锁定、段落完整性、数字/引用/编号保留、否定标记），并输出**可复算的量化指标**（术语锁定率、数字保留率、引用保留率、编号保留率）；人工再按 `references/verification-checklist.md` 过语义项。
5. **术语候选自动抽取（创新点）**：`scripts/extract_terms.py` 从原文按频次生成术语候选草稿（缩写/连字符词/大写词组/高频 n-gram），解决基础 Agent“凭临场记忆抽术语、容易漏”的问题；候选由 Agent 按术语规则审定后入表。

**相对基础 Agent 的增益**：基础 Agent 每次翻译是“无状态”的，术语无法跨段落保持一致、跨页段落易丢、数字/编号易漂移。本 Skill 把“术语表 + 段落 id + 核验清单”变成跨段落共享的约束与证据链，且增益**不是自述**：对同一份案例输入，基础 Agent 与 Skill Agent 的两份输出跑同一条 `verify.py`，指标差值即增益（对照协议见 SKILL.md §6.4）。

## 目录结构

```
SKILL.md                             # 入口：完整工作流与规则
references/
  terminology-rules.md               # 术语抽取与锁定规则（含示例）
  segmentation-rules.md              # 分段与跨页/跨栏处理
  verification-checklist.md          # 自检清单（展开版，含量化指标项）
  output-schema.md                   # result.json 输出契约（含 metrics）
  exceptions.md                      # 异常处理细则
templates/
  terminology-table.md               # 术语表 CSV 模板
  bilingual-block.md                 # 双语对照块模板
scripts/
  verify.py                          # 机器核验 + 量化指标（纯标准库）
  extract_terms.py                   # 术语候选自动抽取（纯标准库）
examples/
  source-sample.txt                  # 示意源文本（人工构造，非真实论文）
  result-example.json                # 示意双语结果（标注为示例）
  worked-example.md                  # 全流程实操演示（真实工具输出 + 对照）
README.md                            # 本文档
```

## 使用方法

**Agent 调用**：加载本 Skill 后，Agent 会读取 `case.json`/`task.md` 定位材料 → 解析分段 →（可选）`extract_terms.py` 生成术语候选 → 审定锁定术语 → 逐段翻译 → 写双语对照 → 跑 `verify.py` + 人工核验 → 输出 `result.json`/`translation.md`/`terminology.csv`。

**人类复用（新学科文献）**：

1. 把论文 PDF 交给加载本 Skill 的 Agent，指定翻译范围（全文/摘要/章节）。
2. Agent 按 SKILL.md 工作流产出三个文件：`result.json`（结构化）、`translation.md`（双语对照）、`terminology.csv`（术语表）。
3. 机器核验：`python3 scripts/verify.py --result result.json`，读 `metrics` 四项指标。
4. 人工核验：按 `references/verification-checklist.md` 逐项复核，重点看脚本覆盖不到的语义项。

**机器核验脚本**（无第三方依赖，Python 3.8+）：

```bash
python3 scripts/extract_terms.py paper.txt --out terms-draft.csv     # 翻译前：术语候选草稿
python3 scripts/verify.py --result /app/output/result.json --out /app/output/verify_report.json
```

**量化指标**（写入 `result.json` 的 `verification.metrics`，可用于基础/Skill Agent 公平对照）：

| 指标 | 含义 |
|-|-|
| `term_lock_rate` | 术语出现的段落中、译文使用锁定译名的比例 |
| `number_preservation_rate` | 原文数字（含单位，多重集口径）在译文中保留的比例 |
| `citation_preservation_rate` | 引用标记 `[n]` 保留率 |
| `ref_preservation_rate` | 图表/公式编号（Fig./Table/Eq.）保留率 |

完整可复算示例见 `examples/worked-example.md`（含与“基础 Agent 典型失败”的真实指标对照）。

## 适用与限制

- 适用：科技论文（全文/摘要/指定段落区间）英译中，尤其材料、化学、物理、工程等术语密集、公式图表多的文献。
- 限制：面向“忠实、可核验”的翻译，不追求文学化润色；扫描件需借助 OCR，公式/表格为图片时不重建、只标注；术语译名需学科通行译法支撑，生僻词需人工校订。

## 接口约定（最小示例）

输入一段英文摘要 → 抽术语锁定 → 输出双语块：

- 原文：`Polymer electrolytes with high ionic conductivity are desirable for solid-state batteries.`
- 术语表：`ionic conductivity → 离子电导率`；`solid-state battery → 固态电池`；`polymer electrolyte → 聚合物电解质`
- 译文：`具有高离子电导率的聚合物电解质是固态电池所期望的材料。`

（此例为示意，非正式案例结果。）

## 版本记录

- **v2**：`verify.py` 增加术语锁定率/数字/引用/编号保留率四项量化指标与漂移译名（`alt_renderings`）检测；新增 `extract_terms.py` 术语候选抽取脚本；新增 `examples/` 全流程实操示例（真实工具输出）；SKILL.md 增加公平对照协议（§6.4）与超长文档分块策略；清单增加量化指标项（G 节）。
- **v1**：术语表驱动 + 段落对齐 + 核验清单首版（已提交，attempt 128888）。
- **v3**：新增执行要点（预算纪律/开工自检/失败对策）与 `scripts/compare_reports.py` 增益对照工具。

## 增益对照（示意数据上的真实运行）

对照协议：同一输入，将「基础 Agent 输出」（模拟术语漂移、丢数字、丢引用）与「Skill 输出」分别用 `verify.py` 核验，再用 `scripts/compare_reports.py` 取指标差值；只报告真实运行结果。

| 指标 | 基础 Agent | Skill Agent | Δ |
|-|-|-|-|
| `term_lock_rate` | 0.0 | 1.0 | +1 |
| `number_preservation_rate` | 0.0 | 1.0 | +1 |
| `citation_preservation_rate` | 0.0 | 1.0 | +1 |
| `violation_count` | 4 | 0 | -4 |

改善 4 项 · 退步 0 项（完整表见 compare_reports.py 输出）。

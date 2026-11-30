# 术语抽取与锁定规则（含示例）

## 判定：什么词入术语表

入表（会重复出现、译错会造成歧义或不一致）：
- 学科概念：`ionic conductivity`、`band gap`、`yield strength`、`catalyst`；
- 方法/技术名：`density functional theory`、`finite element method`、`PCR`；
- 专有名词与命名实体：材料名、化合物名、软件名、机构名；
- 缩写：`DFT`、`SEM`、`XRD`、`MOF`。

不入表（可直译且无歧义）：
- 一般动词、形容词、副词、介词、连词；
- 普通名词（`sample`、`result`、`figure`、`method`）——除非在具体语境是专有概念。

## 锁定规则

1. 一个 `term` 只对应一个 `translation`；同义词分别立条目并各自锁定（如 `ionic conductivity` 与 `conductivity` 若指同一量，译名也应一致，并在 `note` 说明）。
2. 译名优先采用学科通行译法；无通行译法时，音译/直译后全篇锁定。
3. 缩写保留不译；首次出现写“全称 (缩写)”，之后可只用缩写。
4. 化学式、变量符号（`x`、`T`、`σ`）、公式不译，不进术语表。

## 示例

| term | translation | locations | note |
|-|-|-|-|
| ionic conductivity | 离子电导率 | P1,P3 | 全文统一，勿译“离子电导” |
| solid-state battery | 固态电池 | P1,P7 | |
| density functional theory | 密度泛函理论 | P2 | 缩写 DFT 保留 |
| DFT | DFT | P2,P4 | 缩写保留，不译 |
| polymer electrolyte | 聚合物电解质 | P1,P5 | |

## 常见失败与对策

- 失败：正文用“离子电导”，图注用“离子电导率”。→ 对策：锁定后全局搜索同义译法，回改。
- 失败：`conductivity` 有时译“电导率”有时译“导电性”。→ 对策：判定是否同一物理量，同一则统一。
- 失败：术语表只写不执行。→ 对策：把术语表当作约束，每段翻译前先查、译后核对，§7 自检清单 A 项强制过一遍。

# Bohrium Weekly Contest — 10 Agent Skills for Scientific Reading & Writing

玻尔产品周赛（北化分站赛）参赛作品：10 个可被 Agent 直接调用的 Skill，覆盖科研文献的**翻译、解析、笔记、Nanopublication、知识图谱**五大阅读任务与**润色、引用管理、引言、方法章节、LaTeX** 五大写作任务。

每个 Skill 遵循同一工程范式：

- **定制 `SKILL.md`**：针对该任务基础 Agent 的四类高频失败设计工作流与硬规则；
- **机械核验脚本**（`scripts/`，纯 Python 标准库）：输出可复算的量化指标（术语锁定率、引用覆盖率、逐字保真率、原子化率、引用完整性等），干净例零误报、对照例精确报违规；
- **增益对照工具** `compare_reports.py`：同一输入下对齐基础 Agent 与 Skill Agent 两份核验报告，输出指标差值表；
- **输出契约**（`references/`）：结构化 result.json 字段与自检合格线。

## 目录结构

```
skills/
├── reading03-translation/   阅读03｜文献翻译（术语表驱动+双语对齐+双重核验）
├── reading01-parsing/       阅读01｜文献文档解析（结构分块+顺序还原+逐字保真）
├── reading10-notes/         阅读10｜文献总结与结构化笔记（章节对齐+锚点+数值保真）
├── reading14-nanopub/       阅读14｜Nanopublication（原子断言+受控谓词+证据绑定）
├── reading15-kg/            阅读15｜文献知识图谱（证据驱动抽取+别名归一+全证据绑定）
├── writing02-polish/        写作02｜学术语言润色（最小编辑+强度守恒+逐句留痕）
├── writing04-citations/     写作04｜参考文献与引用管理（论断级定位+编号连锁+可解释去重）
├── writing08-intro/         写作08｜引言与相关工作（四要素+论断挂引用+贡献锚点）
├── writing09-methods/       写作09｜方法与实验章节（六要素+参数溯源+正文表对齐）
└── writing13-latex/         写作13｜LaTeX 写作与编译（静态核查先行+错误分类+可重复构建）
```

## 使用方式

将某个 Skill 目录安装到 Agent 的 skills 路径（如 `/skills/<name>/`），Agent 读到 `SKILL.md` 后按其工作流执行；每个任务末尾运行对应核验脚本：

```bash
python3 scripts/<checker>.py --result /app/output/result.json
python3 scripts/compare_reports.py --base base_report.json --skill skill_report.json
```

所有脚本仅依赖 Python 3 标准库，无需安装任何包。

## 许可

MIT License（见 [LICENSE](LICENSE)）。核验脚本与规则文档可直接复用于其他学科文献。

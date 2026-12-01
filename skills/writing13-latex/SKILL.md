---
name: latex-build-fix
description: LaTeX 写作与编译：在指定模板下产出可编译源码，按错误分类定位并修复编译问题，核验交叉引用与文献键、标签唯一性、括号与环境配对，并记录可重复构建所需的发行版、宏包、命令与轮次。用于交付结构清楚、可维护、可复现构建的 .tex 成果。Use when producing compilable LaTeX with static checks and reproducible build records.
---

# LaTeX 写作与编译（编译得通 · 改得对 · 交得可用 · 复现得了）

## 1. 用途与适用场景

LaTeX 源码写作、模板迁移与编译修复。解决基础 Agent 的高频失败：

1. **停在第一条错误**——编译报错级联时只修表面，不定位根因；
2. **交叉引用断链**——`\ref` 指向不存在的 `\label`，`\cite` 键不在 .bib；
3. **结构不可维护**——交付无法编译的片段或“截图当结果”；
4. **构建不可复现**——不记录发行版、宏包、命令与轮次。

核心方法：**先静态核查后编译 + 错误分类定位 + 引用/标签机器核验 + 可重复构建记录**。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/latex_check.py --result /app/output/result.json` (sanity check: `--self-test`).

## 2. 输入与输出

**输入**：`/input/case.json`、`/input/task.md`、稿件与模板（案例指明）。环境提供 `latex-compiler` 工具；环境契约文件先读。

**输出**（`/app/output/`）：
- `result.json`（见 §5）；
- `main.tex`（及子文件）——可编译源码；
- `build.log`——编译记录（命令、轮次、结果）；
- 渲染产物 PDF 预览（按运行时约定）。

## 3. 工作流（严格按序）

1. **识别工程结构**：主文件/子文件、模板类、.bib；确认目标模板与必填项。
2. **静态核查**：先跑 `scripts/latex_check.py`（括号/环境/数学模式/标签/引用键），清零硬伤后再编译——避免在级联报错里排查。
3. **编译**：按模板要求轮次编译（通常 `pdflatex → bibtex/biber → pdflatex ×2`），记录每条命令。
4. **错误分类定位**：按 §4.2 分类定位到文件+行号+根因，修复后重编译；每轮修复写入 `change_log`。
5. **引用与文献收敛**：确认无 `undefined references/citations` 警告。
6. **构建记录**：写明 TeX 发行版、关键宏包版本、编译命令与轮次。
7. **输出源码 + result.json**。

## 4. 规则

### 4.1 源码结构（交得可用）
- 主文件 + 子文件划分清晰，导言区集中；宏包按需加载并注意顺序（hyperref 最后）；
- 禁止靠 `\resizebox`/`\scalebox` 掩盖表格溢出；宽表用 `longtable`/`tabularx`；
- 公式按含义编号与引用，符号与正文一致（变量斜体、单位正体）。

### 4.2 错误分类（编译得通）
| 类别 | 典型信息 | 根因与修法 |
|-|-|-|
| 缺宏包/字体 | `File 'X.sty' not found` | 换用可用宏包或补装，不注释掉功能了事 |
| 环境不配对 | `\end{X}` 无 `\begin` | 栈式配对检查，补全或删除 |
| 数学模式 | `Missing $ inserted` | `$`/环境配对，文本中的 `_`/`^` 转义 |
| 未定义引用 | `Reference 'X' undefined` | 补 `\label` 或修正拼写；多遍编译 |
| 未定义文献 | `Citation 'X' undefined` | 补 .bib 条目或修键名；重跑 bibtex |
| 模板必填项 | 类文件警告 | 按模板说明补齐，不改模板本身 |

### 4.3 可重复构建（复现得了）
- 记录：TeX Live 版本、编译引擎（pdflatex/xelatex）、关键宏包、字体、命令序列与轮次；
- 交付物是**源码**，PDF 只是验证产物。

## 5. 输出格式（result.json）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "tex_files": [{"path": "main.tex", "content": "…"}],
  "bib_entries": [{"key": "smith2020", "type": "article", "fields": {"title": "…", "year": "2020"}}],
  "build": {"engine": "pdflatex", "command": "pdflatex main && bibtex main && pdflatex main ×2", "passes": 4, "texlive": "2024", "status": "success", "warnings": []},
  "verification": {"metrics": {"brace_balanced": true, "env_mismatches": 0, "undefined_refs": 0, "undefined_cites": 0, "duplicate_labels": 0}, "violations": []},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/latex_check.py` 真实运行生成。

## 6. 异常处理

- **缺宏包/字体**：给出等效替代并记录，不静默删功能；
- **模板类文件缺失**：用文章类兜底并在 `uncertainty` 说明；
- **报错级联**：先修第一个根因再重编译，逐轮收敛；
- **bib 条目缺字段**：保留可见字段，缺项标 `〔缺〕`；
- **超时**：保存当前可编译版本与错误清单，`status=partial`。

## 7. 执行要点（预算 · 自检 · 失败对策）

**预算纪律**：执行预算 64 次模型请求 / 900 秒 / 单次 16384 tokens。references/ 按需读取；开工后先写 `result.json` 骨架并逐步填充保存，可编译源码与构建记录优先。

**开工自检**：先用 §8 的最小示例走一遍“源码→`latex_check.py`→编译”流程，确认契约与脚本可用。

**常见失败与对策**：

| 失败 | 对策 |
|-|-|
| 级联报错只修表面 | §3 先静态核查清零硬伤，再按 §4.2 分类定位 |
| ref/cite 断链 | 脚本键存在性核验，编译前强制为 0 |
| 用缩放掩盖表格溢出 | §4.1 禁用 resizebox，用 longtable/tabularx |
| 构建不可复现 | §4.3 记录引擎/命令/轮次/发行版/宏包 |

## 8. 最小调用示例（示意，非正式案例结果）

正文 `见 \ref{fig:sem}` 但无 `\label{fig:sem}` → `latex_check.py` 报 `undefined_refs` 并给出引用名；补 `\label` 后复检为 0，编译通过。

# 输出契约（写作13｜LaTeX 写作与编译）

环境 `output_contract` 优先，以下字段须补齐。

## result.json

| 字段 | 说明 |
|-|-|
| `tex_files[]` | `{path, content}` 全部源码（主文件+子文件） |
| `bib_entries[]` | `{key, type, fields}` |
| `build` | `{engine, command, passes, texlive, status, warnings[]}` 可重复构建记录 |
| `verification.metrics` | latex_check.py 真实运行生成 |

## 静态核查指标（编译前必须清零）

`brace_balanced=true`、`env_mismatches=0`、`math_imbalances=0`、`undefined_refs=0`、`undefined_cites=0`、`duplicate_labels=0`。

## 构建记录

- 引擎与命令序列：如 `pdflatex main && bibtex main && pdflatex main ×2`；
- TeX Live 版本、关键宏包与字体；
- 残余警告逐条列出（`warnings[]`），不得隐瞒 `undefined` 类警告。

## 交付标准

- 交付物是**源码**（PDF 仅为验证产物）；
- 不用 `\resizebox` 掩盖表格溢出；宽表用 `longtable`/`tabularx`；
- 模板必填项按模板说明补齐，不改模板文件本身。

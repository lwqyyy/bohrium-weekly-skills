---
name: academic-slide-editing
description: 学术 PPT 生成与编辑：按页级金标准新增或修改页面，保持数字、图注与图表一致，插入真实图表，保留模板风格与演讲备注，支持逐页 diff、版本回退与导出核验。用于学术演示稿的可控迭代。Use when generating or editing academic slides with page-level gold standards, real figures, template preservation, per-page diffs, version rollback and export verification.
---

# 学术 PPT 生成与编辑（逐页可控 · 修改不扩散 · 版本可回退）

**Quick start (EN)**: read `/input/case.json` + `task.md` → snapshot the source deck → edit only target pages → keep numbers/captions consistent → export and diff per page → write `result.json` → run `ppt_check.py` + `finalize.py`.

## 1. 用途与边界

学术页面生成、内容编辑、图表插入与演示稿迭代。不覆盖模板母版、不用占位图、不让单页修改波及其他页面。

## 2. Workflow

依赖：生成/编辑 pptx 使用 python-pptx（若环境未安装，先 `python -m pip install python-pptx`）；`scripts/ppt_check.py` 仅用标准库解析 OOXML，无需该库。


1. **读契约**：确认 `output_contract` 字段与本次需新增/修改的页面范围。
2. **快照与基线**：复制源 pptx 为 `v0.pptx`，记录页数与每页文本哈希，作为逐页 diff 基线。
3. **页级任务表** `edit_plan.md`：每页列出 目标状态（金标准）、需改文本/图表、对应数据来源、备注要求。
4. **定向编辑**：只改目标页；数字从正文/数据表逐字复制，图注与图上标注一致；插入真实图表文件并保留纵横比；模板字体、配色、页脚不覆盖。
5. **逐页 diff**：对比 v0 与修改版，确认非目标页零改动；把差异写入 `diff.md`。
6. **导出核验**：导出 PDF/PNG，检查字体替换、溢出与图片裁切；`ppt_check.py` 检查页数、备注、字号与证据映射。
7. **版本记录**：保存 v0、交付版、diff 与修改日志，可回退到上一版。

## 3. 状态语义与证据

`case_status=complete` 仅当 目标任务页全部完成、非目标页零改动、导出件与 pptx 一致。来源材料缺数字或图表时写 `missing_information`，不按印象补值。每处修改的 `evidence.quote` 取源材料逐字句。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. 目标页全部达到页级金标准；
3. 非目标页 diff 为空；
4. 数字、图注、图表标注与源材料一致；
5. 插入图表为真实文件且未拉伸变形；
6. 演讲备注齐全，模板风格未破坏，无 <10pt 字号或溢出；
7. 版本与修改日志完整，可回退。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 改一页坏全册 | 从 v0 恢复，仅在目标页版式内编辑 |
| 数字被取整/抄错 | 回源材料逐字复制并重跑 diff |
| 占位图或假曲线 | 替换为真实图表文件，否则标 missing |
| 多轮后不知交付版 | 以版本记录中的交付版为准并导出 |
| 导出图片被裁 | 调整图片框并保持比例后复查 |
| 预算将尽 | 保存当前版本与 diff，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤12 次：读输入 2 → 基线与计划 2 → 编辑 4 → diff 与导出 2 → 校验收尾 2。

## 7. 最小调用示例（示意，非正式案例结果）

任务只改第 3 页：将产率 82% 更正为 79% 并替换 Fig. 2。编辑后 `diff.md` 显示仅第 3 页变化，其余页哈希不变；导出 PDF 无溢出，`result.json` 记录 v0/v1 路径与修改日志。

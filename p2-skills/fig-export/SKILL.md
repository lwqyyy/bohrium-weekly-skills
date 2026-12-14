---
name: artwork-export-preflight
description: 规范导出与文件检查：按技术要求 JSON 调用作图脚本导出 TIFF/PDF/EPS，设置物理尺寸、分辨率、颜色模式、压缩、字体嵌入与线宽，并对真实文件逐项实测生成 preflight.json。用于科研图稿的投稿级导出与预检。Use when exporting matplotlib artwork to TIFF/PDF/EPS under a technical spec and verifying the actual files with a preflight report.
---

# 规范导出与文件检查（按要求导出 · 对真实文件实测 · 不虚构检查）

**Quick start (EN)**: read `/input/case.json` + `task.md` → locate the requirement JSON and the plotting script → run `python3 scripts/export_artwork.py <要求.json> <作图脚本.py> /app/output` → inspect `preflight.json` and fix any failing item → write `result.json` → `finalize.py`.

## 1. 用途与边界

从平台提供的 `make_figure()` 作图脚本出发，按技术要求导出 TIFF/PDF/EPS 并做文件预检。不重新设计科学内容；不把修改文件头 dpi 或插值放大谎称为恢复原生高分辨率；没有实际运行过的外部软件检查不得声称已验证。

## 2. Workflow

1. **读契约**：确认 `output_contract` 字段、配置中的 `file_name`、格式与输出目录。
2. **读技术要求**：列出物理尺寸、分辨率、颜色模式、压缩、字体、透明度、线宽、文件大小上限，作为预检的 required 值。
3. **执行导出脚本**：
   `python3 scripts/export_artwork.py <要求.json> <作图脚本.py> /app/output`
   脚本会导入作图脚本、调用 `make_figure()`、按配置设置尺寸与字体嵌入（PDF/EPS 用 TrueType fonttype=42）、TIFF 用 Pillow 做颜色模式与压缩转换。
4. **读 preflight.json**：每项含 required/measured/pass，`all_pass` 为汇总；任何 `pass=false` 必须回到配置或导出参数修正后重跑。
5. **画面完整性**：导出后检查边缘文字是否被裁、特殊符号是否缺失；若被裁，调整 figure 边距或在作图脚本中修正布局后重新导出，不得只在报告里写"完整"。
6. **写 result.json**：包含契约字段、导出文件路径、preflight.json 路径、各指标实测摘要与 `case_status`；关键结论用 `evidence` 绑定 preflight 中的逐字条目。
7. **收尾**：`finalize.py` 核对契约；`figure_check.py` 可辅助检查位图分辨率。

## 3. 状态语义与证据

`case_status=complete` 仅当 契约字段齐全、目标文件真实存在且可读取、preflight 全部通过。存在无法实测的项（如某软件内打开效果）必须标 `pass=null` 并写入 `uncertainty`，状态不得因此冒充 complete 的"已验证"。任何报告数字必须来自 preflight.json 的实测值。

## 4. Validation（至少 6 项）

1. 文件名与格式严格等于配置 `file_name`；
2. 文件头可识别（%PDF / %!PS / TIFF magic）且能读取；
3. 物理尺寸、分辨率与配置一致（TIFF 从文件 DPI 与像素数反算）；
4. 颜色模式与压缩方式实测符合；
5. 需要保留矢量/字体时，PDF/EPS 中检测到嵌入字体；
6. preflight.json 的每项 required/measured/pass 与真实文件一致，`all_pass` 如实。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 作图脚本无 make_figure | 读脚本找实际入口函数，必要时包装一层；不得编造图 |
| 中文字体缺失 | 安装/选择可用字体后重新导出，再查文字完整性 |
| TIFF 尺寸不符 | 回到 figure 尺寸与 dpi 重算，不插值放大冒充 |
| PDF 字体未嵌入 | 确认 fonttype=42 后重导并复测 |
| 文件超过大小上限 | 调整压缩或位图分辨率，重新实测 |
| 某指标无法实测 | 标 pass=null + uncertainty，不伪造通过 |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤10 次：读输入 2 → 导出 1 → 预检与修正 3 → result.json 1 → 收尾 1。不要在上下文中粘贴二进制或整段脚本文本，用脚本读取与摘要。

## 7. 最小调用示例（示意，非正式案例结果）

配置 `{"file_name":"fig1.tiff","width":90,"height":60,"units":"mm","dpi":600,"color_mode":"CMYK","compression":"lzw"}`。执行后生成 `/app/output/fig1.tiff` 与 `preflight.json`，其中 `resolution_dpi` 项为 `{required:600, measured:600, pass:true}`，`color_mode` 为 `{required:"CMYK", measured:"CMYK", pass:true}`，`all_pass=true`。

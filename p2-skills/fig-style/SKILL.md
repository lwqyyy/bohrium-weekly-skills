---
name: figure-series-style-consistency
description: 科研绘图系列图的素材与风格统一：按给定对象说明、素材与参考样式，对多张图稿执行统一的配色、字体、线宽、标记与面板规则，保持科学含义不变并输出一致性核对表。用于多面板/多图系列的规范化。Use when harmonising style across a series of scientific figures while preserving each object's scientific meaning and reusing explicit style rules.
---

# 系列图素材与风格统一（规则复用 · 含义不变 · 逐图核对）

**Quick start (EN)**: read `/input/case.json` + `task.md` → list figures, objects and style requirements → write a style sheet → apply it with scripts to every figure → produce a consistency matrix + `result.json` → run `figure_check.py` + `finalize.py`.

## 1. 用途与边界

对系列图做素材增补/替换与风格统一。科学含义、对象定义与参考样式均由输入给定，不自行创造科学内容，也不把"顶刊风格"当作唯一目标。

## 2. Workflow

1. **读契约**：确认 `output_contract` 字段与需交付的图稿清单。
2. **盘点输入**：列出每张图稿、待增补对象、可用素材与参考图；把对象说明逐条记录，避免张冠李戴。
3. **写样式表** `style.yaml`：配色（每类对象固定色）、字体与字号、线宽、标记形状、面板字母位置、坐标轴与图例规则、导出格式。样式表只来自输入要求与参考图。
4. **逐图应用**：用脚本读取/修改图稿（矢量优先；位图需重绘时保留原始数据），所有图共用同一样式表，禁止逐图即兴调整。
5. **一致性矩阵** `consistency.md`：行=图稿，列=样式项，逐格记录实测值与是否一致；对象与素材的对应关系单独成表。
6. **核验与交付**：图稿真实生成、`figure_check.py` 通过；`result.json` 含图稿清单、样式表与一致性矩阵路径、`evidence`（quote 取样式表或矩阵逐字行）与 `case_status`。

## 3. 状态语义与证据

`case_status=complete` 仅当 所有要求图稿已生成、样式项在矩阵中全部一致、对象-素材对应无误。任何无法确认的素材或对象含义写入 `missing_information`，不自行杜撰。一致性结论必须能指回矩阵实测值，而非"看起来统一"。

## 4. Validation（至少 6 项）

1. 契约字段齐全（finalize.py）；
2. 图稿数量与清单一致，文件真实存在；
3. 同一对象在各图中的颜色/标记完全一致；
4. 字体、字号、线宽、面板字母位置统一；
5. 增补/替换素材与输入指定一致，科学含义未改；
6. 一致性矩阵逐项有实测值，样式表可复用于新图。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 参考样式不明确 | 提取可观测属性写入样式表，不确定处写 uncertainty |
| 位图无法直接改风格 | 依据源数据重绘；无源数据则说明限制 |
| 对象说明与图不符 | 以输入对象说明为准并记录冲突，不擅自改含义 |
| 某图遗漏样式项 | 回到第 4 步用同一样式表重跑该图 |
| 预算将尽 | 保存已完成图稿与矩阵，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤12 次：读输入 2 → 盘点 1 → 样式表 1 → 应用与重绘 4 → 矩阵 1 → 校验收尾 2。图像不读入上下文，用脚本核验属性。

## 7. 最小调用示例（示意，非正式案例结果）

输入 3 张图与参考样式"实验组蓝色、对照组灰色、面板字母左上角 12pt"。样式表固定这两条规则，逐图应用后 `consistency.md` 记录 3 张图的颜色与面板字母实测均一致，`result.json` 列出 3 个文件与矩阵路径，`case_status=complete`。

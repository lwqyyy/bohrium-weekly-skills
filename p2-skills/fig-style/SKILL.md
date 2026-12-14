---
name: figure-series-style-consistency
description: 科研绘图 G01 系列图素材与风格统一：调用生图模型，以参考图提炼样式锁、以素材映射锁定指定对象与数量，在每次生图提示词中完整注入样式规则，保留科学内容并交付可复用配置。用于系列图的新增、替换与风格统一。Use when generating or editing a series of scientific figures with reference images, reusable asset mappings and a shared style lock while preserving exact scientific content.
---

# G01 系列图素材与风格统一（生图模型 · 样式锁 · 素材映射 · 内容保留）

**Quick start (EN)**: read `/input/case.json` + `task.md` → inspect every reference/asset image → write `style_lock.yaml` and `asset_map.json` → call the image-generation/editing tool with reference images plus the full style rules in the prompt → visually inspect every generated figure → save reusable configs + `result.json` → run `series_check.py` + `finalize.py`.

## 1. 用途与边界

使用环境提供的图像生成/编辑工具完成系列图素材复用、风格统一、新增与替换。参考图提供视觉风格，**不提供科学内容**；指定对象、素材、数量、精确文字和保留内容以案例输入为准。不自行创造科学内容，不把"顶刊风格"当唯一目标。

## 2. Workflow

1. **读契约**：从 `case.json`/`task.md` 提取 `output_contract`、图稿清单、指定对象与素材数量、目标语言及交付配置要求。
2. **逐张查看输入**：实际查看参考图、原图和素材图；列出每张输入的角色（风格参考/内容原图/可复用素材），不得只按文件名猜测。
3. **提炼样式锁** `style_lock.yaml`：记录对象画法、图标形状、配色（含具体色值）、字体与字号、线宽、箭头、边框、背景、布局密度及禁止项。已确认样式是后续所有图的唯一视觉权威，不因单张参考图而静默改变。
4. **建立素材映射** `asset_map.json`：每项记录 `object / asset / count / target_figure / preserve / exact_text`；科学关系、数字、单位和指定标签逐项列入 preserve。
5. **先生成基准图**：调用图像生成/编辑工具时，将参考图与所需素材一并作为参考输入；提示词中**完整写出本图适用的样式锁规则、对象与素材数量、科学关系和精确文字**。不要只写"遵循 style_lock.yaml"——图像模型不会读取该文件。
6. **生成系列其余图**：沿用相同样式锁与素材映射；以基准图为额外风格参考，保持同类对象画法、配色与字体一致。新增或替换图稿同样复用配置，不即兴换风格。
7. **逐张视觉核验**：查看实际生成图，核对对象数量、素材使用、精确文字、科学内容保留及系列一致性。图内文字不得由模型自行翻译、取整或删限定语；需要保留的原内容被改动时必须重做。
8. **定向迭代**：只修改失败的约束类别（素材/对象/文字/风格/保留内容），其余已满足部分保持不变；避免整张反复重roll导致已正确内容丢失。
9. **交付**：保存全部图稿、`style_lock.yaml`、`asset_map.json` 和生成/修改记录；`result.json` 列出图稿与配置路径、逐图核验结论、`case_status` 和异常说明。
10. **机械核验**：`series_check.py` 检查图稿、映射、样式锁和保留项；`finalize.py` 对照契约。

## 3. 状态语义与证据

`case_status=complete` 仅当 所有要求图稿真实生成、指定对象和素材数量齐全、保留内容未改、样式配置可复用且逐图视觉核验通过。缺素材或对象含义不明时写 `missing_information`，不得编造。`evidence.quote` 取输入对象说明、精确文本或核验记录的逐字片段。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. 图稿数量与清单一致，文件真实存在且可打开；
3. 指定对象、素材及数量在对应图稿中准确落实；
4. 同类对象画法、图标、配色和字体跨图一致；
5. 原有科学内容、数字、单位、标签及指定保留部分完整准确；
6. `style_lock.yaml` 与 `asset_map.json` 足以让后续新增图复用；
7. 每张图均有实际视觉核验记录，配置与图稿对应（series_check.py）。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 生图模型漏对象/漏素材 | 在提示词中显式列数量与位置，以素材参考图重生成该图 |
| 科学文字写错或乱码 | 使用输入精确文本重做该文字区域，不自行改写 |
| 系列间风格漂移 | 以基准图和样式锁为参考，仅重做漂移图 |
| 原科学内容被改 | 对照 preserve 清单恢复，状态不得标 complete |
| 新增图另起风格 | 复用已确认样式锁与素材映射，不覆盖配置 |
| 只有截图没有源数据 | 保留可辨认科学内容；无法确认部分写 uncertainty |
| 预算将尽 | 保存已生成图稿与配置，status=partial 并说明未完成图 |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤14 次：读契约与输入 2 → 查看参考与素材 2 → 样式锁/映射 2 → 生图与定向迭代 4 → 视觉核验 2 → 配置与收尾 2。不要在上下文中粘贴图像 base64；图像通过工具引用与查看。

## 7. 最小调用示例（示意，非正式案例结果）

输入要求两张图均包含"催化剂颗粒"且使用给定粒子素材，参考样式为蓝色扁平图标。`style_lock.yaml` 固定蓝色值、图标画法与字体；`asset_map.json` 记录每张图各含 1 个粒子素材及保留标签。生图提示词完整重复这些规则并附参考图与素材图；生成后逐张查看，确认粒子数量、标签和配色一致，配置可继续用于第三张新增图。

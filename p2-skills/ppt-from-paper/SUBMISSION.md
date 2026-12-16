# 论文转学术 PPT

## 好任务
论文转学术 PPT 的难点不是生成幻灯片，而是保持主线、图表归属、证据类型和数字准确，并在目标模板中交付可编辑、可汇报、可逐页核验的文件。本 Skill 面向这一过程，不编造论文结果、不把示意图或前人结果当作本文发现。

## 好作品
SKILL.md 用一份 slide_plan.json 驱动全流程。scripts/deck.py 提供 inspect/extract/crop/build/render。extract 输出物理页、页数和印刷页偏移；crop 按 PDF 原生点坐标真实裁剪论文图表并返回来源/坐标/哈希；evidence 增加 kind（区分本文实验、方法、推导、背景、引用前人、示意图和作者解释）与 supports，result 角色页必须由本文实验/方法/推导支撑；derived 用受限算术安全复算；required_roles 强制主线角色齐全。build 保留源模板母版/版式/主题部件并核对图片哈希；render 导出 PDF 并生成逐页 PNG 预览。ppt_check.py 独立复算证据、derived、角色、模板部件和 visual_review；finalize.py 对照动态契约。

## 好效果
本地用合成论文、真实 PPT 模板和 matplotlib 生成的 PDF 完成 13 项验收：可编辑构建、裁剪溯源、derived 复算、主线角色、模板部件保留、真实 PDF 和逐页 PNG 预览通过；complete 在 visual_review 通过前被门控；独立检查通过。负例全部拦截：示意图或引用前人结果冒充本文结果、缺必需角色、篡改 derived 值、篡改图片来源哈希、伪造 quote、页面缺关键值、备注仅复述 claim。两页渲染预览已实际查看，标题、正文、82%、0.82 和裁剪图正常显示。尚未在平台正式案例上验证 v5；自动检查不能替代对科学归属和全部页面视觉质量的判断。

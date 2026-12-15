# 学术 PPT 生成与编辑

## 好任务
学术演示稿生成和迭代常见问题是整册重建导致模板破坏、改一页波及非目标页、数字与图表脱离论文证据，以及多轮修改后无法回退。本 Skill 面向整册新建和局部编辑，强调可编辑、可复核和可恢复。

## 好作品
SKILL.md 保留新建模式，并为局部编辑提供 scripts/slide_edit.py。edit_plan.json 声明目标页、对象定位和操作；运行器复制 v0 基线，支持子串/对象文本替换、位置尺寸调整、真实图像替换/插入和备注更新。数字、百分比及 Fig./Table/Eq. 引用变化必须显式授权并附 evidence_ref，对象匹配不唯一即失败。交付前回读目标页，比较非目标页的 OOXML 语义哈希，并用 LibreOffice/soffice + pdftoppm 对编辑前后页面做真实像素 diff。edit_log、visual_diff、rollback_manifest 和文件哈希由实际运行生成，scripts/ppt_check.py 独立复核，finalize.py 对照契约。

## 好效果
本地用三页合成 PPT 完成五项验收：有证据地将第 2 页 82% 改为 79% 后通过，目标页已实际渲染查看；第 1、3 页语义不变且真实渲染像素差在 0.1% 容差内；独立检查通过；无证据修改数字、两个对象同时匹配原文、手工改动第 1 页分别被拒绝。尚未在平台正式案例上验证该版本。无真实渲染工具时只能标 visual_diff_unverified + partial；自动 diff 仍不能替代科学内容判断。

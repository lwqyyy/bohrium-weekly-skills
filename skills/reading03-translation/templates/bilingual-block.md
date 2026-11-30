# 双语对照块模板（translation.md）

每个原文段落输出一个块，格式如下：

```markdown
### P1　〔page 1, para 1〕
**原文**：<原文段落，保留数字/单位/公式/引用标记>
**译文**：<译文段落，存疑处用〔译注：…〕标注>
```

## 约定

- `id` 与 `result.json` 的 `blocks[].id` 一致，段落严格一一对应。
- 图注块用 `Fig{n}`、表头块用 `Tbl{n}`、脚注块用 `FN{n}`、标题块用 `H{n}` 或 `P0`。
- 跨页段落 `source_location` 写 `page X + page X+1, para n`。
- 译不准/未解析处：就地 `〔译注：…〕`，并同步进 `result.json` 的 `uncertain` 与全局 `uncertainty`。

## 示例（示意，非正式案例结果）

```markdown
### P1　〔page 1, para 1〕
**原文**：Polymer electrolytes with high ionic conductivity are desirable for solid-state batteries.
**译文**：具有高离子电导率的聚合物电解质是固态电池所期望的材料。
```

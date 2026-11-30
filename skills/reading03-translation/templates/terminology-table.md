# 术语表模板（terminology.csv）

输出为 UTF-8 CSV，无表头时以本模板为准。列顺序固定：

```
term,translation,locations,note
```

- `term`：原文术语（保持大小写、连字符、缩写）。
- `translation`：全文唯一译名。
- `locations`：出现位置，多个用 `|` 分隔，如 `P1|P4|Fig2`。
- `note`：选译理由、易混说明、缩写对应全称；无则留空。

## 空模板

```
term,translation,locations,note
,,,, 
```

## 示例（示意）

```
term,translation,locations,note
ionic conductivity,离子电导率,P1|P3,全文统一勿译"离子电导"
solid-state battery,固态电池,P1|P7,
density functional theory,密度泛函理论,P2,缩写 DFT 保留
DFT,DFT,P2|P4,缩写保留不译
polymer electrolyte,聚合物电解质,P1|P5,
```

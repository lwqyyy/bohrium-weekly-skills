#!/usr/bin/env python3
"""从 result.json 渲染人类可读 document.md——避免模型重复书写全文（输出经济学）。

用法：
    python3 scripts/render_document.py --result /app/output/result.json --out /app/output/document.md

单一事实源原则：全文只存在于 result.json 的 blocks；本脚本零模型成本地生成阅读稿。
"""
import argparse
import json
import sys

LABEL = {
    "heading": "标题", "paragraph": "正文", "figure_caption": "图注",
    "table_caption": "表注", "table": "表格", "formula": "公式",
    "footnote": "脚注", "reference_entry": "参考文献", "other": "其他",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--out", default="/app/output/document.md")
    args = ap.parse_args()
    try:
        r = json.load(open(args.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        sys.exit(2)

    doc = r.get("document") or {}
    blocks = sorted(r.get("blocks") or [], key=lambda b: b.get("order", 0))
    L = []
    L.append(f"# {doc.get('title') or '（未识别标题）'}\n")
    if doc.get("authors"):
        L.append("**作者**：" + "、".join(str(a) for a in doc["authors"]))
    if doc.get("affiliations"):
        L.append("**单位**：" + "、".join(str(a) for a in doc["affiliations"]))
    if doc.get("abstract"):
        L.append("\n**摘要**：" + doc["abstract"])
    L.append(f"\n共 {len(blocks)} 个块；状态 {r.get('status')}；案例 {r.get('case_id')}。\n")

    for b in blocks:
        t = b.get("type", "other")
        head = f"[{b.get('id')}] {LABEL.get(t, t)} · p{b.get('page')} · order {b.get('order')}"
        if b.get("section"):
            head += f" · {b['section']}"
        if t == "heading":
            L.append(f"\n## {b.get('text','')}\n<small>{head}</small>")
        else:
            L.append(f"\n<small>{head}</small>\n\n{b.get('text','')}")
    if r.get("uncertainty"):
        L.append("\n---\n\n## 不确定与未决事项\n")
        L.extend(f"- {u}" for u in r["uncertainty"])
    open(args.out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"rendered {len(blocks)} blocks -> {args.out}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""结构化笔记机械核验：字段覆盖、锚点有效、数值保真、章节覆盖。

用法：
    python3 scripts/notes_check.py --result /app/output/result.json [--out report.json]

指标：
    field_coverage_rate    必填字段（research_question/data/methods/findings/limitations）覆盖率
    anchor_valid_rate      卡片锚点（含 section 或 page）有效率
    number_fidelity_rate   笔记数字在原文（source_text）中出现的比例
    section_coverage_rate  章节笔记对 paper_sections 的覆盖率
纯标准库，无第三方依赖。
"""
import argparse
import json
import re
import sys

REQUIRED_FIELDS = ["research_question", "data", "methods", "findings", "limitations"]
NUM_RE = re.compile(r"(?<![A-Za-z])(?:\d+\.\d+|\d+)(?:\s*(?:×|x)\s*10[−\-^]?\d+)?")


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    cards = result.get("cards") or []
    section_notes = result.get("section_notes") or []
    paper_sections = result.get("paper_sections") or []
    source_text = result.get("source_text") or ""

    fields_present = {f: any(c.get("field") == f and (c.get("content") or "").strip() for c in cards) for f in REQUIRED_FIELDS}
    missing_fields = [f for f, ok in fields_present.items() if not ok]
    if missing_fields:
        report["violations"].append(f"必填字段缺失：{missing_fields}")

    no_anchor = []
    for c in cards:
        a = c.get("anchor") or {}
        if not (a.get("section") or a.get("page")):
            no_anchor.append(f"{c.get('field','?')}: 缺锚点")
    if no_anchor:
        report["violations"].extend(no_anchor[:50])

    fidelity_total = fidelity_hit = 0
    fidelity_missing = []
    if source_text.strip():
        norm_src = re.sub(r"\s+", " ", source_text)
        for c in cards:
            for n in NUM_RE.findall(c.get("content", "") or ""):
                fidelity_total += 1
                if n in norm_src:
                    fidelity_hit += 1
                else:
                    fidelity_missing.append(f"{c.get('field','?')}: 数值 '{n}' 未在原文找到")
        report["violations"].extend(fidelity_missing[:50])
    else:
        report["suspects"].append("未提供 source_text，数值保真核验跳过（应提供原文提取文本）")

    noted = {sn.get("section") for sn in section_notes}
    uncovered = [s for s in paper_sections if s not in noted]
    if paper_sections and uncovered:
        report["violations"].append(f"章节未覆盖：{uncovered}")

    report["metrics"] = {
        "field_coverage_rate": round(sum(fields_present.values()) / len(REQUIRED_FIELDS), 4),
        "anchor_valid_rate": round((len(cards) - len(no_anchor)) / len(cards), 4) if cards else None,
        "number_fidelity_rate": round(fidelity_hit / fidelity_total, 4) if fidelity_total else None,
        "section_coverage_rate": round((len(paper_sections) - len(uncovered)) / len(paper_sections), 4) if paper_sections else None,
        "card_count": len(cards),
        "violation_count": len(report["violations"]),
    }
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    try:
        with open(args.result, encoding="utf-8") as f:
            result = json.load(f)
    except FileNotFoundError:
        print(json.dumps({"error": f"result.json 不存在：{args.result}"}, ensure_ascii=False, indent=2)); sys.exit(2)
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"result.json 解析失败：{e}"}, ensure_ascii=False, indent=2)); sys.exit(3)
    out = json.dumps(check(result), ensure_ascii=False, indent=2)
    print(out)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")


_SELFTEST_RESULT = {"source_text": "the cell retained 92% after 200 cycles", "paper_sections": ["Introduction"], "section_notes": [{"section": "Introduction", "summary": "动机", "anchors": [{"page": 1}]}], "cards": [{"field": "research_question", "content": "问题", "anchor": {"section": "Introduction", "page": 1}}, {"field": "data", "content": "数据", "anchor": {"page": 1}}, {"field": "methods", "content": "方法", "anchor": {"page": 2}}, {"field": "findings", "content": "保持 92%", "anchor": {"page": 3}}, {"field": "limitations", "content": "局限", "anchor": {"page": 4}}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

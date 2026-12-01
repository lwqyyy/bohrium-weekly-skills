#!/usr/bin/env python3
"""Nanopublication 机械核验：原子化、证据绑定、证据支持度、来源完整性、谓词词表合规。

用法：
    python3 scripts/nanopub_check.py --result /app/output/result.json [--out report.json]

指标：
    atomicity_rate           单谓词且宾语无复合标记的断言比例
    evidence_bound_rate      证据片段与位置齐全的比例
    evidence_support_rate    宾语关键 token（数字+实词）在证据片段中出现的比例
    provenance_complete_rate 来源字段（paper_id+title/authors+year）齐全比例
    vocab_compliance_rate    谓词命中受控词表的比例
纯标准库，无第三方依赖。
"""
import argparse
import json
import re
import sys

VOCAB = {"hasProperty", "uses", "improves", "outperforms", "supports", "contradicts",
         "causes", "correlatesWith", "measuredIn", "reports"}
COMPOUND = re.compile(r"、|；|;|\s+and\s+(?:also\s+)?[a-z]*(?:s|es|ed|ing)\b|，并且|，同时|\bretains\b.*\b(?:and|并)\b", re.IGNORECASE)
NUM_RE = re.compile(r"\d+\.\d+|\d+")
WORD_RE = re.compile(r"[a-zA-Z]{4,}|[\u4e00-\u9fff]{2,}")


def key_tokens(text):
    nums = NUM_RE.findall(text or "")
    words = [w.lower() for w in WORD_RE.findall(text or "")]
    return nums + words


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    assertions = result.get("assertions") or []

    atom_bad, ev_bad, prov_bad, vocab_bad, support_bad = [], [], [], [], []
    for a in assertions:
        aid = a.get("id", "?")
        pred = (a.get("predicate") or "").strip()
        obj = a.get("object", "") or ""

        if pred and not pred.startswith("custom:") and pred not in VOCAB:
            vocab_bad.append(f"{aid}: 谓词 '{pred}' 不在受控词表（应映射或加 custom: 前缀）")
        if COMPOUND.search(obj):
            atom_bad.append(f"{aid}: 宾语含复合标记，疑似未原子化：{obj[:40]}…")

        ev = a.get("evidence") or {}
        ev_text = ev.get("text", "") or ""
        loc = ev.get("location") or {}
        if not ev_text.strip() or not (loc.get("page") or loc.get("para")):
            ev_bad.append(f"{aid}: 证据片段或位置缺失")
        elif ev_text.strip():
            tokens = key_tokens(obj)
            if tokens:
                hits = sum(1 for t in tokens if t in ev_text or t.lower() in ev_text.lower())
                if hits / len(tokens) < 0.5:
                    support_bad.append(f"{aid}: 证据片段对宾语关键信息覆盖不足（{hits}/{len(tokens)}）")

        prov = a.get("provenance") or {}
        if not (prov.get("paper_id") and prov.get("year") and (prov.get("title") or prov.get("authors"))):
            prov_bad.append(f"{aid}: 来源元数据不全（需 paper_id+year+title/authors）")

    for lst, label in [(atom_bad, "原子化"), (ev_bad, "证据绑定"), (support_bad, "证据支持"), (prov_bad, "来源"), (vocab_bad, "谓词词表")]:
        report["violations"].extend(lst[:50])

    n = len(assertions)
    report["metrics"] = {
        "atomicity_rate": round((n - len(atom_bad)) / n, 4) if n else None,
        "evidence_bound_rate": round((n - len(ev_bad)) / n, 4) if n else None,
        "evidence_support_rate": round((n - len(support_bad)) / n, 4) if n else None,
        "provenance_complete_rate": round((n - len(prov_bad)) / n, 4) if n else None,
        "vocab_compliance_rate": round((n - len(vocab_bad)) / n, 4) if n else None,
        "assertion_count": n,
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


_SELFTEST_RESULT = {"assertions": [{"id": "A1", "subject": "CPE", "predicate": "hasProperty", "object": "ionic conductivity of 3.5 mS/cm", "qualifiers": {"T": "25 °C"}, "evidence": {"text": "reaches an ionic conductivity of 3.5 mS/cm at 25 °C", "location": {"page": 4, "para": "P9"}, "evidence_type": "direct"}, "provenance": {"paper_id": "p1", "title": "X", "authors": ["Li"], "year": 2023}, "confidence": "high", "confidence_basis": "原文"}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

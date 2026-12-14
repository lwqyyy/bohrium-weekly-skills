#!/usr/bin/env python3
"""证据链与状态语义核验（各 Skill 共用）。
用法：python3 scripts/evidence_check.py --result /app/output/result.json [--source 原文.txt]
核验：quote 逐字命中、答案数字可溯源、case_status 自洽。纯标准库。"""
import argparse, json, re, sys

NUM = r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?%?"
CORPUS_KEYS = ("source_text", "source", "original", "text", "content", "quote_source")


def norm(t):
    return re.sub(r"\s+", " ", str(t or "").strip())


def collect(obj, out, depth=0):
    if depth > 6:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "evidence":
                continue
            if isinstance(v, str):
                out.append(v)
            else:
                collect(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            collect(v, out, depth + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--source", default=None)
    a = ap.parse_args()
    try:
        result = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False, indent=2)); sys.exit(2)
    parts = []
    if a.source:
        try:
            parts.append(open(a.source, encoding="utf-8", errors="replace").read())
        except FileNotFoundError:
            pass
    collect(result, parts)
    corpus = norm("\n".join(parts))
    violations, metrics = [], {}
    ev = result.get("evidence")
    if isinstance(ev, list) and ev:
        hit = num_ok = num_total = 0
        for e in ev:
            field = str(e.get("field", "?"))
            quote = norm(e.get("quote", ""))
            if not quote:
                violations.append(f"evidence[{field}] 缺 quote"); continue
            if quote in corpus:
                hit += 1
            else:
                violations.append(f"evidence[{field}] quote 未逐字命中：{quote[:60]}")
            value = result.get(field)
            if value is not None:
                text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                for n in re.findall(NUM, text):
                    num_total += 1
                    if n in quote:
                        num_ok += 1
                    else:
                        violations.append(f"evidence[{field}] 数字 {n} 未出现在 quote 中")
        metrics["evidence_quote_hit_rate"] = round(hit / len(ev), 4)
        metrics["number_trace_rate"] = round(num_ok / num_total, 4) if num_total else None
    else:
        metrics["evidence_quote_hit_rate"] = None
    cs = result.get("case_status")
    if cs:
        consistent = True
        if cs == "complete":
            if result.get("missing_information"):
                violations.append("case_status=complete 但 missing_information 非空"); consistent = False
            if not ev:
                violations.append("case_status=complete 但没有任何 evidence"); consistent = False
        if cs in ("incomplete", "blocked") and not (result.get("missing_information") or result.get("uncertainty")):
            violations.append(f"case_status={cs} 但未说明原因"); consistent = False
        metrics["status_consistent"] = consistent
    metrics["violation_count"] = len(violations)
    print(json.dumps({"metrics": metrics, "violations": violations[:10]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not violations else 1)


if __name__ == "__main__":
    main()

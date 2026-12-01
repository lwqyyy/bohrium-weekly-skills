#!/usr/bin/env python3
"""通用证据链与状态语义核验（各 Skill 共用）。

用法：
    python3 scripts/evidence_check.py --result /app/output/result.json [--source 原文.txt]

核验项：
    evidence_quote_hit_rate  每条 evidence 的 quote 在原文语料中逐字命中的比例
    number_trace_rate        答案中的数字能在对应 quote 中找到的比例
    status_consistent        case_status 是否由证据与缺失声明支撑（而非乐观填写）

result.json 约定：
    evidence: [{"field": "<合同字段名>", "page": 3, "quote": "原文逐字片段"}]
    case_status: complete | incomplete | blocked | failed
    missing_information: [{"field": "…", "reason": "对象不存在|原文未报告|解析失败"}]
语料来源优先级：--source 文件 > result.source_text > blocks/pairs/tex_files 中的原文与文本字段。
纯标准库，无第三方依赖。
"""
import argparse
import json
import re
import sys

NUM = r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?%?"
CORPUS_KEYS = ("source_text", "source", "original", "text", "content")


def norm(t):
    return re.sub(r"\s+", " ", str(t or "").strip())


def collect(obj, out, depth=0):
    if depth > 6:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in CORPUS_KEYS and isinstance(v, str):
                out.append(v)
            elif k != "evidence":
                collect(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            collect(v, out, depth + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--source", default=None)
    args = ap.parse_args()
    try:
        result = json.load(open(args.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False, indent=2))
        sys.exit(2)

    parts = []
    if args.source:
        try:
            parts.append(open(args.source, encoding="utf-8", errors="replace").read())
        except FileNotFoundError:
            parts.append("")
    collect(result, parts)
    corpus = norm("\n".join(parts))
    violations, metrics = [], {}

    evidence = result.get("evidence")
    if isinstance(evidence, list) and evidence:
        hit, num_ok, num_total = 0, 0, 0
        for e in evidence:
            field = str(e.get("field", "?"))
            quote = norm(e.get("quote", ""))
            if not quote:
                violations.append(f"evidence[{field}] 缺 quote，答案不可回查")
                continue
            if quote in corpus:
                hit += 1
            else:
                violations.append(f"evidence[{field}] quote 未在原文逐字命中：{quote[:60]}")
            value = result.get(field)
            if value is not None:
                text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                for n in re.findall(NUM, text):
                    num_total += 1
                    if n in quote:
                        num_ok += 1
                    else:
                        violations.append(f"evidence[{field}] 答案数字 {n} 未出现在其 quote 中")
        metrics["evidence_quote_hit_rate"] = round(hit / len(evidence), 4)
        metrics["number_trace_rate"] = round(num_ok / num_total, 4) if num_total else None
    else:
        metrics["evidence_quote_hit_rate"] = None
        violations.append("未提供 evidence：每条合同答案都应附 {page|file, quote} 以便回查")

    cs = result.get("case_status")
    if cs:
        consistent = True
        if cs == "complete":
            if result.get("missing_information"):
                violations.append("case_status=complete 但 missing_information 非空，状态自相矛盾")
                consistent = False
            if not evidence:
                violations.append("case_status=complete 但没有任何 evidence")
                consistent = False
        if cs in ("incomplete", "blocked") and not (result.get("missing_information") or result.get("uncertainty")):
            violations.append(f"case_status={cs} 但未在 missing_information/uncertainty 说明原因")
            consistent = False
        metrics["status_consistent"] = consistent
    else:
        metrics["status_consistent"] = None

    metrics["violation_count"] = len(violations)
    print(json.dumps({"metrics": metrics, "violations": violations[:10]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not violations else 1)


if __name__ == "__main__":
    main()

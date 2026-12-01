#!/usr/bin/env python3
"""文档解析机械核验：结构覆盖、逐字保真、页码锚定、阅读顺序。

用法：
    python3 scripts/parse_check.py --result /app/output/result.json [--out report.json]

指标：
    structure_coverage       必备结构（title/authors/abstract/章节/参考文献）覆盖率
    verbatim_fidelity_rate   块文本（空白归一化）在 source_text 中出现的比例
    anchor_rate              块含 page 锚定的比例
    order_inversions         页码/顺序逆序数
纯标准库，无第三方依赖。
"""
import argparse
import json
import re
import sys

REQUIRED_TYPES = {"heading": "章节标题", "reference_entry": "参考文献"}


def norm(t):
    return re.sub(r"\s+", " ", (t or "").strip())


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    doc = result.get("document") or {}
    blocks = result.get("blocks") or []
    source_text = norm(result.get("source_text") or "")

    missing_struct = []
    for f, label in [("title", "标题"), ("authors", "作者"), ("abstract", "摘要")]:
        v = doc.get(f)
        if not v or (isinstance(v, list) and not any(str(x).strip() for x in v)):
            missing_struct.append(label)
    types_present = {b.get("type") for b in blocks}
    for t, label in REQUIRED_TYPES.items():
        if t not in types_present:
            missing_struct.append(label)
    if missing_struct:
        report["violations"].append(f"必备结构缺失：{missing_struct}")

    no_anchor = [b.get("id", "?") for b in blocks if b.get("page") is None]
    if no_anchor:
        report["violations"].append(f"块缺页码锚定：{no_anchor[:30]}")

    fid_total = fid_hit = 0
    fid_bad = []
    if source_text:
        for b in blocks:
            t = norm(b.get("text", ""))
            if not t:
                continue
            fid_total += 1
            if t in source_text:
                fid_hit += 1
            else:
                fid_bad.append(f"{b.get('id','?')}: 块文本与原文不逐字一致：{t[:40]}…")
        report["violations"].extend(fid_bad[:50])
    else:
        report["suspects"].append("未提供 source_text，逐字保真核验跳过")

    inversions = 0
    prev_page, prev_order = None, None
    for b in blocks:
        p, o = b.get("page"), b.get("order")
        if prev_page is not None and p is not None and p < prev_page:
            inversions += 1
        if prev_order is not None and o is not None and o < prev_order:
            inversions += 1
        if p is not None:
            prev_page = p
        if o is not None:
            prev_order = o
    if inversions:
        report["violations"].append(f"阅读顺序逆序 {inversions} 处（页码/顺序号应为非降序）")

    struct_total = 5
    report["metrics"] = {
        "structure_coverage": round((struct_total - len(missing_struct)) / struct_total, 4),
        "verbatim_fidelity_rate": round(fid_hit / fid_total, 4) if fid_total else None,
        "anchor_rate": round((len(blocks) - len(no_anchor)) / len(blocks), 4) if blocks else None,
        "order_inversions": inversions,
        "block_count": len(blocks),
        "violation_count": len(report["violations"]),
    }
    ev_metrics, ev_checks = evidence_status(result, report["violations"], source_text)
    report["metrics"].update(ev_metrics)
    report["metrics"]["violation_count"] = len(report["violations"])
    if ev_checks:
        report["validation"] = ev_checks
    return report


NUM = r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?%?"


def evidence_status(result, violations, source_text):
    """证据可回查 + 状态自洽（字段不存在时不判违规，保持向后兼容）。"""
    metrics, checks = {}, []
    corpus = norm(source_text)
    if not corpus:
        corpus = norm(" ".join(b.get("text", "") for b in result.get("blocks") or []))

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
            page = e.get("page")
            pages = (result.get("parse") or {}).get("pages")
            if page is not None and pages and not (1 <= int(page) <= int(pages)):
                violations.append(f"evidence[{field}] 页码 {page} 超出文档页数 {pages}")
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
        checks.append({"name": "quote_verbatim", "pass": hit == len(evidence)})
        checks.append({"name": "number_traceable", "pass": num_ok == num_total})

    ds = result.get("document_structure")
    if isinstance(ds, dict):
        keys = ["title", "authors", "abstract", "sections", "figures", "tables", "equations", "references"]
        present = [k for k in keys if ds.get(k)]
        metrics["document_structure_coverage"] = round(len(present) / len(keys), 4)
        checks.append({"name": "document_structure", "pass": len(present) == len(keys)})

    case_status = result.get("case_status")
    if case_status:
        missing = result.get("missing_information") or []
        consistent = True
        if case_status == "complete":
            if missing:
                violations.append("case_status=complete 但 missing_information 非空，状态自相矛盾")
                consistent = False
            if not evidence:
                violations.append("case_status=complete 但没有任何 evidence，完成状态缺乏证据支撑")
                consistent = False
        if case_status in ("incomplete", "blocked") and not missing and not (result.get("uncertainty") or []):
            violations.append(f"case_status={case_status} 但未在 missing_information/uncertainty 说明原因")
            consistent = False
        if not (result.get("parse") or {}).get("status"):
            violations.append("缺 parse.status：解析状态与合同完成状态必须分开记录")
            consistent = False
        metrics["status_consistent"] = consistent
        checks.append({"name": "status_consistency", "pass": consistent})
    return metrics, checks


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
    report = check(result)
    _v = report.get("violations", [])
    if len(_v) > 10:
        report["violations"] = _v[:10] + [f"…… 其余 {len(_v) - 10} 条省略（控制输出长度；--out 可保存完整报告）"]
    out = json.dumps(report, ensure_ascii=False, indent=2)
    print(out)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")


_SELFTEST_RESULT = {"source_text": "1 Introduction We study X. References [1] Smith 2020", "document": {"title": "T", "authors": ["A"], "abstract": "abs"}, "blocks": [{"id": "B1", "type": "heading", "page": 1, "order": 1, "section": "1", "text": "1 Introduction"}, {"id": "B2", "type": "paragraph", "page": 1, "order": 2, "section": "1", "text": "We study X."}, {"id": "B3", "type": "reference_entry", "page": 2, "order": 3, "section": "R", "text": "[1] Smith 2020"}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

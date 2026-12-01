#!/usr/bin/env python3
"""引用管理机械核验：正文—文献表一致性、编号连续性、重复条目嫌疑、DOI 格式。

用法：
    python3 scripts/cite_check.py --result /app/output/result.json [--out report.json]

指标：
    citation_coverage_rate      正文引用落在文献表内的比例
    reference_utilization_rate  文献表被正文引用的比例
    numbering_continuous        文献表编号是否连续 1..N
    duplicate_suspects          重复条目嫌疑对数（带可解释依据）
    doi_valid_rate              DOI 格式合法率
纯标准库，无第三方依赖。
"""
import argparse
import json
import re
import sys
from collections import Counter

CITE_RE = re.compile(r"\[(\d+(?:[,\-–]\d+)*)\]")
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")


def expand_citations(text):
    ids = []
    for m in CITE_RE.finditer(text or ""):
        for part in re.split(r"[,，]", m.group(1)):
            part = part.strip()
            mm = re.match(r"^(\d+)[\-–](\d+)$", part)
            if mm:
                ids.extend(range(int(mm.group(1)), int(mm.group(2)) + 1))
            elif part.isdigit():
                ids.append(int(part))
    return ids


def norm_title(t):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (t or "").lower())


def token_overlap(a, b):
    ta, tb = set(re.findall(r"[a-z0-9]+", (a or "").lower())), set(re.findall(r"[a-z0-9]+", (b or "").lower()))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def surname(author):
    a = (author or "").strip()
    if not a:
        return ""
    if re.search(r"[\u4e00-\u9fff]", a):
        return a[0]
    return re.split(r"[\s,]+", a)[0].lower()


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    text = result.get("manuscript_text") or "\n".join(b.get("text", "") for b in (result.get("blocks") or []))
    refs = result.get("references") or []

    cited = expand_citations(text)
    cited_set = set(cited)
    ref_ids = [r.get("id") for r in refs if isinstance(r.get("id"), int)]
    ref_id_set = set(ref_ids)

    not_listed = sorted(cited_set - ref_id_set)
    not_cited = sorted(ref_id_set - cited_set)
    if not_listed:
        report["violations"].append(f"正文引用在文献表中不存在：{not_listed}")
    if not_cited:
        report["suspects"].append(f"文献表条目未被正文引用（不擅自删除，需人工确认）：{not_cited}")

    dup_ids = [k for k, v in Counter(ref_ids).items() if v > 1]
    if dup_ids:
        report["violations"].append(f"文献表编号重复：{dup_ids}")
    continuous = sorted(ref_ids) == list(range(1, len(ref_ids) + 1)) if ref_ids else None
    if continuous is False:
        report["violations"].append(f"文献表编号不连续：期望 1..{len(ref_ids)}，实际 {sorted(ref_ids)[:20]}")

    # 首次出现顺序 → 建议重排映射（提示，不记违规）
    first_order = list(dict.fromkeys(cited))
    if first_order and first_order != sorted(first_order):
        report["checks"]["renumber_suggestion"] = {str(old): i + 1 for i, old in enumerate(first_order)}

    # 重复条目嫌疑
    dup_suspects = []
    for i in range(len(refs)):
        for j in range(i + 1, len(refs)):
            a, b = refs[i], refs[j]
            na, nb = norm_title(a.get("title")), norm_title(b.get("title"))
            reason = None
            if na and na == nb:
                reason = "规范化题名相同"
            elif (a.get("doi") and a.get("doi") == b.get("doi")):
                reason = "DOI 相同"
            elif token_overlap(a.get("title"), b.get("title")) >= 0.8 \
                    and surname((a.get("authors") or [""])[0]) == surname((b.get("authors") or [""])[0]) \
                    and a.get("year") == b.get("year"):
                reason = "题名重合度≥0.8 且第一作者与年份相同"
            if reason:
                dup_suspects.append({"pair": [a.get("id"), b.get("id")], "reason": reason})
    for ds in dup_suspects:
        report["violations"].append(f"重复条目嫌疑（应合并并写明依据）：id {ds['pair']}，依据：{ds['reason']}")

    dois = [r.get("doi") for r in refs if r.get("doi")]
    doi_bad = [d for d in dois if not DOI_RE.match(d)]
    if doi_bad:
        report["violations"].append(f"DOI 格式异常：{doi_bad[:10]}")

    cov = (len(cited_set & ref_id_set) / len(cited_set)) if cited_set else None
    util = (len(ref_id_set & cited_set) / len(ref_id_set)) if ref_id_set else None
    report["checks"]["cited_ids"] = sorted(cited_set)
    report["checks"]["duplicate_suspects_detail"] = dup_suspects
    report["metrics"] = {
        "citation_coverage_rate": round(cov, 4) if cov is not None else None,
        "reference_utilization_rate": round(util, 4) if util is not None else None,
        "numbering_continuous": continuous,
        "duplicate_suspects": len(dup_suspects),
        "doi_valid_rate": round((len(dois) - len(doi_bad)) / len(dois), 4) if dois else None,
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


_SELFTEST_RESULT = {"manuscript_text": "固态电解质被广泛研究[1]。", "references": [{"id": 1, "title": "Solid electrolytes", "authors": ["Li, X."], "year": 2021, "doi": "10.1000/xyz"}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

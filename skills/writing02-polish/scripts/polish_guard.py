#!/usr/bin/env python3
"""润色质量机械核验：检查润色前后的事实守恒与术语一致性，输出量化指标。

用法：
    python3 scripts/polish_guard.py --result /app/output/result.json [--out report.json]

指标：
    number_preservation_rate     数字（含单位）保留率
    citation_preservation_rate   引用/图表编号保留率
    qualifier_preservation_rate  限定词（否定/限定/强度标记）保留率
    term_lock_rate               术语锁定率（术语出现的句子使用锁定写法）
另报告 over_edit_suspects（改写幅度过大的句子，供人工判断，不记违规）。
纯标准库，无第三方依赖。
"""
import argparse
import difflib
import json
import re
import sys
from collections import Counter

NUM_RE = re.compile(
    r"(?<![A-Za-z])(?:\d+\.\d+|\d+)"
    r"(?:\s*(?:×|x)\s*10[−\-^]?\d+)?"
    r"(?:\s*(?:mS/cm|S/cm|wt%|mol/L|kJ/mol|µm|μm|nm|mm|cm|GPa|MPa|eV|°C|K|mM|µM|mol|min|h|s|m|%))?"
)
CITE_RE = re.compile(r"\[\d+(?:[,\-–]\d+)*\]|\([A-Z][A-Za-z\-]+\s+et al\.?,\s*\d{4}\)|(?:Fig(?:ure)?|Table|Eq(?:uation)?|Scheme)\.?\s*\d+", re.IGNORECASE)
# 限定/否定/强度标记：原文出现 → 改文中应仍有对应表达（中英文候选）
QUALIFIERS = [
    ("not", ["not", "n't", "不", "未", "无"]),
    ("no ", ["no ", "无", "没有", "不"]),
    ("without", ["without", "无", "没有", "不"]),
    ("only", ["only", "仅", "只"]),
    ("at most", ["at most", "最多", "至多", "不超过"]),
    ("at least", ["at least", "至少", "不少于"]),
    ("may", ["may", "might", "could", "可能"]),
    ("might", ["may", "might", "could", "可能"]),
    ("suggests", ["suggest", "表明", "提示"]),
    ("all", ["all", "every", "所有", "全部"]),
    ("some", ["some", "部分", "一些"]),
    ("approximately", ["approximately", "about", "around", "约"]),
    ("about", ["approximately", "about", "around", "约"]),
]


def multiset(text, pattern):
    return Counter(pattern.findall(text or ""))


def preservation(src_counter, dst_counter):
    total = sum(src_counter.values())
    if total == 0:
        return None, []
    missing = [k for k, c in src_counter.items() if dst_counter.get(k, 0) < c]
    matched = total - sum(src_counter[k] - min(dst_counter.get(k, 0), src_counter[k]) for k in missing)
    return matched / total, missing


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    pairs = result.get("pairs") or []
    terms = result.get("terminology") or []

    num_src, num_dst = Counter(), Counter()
    cite_src, cite_dst = Counter(), Counter()
    qual_total = qual_kept = 0
    qual_missing = []
    sims = []
    per_pair = []

    for p in pairs:
        o, n = p.get("original", ""), p.get("polished", "")
        pid = p.get("id", "?")
        num_src.update(multiset(o, NUM_RE)); num_dst.update(multiset(n, NUM_RE))
        cite_src.update(multiset(o, CITE_RE)); cite_dst.update(multiset(n, CITE_RE))
        o_low, n_low = o.lower(), n.lower()
        for marker, cands in QUALIFIERS:
            if marker in o_low:
                qual_total += 1
                if any(c in n_low for c in cands):
                    qual_kept += 1
                else:
                    qual_missing.append(f"{pid}: 限定/强度标记 '{marker.strip()}' 未在改文中找到对应表达")
        sim = difflib.SequenceMatcher(None, o, n).ratio()
        sims.append(sim)
        if sim < 0.45:
            report["suspects"].append(f"{pid}: 改写幅度大（相似度 {sim:.2f}），请人工确认语义未漂移")
        per_pair.append({"id": pid, "similarity": round(sim, 3)})

    num_rate, num_missing = preservation(num_src, num_dst)
    cite_rate, cite_missing = preservation(cite_src, cite_dst)
    if num_missing:
        report["violations"].append(f"数字可能缺失/改写：{num_missing[:20]}")
    if cite_missing:
        report["violations"].append(f"引用/编号可能缺失：{cite_missing[:20]}")
    report["violations"].extend(qual_missing[:50])

    # 术语锁定：原句含术语 → 改文含锁定写法
    lock_total = lock_hit = 0
    lock_missing = []
    for t in terms:
        term = (t.get("term") or "").strip()
        locked = (t.get("locked") or t.get("translation") or "").strip()
        if not term or not locked:
            continue
        pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", re.IGNORECASE)
        for p in pairs:
            if pat.search(p.get("original", "")):
                lock_total += 1
                if locked in (p.get("polished") or ""):
                    lock_hit += 1
                else:
                    lock_missing.append(f"{p.get('id')}: 术语 '{term}' 的改文未用锁定写法 '{locked}'")
        for alt in (t.get("alt_renderings") or []):
            for p in pairs:
                dst = p.get("polished") or ""
                start = 0
                while True:
                    i = dst.find(alt, start)
                    if i < 0:
                        break
                    if not dst.startswith(locked, i):
                        report["violations"].append(f"{p.get('id')}: 术语 '{term}' 出现漂移写法 '{alt}'（锁定 '{locked}'）")
                    start = i + 1
    report["violations"].extend(lock_missing[:50])

    qual_rate = (qual_kept / qual_total) if qual_total else None
    lock_rate = (lock_hit / lock_total) if lock_total else None
    report["checks"]["per_pair_similarity"] = per_pair
    report["metrics"] = {
        "number_preservation_rate": round(num_rate, 4) if num_rate is not None else None,
        "citation_preservation_rate": round(cite_rate, 4) if cite_rate is not None else None,
        "qualifier_preservation_rate": round(qual_rate, 4) if qual_rate is not None else None,
        "term_lock_rate": round(lock_rate, 4) if lock_rate is not None else None,
        "mean_edit_similarity": round(sum(sims) / len(sims), 4) if sims else None,
        "pair_count": len(pairs),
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


_SELFTEST_RESULT = {"pairs": [{"id": "S1", "original": "The results may reach 3.5 mS/cm [3].", "polished": "The results may achieve 3.5 mS/cm [3].", "type": ["style"], "reason": "用词"}], "terminology": []}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

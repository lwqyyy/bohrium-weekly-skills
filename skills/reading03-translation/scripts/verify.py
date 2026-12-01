#!/usr/bin/env python3
"""机械核验脚本 v2：对 result.json 做可自动比对的翻译质量检查，并给出量化指标。

用法（在 Skill 执行环境内，result.json 已按 output-schema 生成后）：
    python3 scripts/verify.py --result /app/output/result.json [--out /app/output/verify_report.json]

量化指标（对应评分维度“增益可验证性”，可用于基础 Agent / Skill Agent 公平对照）：
    term_lock_rate              术语锁定率：术语出现的段落中、译文使用锁定译名的段落比例
    number_preservation_rate    数字保留率：原文数字 token（多重集）在译文中保留的比例
    citation_preservation_rate  引用标记 [n] 保留率
    ref_preservation_rate       图表/公式编号（Fig./Table/Eq.）保留率

术语条目支持可选字段 alt_renderings（已知漂移译名列表）。脚本会扫描全部译文，
发现任一漂移译名（且不属于锁定译名的一部分）即记违规。

只做“可机械比对”的项，输出机器核验报告；语义项仍须按 references/verification-checklist.md
人工复核。脚本为纯标准库实现，无第三方依赖。
"""
import argparse
import json
import re
import sys
from collections import Counter


# 数字：整数/小数/科学计数，含常见单位（长单位排前面优先匹配）
NUM_RE = re.compile(
    r"(?<![A-Za-z])(?:\d+\.\d+|\d+)"
    r"(?:\s*(?:×|x)\s*10[−\-^]?\d+)?"
    r"(?:\s*(?:mS/cm|S/cm|wt%|mol/L|kJ/mol|µm|μm|nm|mm|cm|GPa|MPa|eV|°C|K|mM|µM|mol|min|h|s|m|%))?"
)
# 引用标记 [n] 与 (Author et al., year)
CITE_RE = re.compile(r"\[\d+(?:[,\-–]\d+)*\]|\([A-Z][A-Za-z\-]+\s+et al\.?,\s*\d{4}\)|\([A-Z][A-Za-z\-]+,\s*\d{4}\)")
# 图表/公式编号
REF_RE = re.compile(r"(?:Fig(?:ure)?|Table|Eq(?:uation)?|Scheme)\.?\s*\d+", re.IGNORECASE)
# 句末标点（句子数粗估，只作“疑似”提示，不作违规）
SENT_END_RE = re.compile(r"[.!?。！？]")
# 否定/限定/指代英文标记 → 期望的中文指示
NEG_MAP = [
    ("not", ["不", "未", "无"]),
    ("no ", ["无", "没有", "不"]),
    ("without", ["无", "没有", "不"]),
    ("only", ["仅", "只"]),
    ("except", ["除"]),
    ("unless", ["除非"]),
    ("absence", ["不存在", "无", "缺失"]),
    ("at most", ["最多", "至多", "不超过"]),
    ("at least", ["至少", "不少于"]),
    ("exclusively", ["仅", "只"]),
    ("the former", ["前者"]),
    ("the latter", ["后者"]),
]


def extract(text):
    return {
        "numbers": NUM_RE.findall(text or ""),
        "cites": CITE_RE.findall(text or ""),
        "refs": [r.upper() for r in REF_RE.findall(text or "")],
    }


def neg_flags(source, translation):
    src = (source or "").lower()
    tr = (translation or "").lower()
    flags = []
    for marker, zh_candidates in NEG_MAP:
        if marker in src and not any(c in tr for c in zh_candidates):
            flags.append(f"否定/限定/指代标记 '{marker.strip()}' 在原文出现，但译文未检测到对应中文指示（候选：{'/'.join(zh_candidates)}）")
    return flags


def _preservation_rate(src_counter, tr_counter):
    total = sum(src_counter.values())
    if total == 0:
        return None
    matched = sum(min(tr_counter.get(k, 0), c) for k, c in src_counter.items())
    return matched / total


def term_lock_check(blocks, terms):
    """术语锁定率与漂移译名检测。

    - 术语在某 block 的 source 中出现 → 该 block 的 translation 应含锁定译名；
    - alt_renderings 中的漂移译名出现在任何 translation 中（且不是锁定译名的一部分）→ 违规。
    """
    per_term = []
    total_applicable = 0
    total_covered = 0
    alt_violations = []
    for entry in terms:
        term = (entry.get("term") or "").strip()
        locked = (entry.get("translation") or "").strip()
        if not term or not locked:
            continue
        alts = [a for a in (entry.get("alt_renderings") or []) if a and a != locked]
        pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", re.IGNORECASE)
        applicable = [b for b in blocks if pat.search(b.get("source", "") or "")]
        covered = sum(1 for b in applicable if locked in (b.get("translation") or ""))
        total_applicable += len(applicable)
        total_covered += covered
        missing_in = [b.get("id", "") for b in applicable if locked not in (b.get("translation") or "")]
        for alt in alts:
            for b in blocks:
                tr = b.get("translation", "") or ""
                start = 0
                while True:
                    i = tr.find(alt, start)
                    if i < 0:
                        break
                    # 漂移译名若是锁定译名的前缀/子串（如“离子电导”⊂“离子电导率”），该处不算违规
                    if not tr.startswith(locked, i):
                        alt_violations.append(
                            f"{b.get('id')}: 术语 '{term}' 出现漂移译名 '{alt}'（锁定为 '{locked}'）"
                        )
                    start = i + 1
        per_term.append({
            "term": term,
            "locked": locked,
            "applicable_blocks": len(applicable),
            "covered_blocks": covered,
            "missing_in": missing_in,
        })
    rate = (total_covered / total_applicable) if total_applicable else None
    return per_term, rate, alt_violations


def sentence_suspects(blocks):
    """句子数比例粗查：只提示，不作违规。"""
    out = []
    for b in blocks:
        s = len(SENT_END_RE.findall(b.get("source", "") or ""))
        t = len(SENT_END_RE.findall(b.get("translation", "") or ""))
        if s > 0 and (t == 0 or t / s < 0.4 or t / s > 2.5):
            out.append(f"{b.get('id')}: 原文约 {s} 句 / 译文约 {t} 句，请人工核对是否漏译或并句")
    return out


def check(result):
    report = {"checks": {}, "violations": []}
    blocks = result.get("blocks") or []
    terms = result.get("terminology") or []

    # 1. 段落完整性
    ids = [b.get("id", "") for b in blocks]
    dup = [k for k, v in Counter(ids).items() if v > 1]
    comp = {
        "source_count": None,
        "translated_count": len(blocks),
        "missing": [],
        "duplicated": dup,
    }
    if dup:
        report["violations"].append(f"段落重复：{dup}")
    report["checks"]["paragraph_completeness"] = comp

    # 2. 术语表唯一性 + 术语锁定率 + 漂移译名
    term_dups = [k for k, v in Counter((t.get("term") or "") for t in terms).items() if v > 1]
    if term_dups:
        report["violations"].append(f"术语表存在同词多条：{term_dups}")
    per_term, lock_rate, alt_violations = term_lock_check(blocks, terms)
    for pt in per_term:
        if pt["missing_in"]:
            report["violations"].append(
                f"术语 '{pt['term']}' 在段落 {pt['missing_in']} 的译文未使用锁定译名 '{pt['locked']}'"
            )
    report["violations"].extend(alt_violations[:50])
    report["checks"]["terminology"] = {
        "entries": len(terms),
        "duplicate_terms": term_dups,
        "per_term": per_term,
        "alt_rendering_violations": alt_violations,
    }

    # 3. 数字/引用/编号保留（全文多重集 + 逐段定位）
    num_src, num_tr = Counter(), Counter()
    cite_src, cite_tr = Counter(), Counter()
    ref_src, ref_tr = Counter(), Counter()
    cite_missing, ref_missing = [], []
    neg_flags_all = []
    for b in blocks:
        s, t = b.get("source", ""), b.get("translation", "")
        se, te = extract(s), extract(t)
        num_src.update(se["numbers"])
        num_tr.update(te["numbers"])
        cite_src.update(se["cites"])
        cite_tr.update(te["cites"])
        ref_src.update(se["refs"])
        ref_tr.update(te["refs"])
        for c in se["cites"]:
            if c not in t:
                cite_missing.append(f"{b.get('id')}: {c}")
        for r in se["refs"]:
            if r not in [x.upper() for x in te["refs"]]:
                ref_missing.append(f"{b.get('id')}: {r}")
        neg_flags_all.extend(f"{b.get('id')}: {f}" for f in neg_flags(s, t))

    missing_nums = [n for n, c in num_src.items() if num_tr.get(n, 0) < c]
    if missing_nums:
        report["violations"].append(f"数字可能缺失/改写：{missing_nums[:20]}")
    if cite_missing:
        report["violations"].append(f"引用标记可能缺失：{cite_missing[:20]}")
    if ref_missing:
        report["violations"].append(f"图表/公式编号可能缺失：{ref_missing[:20]}")
    report["checks"]["number_preservation"] = {"missing_suspects": missing_nums[:50]}
    report["checks"]["citation_preservation"] = {"missing": cite_missing}
    report["checks"]["figure_equation_refs"] = {"missing": ref_missing}
    report["checks"]["negation_quantifier"] = {"flags": neg_flags_all}
    report["checks"]["sentence_count_suspects"] = sentence_suspects(blocks)

    # 4. 量化指标汇总（用于增益可验证性）
    num_rate = _preservation_rate(num_src, num_tr)
    cite_rate = _preservation_rate(cite_src, cite_tr)
    ref_rate = _preservation_rate(ref_src, ref_tr)
    report["metrics"] = {
        "term_lock_rate": round(lock_rate, 4) if lock_rate is not None else None,
        "number_preservation_rate": round(num_rate, 4) if num_rate is not None else None,
        "citation_preservation_rate": round(cite_rate, 4) if cite_rate is not None else None,
        "ref_preservation_rate": round(ref_rate, 4) if ref_rate is not None else None,
        "paragraph_duplicates": len(dup),
        "sentence_suspect_blocks": len(report["checks"]["sentence_count_suspects"]),
        "violation_count": len(report["violations"]),
    }
    report["summary"] = {
        "blocks": len(blocks),
        "terminology_entries": len(terms),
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
        print(json.dumps({"error": f"result.json 不存在：{args.result}"}, ensure_ascii=False, indent=2))
        sys.exit(2)
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"result.json 解析失败：{e}"}, ensure_ascii=False, indent=2))
        sys.exit(3)
    report = check(result)
    out = json.dumps(report, ensure_ascii=False, indent=2)
    print(out)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")


_SELFTEST_RESULT = {"blocks": [{"id": "P1", "source": "The ionic conductivity reaches 3.5 mS/cm [3].", "translation": "离子电导率达到 3.5 mS/cm [3]。"}], "terminology": [{"term": "ionic conductivity", "translation": "离子电导率", "alt_renderings": []}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

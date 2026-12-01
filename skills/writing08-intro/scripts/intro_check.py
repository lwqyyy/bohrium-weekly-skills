#!/usr/bin/env python3
"""引言与相关工作机械核验：四要素完整性、论断—引用绑定、贡献证据锚点、空转铺垫检出。

用法：
    python3 scripts/intro_check.py --result /app/output/result.json [--out report.json]

指标：
    element_completeness        四要素（背景/相关工作/空白/贡献）齐全省
    claim_citation_rate         相关工作论断句带引用的比例
    contribution_evidence_rate  贡献条目带证据锚点的比例
    gap_grounded                空白是否引用已引文献支撑
    boilerplate_count           空转铺垫句数（违规）
纯标准库，无第三方依赖。
"""
import argparse
import json
import re
import sys

CITE_RE = re.compile(r"\[\d+(?:[,\-–]\d+)*\]")
SENT_SPLIT = re.compile(r"(?<=[。！？.!?])\s*")
BOILERPLATE = [
    "近年来受到广泛关注", "受到了广泛关注", "越来越多的关注", "随着", "的发展，",
    "has attracted much attention", "has attracted increasing attention",
    "attracted considerable attention", "plays an important role", "play a vital role",
    "with the rapid development of",
]
# 论断句信号：含有研究动作词（中英文）
CLAIM_SIGNAL = re.compile(r"提出|报道|使用|采用|达到|证明|表明|发现|改进|设计|开发|propos|report|demonstrat|achiev|show|develop|present|introduc", re.IGNORECASE)


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    intro = result.get("intro") or {}

    bg = intro.get("background") or ""
    rw = intro.get("related_work") or []
    gap = intro.get("gap") or ""
    contrib = intro.get("contributions") or []

    elements = {
        "background": bool(bg.strip()),
        "related_work": len(rw) > 0,
        "gap": bool(gap.strip()),
        "contributions": len(contrib) > 0,
    }
    missing = [k for k, v in elements.items() if not v]
    if missing:
        report["violations"].append(f"四要素缺失：{missing}")

    # 论断—引用绑定（相关工作按句检查）
    sent_total = sent_cited = 0
    uncited = []
    for gi, g in enumerate(rw):
        text = g.get("text", "")
        for si, sent in enumerate(s for s in SENT_SPLIT.split(text) if s.strip()):
            if CLAIM_SIGNAL.search(sent):
                sent_total += 1
                if CITE_RE.search(sent):
                    sent_cited += 1
                else:
                    uncited.append(f"related_work[{gi}].S{si+1}: 论断句未挂引用：{sent[:40]}…")
    report["violations"].extend(uncited[:50])

    # 贡献—证据锚点
    ce_total = len(contrib)
    ce_hit = sum(1 for c in contrib if (c.get("evidence_anchor") or "").strip())
    for c in contrib:
        if not (c.get("evidence_anchor") or "").strip():
            report["violations"].append(f"贡献 {c.get('id','?')} 缺证据锚点")

    # 空白依据
    gap_grounded = bool(CITE_RE.search(gap)) if gap.strip() else None
    if gap_grounded is False:
        report["violations"].append("研究空白未引用已引文献支撑（应为由缺口推出）")

    # 空转铺垫
    boiler = []
    for name, text in [("background", bg), ("gap", gap)] + [(f"related_work[{i}]", g.get("text", "")) for i, g in enumerate(rw)]:
        low = text.lower()
        for bp in BOILERPLATE:
            if bp.lower() in low:
                boiler.append(f"{name}: 检出空转铺垫表述 '{bp}'")
    report["violations"].extend(boiler[:50])

    report["metrics"] = {
        "element_completeness": round(sum(elements.values()) / 4, 4),
        "claim_citation_rate": round(sent_cited / sent_total, 4) if sent_total else None,
        "contribution_evidence_rate": round(ce_hit / ce_total, 4) if ce_total else None,
        "gap_grounded": gap_grounded,
        "boilerplate_count": len(boiler),
        "violation_count": len(report["violations"]),
    }
    report["checks"]["uncited_claims"] = uncited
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


_SELFTEST_RESULT = {"intro": {"background": "界面阻抗是瓶颈[1]。", "related_work": [{"group": "路线A", "text": "[1] 报道了改性方法，适用于高温工况。", "works": [1]}], "gap": "尽管 [1] 改善了电导率，其室温稳定性仍未解决；本文填补。", "contributions": [{"id": "C1", "text": "梯度结构", "evidence_anchor": "Fig.2"}]}}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

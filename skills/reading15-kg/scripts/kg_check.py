#!/usr/bin/env python3
"""知识图谱机械核验：引用完整性、证据绑定、别名冲突、词表合规、查询有效。

用法：
    python3 scripts/kg_check.py --result /app/output/result.json [--out report.json]

指标：
    referential_integrity_rate  关系两端实体存在的比例
    node_evidence_rate          实体带证据（paper_id+位置+snippet）的比例
    edge_evidence_rate          关系带证据的比例
    duplicate_suspects          规范化名称/别名跨 id 冲突数
    vocab_compliance_rate       实体类型与谓词命中受控词表的比例
    query_count                 查询数（需 ≥3，且答案 id 存在）
纯标准库，无第三方依赖。
"""
import argparse
import json
import re
import sys

ENTITY_TYPES = {"material", "method", "task", "metric", "researcher", "conclusion"}
PREDICATES = {"uses", "improves", "outperforms", "supports", "contradicts", "comparesWith", "measuredBy", "causes"}
STRENGTH = {"direct", "indirect"}


def norm(s):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (s or "").lower())


def has_evidence(ev_list):
    for ev in ev_list or []:
        if ev.get("paper_id") and (ev.get("snippet") or "").strip() and (ev.get("location") or {}):
            loc = ev.get("location") or {}
            if loc.get("page") or loc.get("para"):
                return True
    return False


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    entities = result.get("entities") or []
    relations = result.get("relations") or []
    queries = result.get("queries") or []

    ids = {e.get("id") for e in entities}
    bad_refs = [f"边 {i}: 端点不在实体集（{r.get('subject')}→{r.get('object')}）"
                for i, r in enumerate(relations) if r.get("subject") not in ids or r.get("object") not in ids]
    report["violations"].extend(bad_refs[:50])

    node_no_ev = [e.get("id", "?") for e in entities if not has_evidence(e.get("evidence"))]
    if node_no_ev:
        report["violations"].append(f"实体缺证据（疑似凭常识补全）：{node_no_ev[:30]}")
    edge_no_ev = [f"边 {i}（{r.get('subject')}→{r.get('object')}）" for i, r in enumerate(relations) if not has_evidence(r.get("evidence"))]
    if edge_no_ev:
        report["violations"].append(f"关系缺证据：{edge_no_ev[:30]}")

    # 别名/同名冲突：同一规范名映射到多个 id
    name2ids = {}
    for e in entities:
        keys = {norm(e.get("name"))} | {norm(a) for a in (e.get("aliases") or [])}
        for k in keys:
            if k:
                name2ids.setdefault(k, set()).add(e.get("id"))
    dup = {k: sorted(v) for k, v in name2ids.items() if len(v) > 1}
    for k, v in dup.items():
        report["violations"].append(f"别名/同名冲突：'{k}' 同时指向 {v}（应归一并写明依据，或确认为不同对象）")

    type_bad = [e.get("id", "?") for e in entities if e.get("type") not in ENTITY_TYPES]
    pred_bad = [f"边 {i}（{r.get('predicate')}）" for i, r in enumerate(relations) if r.get("predicate") not in PREDICATES]
    if type_bad:
        report["violations"].append(f"实体类型不在词表：{type_bad[:30]}")
    if pred_bad:
        report["violations"].append(f"谓词不在词表：{pred_bad[:30]}")

    strength_bad = [f"边 {i}（{r.get('evidence_strength')}）" for i, r in enumerate(relations)
                    if (r.get("evidence_strength") or "") not in STRENGTH]
    if strength_bad:
        report["violations"].append(f"evidence_strength 缺失或非法（须 direct|indirect）：{strength_bad[:30]}")

    endpoints = set()
    for r in relations:
        endpoints.add(r.get("subject"))
        endpoints.add(r.get("object"))
    isolated = [e.get("id") for e in entities if e.get("id") not in endpoints]
    if isolated:
        report["suspects"].append(f"孤立节点（不参与任何关系，请确认无遗漏关系或在 uncertainty 说明）：{isolated[:30]}")

    if len(queries) < 3:
        report["violations"].append(f"查询数不足（需 ≥3，实际 {len(queries)}）")
    for qi, q in enumerate(queries):
        for aid in (q.get("answer_entity_ids") or []):
            if aid not in ids:
                report["violations"].append(f"查询 {qi + 1}: 答案实体 '{aid}' 不存在")

    n_e, n_r = len(entities), len(relations)
    total_vocab = n_e + n_r
    report["metrics"] = {
        "referential_integrity_rate": round((n_r - len(bad_refs)) / n_r, 4) if n_r else None,
        "node_evidence_rate": round((n_e - len(node_no_ev)) / n_e, 4) if n_e else None,
        "edge_evidence_rate": round((n_r - len(edge_no_ev)) / n_r, 4) if n_r else None,
        "duplicate_suspects": len(dup),
        "vocab_compliance_rate": round((total_vocab - len(type_bad) - len(pred_bad)) / total_vocab, 4) if total_vocab else None,
        "strength_compliance_rate": round((n_r - len(strength_bad)) / n_r, 4) if n_r else None,
        "isolated_nodes": len(isolated),
        "query_count": len(queries),
        "entity_count": n_e,
        "relation_count": n_r,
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


_SELFTEST_RESULT = {"entities": [{"id": "E1", "name": "CPE", "type": "material", "aliases": [], "evidence": [{"paper_id": "p1", "location": {"page": 1, "para": "P2"}, "snippet": "CPE"}]}, {"id": "E2", "name": "PEO", "type": "material", "aliases": [], "evidence": [{"paper_id": "p1", "location": {"page": 1, "para": "P3"}, "snippet": "PEO"}]}], "relations": [{"subject": "E1", "predicate": "outperforms", "object": "E2", "qualifiers": {}, "evidence": [{"paper_id": "p1", "location": {"page": 4, "para": "P9"}, "snippet": "CPE outperforms PEO"}], "evidence_strength": "direct"}], "queries": [{"question": "q1", "answer_entity_ids": ["E1"], "answer_relation_ids": [0], "evidence": ["p1"]}, {"question": "q2", "answer_entity_ids": ["E2"], "answer_relation_ids": [], "evidence": []}, {"question": "q3", "answer_entity_ids": [], "answer_relation_ids": [], "evidence": []}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

#!/usr/bin/env python3
"""Independent statistical verification: cleaning, descriptives, CIs/effects and Holm.

python stats_check.py --result /app/output/result.json --outdir /app/output
The verifier reads the original source and cleaned table; it does not import analyze.py.
"""
import argparse, csv, hashlib, json, math, os, sqlite3, sys
from pathlib import Path
import numpy as np
from scipy import stats as sps


def close(a, b):
    try: return math.isclose(float(a), float(b), rel_tol=2e-3, abs_tol=1e-8)
    except (TypeError, ValueError): return False


def same_nullable(a, b):
    if isinstance(b, (list, tuple)):
        return isinstance(a, (list, tuple)) and len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    return (a is None and b is None) or close(a, b)


def sha256(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def numeric(raw):
    if raw is None or str(raw).strip() == "": return "missing", None
    try: value = float(raw)
    except (TypeError, ValueError): return "nonnumeric", None
    return ("valid", value) if math.isfinite(value) else ("nonfinite", None)


def read_source(spec):
    source = spec["data"]; suffix = Path(source).suffix.lower()
    if suffix in (".sqlite", ".db", ".sqlite3"):
        query = (spec.get("query") or "").strip().rstrip(";")
        if not query.lower().startswith(("select", "with")) or ";" in query:
            raise ValueError("invalid read-only query")
        con = sqlite3.connect(f"file:{Path(source).resolve()}?mode=ro", uri=True)
        try:
            cur = con.execute(query); names = [d[0] for d in cur.description]
            return [dict(zip(names, row)) for row in cur.fetchall()]
        finally: con.close()
    with open(source, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter="\t" if suffix in (".tsv", ".tab") else ","))


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f: return list(csv.DictReader(f))


def key(row): return json.dumps(row, ensure_ascii=False, sort_keys=True, default=str)


def values(rows, group, gc, vc):
    result = []
    for row in rows:
        if str(row.get(gc)) != str(group): continue
        status, value = numeric(row.get(vc))
        if status == "valid": result.append(value)
    return np.array(result, dtype=float)


def hedges(x, y):
    nx, ny = len(x), len(y)
    sp2 = ((nx - 1) * np.var(x, ddof=1) + (ny - 1) * np.var(y, ddof=1)) / (nx + ny - 2)
    return None if sp2 <= 0 else float((1 - 3 / (4 * (nx + ny) - 9)) * (np.mean(x) - np.mean(y)) / math.sqrt(sp2))


def verify_cleaning(spec, source_rows, cleaned_rows, quality):
    v = []
    seen, duplicates = set(), 0
    for row in source_rows:
        k = key(row)
        if k in seen: duplicates += 1
        seen.add(k)
    policy = spec.get("duplicate_policy", "keep")
    excluded = duplicates if policy == "exclude_exact_rows" else 0
    for field, actual in (("rows_input", len(source_rows)), ("exact_duplicate_extra_rows", duplicates),
                          ("duplicate_rows_excluded", excluded), ("rows_after_duplicate_policy", len(source_rows) - excluded)):
        if quality.get(field) != actual: v.append(f"清洗账 {field}={quality.get(field)}，复算为 {actual}")
    if quality.get("row_accounting_pass") is not True: v.append("row_accounting_pass 未通过")
    expected_keys = [key(r) for r in source_rows]
    if policy == "exclude_exact_rows":
        seen = set(); expected_keys = []
        for row in source_rows:
            k = key(row)
            if k not in seen: expected_keys.append(k)
            seen.add(k)
    if [key(r) for r in cleaned_rows] != expected_keys: v.append("cleaned.csv 与声明的重复处理规则不一致")
    vc = spec.get("value_column")
    if vc:
        counts = {"missing": 0, "nonnumeric": 0, "nonfinite": 0, "valid": 0}; vals = []
        for row in source_rows:
            status, value = numeric(row.get(vc)); counts[status] += 1
            if status == "valid": vals.append(value)
        field = next((f for f in quality.get("fields", []) if f.get("field") == vc), None)
        if not field: v.append("quality.json 缺值字段质量记录")
        else:
            for name, actual in counts.items():
                if field.get(name) != actual: v.append(f"质量字段 {vc}/{name}={field.get(name)}，复算为 {actual}")
            if vals:
                arr = np.array(vals); q1, q3 = np.percentile(arr, [25, 75]); iqr = q3 - q1
                lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                actual = int(np.sum((arr < lo) | (arr > hi)))
                if field.get("iqr_outlier_n") != actual: v.append("IQR 异常值数量与复算不符")
                if field.get("outlier_policy") != "flag_only_not_automatically_removed": v.append("异常值必须仅标记，不得静默删除")
    return v


def verify_descriptives(groups, rows, gc, vc, alpha):
    v = []
    for group in groups:
        x = values(rows, group.get("name"), gc, vc); n = len(x)
        if n == 0:
            v.append(f"组 {group.get('name')} 无有效值"); continue
        mean = float(np.mean(x)); sd = float(np.std(x, ddof=1)) if n > 1 else 0.0; sem = sd / math.sqrt(n)
        for field, actual in (("n", n), ("mean", mean), ("sd", sd), ("sem", sem), ("median", float(np.median(x)))):
            if field in group and not close(group[field], actual): v.append(f"组 {group['name']} {field} 与复算不符")
        if n > 1:
            crit = sps.t.ppf(1 - alpha / 2, n - 1); expected = [mean - crit * sem, mean + crit * sem]
            ci = group.get("ci95")
            if not ci or len(ci) != 2 or not all(close(a, b) for a, b in zip(ci, expected)):
                v.append(f"组 {group['name']} CI 与复算不符")
    return v


def verify_test(test, rows, spec):
    v = []; method = test.get("method"); gc, vc = spec.get("group_column"), spec.get("value_column")
    groups = [str(g) for g in test.get("groups") or spec.get("groups") or []]
    alpha = float(spec.get("alpha", 0.05))
    if test.get("status") == "partial":
        if not test.get("reason"): v.append("partial 检验缺原因")
        if test.get("p") is not None: v.append("不可计算的 partial 检验不得伪造 p 值")
        return v
    if test.get("p") is None or not 0 <= float(test["p"]) <= 1: v.append("完整检验缺合法 p 值")
    if test.get("statistic") is None: v.append("完整检验缺统计量")
    if test.get("effect_size") is None: v.append("完整检验缺效应量")
    if method in ("welch_anova", "welch_anova_test"):
        return v + ["Welch ANOVA 未获支持，不得按普通 ANOVA 验收"]
    if method in ("welch_t", "student_t"):
        if len(groups) != 2: return v + ["两组检验组数错误"]
        x, y = [values(rows, g, gc, vc) for g in groups]
        result = sps.ttest_ind(x, y, equal_var=method == "student_t")
        estimate = float(np.mean(x) - np.mean(y)); nx, ny = len(x), len(y)
        vx, vy = np.var(x, ddof=1), np.var(y, ddof=1)
        if method == "welch_t":
            se = math.sqrt(vx / nx + vy / ny)
            df = (vx / nx + vy / ny) ** 2 / ((vx / nx) ** 2 / (nx - 1) + (vy / ny) ** 2 / (ny - 1))
        else:
            sp2 = ((nx - 1) * vx + (ny - 1) * vy) / (nx + ny - 2)
            se = math.sqrt(sp2 * (1 / nx + 1 / ny)); df = nx + ny - 2
        crit = sps.t.ppf(1 - alpha / 2, df); ci = [estimate - crit * se, estimate + crit * se]
        for field, actual in (("statistic", result.statistic), ("p", result.pvalue), ("df", df),
                              ("estimate", estimate), ("effect_size", hedges(x, y))):
            if not same_nullable(test.get(field), actual): v.append(f"{method} {field} 与复算不符")
        if not test.get("ci95") or not all(close(a, b) for a, b in zip(test["ci95"], ci)): v.append(f"{method} 检验级 CI 与复算不符")
    elif method == "paired_t":
        pair_col = spec.get("pair_column")
        if not pair_col: return v + ["配对检验缺 pair_column"]
        pairs = {}
        for row in rows:
            status, value = numeric(row.get(vc))
            if status != "valid" or str(row.get(gc)) not in groups: continue
            k = (str(row.get(pair_col)), str(row.get(gc)))
            if k in pairs: v.append(f"重复 pair_id/condition：{k}"); continue
            pairs[k] = value
        common = sorted({pid for pid, _ in pairs if (pid, groups[0]) in pairs and (pid, groups[1]) in pairs})
        x = np.array([pairs[(pid, groups[0])] for pid in common]); y = np.array([pairs[(pid, groups[1])] for pid in common]); d = x - y
        result = sps.ttest_rel(x, y); n = len(d); mean = float(np.mean(d)); sd = float(np.std(d, ddof=1)); sem = sd / math.sqrt(n)
        crit = sps.t.ppf(1 - alpha / 2, n - 1); ci = [mean - crit * sem, mean + crit * sem]
        for field, actual in (("n_pairs", n), ("statistic", result.statistic), ("p", result.pvalue), ("df", n - 1),
                              ("estimate", mean), ("effect_size", mean / sd)):
            if not same_nullable(test.get(field), actual): v.append(f"paired_t {field} 与复算不符")
        if not test.get("ci95") or not all(close(a, b) for a, b in zip(test["ci95"], ci)): v.append("paired_t 检验级 CI 与复算不符")
    elif method == "mann_whitney":
        x, y = [values(rows, g, gc, vc) for g in groups]; result = sps.mannwhitneyu(x, y, alternative="two-sided")
        effect = 2 * result.statistic / (len(x) * len(y)) - 1
        for field, actual in (("statistic", result.statistic), ("p", result.pvalue), ("effect_size", effect)):
            if not close(test.get(field), actual): v.append(f"Mann–Whitney {field} 与复算不符")
    elif method == "anova":
        arrays = [values(rows, g, gc, vc) for g in groups]; result = sps.f_oneway(*arrays)
        allv = np.concatenate(arrays); grand = np.mean(allv)
        ssb = sum(len(x) * (np.mean(x) - grand) ** 2 for x in arrays); sst = np.sum((allv - grand) ** 2)
        for field, actual in (("statistic", result.statistic), ("p", result.pvalue),
                              ("df", [len(groups) - 1, len(allv) - len(groups)]), ("effect_size", ssb / sst)):
            if not same_nullable(test.get(field), actual): v.append(f"ANOVA {field} 与复算不符")
    elif method in ("chi_square", "chi2", "fisher"):
        table = np.array(test.get("table"), dtype=float)
        if method == "fisher":
            if table.shape != (2, 2): return v + ["Fisher 仅支持 2×2"]
            result = sps.fisher_exact(table)
            for field, actual in (("p", result.pvalue), ("effect_size", result.statistic)):
                if not close(test.get(field), actual): v.append(f"Fisher {field} 与复算不符")
        else:
            result = sps.chi2_contingency(table, correction=bool(spec.get("correction", False)))
            n = table.sum(); denom = n * min(table.shape[0] - 1, table.shape[1] - 1)
            for field, actual in (("statistic", result.statistic), ("p", result.pvalue), ("df", result.dof),
                                  ("effect_size", math.sqrt(result.statistic / denom))):
                if not close(test.get(field), actual): v.append(f"卡方 {field} 与复算不符")
    else:
        v.append(f"未支持的检验方法：{method}")
    return v


def verify_posthoc(posthoc, rows, spec, test):
    if not posthoc: return []
    if test.get("method") != "anova" or spec.get("multiple_comparison") != "holm":
        return ["存在 posthoc 但未预声明 ANOVA + Holm"]
    v = []; gc, vc = spec.get("group_column"), spec.get("value_column"); alpha = float(spec.get("alpha", 0.05))
    expected_pairs = [[test["groups"][i], test["groups"][j]] for i in range(len(test["groups"])) for j in range(i + 1, len(test["groups"]))]
    actual_pairs = [row.get("groups") for row in posthoc]
    if actual_pairs != expected_pairs: v.append("Holm 事后比较组对不完整或顺序不一致")
    valid = []
    for i, row in enumerate(posthoc):
        if i >= len(expected_pairs): break
        x, y = [values(rows, g, gc, vc) for g in expected_pairs[i]]
        result = sps.ttest_ind(x, y, equal_var=True)
        if not close(row.get("p_raw"), result.pvalue): v.append(f"事后比较 {expected_pairs[i]} 原始 p 值与复算不符")
        if not close(row.get("effect_size"), hedges(x, y)): v.append(f"事后比较 {expected_pairs[i]} 效应量与复算不符")
        valid.append(float(result.pvalue))
    order = sorted(range(len(valid)), key=lambda i: valid[i]); running = 0.0; adjusted = [None] * len(valid)
    for rank, i in enumerate(order):
        running = max(running, (len(valid) - rank) * valid[i]); adjusted[i] = min(1.0, running)
    for i, row in enumerate(posthoc[:len(adjusted)]):
        if not close(row.get("p_holm"), adjusted[i]): v.append(f"Holm 校正 p 值与复算不符：{row.get('groups')}")
        if row.get("holm_family_size") != len(valid): v.append("Holm family size 不正确")
        if row.get("significant_holm") != bool(adjusted[i] < alpha): v.append("Holm 显著性判定不正确")
    return v


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output"); ap.add_argument("--stats"); args = ap.parse_args()
    v, m = [], {}; resolve = lambda p: p if os.path.isabs(p) else os.path.join(args.outdir, p)
    try:
        result = json.load(open(resolve(args.result), encoding="utf-8"))
        stats_path = args.stats or result.get("stats") or "stats.json"
        doc = json.load(open(resolve(stats_path), encoding="utf-8"))
        spec = json.load(open(resolve(doc.get("analysis_spec") or "analysis_spec.json"), encoding="utf-8"))
        quality = json.load(open(resolve(doc.get("quality") or "quality.json"), encoding="utf-8"))
        run = json.load(open(resolve(doc.get("run") or "run.json"), encoding="utf-8"))
        source_rows = read_source(spec); cleaned_rows = read_csv(resolve(doc.get("data") or "cleaned.csv"))
        if run.get("source_sha256") != sha256(spec["data"]): v.append("原始数据哈希与 run.json 不符")
        expected_spec_hash = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
        if run.get("spec_sha256") != expected_spec_hash: v.append("分析规格哈希与 run.json 不符")
        v.extend(verify_cleaning(spec, source_rows, cleaned_rows, quality))
        gc, vc = spec.get("group_column"), spec.get("value_column"); alpha = float(spec.get("alpha", 0.05))
        test = doc.get("test") or {}; groups = doc.get("groups") or []
        if test.get("method") == "paired_t":
            # Group summaries are defined on matched observations, not all unpaired rows.
            pair_col = spec.get("pair_column"); pairs = {}
            for row in cleaned_rows:
                status, value = numeric(row.get(vc))
                if status == "valid": pairs[(str(row.get(pair_col)), str(row.get(gc)))] = value
            group_names = [g["name"] for g in groups]
            common = sorted({pid for pid, _ in pairs if all((pid, g) in pairs for g in group_names)})
            matched = [{gc: g, vc: pairs[(pid, g)]} for pid in common for g in group_names]
            v.extend(verify_descriptives(groups, matched, gc, vc, alpha))
        elif gc and vc:
            v.extend(verify_descriptives(groups, cleaned_rows, gc, vc, alpha))
        v.extend(verify_test(test, cleaned_rows, spec)); v.extend(verify_posthoc(doc.get("posthoc") or [], cleaned_rows, spec, test))
        if result.get("case_status") == "complete" and test.get("status") != "complete": v.append("result complete 与检验状态不一致")
        if result.get("case_status") == "partial" and test.get("status") == "complete": v.append("检验完整但 result 错标 partial")
        m.update({"groups": len(groups), "posthoc_rows": len(doc.get("posthoc") or []), "violation_count": len(v)})
    except Exception as exc:
        v.append(f"复核输入或计算失败：{exc}"); m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:25]}, ensure_ascii=False, indent=2))
    return 0 if not v else 1


if __name__ == "__main__": sys.exit(main())

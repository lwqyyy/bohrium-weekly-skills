#!/usr/bin/env python3
"""Specification-driven statistical analysis with cleaning accountability.

python analyze.py --spec /app/work/analysis_spec.json --outdir /app/output
python analyze.py --self-test

Supported methods: welch_t, student_t, paired_t, mann_whitney, anova (with optional
Holm post-hoc), chi_square and fisher (2x2). Welch ANOVA is rejected explicitly rather
than silently routed to ordinary ANOVA. Dependencies: numpy/scipy; SQLite is read-only.
"""
import argparse, csv, datetime, hashlib, json, math, os, shutil, sqlite3, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from scipy import stats as sps


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean_number(x):
    x = float(x)
    return x if math.isfinite(x) else None


def numeric_value(raw):
    if raw is None or str(raw).strip() == "":
        return "missing", None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return "nonnumeric", None
    if not math.isfinite(value):
        return "nonfinite", None
    return "valid", value


def read_source(spec):
    source = spec["data"]
    suffix = Path(source).suffix.lower()
    if suffix in (".sqlite", ".db", ".sqlite3"):
        query = (spec.get("query") or "").strip().rstrip(";")
        if not query or not query.lstrip().lower().startswith(("select", "with")) or ";" in query:
            raise ValueError("SQLite requires one read-only SELECT/WITH query")
        con = sqlite3.connect(f"file:{Path(source).resolve()}?mode=ro", uri=True)
        try:
            cursor = con.execute(query)
            names = [d[0] for d in cursor.description]
            return [dict(zip(names, row)) for row in cursor.fetchall()]
        finally:
            con.close()
    delimiter = "\t" if suffix in (".tsv", ".tab") else ","
    with open(source, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def row_key(row):
    return json.dumps(row, ensure_ascii=False, sort_keys=True, default=str)


def clean_rows(rows, policy):
    seen, kept, duplicates = set(), [], 0
    for row in rows:
        key = row_key(row)
        if key in seen:
            duplicates += 1
            if policy == "exclude_exact_rows":
                continue
        seen.add(key); kept.append(row)
    if policy not in ("keep", "exclude_exact_rows"):
        raise ValueError("duplicate_policy must be keep or exclude_exact_rows")
    return kept, duplicates


def quality_report(rows, kept, duplicates, spec):
    fields = sorted({key for row in rows for key in row})
    vc = spec.get("value_column")
    field_rows = []
    for field in fields:
        counts = {"missing": 0, "nonnumeric": 0, "nonfinite": 0, "valid": 0}
        values = []
        for row in rows:
            status, value = numeric_value(row.get(field))
            counts[status] += 1
            if status == "valid": values.append(value)
        item = {"field": field, **counts}
        if field == vc and values:
            arr = np.array(values, dtype=float)
            q1, med, q3 = np.percentile(arr, [25, 50, 75]); iqr = q3 - q1
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            item.update({"median": clean_number(med), "q1": clean_number(q1), "q3": clean_number(q3),
                         "iqr": clean_number(iqr), "outlier_low_fence": clean_number(lo),
                         "outlier_high_fence": clean_number(hi),
                         "iqr_outlier_n": int(np.sum((arr < lo) | (arr > hi))),
                         "outlier_policy": "flag_only_not_automatically_removed"})
        field_rows.append(item)
    return {"rows_input": len(rows), "rows_after_duplicate_policy": len(kept),
            "exact_duplicate_extra_rows": duplicates,
            "duplicate_rows_excluded": duplicates if spec.get("duplicate_policy", "keep") == "exclude_exact_rows" else 0,
            "duplicate_policy": spec.get("duplicate_policy", "keep"), "fields": field_rows,
            "row_accounting_pass": len(kept) == len(rows) - (duplicates if spec.get("duplicate_policy", "keep") == "exclude_exact_rows" else 0)}


def group_descriptives(rows, groups, gc, vc, alpha):
    result = []
    for name in groups:
        values = np.array([float(r[vc]) for r in rows if str(r.get(gc)) == name], dtype=float)
        n = len(values)
        item = {"name": str(name), "n": n}
        if n:
            mean = float(np.mean(values)); sd = float(np.std(values, ddof=1)) if n > 1 else 0.0
            sem = sd / math.sqrt(n); item.update({"mean": mean, "sd": sd, "sem": sem,
                                                   "median": float(np.median(values))})
            if n > 1:
                crit = float(sps.t.ppf(1 - alpha / 2, n - 1))
                item["ci95"] = [mean - crit * sem, mean + crit * sem]
            else:
                item["ci95"] = [None, None]
        result.append(item)
    return result


def holm(rows):
    valid = [i for i, row in enumerate(rows) if row.get("p_raw") is not None]
    ordered = sorted(valid, key=lambda i: rows[i]["p_raw"])
    running, previous = 0.0, 0.0
    for rank, i in enumerate(ordered):
        previous = max(previous, (len(ordered) - rank) * rows[i]["p_raw"])
        rows[i]["p_holm"] = min(1.0, previous)
    for row in rows:
        row["holm_family_size"] = len(ordered)
        row["significant_holm"] = bool(row.get("p_holm") is not None and row["p_holm"] < row["alpha"])
    return rows


def independent_analysis(spec, rows, groups, gc, vc, alpha):
    method = spec["method"]
    arrays = [np.array([float(r[vc]) for r in rows if str(r.get(gc)) == g], dtype=float) for g in groups]
    x, y = arrays
    n1, n2 = len(x), len(y)
    test = {"method": method, "groups": [str(g) for g in groups], "alpha": alpha,
            "alternative": "two-sided", "effect_type": "hedges_g"}
    if n1 < 2 or n2 < 2:
        return dict(test, status="partial", reason="insufficient group n", p=None, statistic=None,
                    df=None, effect_size=None, estimate=None, ci95=None)
    v1, v2 = float(np.var(x, ddof=1)), float(np.var(y, ddof=1))
    estimate = float(np.mean(x) - np.mean(y))
    sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
    effect = None if sp2 <= 0 else float((1 - 3 / (4 * (n1 + n2) - 9)) * estimate / math.sqrt(sp2))
    if method == "welch_t":
        result = sps.ttest_ind(x, y, equal_var=False)
        se = math.sqrt(v1 / n1 + v2 / n2)
        denominator = (v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1)
        df = (v1 / n1 + v2 / n2) ** 2 / denominator if denominator > 0 else None
    else:
        result = sps.ttest_ind(x, y, equal_var=True)
        se = math.sqrt(sp2 * (1 / n1 + 1 / n2)); df = n1 + n2 - 2
    if se == 0 or df is None or not math.isfinite(float(result.pvalue)):
        return dict(test, status="partial", reason="zero variance or undefined test", p=None,
                    statistic=None, df=df, effect_size=effect, estimate=estimate, ci95=None)
    crit = float(sps.t.ppf(1 - alpha / 2, df))
    test.update({"status": "complete", "estimate": estimate, "statistic": clean_number(result.statistic),
                 "statistic_type": "t", "df": clean_number(df), "p": clean_number(result.pvalue),
                 "effect_size": effect, "ci95": [estimate - crit * se, estimate + crit * se],
                 "effect_definition": "pooled-SD Hedges g; positive means first minus second"})
    return test


def paired_analysis(spec, rows, groups, gc, vc, pair_col, alpha):
    pairs = {}
    duplicates = []
    for row in rows:
        pid = str(row.get(pair_col))
        key = (pid, str(row.get(gc)))
        if key in pairs: duplicates.append({"pair_id": pid, "group": key[1]})
        pairs[key] = float(row[vc])
    if duplicates:
        raise ValueError(f"duplicate pair_id/condition rows: {duplicates[:3]}")
    common = sorted({pid for pid, _ in pairs if (pid, str(groups[0])) in pairs and (pid, str(groups[1])) in pairs})
    if len(common) < 2:
        return {"method": "paired_t", "status": "partial", "reason": "fewer than two complete pairs",
                "n_pairs": len(common), "p": None, "statistic": None, "df": None,
                "effect_size": None, "effect_type": "cohen_dz", "estimate": None, "ci95": None}
    x = np.array([pairs[(pid, str(groups[0]))] for pid in common])
    y = np.array([pairs[(pid, str(groups[1]))] for pid in common]); d = x - y
    n = len(d); mean = float(np.mean(d)); sd = float(np.std(d, ddof=1))
    if sd == 0:
        return {"method": "paired_t", "status": "partial", "reason": "zero variance of paired differences",
                "n_pairs": n, "p": None, "statistic": None, "df": n - 1, "effect_size": None,
                "effect_type": "cohen_dz", "estimate": mean, "ci95": None}
    result = sps.ttest_rel(x, y); sem = sd / math.sqrt(n); crit = float(sps.t.ppf(1 - alpha / 2, n - 1))
    matched = []
    for pid in common:
        matched.extend([{gc: str(groups[0]), vc: pairs[(pid, str(groups[0]))]},
                        {gc: str(groups[1]), vc: pairs[(pid, str(groups[1]))]}])
    return {"method": "paired_t", "status": "complete", "groups": [str(g) for g in groups],
            "n_pairs": n, "estimate": mean, "statistic": clean_number(result.statistic),
            "statistic_type": "t", "df": n - 1, "p": clean_number(result.pvalue),
            "effect_size": mean / sd, "effect_type": "cohen_dz",
            "ci95": [mean - crit * sem, mean + crit * sem], "matched_rows": matched,
            "effect_definition": "mean paired difference / sample SD of paired differences"}


def anova_analysis(spec, rows, groups, gc, vc, alpha):
    arrays = [np.array([float(r[vc]) for r in rows if str(r.get(gc)) == g], dtype=float) for g in groups]
    if any(len(x) < 2 for x in arrays):
        return {"method": "anova", "groups": [str(g) for g in groups], "status": "partial",
                "reason": "ANOVA requires at least two observations per group", "p": None,
                "statistic": None, "df": None, "effect_size": None, "effect_type": "eta_squared",
                "estimate": None, "ci95": None}, []
    result = sps.f_oneway(*arrays)
    all_values = np.concatenate(arrays); grand = float(np.mean(all_values))
    ssb = sum(len(x) * (float(np.mean(x)) - grand) ** 2 for x in arrays)
    sst = float(np.sum((all_values - grand) ** 2))
    if sst <= 0 or not math.isfinite(float(result.pvalue)):
        return {"method": "anova", "groups": [str(g) for g in groups], "status": "partial",
                "reason": "zero total variance or undefined ANOVA", "p": None, "statistic": None,
                "df": [len(groups) - 1, len(all_values) - len(groups)], "effect_size": None,
                "effect_type": "eta_squared", "estimate": None, "ci95": None}, []
    test = {"method": "anova", "groups": [str(g) for g in groups], "alpha": alpha,
            "status": "complete", "statistic": clean_number(result.statistic), "statistic_type": "f",
            "df": [len(groups) - 1, len(all_values) - len(groups)], "p": clean_number(result.pvalue),
            "effect_size": ssb / sst if sst > 0 else None, "effect_type": "eta_squared",
            "estimate": None, "ci95": None, "multiple_comparison": spec.get("multiple_comparison", "none")}
    posthoc = []
    if spec.get("multiple_comparison", "none") == "holm":
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                x, y = arrays[i], arrays[j]; nx, ny = len(x), len(y)
                vx, vy = float(np.var(x, ddof=1)), float(np.var(y, ddof=1))
                sp2 = ((nx - 1) * vx + (ny - 1) * vy) / (nx + ny - 2)
                pair = sps.ttest_ind(x, y, equal_var=True)
                estimate = float(np.mean(x) - np.mean(y))
                effect = None if sp2 <= 0 else (1 - 3 / (4 * (nx + ny) - 9)) * estimate / math.sqrt(sp2)
                posthoc.append({"groups": [str(groups[i]), str(groups[j])], "method": "student_t",
                                "estimate": estimate, "p_raw": clean_number(pair.pvalue),
                                "effect_size": effect, "effect_type": "hedges_g", "alpha": alpha})
        posthoc = holm(posthoc)
    return test, posthoc


def categorical_analysis(spec, rows):
    method = spec["method"]
    if spec.get("table") is not None:
        table = np.array(spec["table"], dtype=float)
    else:
        rc, cc = spec.get("row_column"), spec.get("column_column")
        if not rc or not cc: raise ValueError("categorical analysis needs table or row_column+column_column")
        levels_r = spec.get("row_levels") or sorted({str(r.get(rc)) for r in rows})
        levels_c = spec.get("column_levels") or sorted({str(r.get(cc)) for r in rows})
        table = np.array([[sum(1 for r in rows if str(r.get(rc)) == a and str(r.get(cc)) == b) for b in levels_c] for a in levels_r], dtype=float)
    if method == "fisher":
        if table.shape != (2, 2): raise ValueError("Fisher exact test requires a 2x2 table")
        result = sps.fisher_exact(table)
        return {"method": method, "table": table.tolist(), "status": "complete", "p": clean_number(result.pvalue),
                "statistic": clean_number(result.statistic), "statistic_type": "odds_ratio",
                "effect_size": clean_number(result.statistic), "effect_type": "odds_ratio", "estimate": None, "ci95": None}
    result = sps.chi2_contingency(table, correction=bool(spec.get("correction", False)))
    n = float(table.sum()); denom = n * min(table.shape[0] - 1, table.shape[1] - 1)
    return {"method": method, "table": table.tolist(), "status": "complete", "p": clean_number(result.pvalue),
            "statistic": clean_number(result.statistic), "statistic_type": "chi2", "df": int(result.dof),
            "effect_size": math.sqrt(result.statistic / denom) if denom > 0 else None,
            "effect_type": "cramers_v", "estimate": None, "ci95": None}


def execute(spec_path, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    method = str(spec.get("method") or "").lower().replace("-", "_").replace(" ", "_")
    spec["method"] = method
    if method in ("welch_anova", "welch_anova_test"):
        raise ValueError("Welch ANOVA is not supported; refusing to substitute ordinary ANOVA")
    rows = read_source(spec)
    kept, duplicates = clean_rows(rows, spec.get("duplicate_policy", "keep"))
    quality = quality_report(rows, kept, duplicates, spec)
    gc, vc = spec.get("group_column"), spec.get("value_column")
    alpha = float(spec.get("alpha", 0.05))
    if not 0 < alpha < 1: raise ValueError("alpha must be between 0 and 1")
    groups = [str(g) for g in spec.get("groups") or []]
    exclusions = {"missing_value": 0, "nonnumeric_value": 0, "nonfinite_value": 0,
                  "missing_group_or_pair": 0, "outside_declared_groups": 0}
    analysis_rows = []
    if method in ("welch_t", "student_t", "paired_t", "mann_whitney", "anova"):
        if not gc or not vc or len(groups) < 2: raise ValueError("group analysis needs group/value columns and groups")
        pair_col = spec.get("pair_column")
        if method == "paired_t" and not pair_col: raise ValueError("paired_t requires pair_column")
        for row in kept:
            status, value = numeric_value(row.get(vc))
            if status != "valid":
                exclusions[status + "_value"] += 1; continue
            if str(row.get(gc)) not in groups:
                exclusions["outside_declared_groups"] += 1; continue
            if not str(row.get(gc) or "").strip() or (method == "paired_t" and not str(row.get(pair_col) or "").strip()):
                exclusions["missing_group_or_pair"] += 1; continue
            item = dict(row); item[vc] = value; analysis_rows.append(item)
        matched_rows = None
        if method in ("welch_t", "student_t"):
            if len(groups) != 2: raise ValueError("two-group method requires exactly two groups")
            test = independent_analysis(spec, analysis_rows, groups, gc, vc, alpha)
        elif method == "paired_t":
            if len(groups) != 2: raise ValueError("paired_t requires exactly two conditions")
            test = paired_analysis(spec, analysis_rows, groups, gc, vc, pair_col, alpha)
            matched_rows = test.pop("matched_rows", None)
        elif method == "mann_whitney":
            if len(groups) != 2: raise ValueError("Mann–Whitney requires exactly two groups")
            x = np.array([r[vc] for r in analysis_rows if str(r[gc]) == groups[0]])
            y = np.array([r[vc] for r in analysis_rows if str(r[gc]) == groups[1]])
            if len(x) < 1 or len(y) < 1:
                test = {"method": method, "groups": groups, "status": "partial", "reason": "empty group",
                        "p": None, "statistic": None, "effect_size": None, "effect_type": "rank_biserial",
                        "estimate": None, "ci95": None}
            else:
                result = sps.mannwhitneyu(x, y, alternative="two-sided")
                test = {"method": method, "groups": groups, "status": "complete", "p": clean_number(result.pvalue),
                        "statistic": clean_number(result.statistic), "statistic_type": "u",
                        "effect_size": float(2 * result.statistic / (len(x) * len(y)) - 1),
                        "effect_type": "rank_biserial", "estimate": None, "ci95": None,
                        "note": "rank-biserial effect CI is not fabricated"}
        else:
            if len(groups) < 3: raise ValueError("ANOVA requires at least three groups")
            test, posthoc = anova_analysis(spec, analysis_rows, groups, gc, vc, alpha)
        if matched_rows is not None:
            analysis_rows = matched_rows
        group_stats = group_descriptives(analysis_rows, groups, gc, vc, alpha)
        posthoc = locals().get("posthoc", [])
    elif method in ("chi_square", "chi2", "fisher"):
        test = categorical_analysis(spec, kept); group_stats = []; posthoc = []
    else:
        raise ValueError(f"unsupported method: {method}")
    exclusions["analysis_rows"] = len(analysis_rows) if analysis_rows else len(kept)
    exclusions["input_after_duplicate_policy"] = len(kept)
    with open(out / "cleaned.csv", "w", newline="", encoding="utf-8") as f:
        fields = sorted({k for row in kept for k in row})
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(kept)
    stats_doc = {"data": "cleaned.csv", "group_column": gc, "value_column": vc, "groups": group_stats,
                 "test": test, "posthoc": posthoc, "method_predeclared": True,
                 "quality": "quality.json", "analysis_spec": "analysis_spec.json", "run": "run.json"}
    write_json(out / "stats.json", stats_doc); write_json(out / "quality.json", quality)
    write_json(out / "analysis_spec.json", spec)
    complete = test.get("status") == "complete"
    run = {"source": spec["data"], "source_sha256": sha256(spec["data"]),
           "spec_sha256": hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest(),
           "python": sys.version, "scipy": __import__("scipy").__version__, "numpy": np.__version__,
           "seed": spec.get("seed"), "status": "complete" if complete else "partial", "exclusions": exclusions,
           "utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    write_json(out / "run.json", run)
    report = ["# Statistical analysis", "", f"Method: **{method}**; status: **{run['status']}**.", "",
              f"Rows input: {len(rows)}; after duplicate policy: {len(kept)}; exact duplicate extras: {duplicates}.",
              "IQR outliers are flagged only and are not automatically removed.", "", "## Test", "", "```json",
              json.dumps(test, ensure_ascii=False, indent=2), "```"]
    if posthoc:
        report += ["", "## Holm post-hoc", "", "```json", json.dumps(posthoc, ensure_ascii=False, indent=2), "```"]
    (out / "stats_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    result = {"case_id": spec.get("case_id", "analysis"), "case_status": "complete" if complete else "partial",
              "status": "complete" if complete else "partial", "stats": "stats.json", "quality": "quality.json",
              "run": "run.json", "analysis_spec": "analysis_spec.json", "report": "stats_report.md",
              "sources": [spec["data"]], "uncertainty": None if complete else test.get("reason"),
              "change_log": ["Executed declared cleaning and statistical analysis from source data"]}
    write_json(out / "result.json", result)
    print(json.dumps({"status": result["case_status"], "stats": str(out / "stats.json"),
                      "posthoc_rows": len(posthoc)}, ensure_ascii=False))
    return 0 if complete else 1


def self_test():
    root = Path(tempfile.mkdtemp(prefix="stats-v5-")); checker = Path(__file__).with_name("stats_check.py")
    results = {}
    def run_case(name, rows, spec):
        directory = root / name; directory.mkdir(); source = directory / "source.csv"
        fields = sorted({k for row in rows for k in row})
        with open(source, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
        full = dict(spec, data=str(source), case_id=name)
        path = directory / "spec.json"; write_json(path, full)
        out = directory / "output"
        proc = subprocess.run([sys.executable, __file__, "--spec", str(path), "--outdir", str(out)], capture_output=True, text=True)
        return directory, out, proc
    def check(out):
        return subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    independent = [{"group": g, "value": v} for g, vals in (("A", [1, 2, 3, 4]), ("B", [2, 4, 6, 8])) for v in vals]
    messy = independent + [{"group": "A", "value": ""}, {"group": "A", "value": "bad"}, {"group": "A", "value": "inf"}, independent[0]]
    for method in ("welch_t", "student_t"):
        directory, out, proc = run_case(method, messy, {"method": method, "group_column": "group", "value_column": "value",
                                                        "groups": ["A", "B"], "duplicate_policy": "exclude_exact_rows"})
        assert proc.returncode == 0, proc.stderr + proc.stdout
        verified = check(out); assert verified.returncode == 0, verified.stdout
        results[method + "_cleaning_ci_effect"] = "PASS"
    stats_path = out / "stats.json"; stats_doc = json.loads(stats_path.read_text()); stats_doc["test"]["ci95"] = [100, 101]
    write_json(stats_path, stats_doc); rejected = check(out); assert rejected.returncode != 0 and "CI" in rejected.stdout
    results["tampered_ci_rejected"] = "PASS"
    paired = []
    for i, (a, b) in enumerate(((1, 2), (2, 4), (3, 5), (4, 7)), 1):
        paired += [{"id": i, "condition": "pre", "value": a}, {"id": i, "condition": "post", "value": b}]
    _, out, proc = run_case("paired", paired, {"method": "paired_t", "group_column": "condition", "value_column": "value",
                                               "pair_column": "id", "groups": ["pre", "post"]})
    assert proc.returncode == 0 and check(out).returncode == 0
    results["paired_dz_ci"] = "PASS"
    _, out, proc = run_case("paired_duplicate", paired + [paired[0]], {"method": "paired_t", "group_column": "condition",
                                                                       "value_column": "value", "pair_column": "id", "groups": ["pre", "post"]})
    assert proc.returncode != 0 and "duplicate pair_id" in proc.stderr
    results["duplicate_pair_rejected"] = "PASS"
    multi = [{"group": g, "value": v} for g, vals in (("A", [1, 2, 3, 4]), ("B", [2, 4, 6, 8]), ("C", [3, 6, 9, 12])) for v in vals]
    _, out, proc = run_case("anova", multi, {"method": "anova", "group_column": "group", "value_column": "value",
                                             "groups": ["A", "B", "C"], "multiple_comparison": "holm"})
    assert proc.returncode == 0 and check(out).returncode == 0
    results["anova_holm"] = "PASS"
    stats_doc = json.loads((out / "stats.json").read_text()); stats_doc["posthoc"][0]["p_holm"] = 0.99
    write_json(out / "stats.json", stats_doc); rejected = check(out); assert rejected.returncode != 0 and "Holm" in rejected.stdout
    results["tampered_holm_rejected"] = "PASS"
    _, out, proc = run_case("welch_anova", multi, {"method": "welch_anova", "group_column": "group", "value_column": "value",
                                                   "groups": ["A", "B", "C"]})
    assert proc.returncode != 0 and "refusing to substitute" in proc.stderr
    results["welch_anova_not_misrouted"] = "PASS"
    constant = [{"group": g, "value": v} for g, val in (("A", 1), ("B", 2)) for v in [val] * 4]
    _, out, proc = run_case("zero_variance", constant, {"method": "welch_t", "group_column": "group", "value_column": "value",
                                                        "groups": ["A", "B"]})
    result = json.loads((out / "result.json").read_text()); assert proc.returncode == 1 and result["case_status"] == "partial"
    results["zero_variance_partial"] = "PASS"
    for method in ("chi_square", "fisher"):
        categorical_rows = ([{"outcome": "yes" if i < 7 else "no", "treatment": "A"} for i in range(10)] +
                            [{"outcome": "yes" if i < 4 else "no", "treatment": "B"} for i in range(10)])
        _, out, proc = run_case(method, categorical_rows, {"method": method, "row_column": "treatment", "column_column": "outcome"})
        assert proc.returncode == 0 and check(out).returncode == 0, proc.stderr + proc.stdout + check(out).stdout
        results[method + "_categorical"] = "PASS"
    print(json.dumps({"self_test": results, "workspace": str(root)}, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--spec"); ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--self-test", action="store_true"); args = ap.parse_args()
    if args.self_test: return self_test()
    if not args.spec: ap.error("--spec is required")
    return execute(args.spec, args.outdir)


if __name__ == "__main__":
    sys.exit(main())

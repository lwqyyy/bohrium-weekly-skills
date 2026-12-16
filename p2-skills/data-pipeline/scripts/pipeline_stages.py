#!/usr/bin/env python3
"""Built-in ingest/clean/analyze/visualize/report stages for run_pipeline.py.

Invoked by the runner with --spec, --step-id and --outdir. All paths in a step are
local inputs; SQLite uses URI mode=ro and an authorizer. No workflow framework.
"""
import argparse, csv, json, math, re, sqlite3
from decimal import Decimal
from pathlib import Path
import numpy as np
from scipy import stats as sps
import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams.update({"svg.fonttype": "none", "pdf.fonttype": 42, "axes.unicode_minus": False})
import matplotlib.pyplot as plt


def write_json(path, obj): Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def read_table(path, query=None):
    path = str(path); suffix = Path(path).suffix.lower()
    if suffix in (".sqlite", ".sqlite", ".db", ".sqlite3"):
        query = (query or "").strip().rstrip(";")
        if not query.lower().startswith(("select", "with")) or ";" in query: raise ValueError("SQLite requires one SELECT/WITH query")
        con = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
        con.set_authorizer(lambda action, *_: sqlite3.SQLITE_DENY if action in {
            sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE, sqlite3.SQLITE_ALTER_TABLE,
            sqlite3.SQLITE_DROP_TABLE, sqlite3.SQLITE_CREATE_TABLE, sqlite3.SQLITE_CREATE_INDEX,
            sqlite3.SQLITE_CREATE_VIEW, sqlite3.SQLITE_CREATE_TRIGGER, sqlite3.SQLITE_PRAGMA} else sqlite3.SQLITE_OK)
        try:
            cur = con.execute(query); names = [d[0] for d in cur.description]
            return [dict(zip(names, row)) for row in cur.fetchall()]
        finally: con.close()
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter="\t" if suffix in (".tsv", ".tab") else ","))


def write_table(path, rows):
    fields = sorted({k for row in rows for k in row})
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def number(value):
    if value is None or str(value).strip() == "": return None
    try:
        x = float(value); return x if math.isfinite(x) else None
    except (TypeError, ValueError): return None


def ingest(step, out):
    source = step.get("source") or step.get("data")
    if not source: raise ValueError("ingest requires source/data")
    rows = read_table(source, step.get("query"))
    if not rows: raise ValueError("ingest produced an empty table")
    mapping = step.get("fields") or {}
    if mapping:
        missing = [v for v in mapping.values() if v not in rows[0]]
        if missing: raise ValueError(f"source fields absent: {missing}")
        rows = [{canonical: row.get(source) for canonical, source in mapping.items()} for row in rows]
    for i, row in enumerate(rows, 1): row["_source_row"] = i
    write_table(out / "raw.csv", rows)
    write_json(out / "field-mapping.json", {"source": source, "query": step.get("query"), "fields": mapping,
                                             "rows_input": len(rows), "columns": sorted({k for r in rows for k in r})})


def clean(step, out):
    rows = read_table(out / "raw.csv"); input_n = len(rows)
    quality = {"rows_input": input_n, "nonnumeric": 0, "missing_excluded": 0, "duplicates_excluded": 0,
               "filters_excluded": 0, "outlier_policy": "flag_only"}
    for column in step.get("numeric_columns") or []:
        if column not in rows[0]: raise ValueError(f"missing column: {column}")
        for row in rows:
            value = number(row.get(column))
            if value is None and row.get(column) not in (None, ""): quality["nonnumeric"] += 1
            row[column] = value
    for conv in step.get("conversions") or []:
        column = conv["column"]
        if not conv.get("from") or not conv.get("to") or conv["from"] == conv["to"] and Decimal(str(conv.get("factor", 1))) != 1:
            raise ValueError("unit conversion requires explicit from/to and a consistent factor")
        factor = Decimal(str(conv.get("factor", 1)))
        for row in rows:
            value = number(row.get(column))
            if value is not None: row[column] = float(Decimal(str(value)) * factor)
    duplicates = step.get("duplicates", "keep"); seen = set(); deduped = []
    for row in rows:
        key = json.dumps({k: v for k, v in row.items() if k != "_source_row"}, sort_keys=True, default=str)
        if key in seen:
            if duplicates == "fail": raise ValueError("exact duplicate under fail policy")
            if duplicates == "exclude_exact": quality["duplicates_excluded"] += 1; continue
        seen.add(key); deduped.append(row)
    if duplicates not in ("keep", "fail", "exclude_exact"): raise ValueError("invalid duplicate policy")
    rows = deduped
    required = step.get("required") or []
    missing_columns = [c for c in required if c not in rows[0]]
    if missing_columns: raise ValueError(f"missing required columns: {missing_columns}")
    missing_policy = step.get("missing", "exclude"); kept = []
    for row in rows:
        if any(number(row.get(c)) is None and c in (step.get("numeric_columns") or []) or not str(row.get(c) or "").strip() for c in required):
            quality["missing_excluded"] += 1
            if missing_policy == "fail": raise ValueError("missing value under fail policy")
            continue
        keep = True
        for filt in step.get("filters") or []:
            column, op, target = filt["column"], filt.get("op", "=="), filt.get("value")
            value = row.get(column); left, right = number(value), number(target)
            if left is not None and right is not None: value, target = left, right
            if value is None or value == "": keep = False
            elif op == "==": keep = value == target
            elif op == "!=": keep = value != target
            elif op == ">": keep = value > target
            elif op == ">=": keep = value >= target
            elif op == "<": keep = value < target
            elif op == "<=": keep = value <= target
            elif op == "in": keep = value in filt["value"]
            else: raise ValueError(f"unsupported filter: {op}")
            if not keep: break
        if keep: kept.append(row)
        else: quality["filters_excluded"] += 1
    rows = kept
    if not rows: raise ValueError("cleaning produced an empty table")
    quality.update({"rows_after": len(rows), "duplicate_policy": duplicates, "missing_policy": missing_policy,
                    "row_accounting_pass": input_n == len(rows) + quality["duplicates_excluded"] + quality["missing_excluded"] + quality["filters_excluded"]})
    if not quality["row_accounting_pass"]: raise ValueError("cleaning row accounting does not close")
    write_table(out / "cleaned.csv", rows); write_json(out / "quality.json", quality)


def add_result(results, rid, value, unit, method):
    results.append({"result_id": rid, "value": None if value is None else float(value), "unit": unit, "method": method, "source": "cleaned.csv"})


def group_arrays(rows, groups, gc, vc):
    if not gc or not vc or gc not in rows[0] or vc not in rows[0]: raise ValueError("group/value columns absent")
    arrays = []
    for group in groups:
        values = [number(r.get(vc)) for r in rows if str(r.get(gc)) == str(group)]
        arrays.append(np.array([x for x in values if x is not None], dtype=float))
    if any(len(x) == 0 for x in arrays): raise ValueError("analysis group has no valid values")
    return arrays


def analyze(step, out):
    rows = read_table(out / "cleaned.csv")
    if not rows: raise ValueError("empty cleaned table")
    method = step.get("method", "descriptive"); unit = step.get("unit", ""); results = []
    gc, vc = step.get("group_column"), step.get("value_column"); groups = [str(g) for g in step.get("groups") or []]
    alpha = float(step.get("alpha", .05))
    if method in ("descriptive", "welch_t", "student_t", "anova", "kruskal"):
        if not groups: groups = sorted({str(r.get(gc)) for r in rows})
        arrays = group_arrays(rows, groups, gc, vc)
        for name, values in zip(groups, arrays):
            n = len(values); mean = float(np.mean(values)); sd = float(np.std(values, ddof=1)) if n > 1 else None
            sem = sd / math.sqrt(n) if sd is not None else None
            for suffix, value in (("n", n), ("mean", mean), ("sd", sd), ("sem", sem)):
                add_result(results, f"{suffix}_{name}", value, unit if suffix != "n" else "count", method)
            if n > 1:
                crit = float(sps.t.ppf(1 - alpha / 2, n - 1))
                add_result(results, f"ci95_lower_{name}", mean - crit * sem, unit, method)
                add_result(results, f"ci95_upper_{name}", mean + crit * sem, unit, method)
        if method in ("welch_t", "student_t"):
            if len(arrays) != 2 or min(map(len, arrays)) < 2: raise ValueError("two-sample t requires two groups with n>=2")
            test = sps.ttest_ind(*arrays, equal_var=method == "student_t"); estimate = float(np.mean(arrays[0]) - np.mean(arrays[1]))
            nx, ny = map(len, arrays); vx, vy = np.var(arrays[0], ddof=1), np.var(arrays[1], ddof=1)
            sp2 = ((nx - 1) * vx + (ny - 1) * vy) / (nx + ny - 2)
            add_result(results, "test_p", test.pvalue, "probability", method); add_result(results, "test_statistic", test.statistic, "t", method)
            add_result(results, "mean_difference", estimate, unit, method)
            add_result(results, "hedges_g", (1 - 3 / (4 * (nx + ny) - 9)) * estimate / math.sqrt(sp2) if sp2 > 0 else None, "effect_size", method)
        elif method == "anova":
            if len(arrays) < 3: raise ValueError("ANOVA requires at least three groups")
            test = sps.f_oneway(*arrays); allv = np.concatenate(arrays); grand = np.mean(allv)
            ssb = sum(len(x) * (np.mean(x) - grand) ** 2 for x in arrays); sst = np.sum((allv - grand) ** 2)
            add_result(results, "test_p", test.pvalue, "probability", method); add_result(results, "test_statistic", test.statistic, "f", method)
            add_result(results, "eta_squared", ssb / sst if sst > 0 else None, "effect_size", method)
        elif method == "kruskal":
            if len(arrays) < 3: raise ValueError("Kruskal requires at least three groups")
            test = sps.kruskal(*arrays); n = sum(map(len, arrays)); k = len(arrays)
            add_result(results, "test_p", test.pvalue, "probability", method); add_result(results, "test_statistic", test.statistic, "H", method)
            add_result(results, "epsilon_squared", (test.statistic - k + 1) / (n - k), "effect_size", method)
    elif method == "paired_t":
        pair, condition = step.get("pair_column"), step.get("group_column")
        if not pair or not condition or len(groups) != 2: raise ValueError("paired_t requires pair_column and two conditions")
        pairs = {}
        for row in rows:
            key = (str(row.get(pair)), str(row.get(condition)))
            if key in pairs: raise ValueError(f"duplicate pair-condition: {key}")
            value = number(row.get(vc))
            if value is not None: pairs[key] = value
        common = sorted({pid for pid, _ in pairs if (pid, groups[0]) in pairs and (pid, groups[1]) in pairs})
        if len(common) < 2: raise ValueError("fewer than two complete pairs")
        x = np.array([pairs[(pid, groups[0])] for pid in common]); y = np.array([pairs[(pid, groups[1])] for pid in common]); d = x - y
        test = sps.ttest_rel(x, y); sd = np.std(d, ddof=1)
        for rid, value, unit_name in (("n_pairs", len(d), "count"), ("mean_difference", np.mean(d), unit),
                                      ("test_statistic", test.statistic, "t"), ("test_p", test.pvalue, "probability"),
                                      ("cohen_dz", np.mean(d) / sd if sd > 0 else None, "effect_size")):
            add_result(results, rid, value, unit_name, method)
    elif method in ("pearson", "spearman"):
        xf, yf = step.get("x"), step.get("y")
        pairs = [(number(r.get(xf)), number(r.get(yf))) for r in rows]; pairs = [(x, y) for x, y in pairs if x is not None and y is not None]
        if len(pairs) < 3: raise ValueError("correlation requires at least three complete pairs")
        x, y = np.array(pairs).T; test = sps.pearsonr(x, y) if method == "pearson" else sps.spearmanr(x, y)
        add_result(results, "n_pairs", len(x), "count", method); add_result(results, "correlation", test.statistic, "effect_size", method)
        add_result(results, "test_p", test.pvalue, "probability", method)
    else: raise ValueError(f"unsupported analysis method: {method}")
    write_json(out / "analysis-results.json", {"method": method, "groups": groups, "alpha": alpha, "results": results})


def visualize(step, out):
    rows = read_table(out / "cleaned.csv"); analysis = json.loads((out / "analysis-results.json").read_text())
    results = {r["result_id"]: r for r in analysis["results"]}; typ = step.get("type", "grouped_bar")
    fig, ax = plt.subplots(figsize=(float(step.get("width_mm", 90)) / 25.4, float(step.get("height_mm", 70)) / 25.4))
    gc, vc = step.get("group_column"), step.get("value_column"); figure_data = {"type": typ}
    if typ == "scatter":
        xf, yf = step.get("x"), step.get("y")
        points = [{"source_row": r.get("_source_row"), "x": number(r.get(xf)), "y": number(r.get(yf))} for r in rows]
        points = [p for p in points if p["x"] is not None and p["y"] is not None]
        ax.scatter([p["x"] for p in points], [p["y"] for p in points], s=25); figure_data["points"] = points
        ax.set_xlabel(step.get("xlabel", xf)); ax.set_ylabel(step.get("ylabel", yf))
    elif typ == "histogram":
        vals = [number(r.get(vc)) for r in rows]; vals = [x for x in vals if x is not None]
        counts, edges, _ = ax.hist(vals, bins=step.get("bins", 10)); figure_data.update({"values": vals, "counts": counts.astype(int).tolist(), "bin_edges": edges.tolist()})
        ax.set_xlabel(step.get("xlabel", vc)); ax.set_ylabel("Count")
    elif typ == "box":
        groups = step.get("groups") or analysis.get("groups"); arrays = [[number(r.get(vc)) for r in rows if str(r.get(gc)) == g and number(r.get(vc)) is not None] for g in groups]
        ax.boxplot(arrays, tick_labels=groups); figure_data["groups"] = [{"name": g, "values": vals} for g, vals in zip(groups, arrays)]
        ax.set_ylabel(step.get("ylabel", vc))
    elif typ == "grouped_bar":
        groups = step.get("groups") or analysis.get("groups"); means = [results[f"mean_{g}"]["value"] for g in groups]
        errors = None
        if step.get("error", "ci95") == "ci95" and all(f"ci95_lower_{g}" in results for g in groups):
            errors = [[means[i] - results[f"ci95_lower_{g}"]["value"] for i, g in enumerate(groups)],
                      [results[f"ci95_upper_{g}"]["value"] - means[i] for i, g in enumerate(groups)]]
        ax.bar(range(len(groups)), means, yerr=errors, capsize=3 if errors else 0); ax.set_xticks(range(len(groups)), groups)
        figure_data["groups"] = [{"name": g, "mean_result_id": f"mean_{g}", "mean": means[i],
                                  "ci95": [results.get(f"ci95_lower_{g}", {}).get("value"), results.get(f"ci95_upper_{g}", {}).get("value")]} for i, g in enumerate(groups)]
        ax.set_ylabel(step.get("ylabel", vc or "Mean"))
    else: raise ValueError(f"unsupported figure type: {typ}")
    fig.tight_layout(); fig.savefig(out / "figure.svg"); fig.savefig(out / "figure.png", dpi=int(step.get("dpi", 300))); plt.close(fig)
    write_json(out / "figure-data.json", figure_data)


def report(step, out):
    analysis = json.loads((out / "analysis-results.json").read_text()); results = {r["result_id"]: r for r in analysis["results"]}
    if step.get("template_path"): template = Path(step["template_path"]).read_text(encoding="utf-8")
    elif step.get("template"): template = step["template"]
    else: template = "# Analysis report\n\n" + "\n".join(f"- {rid}: {{{{{rid}}}}}" for rid in results)
    bindings = []
    def replace(match):
        rid = match.group(1).strip()
        if rid not in results: raise ValueError(f"unknown report result_id: {rid}")
        result = results[rid]; value = result["value"]; bindings.append({"result_id": rid, "value": value, "unit": result.get("unit")})
        return "NA" if value is None else str(value)
    text = re.sub(r"\{\{\s*([^{}]+?)\s*\}\}", replace, template)
    if re.search(r"\{\{[^{}]*\}\}", text): raise ValueError("unresolved report placeholder")
    (out / "report.md").write_text(text, encoding="utf-8"); write_json(out / "report_bindings.json", {"bindings": bindings})


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("kind"); ap.add_argument("--spec", required=True); ap.add_argument("--step-id", required=True); ap.add_argument("--outdir", required=True)
    args = ap.parse_args(); spec = json.loads(Path(args.spec).read_text(encoding="utf-8")); steps = spec.get("steps") or []
    if isinstance(steps, dict): steps = [dict(v, id=k) for k, v in steps.items()]
    step = next(s for s in steps if str(s.get("id") or s.get("kind")) == args.step_id)
    out = Path(args.outdir); out.mkdir(parents=True, exist_ok=True)
    {"ingest": ingest, "clean": clean, "analyze": analyze, "visualize": visualize, "report": report}[args.kind](step, out)
    print(json.dumps({"step": args.step_id, "status": "complete"}))


if __name__ == "__main__": main()

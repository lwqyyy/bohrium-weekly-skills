#!/usr/bin/env python3
"""多步骤流水线独立核验：五段产物、检查点哈希、上游关系与报告数字绑定。
用法：python3 scripts/pipeline_check.py --result /app/output/result.json [--outdir /app/output]
纯标准库。核验真实文件，不接受文字自述代替产物。"""
import argparse, csv, hashlib, json, math, os, re, sys
import numpy as np
from scipy import stats as sps

STAGES = ("ingest", "clean", "analyze", "visualize", "report")
DONE = {"complete", "completed", "skipped_verified"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def entries(x):
    if isinstance(x, dict):
        return [dict(v, id=k) if isinstance(v, dict) else {"id": k, "value": v} for k, v in x.items()]
    return x if isinstance(x, list) else []


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f: return list(csv.DictReader(f))


def number(value):
    if value is None or str(value).strip() == "": return None
    try:
        x = float(value); return x if math.isfinite(x) else None
    except (TypeError, ValueError): return None


def close(a, b):
    try: return math.isclose(float(a), float(b), rel_tol=2e-3, abs_tol=1e-8)
    except (TypeError, ValueError): return False


def verify_builtin(spec, outdir, analysis, violations):
    steps = entries(spec.get("steps")); by_kind = {str(s.get("kind") or s.get("id")): s for s in steps}
    if not any(s.get("builtin") for s in steps): return
    clean_step = by_kind.get("clean")
    if clean_step and os.path.exists(os.path.join(outdir, "raw.csv")):
        raw = read_csv(os.path.join(outdir, "raw.csv")); quality = json.load(open(os.path.join(outdir, "quality.json"), encoding="utf-8"))
        if quality.get("rows_input") != len(raw): violations.append("清洗 rows_input 与 raw.csv 不符")
        seen, duplicates = set(), 0
        for row in raw:
            key = json.dumps({k: v for k, v in row.items() if k != "_source_row"}, sort_keys=True)
            if key in seen: duplicates += 1
            seen.add(key)
        if quality.get("duplicates_excluded") != (duplicates if clean_step.get("duplicates") == "exclude_exact" else 0):
            violations.append("精确重复排除数与 raw.csv 复算不符")
    analyze_step = by_kind.get("analyze")
    if not analyze_step or not analyze_step.get("builtin") or not os.path.exists(os.path.join(outdir, "cleaned.csv")): return
    rows = read_csv(os.path.join(outdir, "cleaned.csv")); actual = {r.get("result_id"): r.get("value") for r in entries((analysis or {}).get("results"))}
    method = analyze_step.get("method", "descriptive"); expected = {}
    gc, vc = analyze_step.get("group_column"), analyze_step.get("value_column")
    groups = [str(g) for g in analyze_step.get("groups") or sorted({str(r.get(gc)) for r in rows})]
    alpha = float(analyze_step.get("alpha", .05))
    def arrays(): return [np.array([number(r.get(vc)) for r in rows if str(r.get(gc)) == g and number(r.get(vc)) is not None]) for g in groups]
    if method in ("descriptive", "welch_t", "student_t", "anova", "kruskal"):
        vals = arrays()
        for g, x in zip(groups, vals):
            n = len(x); mean = float(np.mean(x)); sd = float(np.std(x, ddof=1)) if n > 1 else None; sem = sd / math.sqrt(n) if sd is not None else None
            expected.update({f"n_{g}": n, f"mean_{g}": mean, f"sd_{g}": sd, f"sem_{g}": sem})
            if n > 1:
                crit = sps.t.ppf(1 - alpha / 2, n - 1); expected[f"ci95_lower_{g}"] = mean - crit * sem; expected[f"ci95_upper_{g}"] = mean + crit * sem
        if method in ("welch_t", "student_t"):
            test = sps.ttest_ind(*vals, equal_var=method == "student_t"); estimate = np.mean(vals[0]) - np.mean(vals[1]); nx, ny = map(len, vals)
            sp2 = ((nx - 1) * np.var(vals[0], ddof=1) + (ny - 1) * np.var(vals[1], ddof=1)) / (nx + ny - 2)
            expected.update({"test_p": test.pvalue, "test_statistic": test.statistic, "mean_difference": estimate,
                             "hedges_g": (1 - 3 / (4 * (nx + ny) - 9)) * estimate / math.sqrt(sp2) if sp2 > 0 else None})
        elif method == "anova":
            test = sps.f_oneway(*vals); allv = np.concatenate(vals); grand = np.mean(allv)
            ssb = sum(len(x) * (np.mean(x) - grand) ** 2 for x in vals); sst = np.sum((allv - grand) ** 2)
            expected.update({"test_p": test.pvalue, "test_statistic": test.statistic, "eta_squared": ssb / sst})
        elif method == "kruskal":
            test = sps.kruskal(*vals); n = sum(map(len, vals)); k = len(vals)
            expected.update({"test_p": test.pvalue, "test_statistic": test.statistic, "epsilon_squared": (test.statistic - k + 1) / (n - k)})
    elif method == "paired_t":
        pair = analyze_step.get("pair_column"); pairs = {}
        for row in rows:
            key = (str(row.get(pair)), str(row.get(gc))); value = number(row.get(vc))
            if key in pairs: violations.append(f"重复 pair-condition 未被拦截：{key}")
            if value is not None: pairs[key] = value
        common = sorted({pid for pid, _ in pairs if (pid, groups[0]) in pairs and (pid, groups[1]) in pairs})
        d = np.array([pairs[(pid, groups[0])] - pairs[(pid, groups[1])] for pid in common]); test = sps.ttest_1samp(d, 0); sd = np.std(d, ddof=1)
        expected.update({"n_pairs": len(d), "mean_difference": np.mean(d), "test_statistic": test.statistic, "test_p": test.pvalue,
                         "cohen_dz": np.mean(d) / sd if sd > 0 else None})
    elif method in ("pearson", "spearman"):
        xf, yf = analyze_step.get("x"), analyze_step.get("y"); pairs = [(number(r.get(xf)), number(r.get(yf))) for r in rows]
        pairs = [(x, y) for x, y in pairs if x is not None and y is not None]; x, y = np.array(pairs).T
        test = sps.pearsonr(x, y) if method == "pearson" else sps.spearmanr(x, y)
        expected.update({"n_pairs": len(x), "correlation": test.statistic, "test_p": test.pvalue})
    for rid, value in expected.items():
        if rid not in actual: violations.append(f"分析结果缺 {rid}")
        elif value is None:
            if actual[rid] is not None: violations.append(f"分析结果 {rid} 应为 null")
        elif not close(actual[rid], value): violations.append(f"分析结果 {rid} 与 cleaned.csv 复算不符")
    figure_step = by_kind.get("visualize"); figure_path = os.path.join(outdir, "figure-data.json")
    if figure_step and figure_step.get("builtin") and os.path.exists(figure_path):
        figure = json.load(open(figure_path, encoding="utf-8")); typ = figure_step.get("type", "grouped_bar")
        if typ == "grouped_bar":
            for group in figure.get("groups") or []:
                name = group.get("name"); rid = f"mean_{name}"
                if group.get("mean_result_id") != rid or not close(group.get("mean"), actual.get(rid)): violations.append("分组柱状图均值未绑定分析结果")
                ci = group.get("ci95") or [None, None]
                for value, suffix in zip(ci, ("ci95_lower", "ci95_upper")):
                    if value is not None and not close(value, actual.get(f"{suffix}_{name}")): violations.append("分组柱状图 CI 未绑定分析结果")
        elif typ == "scatter":
            xf, yf = figure_step.get("x"), figure_step.get("y")
            expected_points = [{"source_row": r.get("_source_row"), "x": number(r.get(xf)), "y": number(r.get(yf))} for r in rows]
            expected_points = [p for p in expected_points if p["x"] is not None and p["y"] is not None]
            if figure.get("points") != expected_points: violations.append("散点图数据与 cleaned.csv 不符")
        elif typ == "histogram":
            vals = [number(r.get(vc)) for r in rows]; vals = [x for x in vals if x is not None]; counts, edges = np.histogram(vals, bins=figure_step.get("bins", 10))
            if figure.get("values") != vals or figure.get("counts") != counts.astype(int).tolist() or not np.allclose(figure.get("bin_edges") or [], edges): violations.append("直方图与 cleaned.csv 复算不符")
        elif typ == "box":
            for group in figure.get("groups") or []:
                vals = [number(r.get(vc)) for r in rows if str(r.get(gc)) == group.get("name") and number(r.get(vc)) is not None]
                if group.get("values") != vals: violations.append("箱线图数据与 cleaned.csv 不符")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output")
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m = [], {}
    resolve = lambda p: p if os.path.isabs(p) else os.path.join(a.outdir, p)

    def load(name):
        p = os.path.join(a.outdir, name)
        if not os.path.exists(p):
            v.append(f"缺 {name}"); return None
        try:
            return json.load(open(p, encoding="utf-8"))
        except json.JSONDecodeError as e:
            v.append(f"{name} JSON 无效：{e}"); return None

    spec = load("pipeline_spec.json")
    state = load("state.json")
    analysis = load("analysis-results.json")
    bindings = load("report_bindings.json")
    run_log = load("run.json")
    if spec:
        kinds = {str(s.get("kind") or s.get("id", "")).lower() for s in entries(spec.get("steps"))}
        for stage in STAGES:
            if not any(stage in k for k in kinds):
                v.append(f"pipeline_spec 缺五段之一：{stage}")
    state_map = {}
    if state:
        state_steps = entries(state.get("steps"))
        for s in state_steps:
            state_map[s.get("id") or s.get("step")] = s
        for s in state_steps:
            sid = s.get("id") or s.get("step")
            if s.get("status") not in DONE:
                v.append(f"步骤 {sid} 状态为 {s.get('status')}，未完成")
            for field in ("input_hash", "spec_hash", "code_hash", "output_hash", "execution_id"):
                if not s.get(field):
                    v.append(f"步骤 {sid} 缺检查点字段 {field}")
            for up in s.get("upstream") or []:
                if up not in state_map:
                    v.append(f"步骤 {sid} 的上游 {up} 不存在")
            outputs = s.get("outputs") or []
            if isinstance(outputs, dict):
                outputs = [{"path": p, "sha256": h} for p, h in outputs.items()]
            for o in outputs:
                path = o.get("path") if isinstance(o, dict) else o
                full = resolve(path)
                if not os.path.exists(full):
                    v.append(f"步骤 {sid} 产物不存在：{path}"); continue
                expected = o.get("sha256") if isinstance(o, dict) else None
                if expected and sha256(full) != expected:
                    v.append(f"步骤 {sid} 产物哈希不符：{path}")
        m["checkpoint_steps"] = len(state_map)
    if run_log:
        runs = run_log.get("runs") or []
        if not runs:
            v.append("run.json 没有实际运行记录")
        else:
            last = runs[-1]
            if last.get("status") != "complete":
                v.append(f"最近一次运行状态为 {last.get('status')}")
            executed = set()
            for event in last.get("steps") or []:
                sid = event.get("id")
                executed.add(sid)
                if event.get("status") not in DONE or event.get("returncode", 0) != 0:
                    v.append(f"运行记录中步骤 {sid} 未成功：{event.get('status')}")
            if state_map and executed != set(state_map):
                v.append("最近一次运行记录的步骤与 state.json 不一致")
        m["actual_runs"] = len(runs)
    results = {str(x.get("result_id") or x.get("id")): x.get("value") for x in entries((analysis or {}).get("results"))}
    if spec:
        try: verify_builtin(spec, a.outdir, analysis, v)
        except Exception as exc: v.append(f"内置流水线复算失败：{exc}")
    if not results:
        v.append("analysis-results.json 未提供带 result_id 的结果")
    binds = entries(bindings)
    if bindings is not None and isinstance(bindings, dict) and "bindings" in bindings:
        binds = entries(bindings["bindings"])
    for b in binds:
        rid = str(b.get("result_id") or b.get("id"))
        value = b.get("value")
        if rid not in results:
            v.append(f"报告绑定引用不存在的 result_id：{rid}")
        elif value != results[rid]:
            v.append(f"报告绑定 {rid}={value} 与分析结果 {results[rid]} 不符")
    m["analysis_results"] = len(results)
    m["report_bindings"] = len(binds)
    report = os.path.join(a.outdir, "report.md")
    if not os.path.exists(report):
        v.append("缺 report.md")
    else:
        text = open(report, encoding="utf-8").read()
        unresolved = re.findall(r"\{\{\s*[^{}]+\s*\}\}", text)
        if unresolved:
            v.append(f"report.md 残留未解析占位符：{unresolved[:5]}")
        for b in binds:
            rid = str(b.get("result_id") or b.get("id"))
            if str(b.get("value")) not in text:
                v.append(f"report.md 未出现绑定值 {rid}={b.get('value')}")
    qpath = os.path.join(a.outdir, "quality.json")
    cpath = os.path.join(a.outdir, "cleaned.csv")
    if os.path.exists(qpath) and os.path.exists(cpath):
        q = json.load(open(qpath, encoding="utf-8"))
        with open(cpath, newline="", encoding="utf-8") as fh:
            n = max(0, len(list(csv.reader(fh))) - 1)
        if "rows_after" in q and q["rows_after"] != n:
            v.append(f"清洗账 rows_after={q['rows_after']} 与 cleaned.csv 实测 {n} 不符")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()

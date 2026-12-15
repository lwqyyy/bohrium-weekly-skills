#!/usr/bin/env python3
"""统计结果自动复核：从分析表重算组级 n/mean/SD/SEM/95%CI，并与 stats.json 比对。
用法：python3 scripts/stats_check.py --result /app/output/result.json [--outdir /app/output]
stats.json 需含 data、group_column、value_column、groups 与 test/inference。
纯标准库计算描述统计；CI 复算使用 scipy（不可用时明确跳过，不伪造通过）。"""
import argparse, csv, json, math, os, statistics, sys


def close(a, b):
    try:
        return math.isclose(float(a), float(b), rel_tol=2e-3, abs_tol=1e-8)
    except (TypeError, ValueError):
        return False


def verify_test(test, rows, gc, vc, groups):
    """Independently recompute common tests; unsupported methods must not claim full verification."""
    import numpy as np
    from scipy import stats as sps
    v = []
    order = test.get("groups") or [g.get("name") for g in groups]
    order = [str(x) for x in order]
    vals = []
    for name in order:
        xs = []
        for row in rows:
            if str(row.get(gc)) != name:
                continue
            try:
                x = float(row.get(vc))
                if math.isfinite(x):
                    xs.append(x)
            except (TypeError, ValueError):
                pass
        vals.append(np.array(xs, dtype=float))
    method = str(test.get("method") or test.get("name") or "").lower().replace("-", "_").replace(" ", "_")
    p_reported = test.get("p") if "p" in test else test.get("p_value")
    result = None
    df = None
    effect = None
    try:
        if "welch" in method and len(vals) == 2:
            result = sps.ttest_ind(vals[0], vals[1], equal_var=False)
            n1, n2 = len(vals[0]), len(vals[1])
            v1, v2 = np.var(vals[0], ddof=1), np.var(vals[1], ddof=1)
            df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
            sp = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2))
            if sp > 0:
                d = (np.mean(vals[0]) - np.mean(vals[1])) / sp
                effect = float((1 - 3 / (4 * (n1 + n2) - 9)) * d)
        elif ("student" in method or method in ("t", "t_test", "independent_t")) and len(vals) == 2:
            result = sps.ttest_ind(vals[0], vals[1], equal_var=True)
            df = len(vals[0]) + len(vals[1]) - 2
        elif "mann" in method and len(vals) == 2:
            result = sps.mannwhitneyu(vals[0], vals[1], alternative="two_sided")
            effect = float(2 * result.statistic / (len(vals[0]) * len(vals[1])) - 1)
        elif "paired" in method or ("wilcoxon" not in method and "ttest_rel" in method):
            result = sps.ttest_rel(vals[0], vals[1]); df = len(vals[0]) - 1
        elif "wilcoxon" in method and len(vals) == 2:
            result = sps.wilcoxon(vals[0], vals[1])
        elif "anova" in method and len(vals) >= 3:
            result = sps.f_oneway(*vals)
            df = [len(vals) - 1, sum(len(x) for x in vals) - len(vals)]
            allv = np.concatenate(vals); grand = np.mean(allv)
            ssb = sum(len(x) * (np.mean(x) - grand) ** 2 for x in vals)
            sst = np.sum((allv - grand) ** 2)
            effect = float(ssb / sst) if sst > 0 else None
        elif "kruskal" in method and len(vals) >= 3:
            result = sps.kruskal(*vals); df = len(vals) - 1
            n = sum(len(x) for x in vals)
            effect = float((result.statistic - len(vals) + 1) / (n - len(vals))) if n > len(vals) else None
        elif "chi" in method and test.get("table"):
            table = np.array(test["table"], dtype=float)
            result = sps.chi2_contingency(table, correction=bool(test.get("correction", False)))
            n = table.sum(); effect = float(math.sqrt(result.statistic / (n * min(table.shape[0] - 1, table.shape[1] - 1)))) if n else None
            df = result.dof
        elif "fisher" in method and test.get("table"):
            table = np.array(test["table"], dtype=float)
            if table.shape != (2, 2):
                v.append("Fisher 仅支持 2×2 表"); return v
            result = sps.fisher_exact(table)
        else:
            v.append(f"检验方法未被独立复算覆盖：{method}")
            return v
    except Exception as e:
        return [f"检验复算失败：{e}"]
    if p_reported is not None and not close(p_reported, result.pvalue):
        v.append(f"p 值 {p_reported} 与独立复算 {result.pvalue:.8g} 不符")
    if test.get("df") is not None and df is not None:
        reported_df = test["df"] if isinstance(test["df"], list) else [test["df"]]
        actual_df = df if isinstance(df, list) else [df]
        if len(reported_df) != len(actual_df) or any(not close(x, y) for x, y in zip(reported_df, actual_df)):
            v.append(f"自由度 {test['df']} 与独立复算 {df} 不符")
    stat_type = str(test.get("statistic_type") or "").lower()
    if test.get("statistic") is not None and (not stat_type or stat_type in ("t", "u", "f", "h", "chi2", "statistic")):
        if not close(test["statistic"], result.statistic):
            v.append(f"检验统计量 {test['statistic']} 与独立复算 {result.statistic:.8g} 不符")
    etype = str(test.get("effect_type") or test.get("effect_size_type") or "").lower().replace(" ", "_")
    supported = (("hedges" in etype and ("welch" in method or "student" in method)) or
                 ("rank" in etype and "mann" in method) or ("eta" in etype and "anova" in method) or
                 ("epsilon" in etype and "kruskal" in method) or ("cram" in etype and "chi" in method))
    if supported and effect is not None and test.get("effect_size") is not None:
        if not close(test["effect_size"], effect):
            v.append(f"效应量 {test['effect_size']} 与独立复算 {effect:.8g} 不符")
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stats", default=None)
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m, info = [], {}, []
    artifacts = r.get("artifacts", {})
    sp = a.stats or r.get("stats") or r.get("stats_file") or artifacts.get("stats")
    if not sp and os.path.exists(os.path.join(a.outdir, "stats.json")):
        sp = "stats.json"
    if not sp:
        v.append("缺机器可读 stats.json")
        print(json.dumps({"violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)
    resolve = lambda p: p if os.path.isabs(p) else os.path.join(a.outdir, p)
    try:
        s = json.load(open(resolve(sp), encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        v.append(f"stats.json 不可读：{e}")
        print(json.dumps({"violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)
    data_path = s.get("data") or r.get("analysis_table") or artifacts.get("analysis_table")
    gc, vc = s.get("group_column"), s.get("value_column")
    if not (data_path and gc and vc):
        v.append("stats.json 需声明 data、group_column、value_column")
        print(json.dumps({"violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)
    try:
        with open(resolve(data_path), newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    except FileNotFoundError as e:
        v.append(f"分析表不可读：{e}")
        print(json.dumps({"violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)
    try:
        from scipy.stats import t as student_t
    except ImportError:
        student_t = None
        info.append("scipy 不可用：跳过 CI 数值复算")
    groups = s.get("groups") or []
    if not groups:
        v.append("stats.json 未列出 groups")
    for g in groups:
        name = str(g.get("name"))
        vals = []
        for row in rows:
            if str(row.get(gc)) != name:
                continue
            try:
                vals.append(float(row.get(vc)))
            except (TypeError, ValueError):
                pass
        n = len(vals)
        m[f"group_{name}_n"] = n
        if n == 0:
            v.append(f"组 {name} 在分析表中无可用数值"); continue
        mean = statistics.mean(vals)
        sd = statistics.stdev(vals) if n > 1 else 0.0
        sem = sd / math.sqrt(n)
        for key, actual in (("n", n), ("mean", mean), ("sd", sd), ("sem", sem)):
            if key in g and not close(g[key], actual):
                v.append(f"组 {name} {key}={g[key]} 与重算 {actual:.8g} 不符")
        ci = g.get("ci95") or g.get("ci")
        if ci and len(ci) == 2:
            if not (ci[0] <= g.get("mean", mean) <= ci[1]):
                v.append(f"组 {name} 的 CI 不包含点估计")
            if student_t is not None and n > 1:
                crit = student_t.ppf(0.975, n - 1)
                expected = [mean - crit * sem, mean + crit * sem]
                if not (close(ci[0], expected[0]) and close(ci[1], expected[1])):
                    v.append(f"组 {name} ci95={ci} 与重算 {expected} 不符")
    test = s.get("test") or s.get("inference") or {}
    if not test:
        v.append("缺检验结果 test/inference")
    else:
        p = test.get("p") if "p" in test else test.get("p_value")
        if p is None:
            v.append("检验缺 p 值")
        elif not (0 <= float(p) <= 1):
            v.append(f"p 值越界：{p}")
        for key in ("statistic", "effect_size"):
            if key not in test:
                v.append(f"检验缺 {key}")
        df_reported = test.get("df")
        if df_reported is not None:
            df_values = df_reported if isinstance(df_reported, list) else [df_reported]
            if any(float(x) <= 0 for x in df_values):
                v.append("自由度必须为正")
        est = test.get("estimate")
        ci = test.get("ci95") or test.get("ci")
        if est is not None and ci and len(ci) == 2 and not (ci[0] <= est <= ci[1]):
            v.append("检验级 CI 不包含点估计")
        v.extend(verify_test(test, rows, gc, vc, groups))
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "info": info, "violations": v[:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()

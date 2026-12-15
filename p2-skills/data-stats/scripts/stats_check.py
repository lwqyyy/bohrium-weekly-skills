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
        if test.get("df") is not None and float(test["df"]) <= 0:
            v.append("自由度必须为正")
        est = test.get("estimate")
        ci = test.get("ci95") or test.get("ci")
        if est is not None and ci and len(ci) == 2 and not (ci[0] <= est <= ci[1]):
            v.append("检验级 CI 不包含点估计")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "info": info, "violations": v[:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()

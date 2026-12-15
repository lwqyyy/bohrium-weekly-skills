#!/usr/bin/env python3
"""数据清洗 v3 核验：结构/复现证据 + 从清洗表自动复算 metrics.json。
用法：python3 scripts/data_check.py --result /app/output/result.json [--outdir /app/output]
可选 --cleaned PATH --metrics PATH 覆盖自动定位。纯标准库。"""
import argparse, csv, json, os, sys

MISSING = {"", "NA", "N/A", "NaN", "null", "None"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--cleaned", default=None)
    ap.add_argument("--metrics", default=None)
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m = [], {}

    def resolve(p):
        return p if os.path.isabs(p) else os.path.join(a.outdir, p)

    for f in ("case_id", "status"):
        if f not in r:
            v.append(f"缺字段 {f}")
    steps = r.get("steps") or r.get("analysis") or r.get("operations")
    if not steps:
        v.append("缺少 steps/analysis：必须列出实际处理步骤")
    rep = r.get("reproducibility") or {}
    for f in ("code", "log"):
        if not (rep.get(f) or r.get(f) or r.get("artifacts", {}).get(f)):
            v.append(f"复现证据缺 {f}")
    if not any(k in r for k in ("anomalies", "missing_information", "uncertainty", "uncertainties")):
        v.append("缺少异常/不确定性说明（无异常也应显式为空数组）")

    artifacts = r.get("artifacts", {})
    cleaned = (a.cleaned or r.get("cleaned_table") or r.get("cleaned_csv") or
               r.get("cleaned_file") or artifacts.get("cleaned") or artifacts.get("table"))
    if not cleaned and os.path.exists(os.path.join(a.outdir, "cleaned.csv")):
        cleaned = "cleaned.csv"
    metrics_path = a.metrics or r.get("metrics") or r.get("quality_metrics") or artifacts.get("metrics")
    if not metrics_path and os.path.exists(os.path.join(a.outdir, "metrics.json")):
        metrics_path = "metrics.json"
    if not cleaned:
        v.append("未给出清洗结果表 cleaned_table")
    if not metrics_path:
        v.append("缺机器可读指标 metrics.json")
    if not cleaned or not metrics_path:
        print(json.dumps({"metrics": m, "violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)

    try:
        with open(resolve(cleaned), newline="", encoding="utf-8", errors="replace") as fh:
            rows = list(csv.reader(fh))
        data = rows[1:] if rows else []
        header = rows[0] if rows else []
        actual_rows = len(data)
        actual_missing = sum(1 for row in data for c in row if c.strip() in MISSING)
        actual_dup_full = len(data) - len({tuple(row) for row in data})
        m.update(cleaned_rows=actual_rows, cleaned_missing=actual_missing, cleaned_full_duplicates=actual_dup_full)
    except (FileNotFoundError, csv.Error) as e:
        v.append(f"清洗表不可读：{e}")
        print(json.dumps({"metrics": m, "violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)
    try:
        mt = json.load(open(resolve(metrics_path), encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        v.append(f"metrics.json 不可读：{e}")
        print(json.dumps({"metrics": m, "violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)

    if "rows_after" in mt and mt["rows_after"] != actual_rows:
        v.append(f"rows_after={mt['rows_after']} 与实测 {actual_rows} 不符")
    if "missing_after" in mt and mt["missing_after"] != actual_missing:
        v.append(f"missing_after={mt['missing_after']} 与实测 {actual_missing} 不符")
    if "rows_before" in mt and mt["rows_before"] < actual_rows:
        v.append(f"rows_before={mt['rows_before']} 小于清洗后行数 {actual_rows}")
    if "duplicates_remaining" in mt:
        keys = mt.get("duplicates_key")
        if keys and all(k in header for k in keys):
            idx = [header.index(k) for k in keys]
            seen = set()
            dup = 0
            for row in data:
                key = tuple(row[i] if i < len(row) else "" for i in idx)
                if key in seen:
                    dup += 1
                seen.add(key)
        else:
            dup = actual_dup_full
        m["duplicates_remaining_actual"] = dup
        if mt["duplicates_remaining"] != dup:
            v.append(f"duplicates_remaining={mt['duplicates_remaining']} 与实测 {dup} 不符")
    if all(k in mt for k in ("rows_before", "duplicates_removed", "other_rows_removed")):
        expected = mt["rows_before"] - mt["duplicates_removed"] - mt["other_rows_removed"]
        if expected != actual_rows:
            v.append(f"行数账不符：before - duplicates - other = {expected}，实际 {actual_rows}")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:15]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()

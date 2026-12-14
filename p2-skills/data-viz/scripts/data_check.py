#!/usr/bin/env python3
"""数据分析类 Skill 的机械核验：结构完整 + 可复现证据 + 报告数字与结果表一致。
用法：python3 scripts/data_check.py --result /app/output/result.json
可选：--cleaned cleaned.csv --reported '{"rows":123,"missing":4}' 复核行数/缺失数。
纯标准库。"""
import argparse, csv, json, os, re, sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--cleaned", default=None)
    ap.add_argument("--reported", default=None, help='JSON 形如 {"rows":N,"missing":M}')
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m = [], {}
    for f in ("case_id", "status"):
        if f not in r:
            v.append(f"缺字段 {f}")
    steps = r.get("steps") or r.get("analysis") or r.get("operations")
    if not steps:
        v.append("缺少 steps/analysis：必须列出实际执行的处理步骤")
    else:
        m["step_count"] = len(steps) if isinstance(steps, list) else 1
    rep = r.get("reproducibility") or {}
    for f in ("code", "log"):
        if not (rep.get(f) or r.get(f) or r.get("artifacts", {}).get(f)):
            v.append(f"复现证据缺 {f}（代码/日志路径或内容）")
    if not (rep.get("seed") is not None or r.get("seed") is not None):
        v.append("未记录随机种子 seed（无随机过程可填 null 并说明）")
    if not (rep.get("versions") or r.get("versions") or r.get("environment")):
        v.append("未记录运行环境/包版本")
    if not any(k in r for k in ("anomalies", "missing_information", "uncertainty")):
        v.append("缺少异常/不确定性说明（无异常也应显式为空数组）")
    if a.cleaned and a.reported and os.path.exists(a.cleaned):
        repn = json.loads(a.reported)
        with open(a.cleaned, newline="", encoding="utf-8", errors="replace") as fh:
            rows = list(csv.reader(fh))
        data = rows[1:] if rows else []
        if "rows" in repn and repn["rows"] != len(data):
            v.append(f"报告行数 {repn['rows']} 与清洗表实际行数 {len(data)} 不符")
        if "missing" in repn:
            miss = sum(1 for row in data for c in row if c.strip() in ("", "NA", "NaN", "null"))
            if repn["missing"] != miss:
                v.append(f"报告缺失数 {repn['missing']} 与实测 {miss} 不符")
        m["cleaned_rows"] = len(data)
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:15]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()

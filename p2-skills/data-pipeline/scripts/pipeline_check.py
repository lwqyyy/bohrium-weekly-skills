#!/usr/bin/env python3
"""多步骤流水线独立核验：五段产物、检查点哈希、上游关系与报告数字绑定。
用法：python3 scripts/pipeline_check.py --result /app/output/result.json [--outdir /app/output]
纯标准库。核验真实文件，不接受文字自述代替产物。"""
import argparse, csv, hashlib, json, os, re, sys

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

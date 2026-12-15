#!/usr/bin/env python3
"""Execute a five-stage pipeline with hashed checkpoints and verified resume.

Usage:
  python run_pipeline.py --spec /app/work/pipeline_spec.json --outdir /app/output [--resume]
  python run_pipeline.py --self-test

Each step: {id, kind, command:[...], code:path, inputs:[...], outputs:[...], upstream:[...]}.
Commands are argv lists (or shell-free strings split with shlex). Relative inputs/outputs
resolve against outdir; use absolute paths for source data. Standard library only.
"""
import argparse, datetime, hashlib, json, os, shlex, shutil, subprocess, sys, tempfile, textwrap, time

STAGES = ("ingest", "clean", "analyze", "visualize", "report")
DONE = {"complete", "skipped_verified"}


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def entries(value):
    if isinstance(value, dict):
        return [dict(v, id=k) if isinstance(v, dict) else {"id": k, "value": v} for k, v in value.items()]
    return value if isinstance(value, list) else []


def resolve(path, outdir):
    return path if os.path.isabs(path) else os.path.join(outdir, path)


def hashes(paths, outdir):
    result = {}
    for item in paths or []:
        path = item.get("path") if isinstance(item, dict) else item
        full = resolve(path, outdir)
        if not os.path.isfile(full):
            raise FileNotFoundError(path)
        result[path] = file_hash(full)
    return result


def execute(spec_path, outdir, resume=False):
    os.makedirs(outdir, exist_ok=True)
    spec = json.load(open(spec_path, encoding="utf-8"))
    steps = entries(spec.get("steps"))
    shutil.copyfile(spec_path, os.path.join(outdir, "pipeline_spec.json"))
    state_path = os.path.join(outdir, "state.json")
    old = json.load(open(state_path, encoding="utf-8")) if resume and os.path.exists(state_path) else {}
    old_map = {s.get("id"): s for s in entries(old.get("steps"))}
    state_map, events = {}, []
    previous_id = None
    failed = False
    for index, step in enumerate(steps):
        sid = str(step.get("id") or step.get("kind") or f"step_{index + 1}")
        kind = str(step.get("kind") or sid).lower()
        upstream = list(step.get("upstream") or ([previous_id] if previous_id else []))
        command = step.get("command")
        if isinstance(command, str):
            command = shlex.split(command)
        if not isinstance(command, list) or not command:
            raise ValueError(f"{sid}: command must be a non-empty argv list or string")
        command = [str(x).replace("{outdir}", outdir).replace("{specdir}", os.path.dirname(os.path.abspath(spec_path))) for x in command]
        code_path = step.get("code")
        code_hash = file_hash(resolve(code_path, outdir)) if code_path else digest_bytes(command[0].encode())
        spec_hash = digest_bytes(canonical(step).encode())
        prior = old_map.get(sid, {})
        if failed:
            current = dict(prior)
            current.update({"id": sid, "kind": kind, "status": "stale", "upstream": upstream})
            state_map[sid] = current
            events.append({"id": sid, "status": "stale"})
            json.dump({"steps": list(state_map.values()), "updated_at": now()}, open(state_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            previous_id = sid
            continue
        try:
            input_files = hashes(step.get("inputs"), outdir)
            upstream_exec = {u: state_map[u]["execution_id"] for u in upstream}
            input_hash = digest_bytes(canonical({"files": input_files, "upstream_execution": upstream_exec}).encode())
            outputs = step.get("outputs") or []
            try:
                output_files = hashes(outputs, outdir)
                output_hash = digest_bytes(canonical(output_files).encode())
            except FileNotFoundError:
                output_files = {}
                output_hash = None
            reusable = (resume and output_hash is not None and prior.get("status") in DONE and prior.get("spec_hash") == spec_hash
                        and prior.get("code_hash") == code_hash and prior.get("input_hash") == input_hash
                        and prior.get("output_hash") == output_hash and prior.get("execution_id"))
            if reusable:
                current = dict(prior)
                current.update({"status": "skipped_verified", "upstream": upstream})
                events.append({"id": sid, "status": "skipped_verified", "execution_id": current["execution_id"], "returncode": 0})
            else:
                started = time.monotonic()
                proc = subprocess.run(command, cwd=step.get("cwd") or outdir, capture_output=True, text=True)
                duration = time.monotonic() - started
                present = {}
                for item in outputs:
                    path = item.get("path") if isinstance(item, dict) else item
                    full = resolve(path, outdir)
                    if os.path.isfile(full):
                        present[path] = file_hash(full)
                current = {"id": sid, "kind": kind, "status": "complete" if proc.returncode == 0 and len(present) == len(outputs) else "failed",
                           "input_hash": input_hash, "spec_hash": spec_hash, "code_hash": code_hash,
                           "output_hash": digest_bytes(canonical(present).encode()), "upstream": upstream,
                           "execution_id": digest_bytes(f"{sid}\0{now()}\0{time.monotonic_ns()}".encode()),
                           "command": command, "returncode": proc.returncode, "started_at": now(),
                           "duration_s": round(duration, 6), "outputs": [{"path": p, "sha256": h} for p, h in present.items()],
                           "early_artifacts": sorted(present), "stdout_tail": (proc.stdout or "")[-1000:],
                           "stderr_tail": (proc.stderr or "")[-1000:]}
                events.append({"id": sid, "status": current["status"], "execution_id": current["execution_id"],
                               "returncode": proc.returncode, "duration_s": current["duration_s"]})
                if current["status"] != "complete":
                    failed = True
        except Exception as exc:
            current = dict(prior)
            current.update({"id": sid, "kind": kind, "status": "failed", "upstream": upstream,
                            "spec_hash": spec_hash, "code_hash": code_hash, "error": str(exc)})
            events.append({"id": sid, "status": "failed", "error": str(exc)})
            failed = True
        state_map[sid] = current
        json.dump({"steps": list(state_map.values()), "updated_at": now()}, open(state_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        previous_id = sid
    run_path = os.path.join(outdir, "run.json")
    run_log = json.load(open(run_path, encoding="utf-8")) if os.path.exists(run_path) else {"runs": []}
    run_log.setdefault("runs", []).append({"run_id": digest_bytes(f"{now()}\0{time.monotonic_ns()}".encode()),
                                           "resume": bool(resume), "finished_at": now(),
                                           "status": "failed" if failed else "complete", "steps": events})
    json.dump(run_log, open(run_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return 1 if failed else 0


def self_test():
    root = tempfile.mkdtemp(prefix="pipeline-v4-")
    outdir = os.path.join(root, "output"); os.makedirs(outdir)
    source = os.path.join(root, "source.csv")
    with open(source, "w", encoding="utf-8") as f:
        f.write("group,value\nA,1\nA,2\nA,3\nA,4\n")
    stage = os.path.join(root, "stage.py")
    with open(stage, "w", encoding="utf-8") as f:
        f.write(textwrap.dedent("""
            import csv, json, os, statistics, sys
            kind, outdir, source = sys.argv[1:]
            path = lambda name: os.path.join(outdir, name)
            if kind == 'ingest':
                open(path('raw.csv'), 'w').write(open(source).read())
                json.dump({'group_column': 'group', 'value_column': 'value'}, open(path('field-mapping.json'), 'w'))
            elif kind == 'clean':
                open(path('cleaned.csv'), 'w').write(open(path('raw.csv')).read())
                json.dump({'rows_after': 4}, open(path('quality.json'), 'w'))
            elif kind == 'analyze':
                json.dump({'progress': 'started'}, open(path('analysis-progress.json'), 'w'))
                if os.path.exists(os.path.join(outdir, 'fail_analyze')):
                    raise SystemExit(3)
                rows = list(csv.DictReader(open(path('cleaned.csv'))))
                values = [float(r['value']) for r in rows if r['group'] == 'A']
                json.dump({'results': [{'result_id': 'mean_A', 'value': statistics.mean(values), 'unit': 'a.u.'}]}, open(path('analysis-results.json'), 'w'))
            elif kind == 'visualize':
                open(path('figure.svg'), 'w').write('<svg xmlns="http://www.w3.org/2000/svg"><text>mean A</text></svg>')
            elif kind == 'report':
                analysis = json.load(open(path('analysis-results.json')))
                value = analysis['results'][0]['value']
                open(path('report.md'), 'w').write('Mean A = 2.5 a.u.\\n')
                json.dump({'bindings': [{'result_id': 'mean_A', 'value': value}]}, open(path('report_bindings.json'), 'w'))
        """).strip() + "\n")
    specs = []
    commands = {
        "ingest": ("raw.csv", ["field-mapping.json", "raw.csv"]),
        "clean": ("raw.csv", ["cleaned.csv", "quality.json"]),
        "analyze": ("cleaned.csv", ["analysis-results.json", "analysis-progress.json"]),
        "visualize": ("analysis-results.json", ["figure.svg"]),
        "report": ("analysis-results.json", ["report.md", "report_bindings.json"]),
    }
    for kind in STAGES:
        inp, outputs = commands[kind]
        inputs = [source] if kind == "ingest" else [inp]
        specs.append({"id": kind, "kind": kind, "command": [sys.executable, stage, kind, outdir, source],
                      "code": stage, "inputs": inputs, "outputs": outputs})
    spec_path = os.path.join(root, "pipeline_spec.json")
    json.dump({"steps": specs}, open(spec_path, "w", encoding="utf-8"))
    checker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipeline_check.py")

    def run(resume=True):
        return subprocess.run([sys.executable, __file__, "--spec", spec_path, "--outdir", outdir] + (["--resume"] if resume else [])).returncode

    def state():
        return {s["id"]: s for s in json.load(open(os.path.join(outdir, "state.json")))["steps"]}

    def check():
        return subprocess.run([sys.executable, checker, "--result", os.path.join(outdir, "result.json"), "--outdir", outdir], capture_output=True, text=True)

    results = {}
    assert run(False) == 0
    json.dump({"case_id": "synthetic", "status": "success"}, open(os.path.join(outdir, "result.json"), "w"))
    first = check(); assert first.returncode == 0, first.stdout
    results["initial_five_stage_run"] = "PASS"
    assert run(True) == 0 and all(s["status"] == "skipped_verified" for s in state().values())
    results["unchanged_resume_reuses_all"] = "PASS"
    specs[1]["rule"] = "changed"
    json.dump({"steps": specs}, open(spec_path, "w", encoding="utf-8"))
    assert run(True) == 0
    changed = state()
    assert changed["ingest"]["status"] == "skipped_verified"
    assert all(changed[s]["status"] == "complete" for s in STAGES[1:])
    results["upstream_change_invalidates_downstream"] = "PASS"
    open(os.path.join(outdir, "fail_analyze"), "w").write("inject failure")
    specs[2]["revision"] = 2
    json.dump({"steps": specs}, open(spec_path, "w", encoding="utf-8"))
    assert run(True) != 0
    failed = state()
    assert failed["ingest"]["status"] == failed["clean"]["status"] == "skipped_verified"
    assert failed["analyze"]["status"] == "failed" and failed["report"]["status"] == "stale"
    assert os.path.exists(os.path.join(outdir, "analysis-progress.json"))
    results["failure_preserves_work_and_early_artifacts"] = "PASS"
    os.remove(os.path.join(outdir, "fail_analyze"))
    assert run(True) == 0 and check().returncode == 0
    results["repair_and_resume"] = "PASS"
    report_path = os.path.join(outdir, "report.md")
    original_report = open(report_path, encoding="utf-8").read()
    open(report_path, "a", encoding="utf-8").write("Unresolved {{missing_result}}\n")
    rejected = check()
    assert rejected.returncode != 0 and "未解析占位符" in rejected.stdout
    open(report_path, "w", encoding="utf-8").write(original_report)
    assert check().returncode == 0
    results["unresolved_placeholder_rejected"] = "PASS"
    print(json.dumps({"self_test": results, "workspace": root}, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not args.spec:
        ap.error("--spec is required unless --self-test is used")
    return execute(args.spec, args.outdir, args.resume)


if __name__ == "__main__":
    sys.exit(main())

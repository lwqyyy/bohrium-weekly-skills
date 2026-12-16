#!/usr/bin/env python3
"""Execute a five-stage pipeline with hashed checkpoints and verified resume.

Usage:
  python run_pipeline.py --spec /app/work/pipeline_spec.json --outdir /app/output [--resume]
  python run_pipeline.py --self-test

Each step: {id, kind, command:[...], code:path, inputs:[...], outputs:[...], upstream:[...]}.
Commands are argv lists (or shell-free strings split with shlex). Relative inputs/outputs
resolve against outdir; use absolute paths for source data. Standard library only.
"""
import argparse, csv, datetime, hashlib, json, os, re, shlex, shutil, subprocess, sys, tempfile, textwrap, time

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


def validate_acceptance(step, outdir):
    """Return a step-level acceptance error, or None. File existence alone is insufficient."""
    accept = step.get("accept") or {}
    kind = str(step.get("kind") or step.get("id") or "").lower()
    def load_json(name): return json.load(open(resolve(name, outdir), encoding="utf-8"))
    if accept.get("data") and (accept.get("min_rows") is not None or accept.get("required_fields")):
        with open(resolve(accept["data"], outdir), newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        if len(rows) < int(accept.get("min_rows", 0)): return f"acceptance: only {len(rows)} rows"
        missing = [c for c in accept.get("required_fields") or [] if not rows or c not in rows[0]]
        if missing: return f"acceptance: missing fields {missing}"
    for name, keys in (accept.get("json_keys") or {}).items():
        obj = load_json(name)
        for key in keys:
            if key not in obj: return f"acceptance: {name} lacks {key}"
    if step.get("builtin"):
        if kind == "clean":
            q = load_json("quality.json")
            with open(resolve("cleaned.csv", outdir), newline="", encoding="utf-8") as f: n = len(list(csv.DictReader(f)))
            if not q.get("row_accounting_pass") or q.get("rows_after") != n: return "cleaning acceptance failed"
        elif kind == "analyze":
            results = entries(load_json("analysis-results.json").get("results"))
            ids = [r.get("result_id") for r in results]
            if not results or len(ids) != len(set(ids)) or any("value" not in r or "method" not in r or "source" not in r for r in results):
                return "analysis result acceptance failed"
        elif kind == "visualize":
            if not load_json("figure-data.json") or os.path.getsize(resolve("figure.svg", outdir)) == 0: return "figure acceptance failed"
        elif kind == "report":
            text = open(resolve("report.md", outdir), encoding="utf-8").read()
            if re.search(r"\{\{\s*[^{}]+\s*\}\}", text): return "unresolved report placeholder"
    return None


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
        if step.get("builtin"):
            if kind not in STAGES: raise ValueError(f"{sid}: unknown built-in stage {kind}")
            adapter = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipeline_stages.py")
            command = [sys.executable, adapter, kind, "--spec", os.path.abspath(spec_path),
                       "--step-id", sid, "--outdir", outdir]
            step = dict(step, code=adapter)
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
                started = time.monotonic(); timed_out = False
                try:
                    proc = subprocess.run(command, cwd=step.get("cwd") or outdir, capture_output=True, text=True,
                                          timeout=float(step.get("timeout", 120)))
                except subprocess.TimeoutExpired as exc:
                    timed_out = True
                    proc = subprocess.CompletedProcess(command, 124, exc.stdout or "", exc.stderr or "")
                duration = time.monotonic() - started
                present = {}
                for item in outputs:
                    path = item.get("path") if isinstance(item, dict) else item
                    full = resolve(path, outdir)
                    if os.path.isfile(full):
                        present[path] = file_hash(full)
                acceptance_error = validate_acceptance(step, outdir) if proc.returncode == 0 and len(present) == len(outputs) else None
                current = {"id": sid, "kind": kind, "status": "complete" if proc.returncode == 0 and len(present) == len(outputs) and not acceptance_error else "failed",
                           "input_hash": input_hash, "spec_hash": spec_hash, "code_hash": code_hash,
                           "output_hash": digest_bytes(canonical(present).encode()), "upstream": upstream,
                           "execution_id": digest_bytes(f"{sid}\0{now()}\0{time.monotonic_ns()}".encode()),
                           "command": command, "returncode": proc.returncode, "started_at": now(),
                           "duration_s": round(duration, 6), "outputs": [{"path": p, "sha256": h} for p, h in present.items()],
                           "early_artifacts": sorted(present), "stdout_tail": (proc.stdout or "")[-1000:],
                           "stderr_tail": (proc.stderr or "")[-1000:], "timed_out": timed_out,
                           "acceptance_error": acceptance_error}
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
    json.dump({"steps": list(state_map.values()), "spec_sha256": file_hash(spec_path)},
              open(os.path.join(outdir, "lineage.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    reproduce = ("#!/usr/bin/env python3\nimport subprocess, sys\n" +
                 f"subprocess.run([sys.executable, {os.path.abspath(__file__)!r}, '--spec', {os.path.abspath(spec_path)!r}, '--outdir', {os.path.abspath(outdir)!r}, '--resume'], check=True)\n")
    with open(os.path.join(outdir, "reproduce.py"), "w", encoding="utf-8") as f: f.write(reproduce)
    result_path = os.path.join(outdir, "result.json")
    result = {"case_id": spec.get("case_id", "pipeline"), "case_status": "partial" if failed else "complete",
              "status": "failed" if failed else "complete", "pipeline_spec": "pipeline_spec.json",
              "state": "state.json", "lineage": "lineage.json", "run": "run.json", "reproduce": "reproduce.py",
              "sources": [spec.get("source") or next((s.get("source") or s.get("data") for s in steps if s.get("source") or s.get("data")), None)],
              "uncertainty": "pipeline failed; inspect state.json" if failed else None,
              "change_log": ["Executed declared stages and recorded verified checkpoint lineage"]}
    json.dump(result, open(result_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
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
    results.update(self_test_builtin())
    print(json.dumps({"self_test": results, "workspace": root}, ensure_ascii=False, indent=2))
    return 0


def self_test_builtin():
    import sqlite3
    root = tempfile.mkdtemp(prefix="pipeline-v5-builtin-"); checker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipeline_check.py")
    source = os.path.join(root, "source.csv")
    rows = []
    for group, values in (("A", [1, 2, 3, 4]), ("B", [2, 4, 6, 8])):
        for i, value in enumerate(values): rows.append({"id": f"{group}{i}", "group": group, "value": value, "x": i + 1, "y": value * 2})
    rows += [rows[0], {"id": "bad", "group": "A", "value": "", "x": 9, "y": 1}]
    with open(source, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    spec = {"case_id": "builtin", "steps": [
        {"id": "ingest", "kind": "ingest", "builtin": True, "source": source, "outputs": ["raw.csv", "field-mapping.json"]},
        {"id": "clean", "kind": "clean", "builtin": True, "numeric_columns": ["value", "x", "y"], "required": ["group", "value"],
         "duplicates": "exclude_exact", "missing": "exclude", "inputs": ["raw.csv"], "outputs": ["cleaned.csv", "quality.json"]},
        {"id": "analyze", "kind": "analyze", "builtin": True, "method": "welch_t", "group_column": "group", "value_column": "value",
         "groups": ["A", "B"], "unit": "a.u.", "inputs": ["cleaned.csv"], "outputs": ["analysis-results.json"]},
        {"id": "visualize", "kind": "visualize", "builtin": True, "type": "grouped_bar", "group_column": "group", "value_column": "value",
         "groups": ["A", "B"], "inputs": ["cleaned.csv", "analysis-results.json"], "outputs": ["figure.svg", "figure.png", "figure-data.json"]},
        {"id": "report", "kind": "report", "builtin": True, "template": "Mean A = {{mean_A}} a.u.; Welch p = {{test_p}}.",
         "inputs": ["analysis-results.json"], "outputs": ["report.md", "report_bindings.json"]}]}
    spec_path = os.path.join(root, "pipeline_spec.json"); json.dump(spec, open(spec_path, "w"), ensure_ascii=False)
    outdir = os.path.join(root, "output")
    def run(spec_file=spec_path, out=outdir, resume=False):
        return subprocess.run([sys.executable, __file__, "--spec", spec_file, "--outdir", out] + (["--resume"] if resume else []), capture_output=True, text=True)
    def check(out=outdir):
        return subprocess.run([sys.executable, checker, "--result", os.path.join(out, "result.json"), "--outdir", out], capture_output=True, text=True)
    results = {}
    first = run(); assert first.returncode == 0, first.stderr + first.stdout
    passed = check(); assert passed.returncode == 0, passed.stdout + passed.stderr
    quality = json.load(open(os.path.join(outdir, "quality.json"))); assert quality["duplicates_excluded"] == 1 and quality["missing_excluded"] == 1
    results["builtin_csv_five_stage_and_numeric_verification"] = "PASS"
    results["missing_and_exact_duplicate_accounting"] = "PASS"
    resumed = run(resume=True); assert resumed.returncode == 0
    state = json.load(open(os.path.join(outdir, "state.json"))); assert all(s["status"] == "skipped_verified" for s in state["steps"])
    results["builtin_unchanged_resume"] = "PASS"
    analysis_path = os.path.join(outdir, "analysis-results.json"); analysis = json.load(open(analysis_path)); analysis["results"][1]["value"] = 999
    json.dump(analysis, open(analysis_path, "w")); assert check().returncode != 0
    assert run(resume=True).returncode == 0 and check().returncode == 0
    results["tampered_analysis_rejected_and_repaired"] = "PASS"
    figure_path = os.path.join(outdir, "figure-data.json"); figure = json.load(open(figure_path)); figure["groups"][0]["mean"] = 999
    json.dump(figure, open(figure_path, "w")); assert check().returncode != 0
    assert run(resume=True).returncode == 0 and check().returncode == 0
    results["tampered_figure_binding_rejected_and_repaired"] = "PASS"
    pair_source = os.path.join(root, "paired.csv")
    with open(pair_source, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "condition", "value"]); writer.writeheader()
        writer.writerows([{"id": 1, "condition": "pre", "value": 1}, {"id": 1, "condition": "pre", "value": 1},
                          {"id": 1, "condition": "post", "value": 2}, {"id": 2, "condition": "pre", "value": 2}, {"id": 2, "condition": "post", "value": 3}])
    pair_spec = {"steps": [spec["steps"][0] | {"source": pair_source}, spec["steps"][1] | {"required": ["condition", "value"], "numeric_columns": ["value"], "duplicates": "keep"},
                           {"id": "analyze", "kind": "analyze", "builtin": True, "method": "paired_t", "pair_column": "id", "group_column": "condition",
                            "value_column": "value", "groups": ["pre", "post"], "inputs": ["cleaned.csv"], "outputs": ["analysis-results.json"]}]}
    pair_path = os.path.join(root, "pair.json"); json.dump(pair_spec, open(pair_path, "w")); pair_out = os.path.join(root, "pairout")
    rejected = run(pair_path, pair_out); assert rejected.returncode != 0
    pair_state = json.load(open(os.path.join(pair_out, "state.json"))); assert pair_state["steps"][-1]["status"] == "failed"
    results["duplicate_pair_condition_rejected"] = "PASS"
    valid_pair_source = os.path.join(root, "paired_valid.csv")
    with open(valid_pair_source, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "condition", "value"]); writer.writeheader()
        writer.writerows([{"id": i, "condition": condition, "value": value} for i, (a, b) in enumerate(((1, 2), (2, 4), (3, 5), (4, 7)), 1)
                          for condition, value in (("pre", a), ("post", b))])
    valid_pair_spec = {"case_id": "paired_valid", "steps": [pair_spec["steps"][0] | {"source": valid_pair_source}, pair_spec["steps"][1], pair_spec["steps"][2],
                       {"id": "visualize", "kind": "visualize", "builtin": True, "type": "box", "group_column": "condition", "value_column": "value",
                        "groups": ["pre", "post"], "inputs": ["cleaned.csv", "analysis-results.json"], "outputs": ["figure.svg", "figure.png", "figure-data.json"]},
                       {"id": "report", "kind": "report", "builtin": True, "template": "Paired difference = {{mean_difference}}; p = {{test_p}}.",
                        "inputs": ["analysis-results.json"], "outputs": ["report.md", "report_bindings.json"]}]}
    valid_pair_path = os.path.join(root, "paired_valid.json"); json.dump(valid_pair_spec, open(valid_pair_path, "w")); valid_pair_out = os.path.join(root, "pairedvalidout")
    assert run(valid_pair_path, valid_pair_out).returncode == 0
    valid_check = check(valid_pair_out); assert valid_check.returncode == 0, valid_check.stdout
    results["valid_paired_pipeline_recomputed"] = "PASS"
    database = os.path.join(root, "input.sqlite"); con = sqlite3.connect(database); con.execute("create table t(x)"); con.execute("insert into t values (1)"); con.commit(); con.close()
    read_spec = {"steps": [{"id": "ingest", "kind": "ingest", "builtin": True, "source": database, "query": "SELECT x FROM t", "outputs": ["raw.csv", "field-mapping.json"]}]}
    read_path = os.path.join(root, "read.json"); json.dump(read_spec, open(read_path, "w")); read_out = os.path.join(root, "readout")
    assert run(read_path, read_out).returncode == 0 and len(list(csv.DictReader(open(os.path.join(read_out, "raw.csv"))))) == 1
    results["sqlite_read_only_query_succeeds"] = "PASS"
    write_spec = {"steps": [{"id": "ingest", "kind": "ingest", "builtin": True, "source": database, "query": "DELETE FROM t", "outputs": ["raw.csv"]}]}
    write_path = os.path.join(root, "write.json"); json.dump(write_spec, open(write_path, "w")); rejected = run(write_path, os.path.join(root, "writeout"))
    assert rejected.returncode != 0
    results["sqlite_write_rejected"] = "PASS"
    missing_spec = {"steps": [{"id": "ingest", "kind": "ingest", "builtin": True, "source": source, "fields": {"value": "absent_column"}, "outputs": ["raw.csv"]}]}
    missing_path = os.path.join(root, "missing.json"); json.dump(missing_spec, open(missing_path, "w")); assert run(missing_path, os.path.join(root, "missingout")).returncode != 0
    results["missing_column_rejected"] = "PASS"
    timeout_spec = {"steps": [{"id": "ingest", "kind": "ingest", "command": [sys.executable, "-c", "import time;time.sleep(2)"], "timeout": .05, "outputs": []}]}
    timeout_path = os.path.join(root, "timeout.json"); json.dump(timeout_spec, open(timeout_path, "w")); timeout_out = os.path.join(root, "timeoutout")
    assert run(timeout_path, timeout_out).returncode != 0
    timeout_state = json.load(open(os.path.join(timeout_out, "state.json"))); assert timeout_state["steps"][0]["timed_out"] is True
    results["step_timeout_enforced"] = "PASS"
    accept_spec = {"steps": [{"id": "ingest", "kind": "ingest", "command": [sys.executable, "-c", "open('data.csv','w').write('x\\n1\\n')"],
                              "outputs": ["data.csv"], "accept": {"data": "data.csv", "min_rows": 2}}]}
    accept_path = os.path.join(root, "accept.json"); json.dump(accept_spec, open(accept_path, "w")); assert run(accept_path, os.path.join(root, "acceptout")).returncode != 0
    results["exit_zero_cannot_bypass_step_acceptance"] = "PASS"
    return results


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

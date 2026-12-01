#!/usr/bin/env python3
"""LaTeX 静态核查：括号/环境/数学模式配对、标签唯一性、交叉引用与文献键存在性。

用法：
    python3 scripts/latex_check.py --result /app/output/result.json [--out report.json]

输入 result.json 含 tex_files[]（path+content）与 bib_entries[]（key）。
指标：
    brace_balanced      花括号是否配对
    env_mismatches      \\begin/\\end 不配对数
    math_imbalances     $ 不配对行数
    undefined_refs      \\ref 类命令指向不存在的 \\label 数
    undefined_cites     \\cite 键不在 bib 中的数
    duplicate_labels    重复 \\label 数
纯标准库，无第三方依赖。静态核查不能替代真实编译，build 结果仍以 latex-compiler 为准。
"""
import argparse
import json
import re
import sys

BEGIN_RE = re.compile(r"\\begin\{([^}]+)\}")
END_RE = re.compile(r"\\end\{([^}]+)\}")
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eqref|autoref|pageref|ref)\{([^}]+)\}")
CITE_RE = re.compile(r"\\cite\w*\*?(?:\[[^\]]*\])*\{([^}]+)\}")


def strip_comments(text):
    lines = []
    for line in (text or "").split("\n"):
        out, i = [], 0
        while i < len(line):
            if line[i] == "%" and (i == 0 or line[i - 1] != "\\"):
                break
            out.append(line[i])
            i += 1
        lines.append("".join(out))
    return "\n".join(lines)


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    tex_files = result.get("tex_files") or []
    bib_keys = {b.get("key") for b in (result.get("bib_entries") or []) if b.get("key")}

    labels = {}
    refs_used, cites_used = [], []
    brace_bad, env_mismatches, math_imbalance = [], [], []

    for tf in tex_files:
        path = tf.get("path", "?")
        text = strip_comments(tf.get("content", ""))

        depth = 0
        bad = False
        for ch in text:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            if depth < 0:
                bad = True
                break
        if bad or depth != 0:
            brace_bad.append(path)
            report["violations"].append(f"{path}: 花括号不配对（最终深度 {depth}）")

        stack = []
        for m in re.finditer(r"\\(begin|end)\{([^}]+)\}", text):
            kind, env = m.group(1), m.group(2)
            if kind == "begin":
                stack.append(env)
            else:
                if stack and stack[-1] == env:
                    stack.pop()
                else:
                    env_mismatches.append(f"{path}: \\end{{{env}}} 无匹配 \\begin")
        for env in stack:
            env_mismatches.append(f"{path}: \\begin{{{env}}} 缺 \\end")
        for em in env_mismatches:
            if em not in report["violations"]:
                report["violations"].append(em)

        for ln, line in enumerate(text.split("\n"), 1):
            n = 0
            i = 0
            while i < len(line):
                if line[i] == "$" and (i == 0 or line[i - 1] != "\\"):
                    if line[i:i + 2] == "$$":
                        n += 1
                        i += 2
                        continue
                    n += 1
                i += 1
            if n % 2 != 0:
                math_imbalance.append(f"{path}:{ln}")
                report["violations"].append(f"{path} 第 {ln} 行：$ 不配对")

        for m in LABEL_RE.finditer(text):
            labels.setdefault(m.group(1), []).append(path)
        refs_used.extend((path, m.group(1)) for m in REF_RE.finditer(text))
        for m in CITE_RE.finditer(text):
            cites_used.extend((path, k.strip()) for k in m.group(1).split(","))

    dup_labels = {k: v for k, v in labels.items() if len(v) > 1}
    for k, v in dup_labels.items():
        report["violations"].append(f"重复标签 \\label{{{k}}} 出现于 {v}")

    undef_refs = [(p, r) for p, r in refs_used if r not in labels]
    for p, r in undef_refs:
        report["violations"].append(f"{p}: \\ref{{{r}}} 无对应 \\label")
    undef_cites = [(p, k) for p, k in cites_used if k not in bib_keys]
    for p, k in undef_cites:
        report["violations"].append(f"{p}: \\cite 键 '{k}' 不在 .bib 中")

    report["metrics"] = {
        "brace_balanced": not brace_bad,
        "env_mismatches": len(env_mismatches),
        "math_imbalances": len(math_imbalance),
        "undefined_refs": len(undef_refs),
        "undefined_cites": len(undef_cites),
        "duplicate_labels": len(dup_labels),
        "tex_file_count": len(tex_files),
        "violation_count": len(report["violations"]),
    }

    # 证据回查：quote 必须逐字存在于源文件或编译日志
    corpus = re.sub(r"\s+", " ", "\n".join(
        [t.get("content", "") for t in tex_files]
        + [str(result.get("build_log_excerpt") or (result.get("build") or {}).get("log_excerpt") or "")]))
    ev = result.get("evidence")
    if isinstance(ev, list) and ev:
        hit = 0
        for e in ev:
            q = re.sub(r"\s+", " ", str(e.get("quote", "")).strip())
            f = e.get("file", "?")
            if not q:
                report["violations"].append(f"evidence[{f}] 缺 quote，结论不可回查")
            elif q in corpus:
                hit += 1
            else:
                report["violations"].append(f"evidence[{f}] quote 未在源文件/日志中逐字命中：{q[:60]}")
        report["metrics"]["evidence_quote_hit_rate"] = round(hit / len(ev), 4)

    # 状态语义：complete 必须由校验结果支撑
    cs = result.get("case_status")
    if cs:
        consistent = True
        if cs == "complete":
            if result.get("missing_information"):
                report["violations"].append("case_status=complete 但 missing_information 非空，状态自相矛盾"); consistent = False
            if (result.get("build") or {}).get("status") != "success":
                report["violations"].append("case_status=complete 但 build.status 非 success"); consistent = False
            if report["violations"]:
                report["violations"].append(f"case_status=complete 但静态核验已有违规 {len(report['violations'])} 项"); consistent = False
        if cs in ("incomplete", "blocked") and not (result.get("missing_information") or result.get("uncertainty")):
            report["violations"].append(f"case_status={cs} 但未在 missing_information/uncertainty 说明原因"); consistent = False
        report["metrics"]["status_consistent"] = consistent

    report["metrics"]["violation_count"] = len(report["violations"])
    return report


def load_tex_dir(root):
    """直接读取目录下的 .tex/.bib 源文件，构造与 result.json 等价的检查输入。

    用途：在写出 .tex 之后、组装 result.json 之前就能做静态核查，
    避免「核查需要 result.json，而 result.json 又依赖核查结果」的循环依赖。
    """
    import os
    import re as _re
    tex_files, bib_entries = [], []
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root)
            if fn.endswith(".tex"):
                tex_files.append({"path": rel, "content": open(p, encoding="utf-8", errors="replace").read()})
            elif fn.endswith(".bib"):
                content = open(p, encoding="utf-8", errors="replace").read()
                for m in _re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)", content):
                    bib_entries.append({"key": m.group(2), "type": m.group(1), "fields": {}})
    return {"tex_files": tex_files, "bib_entries": bib_entries}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--tex-dir", default=None, help="直接检查该目录下的 .tex/.bib 源文件，优先于 --result")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    if args.tex_dir:
        result = load_tex_dir(args.tex_dir)
        if not result["tex_files"]:
            print(json.dumps({"error": f"{args.tex_dir} 下未找到 .tex 文件"}, ensure_ascii=False, indent=2))
            sys.exit(2)
    else:
        try:
            with open(args.result, encoding="utf-8") as f:
                result = json.load(f)
        except FileNotFoundError:
            print(json.dumps({"error": f"result.json 不存在：{args.result}"}, ensure_ascii=False, indent=2)); sys.exit(2)
        except json.JSONDecodeError as e:
            print(json.dumps({"error": f"result.json 解析失败：{e}"}, ensure_ascii=False, indent=2)); sys.exit(3)
    report = check(result)
    _v = report.get("violations", [])
    if len(_v) > 10:
        report["violations"] = _v[:10] + [f"…… 其余 {len(_v) - 10} 条省略（控制输出长度；--out 可保存完整报告）"]
    out = json.dumps(report, ensure_ascii=False, indent=2)
    print(out)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")


_SELFTEST_RESULT = {"tex_files": [{"path": "main.tex", "content": "\\documentclass{article}\n\\begin{document}\n见 \\ref{eq:e} 与 \\cite{a1}。\n\\begin{equation} E=mc^2 \\label{eq:e} \\end{equation}\n\\end{document}"}], "bib_entries": [{"key": "a1", "type": "article", "fields": {}}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()

#!/usr/bin/env python3
"""收尾闸门：提交前确认 result.json 可解析、标识正确、契约字段齐全。
用法：python3 scripts/finalize.py --result /app/output/result.json [--case /input/case.json]
退出码 0=通过，1=存在阻断问题。纯标准库。"""
import argparse, json, os, sys

GENERIC = ["case_id", "status", "sources", "uncertainty", "change_log"]
CONTRACT_KEYS = ("output_contract", "outputContract", "required_outputs", "required_fields")


def find_contract(obj, depth=0):
    if depth > 6:
        return None
    if isinstance(obj, dict):
        for k in CONTRACT_KEYS:
            if k in obj:
                return obj[k]
        for v in obj.values():
            r = find_contract(v, depth + 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_contract(v, depth + 1)
            if r is not None:
                return r
    return None


def fields_of(c):
    if isinstance(c, dict):
        return [str(k) for k in c]
    if isinstance(c, list):
        return [str(x) for x in c if isinstance(x, (str, int, float))]
    if isinstance(c, str):
        return [s.strip() for s in c.replace("\n", ",").split(",") if s.strip()]
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--case", default="/input/case.json")
    a = ap.parse_args()
    blockers, info = [], []
    if not os.path.exists(a.result):
        print(json.dumps({"pass": False, "blockers": [f"result.json 不存在：{a.result}"]}, ensure_ascii=False, indent=2)); sys.exit(1)
    raw = open(a.result, encoding="utf-8", errors="replace").read()
    try:
        result = json.loads(raw)
    except json.JSONDecodeError as e:
        print(json.dumps({"pass": False, "blockers": [f"JSON 解析失败：{e}（可能被截断，需分块写入）"]}, ensure_ascii=False, indent=2)); sys.exit(1)
    for f in GENERIC:
        if f not in result:
            blockers.append(f"缺通用字段：{f}")
    if os.path.exists(a.case):
        try:
            case = json.load(open(a.case, encoding="utf-8"))
        except json.JSONDecodeError:
            case = None
        if case:
            for k in ("case_id", "id", "caseId"):
                if k in case and result.get("case_id") and str(case[k]) != str(result["case_id"]):
                    blockers.append(f"case_id 不匹配：result={result['case_id']} vs case={case[k]}")
            c = find_contract(case)
            fs = fields_of(c) if c is not None else []
            if fs:
                info.append(f"output_contract 声明 {len(fs)} 个字段")
                missing = [f for f in fs if f not in result]
                if missing:
                    blockers.append(f"契约字段缺失：{missing}")
            else:
                info.append("未解析到 output_contract，跳过字段核验")
    print(json.dumps({"pass": not blockers, "blockers": blockers, "info": info}, ensure_ascii=False, indent=2))
    sys.exit(0 if not blockers else 1)


if __name__ == "__main__":
    main()

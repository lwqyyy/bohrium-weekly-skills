#!/usr/bin/env python3
"""收尾闸门：在提交前确认 result.json 可解析、标识正确、契约字段齐全。

用法：
    python3 scripts/finalize.py --result /app/output/result.json [--case /input/case.json]

检查项：
    1. result.json 存在且为合法 JSON（防超长截断导致整案 0 分）
    2. case_id 存在；若提供 case.json，核对其中的案例标识
    3. 通用字段 status / sources / uncertainty / change_log 存在
    4. 若 case.json 含 output_contract，逐项核对其声明的字段是否出现在 result.json
       （contract 为 dict 时取其键，为 list 时取其字符串项；缺失字段逐个列出）

退出码 0=全部通过，1=存在阻断问题。只报告事实，不修改文件。
纯标准库，无第三方依赖。
"""
import argparse
import json
import os
import sys

GENERIC_FIELDS = ["case_id", "status", "sources", "uncertainty", "change_log"]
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


def contract_fields(contract):
    if isinstance(contract, dict):
        return [str(k) for k in contract.keys()]
    if isinstance(contract, list):
        return [str(x) for x in contract if isinstance(x, (str, int, float))]
    if isinstance(contract, str):
        return [s.strip() for s in contract.replace("\n", ",").split(",") if s.strip()]
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--case", default="/input/case.json")
    args = ap.parse_args()

    blockers, warnings, info = [], [], []

    if not os.path.exists(args.result):
        print(json.dumps({"pass": False, "blockers": [f"result.json 不存在：{args.result}"]}, ensure_ascii=False, indent=2))
        sys.exit(1)
    raw = open(args.result, encoding="utf-8", errors="replace").read()
    info.append(f"result.json 大小 {len(raw)} 字符")
    try:
        result = json.loads(raw)
    except json.JSONDecodeError as e:
        print(json.dumps({"pass": False, "blockers": [f"JSON 解析失败：{e}（文件可能被截断，需分块写入或缩减内联文本）"]}, ensure_ascii=False, indent=2))
        sys.exit(1)

    for f in GENERIC_FIELDS:
        if f not in result:
            blockers.append(f"缺通用字段：{f}")
    if not str(result.get("status", "")).strip():
        warnings.append("status 为空，应填 success/partial/failed")

    case_id = result.get("case_id")
    if os.path.exists(args.case):
        try:
            case = json.load(open(args.case, encoding="utf-8"))
        except json.JSONDecodeError:
            case = None
            warnings.append("case.json 解析失败，跳过契约核验")
        if case:
            for key in ("case_id", "id", "caseId"):
                if key in case and case_id and str(case[key]) != str(case_id):
                    blockers.append(f"case_id 不匹配：result={case_id} vs case={case[key]}")
            contract = find_contract(case)
            fields = contract_fields(contract) if contract is not None else []
            if fields:
                missing = [f for f in fields if f not in result]
                info.append(f"output_contract 声明 {len(fields)} 个字段")
                if missing:
                    blockers.append(f"契约字段缺失：{missing}")
            else:
                info.append("case.json 未声明可解析的 output_contract，跳过字段核验")
    else:
        info.append(f"未找到 {args.case}，跳过契约核验")

    out = {"pass": not blockers, "blockers": blockers, "warnings": warnings, "info": info}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    sys.exit(0 if not blockers else 1)


if __name__ == "__main__":
    main()

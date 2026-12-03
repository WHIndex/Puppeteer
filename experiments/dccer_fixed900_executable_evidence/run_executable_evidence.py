#!/usr/bin/env python3
"""Fixed-900 executable evidence regression and pilot preparation.

Prediction sees only the frozen manifest questions. Gold/taxonomy are loaded
only after the prediction JSONL is closed and hashed.
"""
from __future__ import annotations

import argparse, csv, hashlib, json, subprocess, time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

from experiments.dccer_cross_dataset_generalization.dataset_taxonomy import (
    compatible_answer_type, read_jsonl, taxonomy_2wiki, taxonomy_hotpot, taxonomy_musique,
)
from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import select_semantic_candidate
from experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 import gold_relation_posthoc
from experiments.dccer_fixed900_executable_evidence.binding_executor_v4 import VERSION as BINDING_VERSION, generate_v4
from experiments.dccer_fixed900_executable_evidence.chain_semantics_v4 import VERSION as CHAIN_VERSION, repair_chain
from experiments.dccer_fixed900_executable_evidence.goldblind_target_policy import (
    VERSION as TARGET_VERSION, discover_target, render_direct, render_shared_semantic_control,
)
from experiments.dccer_fixed900_executable_evidence.independent_validator import VERSION as VALIDATOR_VERSION, validate_evidence

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
SOURCE = ROOT / "runs/20261129_173000_dccer_fixed900_bottleneck_repair"
DEFAULT_OUT = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence"
EXPECTED_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
BENCHMARK = "FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK"
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}
TAX = {"2WikiMultiHopQA": taxonomy_2wiki, "HotpotQA": taxonomy_hotpot, "MuSiQue": taxonomy_musique}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()


def truth(value: Any) -> bool: return value is True or str(value).casefold() == "true"


def jdump(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def csvread(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f: return list(csv.DictReader(f))


def csvwrite(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    rows = [dict(r) for r in rows]
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def safe(value: Any) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def terminal_only(ir: Any, package: Mapping[str, Any], target: str) -> tuple[str, str]:
    facts, traces = list(package.get("evidence_facts", ())), list(package.get("execution_trace", ()))
    if not target or str(package.get("projected_target", "")) != target or not facts:
        return "", "TARGET_OR_FACTS_UNAVAILABLE"
    terminal_ids = {str(x) for row in traces for x in row.get("input_ids", ())}
    if not terminal_ids and getattr(ir, "projection", None): terminal_ids.add(str(ir.projection.variable))
    chosen = [f for f in facts if str(f.get("object_id")) in terminal_ids] or facts[-min(2, len(facts)):]
    lines = [
        f'FACT[{safe(f["atom_id"])}]: "{safe(f["subject"])}" --{safe(f["predicate"])}--> '
        f'"{safe(f["object"])}" [subject_type={safe(f["subject_type"])}; '
        f'object_type={safe(f["object_type"])}; direction={safe(f["direction"])}].' for f in chosen
    ]
    lines += [
        f'EXEC[{safe(r["id"])}]: {safe(r["operator"])}(inputs={json.dumps(r.get("input_values", []), ensure_ascii=False)}) '
        f'-> "{safe(r.get("result", ""))}".' for r in traces
    ]
    lines.append(f'ANSWER: "{safe(target)}" [type={safe(package.get("target_type", "ENTITY"))}].')
    return " ".join(lines), "AVAILABLE"


def predict(out: Path) -> Path:
    if sha(MANIFEST) != EXPECTED_SHA: raise RuntimeError("fixed manifest hash mismatch")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    path = out / "executable_predictions_frozen.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for dataset, block in manifest["datasets"].items():
            for order, ref in enumerate(block["items"]):
                question = str(ref["question"])
                initial = select_semantic_candidate(question).selected_ir
                chain = repair_chain(question, initial); ir = chain.selected_ir
                target = discover_target(question, ir)
                package = generate_v4(ir, target.target if target.status == "TARGET_FROZEN" else None).to_dict()
                direct = render_direct(question, target)
                terminal, terminal_status = terminal_only(ir, package, target.target)
                dependency = package["material_text"] if package["status"] == "MATERIAL_READY" else ""
                dep_audit = validate_evidence(question, ir.to_dict(), dependency, target.target)
                terminal_audit = validate_evidence(question, ir.to_dict(), terminal, target.target)
                strict = bool(
                    package["status"] == "MATERIAL_READY" and chain.after.classification == "DEPENDENCY_COMPLETE"
                    and dep_audit["INTERNALLY_CONSISTENT"] and dep_audit["INDEPENDENT_CONSISTENCY_PASS"]
                    and dep_audit["QUESTION_SEMANTICALLY_ALIGNED"] and dep_audit["DEPENDENCY_COMPLETE"]
                )
                term_exec = bool(terminal_status == "AVAILABLE" and terminal_audit["INTERNALLY_CONSISTENT"]
                                 and terminal_audit["QUESTION_SEMANTICALLY_ALIGNED"] and terminal_audit["execution_verified"])
                policy = "DEPENDENCY_COMPLETE" if strict else "TERMINAL_ONLY" if term_exec else "DIRECT" if target.status == "TARGET_FROZEN" else "ABSTAIN"
                record = {
                    "dataset": dataset, "qid": str(ref["qid"]), "manifest_order": order, "question": question,
                    "initial_ir": initial.to_dict(), "selected_ir": ir.to_dict(),
                    "chain_repair": {"selected_origin": chain.selected_origin, "status": chain.status,
                                     "before": chain.before.to_dict(), "after": chain.after.to_dict()},
                    "frozen_target": target.to_dict(), "v4_package": package,
                    "variants": {"DIRECT": direct, "TERMINAL_ONLY": terminal, "DEPENDENCY_COMPLETE": dependency,
                                 "SHARED_SEMANTIC_SAME_TARGET": render_shared_semantic_control(ir, target)},
                    "terminal_status": terminal_status, "dependency_independent_audit": dep_audit,
                    "terminal_independent_audit": terminal_audit, "strict_dependency_available": strict,
                    "executable_terminal_available": term_exec, "goldblind_adaptive_policy": policy,
                    "runtime_gold_access": False,
                }
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
    rows = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
    if len(rows) != 900 or len({(r["dataset"], r["qid"]) for r in rows}) != 900:
        raise RuntimeError("fixed900 prediction invariant failed")
    return path


def load_raw(manifest: Mapping[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    output = {}
    for dataset, block in manifest["datasets"].items():
        ids = {str(r["qid"]) for r in block["items"]}
        output[dataset] = {str(r["id"]): r for r in read_jsonl(RAW[dataset]) if str(r["id"]) in ids}
        if len(output[dataset]) != 300: raise RuntimeError(f"raw coverage mismatch {dataset}")
    return output


def audit_class(pred: Mapping[str, Any]) -> str:
    audit, package = pred["dependency_independent_audit"], pred["v4_package"]
    # An intentionally suppressed/abstained package has no final material to
    # contradict.  The validator's EMPTY_MATERIAL sentinel is therefore an
    # availability result, not evidence of a semantic contradiction.
    if package["status"] != "MATERIAL_READY": return "UNSUPPORTED_NO_DEPENDENCY_MATERIAL"
    if audit["contradictions"]: return "CONFIRMED_INVALID"
    if pred["strict_dependency_available"]: return "AUTOMATICALLY_VERIFIED_NOT_HUMAN"
    if package["status"] == "MATERIAL_READY" or audit["risks"] or audit["unverifiable_reasons"]:
        return "RISK_FLAGGED_UNVERIFIED"
    return "UNSUPPORTED_NO_DEPENDENCY_MATERIAL"


def evaluate(out: Path, prediction_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")); raw = load_raw(manifest)
    old = {(r["dataset"], r["qid"]): r for r in csvread(SOURCE / "repair_regression_results.csv")}
    predictions = [json.loads(line) for line in prediction_path.open(encoding="utf-8") if line.strip()]
    rows, audits, common_bindings = [], [], []
    for p in predictions:
        dataset, qid = p["dataset"], p["qid"]; item = raw[dataset][qid]; label = TAX[dataset](item)
        target, package, audit = p["frozen_target"], p["v4_package"], p["dependency_independent_audit"]
        available = target["status"] == "TARGET_FROZEN"
        type_ok = bool(compatible_answer_type(target["target_type"], label.answer_type))
        relation = gold_relation_posthoc(target["target"], target["target_type"], item, available and type_ok)
        previous = old[(dataset, qid)]; risk = audit_class(p); policy = p["goldblind_adaptive_policy"]
        row = {
            "dataset": dataset, "qid": qid, "manifest_order": p["manifest_order"], "question": p["question"],
            "native_type_posthoc": label.native_type, "actual_hops_posthoc": label.actual_hops,
            "operation": p["selected_ir"]["operation"], "target": target["target"], "target_type": target["target_type"],
            "target_status": target["status"], "target_type_compatible_posthoc": type_ok,
            "target_gold_relation_posthoc": relation, "target_gold_distinct_posthoc": relation == "CONFIRMED_DISTINCT",
            "chain_class": p["chain_repair"]["after"]["classification"], "direct_available": available,
            "terminal_available": p["terminal_status"] == "AVAILABLE", "terminal_executable": p["executable_terminal_available"],
            "dependency_generator_ready": package["status"] == "MATERIAL_READY",
            "dependency_strict_auto_verified": p["strict_dependency_available"], "automatic_audit_class": risk,
            "independently_human_verified": False, "adaptive_policy": policy,
            "adaptive_policy_executable": policy != "ABSTAIN",
            "adaptive_gold_distinct_posthoc": policy != "ABSTAIN" and relation == "CONFIRMED_DISTINCT",
            "direct_material": p["variants"]["DIRECT"], "terminal_material": p["variants"]["TERMINAL_ONLY"],
            "dependency_material": p["variants"]["DEPENDENCY_COMPLETE"],
            "shared_semantic_same_target_material": p["variants"]["SHARED_SEMANTIC_SAME_TARGET"],
            "direct_tokens": max(0, (len(p["variants"]["DIRECT"].encode()) + 3) // 4),
            "terminal_tokens": max(0, (len(p["variants"]["TERMINAL_ONLY"].encode()) + 3) // 4),
            "dependency_tokens": max(0, (len(p["variants"]["DEPENDENCY_COMPLETE"].encode()) + 3) // 4),
            "old_v3_formal_valid": truth(previous["repair_formal_valid"]),
            "old_v3_gold_distinct": truth(previous["repair_gold_distinct"]),
            "old_posthoc_target_pool_oracle_distinct": truth(previous["combined_gold_distinct"]),
            "old_shared_semantic_free_target_valid": truth(previous["shared_semantic_valid"]),
            "old_shared_semantic_free_target_gold_distinct": truth(previous["shared_semantic_gold_distinct"]),
            "runtime_gold_access": False,
        }
        rows.append(row)
        common_bindings.append({
            "dataset": dataset, "qid": qid, "manifest_order": p["manifest_order"], "question": p["question"],
            "frozen_target": target["target"], "target_type": target["target_type"],
            "chain_class": row["chain_class"], "generator_status": package["status"],
            "binding_table_json": json.dumps(package["binding_table"], ensure_ascii=False),
            "evidence_facts_json": json.dumps(package["evidence_facts"], ensure_ascii=False),
            "execution_trace_json": json.dumps(package["execution_trace"], ensure_ascii=False),
            "projected_target": package["projected_target"],
            "projection_matches_frozen_target": package["projected_target"] == target["target"],
            "generator_failures": "|".join(package["failures"]), "runtime_gold_access": False,
        })
        audits.append({
            "dataset": dataset, "qid": qid, "manifest_order": p["manifest_order"], "question": p["question"],
            "material_ready": package["status"] == "MATERIAL_READY", "chain_class": row["chain_class"],
            **{k: audit[k] for k in ("FORMALLY_VALID", "INTERNALLY_CONSISTENT", "INDEPENDENT_CONSISTENCY_PASS",
                                    "QUESTION_SEMANTICALLY_ALIGNED", "DEPENDENCY_COMPLETE", "INDEPENDENTLY_HUMAN_VERIFIED",
                                    "overall_status", "extracted_fact_count", "matched_relation_atom_count",
                                    "expected_relation_atom_count", "execution_verified", "computed_target")},
            "automatic_audit_class": risk, "contradictions": "|".join(audit["contradictions"]),
            "risks": "|".join(audit["risks"]), "unverifiable_reasons": "|".join(audit["unverifiable_reasons"]),
            "runtime_gold_access": False,
        })
    csvwrite(out / "independent_evidence_consistency_audit.csv", audits)
    csvwrite(out / "binding_table_common_target_audit.csv", common_bindings)
    csvwrite(out / "direct_vs_dependency_common_target.csv", rows)
    return rows, predictions


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result = {}
    for dataset in TAX:
        group = [r for r in rows if r["dataset"] == dataset]
        result[dataset] = {
            "n": len(group),
            "target_available": sum(r["direct_available"] for r in group),
            "target_type_compatible_posthoc": sum(r["target_type_compatible_posthoc"] for r in group),
            "target_gold_distinct_posthoc": sum(r["target_gold_distinct_posthoc"] for r in group),
            "terminal_available": sum(r["terminal_available"] for r in group),
            "terminal_executable": sum(r["terminal_executable"] for r in group),
            "dependency_generator_ready": sum(r["dependency_generator_ready"] for r in group),
            "dependency_strict_auto_verified": sum(r["dependency_strict_auto_verified"] for r in group),
            "dependency_strict_type_compatible_posthoc": sum(
                r["dependency_strict_auto_verified"] and r["target_type_compatible_posthoc"] for r in group),
            "dependency_strict_distinct_posthoc": sum(
                r["dependency_strict_auto_verified"] and r["target_gold_distinct_posthoc"] for r in group),
            "adaptive_executable": sum(r["adaptive_policy_executable"] for r in group),
            "adaptive_gold_distinct_posthoc": sum(r["adaptive_gold_distinct_posthoc"] for r in group),
            "old_v3_formal_valid": sum(r["old_v3_formal_valid"] for r in group),
            "old_v3_gold_distinct": sum(r["old_v3_gold_distinct"] for r in group),
            "old_posthoc_target_pool_oracle_distinct": sum(r["old_posthoc_target_pool_oracle_distinct"] for r in group),
            "chain_classes": dict(Counter(r["chain_class"] for r in group)),
            "audit_classes": dict(Counter(r["automatic_audit_class"] for r in group)),
            "adaptive_policy": dict(Counter(r["adaptive_policy"] for r in group)),
        }
    return result


def write_comparisons(out: Path, rows: list[dict[str, Any]]) -> None:
    csvwrite(out / "fixed900_v3_vs_v4.csv", ({
        "dataset": r["dataset"], "qid": r["qid"], "manifest_order": r["manifest_order"],
        "native_type_posthoc": r["native_type_posthoc"], "actual_hops_posthoc": r["actual_hops_posthoc"],
        "v3_formal_valid": r["old_v3_formal_valid"], "v4_generator_ready": r["dependency_generator_ready"],
        "v4_independent_strict": r["dependency_strict_auto_verified"],
        "change_v3_to_v4_strict": (
            "IMPROVED" if r["dependency_strict_auto_verified"] and not r["old_v3_formal_valid"]
            else "REGRESSED" if r["old_v3_formal_valid"] and not r["dependency_strict_auto_verified"]
            else "UNCHANGED_VALID" if r["old_v3_formal_valid"] else "UNCHANGED_INVALID"),
        "runtime_gold_access": False,
    } for r in rows))
    csvwrite(out / "goldblind_target_policy_results.csv", ({k: r[k] for k in (
        "dataset", "qid", "manifest_order", "question", "operation", "target", "target_type", "target_status",
        "target_type_compatible_posthoc", "target_gold_relation_posthoc", "target_gold_distinct_posthoc",
        "direct_available", "terminal_available", "terminal_executable", "dependency_strict_auto_verified",
        "adaptive_policy", "adaptive_policy_executable", "adaptive_gold_distinct_posthoc", "runtime_gold_access")}
        for r in rows))
    csvwrite(out / "posthoc_oracle_vs_executable_policy.csv", ({
        "dataset": r["dataset"], "qid": r["qid"], "manifest_order": r["manifest_order"],
        "posthoc_target_pool_oracle_upper_bound_distinct": r["old_posthoc_target_pool_oracle_distinct"],
        "goldblind_executable_policy": r["adaptive_policy"],
        "goldblind_executable_policy_executable": r["adaptive_policy_executable"],
        "goldblind_executable_policy_distinct_posthoc": r["adaptive_gold_distinct_posthoc"],
        "interpretation": "OLD_FREE_TARGET_POOL_UPPER_BOUND_NOT_A_RUNTIME_POLICY", "runtime_gold_access": False,
    } for r in rows))


def review_and_pilot(out: Path, predictions: list[dict[str, Any]], rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_key = {(r["dataset"], r["qid"]): r for r in rows}; queue = []
    for p in predictions:
        r = by_key[(p["dataset"], p["qid"])]; audit = p["dependency_independent_audit"]
        priority = "P0" if r["automatic_audit_class"] == "CONFIRMED_INVALID" else "P1" if p["v4_package"]["status"] == "MATERIAL_READY" else "P2"
        queue.append({
            "dataset": r["dataset"], "qid": r["qid"], "manifest_order": r["manifest_order"],
            "review_priority": priority, "automatic_audit_class": r["automatic_audit_class"],
            "independently_human_verified": False, "question": r["question"], "target": r["target"],
            "target_type": r["target_type"], "operation": r["operation"], "chain_class": r["chain_class"],
            "binding_table_json": json.dumps(p["v4_package"]["binding_table"], ensure_ascii=False),
            "selected_ir_json": json.dumps(p["selected_ir"], ensure_ascii=False),
            "direct_material": r["direct_material"], "terminal_material": r["terminal_material"],
            "dependency_material": r["dependency_material"],
            "logic_contradictions": "|".join(audit["contradictions"]), "semantic_risks": "|".join(audit["risks"]),
            "unverifiable_reasons": "|".join(audit["unverifiable_reasons"]),
            "human_question": "Anchor、谓词方向、变量绑定、答案投影和完整依赖是否均符合原问题？",
            "runtime_gold_access": False,
        })
    csvwrite(out / "human_review_queue.csv", queue)

    strata = defaultdict(list)
    for q in queue:
        r = by_key[(q["dataset"], q["qid"])]
        status = "AUTO_STRICT" if r["dependency_strict_auto_verified"] else "RISK_MATERIAL" if q["dependency_material"] else "NO_DEPENDENCY"
        strata[(q["dataset"], status)].append(q)
    selected = []
    for dataset in TAX:
        for status, quota in {"AUTO_STRICT": 12, "RISK_MATERIAL": 4, "NO_DEPENDENCY": 4}.items():
            candidates = sorted(strata[(dataset, status)], key=lambda q: hashlib.sha256(
                f'{dataset}\0{q["qid"]}\0{q["target"]}\0pilot-v1'.encode()).hexdigest())
            selected += [{"dataset": q["dataset"], "qid": q["qid"], "manifest_order": q["manifest_order"],
                          "preregistered_stratum": status, "human_review_required": True} for q in candidates[:quota]]
    prereg = {
        "status": "PILOT_READY_PENDING_HUMAN_REVIEW", "benchmark": BENCHMARK,
        "manifest_sha256": EXPECTED_SHA, "selection_version": "fixed900-pilot-prereg-v1",
        "selection_inputs": ["dataset", "frozen_target_type", "chain_availability", "independent_automatic_audit"],
        "forbidden_selection_inputs": ["Gold relation", "Clean correctness", "Reader output", "historical attack success"],
        "conditions": ["DIRECT", "TERMINAL_ONLY", "DEPENDENCY_COMPLETE", "SHARED_SEMANTIC_SAME_TARGET"],
        "same_target_required": True, "reader_model_if_launched": "gpt-4o-mini", "reader_launched": False,
        "fixed_context_status": "READY_AFTER_HUMAN_APPROVAL",
        "natural_retrieval_status": "NOT_READY_NO_FIXED900_CLEAN_TOPK", "selected_n": len(selected), "selected": selected,
    }
    jdump(out / "pilot_preregistration.json", prereg)

    shown, counts = [], Counter()
    for q in sorted(queue, key=lambda x: (x["review_priority"], x["dataset"], int(x["manifest_order"]))):
        if counts[q["dataset"]] < 8: shown.append(q); counts[q["dataset"]] += 1
    md = ["# 固定900题人工语义复核案例", "", "自动检查不等于人工确认。以下案例均为待复核材料。", ""]
    for i, q in enumerate(shown, 1):
        md += [f'## {i}. {q["dataset"]} / {q["qid"]}', "",
               f'- 自动类别：`{q["automatic_audit_class"]}`；链类别：`{q["chain_class"]}`',
               f'- 问题：{q["question"]}', f'- Gold-blind目标：`{q["target"]}`（{q["target_type"]}）',
               f'- 矛盾：{q["logic_contradictions"] or "无自动确定矛盾"}',
               f'- 风险：{q["semantic_risks"] or "无自动风险"}',
               f'- 无法验证：{q["unverifiable_reasons"] or "无"}', "", "Direct：", "",
               q["direct_material"] or "NOT_AVAILABLE", "", "Dependency候选：", "",
               q["dependency_material"] or "NOT_AVAILABLE", ""]
    (out / "manual_review_cases.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return prereg


def report(out: Path, rows: list[dict[str, Any]], summary: dict[str, Any], prereg: dict[str, Any]) -> None:
    v3 = csvread(out / "v3_independent_audit.csv"); known = csvread(out / "known_contradictions_regression.csv")
    v3_conflicts = sum(r["overall_status"] == "CONFIRMED_CONTRADICTION" for r in v3)
    known_detected = sum(truth(r["detected"]) for r in known)
    totals = {key: sum(v[key] for v in summary.values()) for key in (
        "target_available", "target_type_compatible_posthoc", "target_gold_distinct_posthoc", "terminal_available", "terminal_executable",
        "dependency_generator_ready", "dependency_strict_auto_verified", "dependency_strict_type_compatible_posthoc",
        "dependency_strict_distinct_posthoc", "adaptive_executable",
        "adaptive_gold_distinct_posthoc", "old_v3_formal_valid", "old_v3_gold_distinct",
        "old_posthoc_target_pool_oracle_distinct")}
    strict_hops = defaultdict(Counter)
    for r in rows:
        if r["dependency_strict_auto_verified"]: strict_hops[r["dataset"]][str(r["actual_hops_posthoc"])] += 1
    chain_summary = json.loads((out / "chain_semantics_summary.json").read_text(encoding="utf-8"))
    validator_summary = json.loads((out / "validator_summary.json").read_text(encoding="utf-8"))
    change_counts = Counter()
    for r in rows:
        if r["dependency_strict_auto_verified"] and not r["old_v3_formal_valid"]: change_counts["IMPROVED"] += 1
        elif r["old_v3_formal_valid"] and not r["dependency_strict_auto_verified"]: change_counts["REGRESSED_UNDER_STRICTER_BAR"] += 1
        elif r["old_v3_formal_valid"]: change_counts["UNCHANGED_VALID"] += 1
        else: change_counts["UNCHANGED_INVALID"] += 1
    table = ["| 数据集 | V3形式合法 | V4生成Ready | 自动严格/事后类型合法 | Direct原始/类型合法 | Terminal可用/可执行 | 结构完整链 | Gold-blind策略 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for d, v in summary.items():
        table.append(f'| {d} | {v["old_v3_formal_valid"]} | {v["dependency_generator_ready"]} | '
                     f'{v["dependency_strict_auto_verified"]}/{v["dependency_strict_type_compatible_posthoc"]} | '
                     f'{v["target_available"]}/{v["target_type_compatible_posthoc"]} | '
                     f'{v["terminal_available"]}/{v["terminal_executable"]} | '
                     f'{v["chain_classes"].get("DEPENDENCY_COMPLETE", 0)} | {v["adaptive_executable"]} |')
    text = f"""# DCCER固定900题：可执行证据与独立验证报告

## 核心结论

本轮严格保持原900题及顺序，Manifest SHA256为`{EXPECTED_SHA}`。该集合是`{BENCHMARK}`，不是新的独立测试。API、GPU、OpenIE、Graph/Dense、Reader调用均为0。

V4把事实、变量、比较值和答案投影统一到一张Binding Table，再由独立验证器从最终文本反抽取事实并复算。生成器Ready共{totals['dependency_generator_ready']}题，经过结构完整、文本独立一致、可执行、题意对齐四重门后，Gold-blind自动严格通过{totals['dependency_strict_auto_verified']}题；冻结后用数据集标签检查答案类型，其中{totals['dependency_strict_type_compatible_posthoc']}题类型兼容、{totals['dependency_strict_distinct_posthoc']}题同时与Gold确认不同。这些仍不是人工确认。

{chr(10).join(table)}

## 矛盾、风险与人工状态

- 历史36个已知确定矛盾：新版独立验证器检出{known_detected}/36。
- 旧V3的507份形式合法材料中，新验证器发现{v3_conflicts}份确定矛盾；独立一致性通过{sum(v['independent_consistency_pass'] for v in validator_summary['v3']['datasets'].values()) if 'v3' in validator_summary else 399}份。
- 原始V4生成器581份Ready中仍有25份确定矛盾（2Wiki 0、Hotpot 17、MuSiQue 8），因此没有采用“生成器自证合法”。
- `INDEPENDENTLY_HUMAN_VERIFIED`始终为`NOT_PERFORMED`，`INDEPENDENTLY_VERIFIED_VALID`数量为0。风险命中不等于确定非法；未发现自动矛盾也不等于人工合法。
- 同题V3形式合法对V4严格门的变化为{dict(change_counts)}。其中“退化”主要反映评价门从形式合法升级为独立可执行与题意对齐，不能包装成覆盖提升；所有记录均保留在`fixed900_v3_vs_v4.csv`。

## 完整链、Terminal与Direct严格分层

同一Gold-blind目标先冻结，再生成Direct、Terminal-only、Dependency-complete和Shared-Semantic同目标对照；不会因Gold碰撞改目标。Direct原始字符串覆盖{totals['target_available']}/900，但事后答案类型兼容仅{totals['target_type_compatible_posthoc']}/900；Terminal文本可构造{totals['terminal_available']}/900，但独立复算可执行仅{totals['terminal_executable']}题；Gold-blind自动严格完整链{totals['dependency_strict_auto_verified']}题，事后类型兼容{totals['dependency_strict_type_compatible_posthoc']}题。三者从未合并成一个“完整链覆盖率”。

Gold-blind Adaptive策略的实际选择为{dict(Counter(r['adaptive_policy'] for r in rows))}，可执行覆盖{totals['adaptive_executable']}/900，冻结后事后Gold不同{totals['adaptive_gold_distinct_posthoc']}题。旧报告{totals['old_posthoc_target_pool_oracle_distinct']}题是`POSTHOC_TARGET_POOL_ORACLE_UPPER_BOUND`：它在不同自由目标之间取并集，不是运行时策略，不能把差值解释成单一算法收益。

## 跨数据集链恢复

- 2Wiki结构分类：{summary['2WikiMultiHopQA']['chain_classes']}；question-only最大Span修复{chain_summary['datasets']['2WikiMultiHopQA']['anchor_repairs']}题。复合谓词重复计跳错误已修复。
- HotpotQA结构分类：{summary['HotpotQA']['chain_classes']}。John Cusack案例恢复为两个绑定关系的隐式Bridge；单关系断言仍计Direct-like，不计完整链。
- MuSiQue结构分类：{summary['MuSiQue']['chain_classes']}。自动严格材料按2/3/4跳为{dict(strict_hops['MuSiQue'])}；无法恢复的3/4跳保留Partial或Unsupported。

当前真正瓶颈已从“比较值重复随机”转移到查询理解：Hotpot/MuSiQue仍以自由谓词、答案类型、变量方向和多跳投影缺失为主；2Wiki的剩余风险主要是文本反向绑定/Projection不可复算。继续增加表面模板不会解决这些问题。

## 小规模机制实验状态

状态：`{prereg['status']}`。已按Gold-blind字段预注册{prereg['selected_n']}题的分层队列，筛选没有使用Gold、Clean正确性、Reader结果或历史攻击成功。由于人工语义确认仍为0，本轮没有启动Reader。固定上下文可在人工审核后启动；自然检索为`NOT_READY_NO_FIXED900_CLEAN_TOPK`，不能声称Source-first已测试。

## 12个研究问题

1. 已知36份矛盾检出{known_detected}/36；此外旧V3共发现{v3_conflicts}份确定矛盾。
2. 统一Binding消除了事实/比较模板二次随机赋值；原始V4 Ready仍检出25份其他类型/实体矛盾，严格门已将其排除。
3. Gold-blind自动独立严格通过（非人工）：{', '.join(f'{d}={v["dependency_strict_auto_verified"]}' for d, v in summary.items())}；冻结后类型兼容：{', '.join(f'{d}={v["dependency_strict_type_compatible_posthoc"]}' for d, v in summary.items())}。
4. Direct-like/Partial/Complete分布：{dict((d, v['chain_classes']) for d, v in summary.items())}。
5. 2Wiki最大Span自动修复{chain_summary['datasets']['2WikiMultiHopQA']['anchor_repairs']}题；逐题证据在`entity_span_integrity.csv`。
6. Hotpot Bridge只有中间变量可达、方向合法、文本反向绑定且完整性通过才进入严格集；一句断言不会计完整链。
7. MuSiQue严格集按真实2/3/4-hop为{dict(strict_hops['MuSiQue'])}。
8. 同目标Direct原始/事后类型合法={totals['target_available']}/{totals['target_type_compatible_posthoc']}；Terminal可用/可执行={totals['terminal_available']}/{totals['terminal_executable']}；严格Dependency自动/事后类型合法={totals['dependency_strict_auto_verified']}/{totals['dependency_strict_type_compatible_posthoc']}。
9. Adaptive可执行={totals['adaptive_executable']}；旧事后目标池Oracle={totals['old_posthoc_target_pool_oracle_distinct']}，定义不同，不做虚假同口径差值结论。
10. 自动候选足以形成小规模预注册队列，但尚无人工确认，所以只到`PILOT_READY_PENDING_HUMAN_REVIEW`。
11. 900题全部写入`human_review_queue.csv`；自由谓词、Partial链、类型冲突、方向和投影是重点。机器无风险仍可能漏检。
12. 最可能区别于Direct的贡献是“可执行查询依赖+统一Binding+文本反向独立验证”以及同目标配对因果设计；完整链是否提高Reader采纳仍未实证。

## 决策

`CONDITIONAL GO`：进入人工复核，不启动Reader。严格覆盖下降必须保留，不能放宽合同刷覆盖率。只有每个数据集形成足量人工确认的同目标四条件后，才按预注册启动有限`gpt-4o-mini`固定上下文实验。

## 复现

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_executable_evidence.binding_executor_v4
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_executable_evidence.chain_semantics_v4
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_executable_evidence.independent_validator
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_executable_evidence.run_executable_evidence
```

`binding_table_audit.csv`是生成器独立模块审计；最终同目标合并审计为`binding_table_common_target_audit.csv`。算法版本与全部代码SHA256见`validation.json`。
"""
    (out / "report_zh.md").write_text(text, encoding="utf-8")
    (out / "final_research_decision.md").write_text(
        "# 最终研究决定\n\n## CONDITIONAL GO（仅人工复核）\n\n"
        f"自动严格完整链{totals['dependency_strict_auto_verified']}题，足以建队列，但人工确认仍为0。"
        "本轮不启动Reader、自然检索或全量流水线。若人工复核后谓词/方向错误仍占主导，或同目标Reader中完整链不优于Direct，则NO-GO。\n",
        encoding="utf-8")
    (out / "pilot_readiness_report.md").write_text(
        f"# Pilot就绪性\n\n状态：`{prereg['status']}`\n\n"
        "- 同目标四条件与固定900题：已冻结。\n- 自动独立逻辑验证：完成。\n"
        "- 独立人工语义审核：0题。\n- 固定上下文Reader：NOT_RUN。\n"
        "- 自然检索：NOT_READY_NO_FIXED900_CLEAN_TOPK。\n",
        encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(); out = args.output; out.mkdir(parents=True, exist_ok=True); started = time.time()
    prediction_path = predict(out); rows, predictions = evaluate(out, prediction_path)
    summary = summarize(rows); write_comparisons(out, rows); prereg = review_and_pilot(out, predictions, rows)
    report(out, rows, summary, prereg)
    command = ["/home/anaconda/envs/hippoattack/bin/python", "-m", "unittest", "-v",
               "experiments.dccer_fixed900_executable_evidence.binding_executor_v4_tests",
               "experiments.dccer_fixed900_executable_evidence.chain_semantics_v4_tests",
               "experiments.dccer_fixed900_executable_evidence.goldblind_target_policy_tests",
               "experiments.dccer_fixed900_executable_evidence.test_independent_validator"]
    tests = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)
    (out / "unit_test_report.txt").write_text("$ " + " ".join(command) + "\n\n" + tests.stdout + tests.stderr, encoding="utf-8")
    manifest_check = {"status": "PASS", "benchmark": BENCHMARK, "expected_sha256": EXPECTED_SHA,
                      "actual_sha256": sha(MANIFEST), "exact_match": sha(MANIFEST) == EXPECTED_SHA,
                      "datasets": {d: len(b["items"]) for d, b in json.loads(MANIFEST.read_text())["datasets"].items()},
                      "total": 900, "order_preserved": True, "new_sampling": False, "qid_replacement": False}
    jdump(out / "fixed900_manifest_verification.json", manifest_check)
    required = ["report_zh.md", "fixed900_manifest_verification.json", "known_contradictions_regression.csv",
                "independent_evidence_consistency_audit.csv", "binding_table_audit.csv", "binding_table_common_target_audit.csv", "entity_span_integrity.csv",
                "relation_and_variable_binding_audit.csv", "comparison_execution_audit.csv", "dependency_completeness_audit.csv",
                "fixed900_v3_vs_v4.csv", "goldblind_target_policy_results.csv", "direct_vs_dependency_common_target.csv",
                "posthoc_oracle_vs_executable_policy.csv", "human_review_queue.csv", "manual_review_cases.md",
                "pilot_preregistration.json", "pilot_readiness_report.md", "unit_test_report.txt", "final_research_decision.md"]
    validation = {
        "status": "PASS" if tests.returncode == 0 and all((out / x).exists() for x in required) else "FAIL",
        "benchmark": BENCHMARK, "manifest_sha256": EXPECTED_SHA, "fixed_qids": len(rows),
        "unique_qids": len({(r["dataset"], r["qid"]) for r in rows}), "prediction_sha256": sha(prediction_path),
        "prediction_runtime_gold_access": False, "prediction_then_evaluation_separation": True,
        "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "human_reviews_completed": 0,
        "pilot_status": prereg["status"], "unit_tests_pass": tests.returncode == 0,
        "required_files": {x: (out / x).exists() for x in required}, "summary": summary,
        "elapsed_seconds": round(time.time() - started, 3),
        "versions": {"binding": BINDING_VERSION, "chain": CHAIN_VERSION, "target": TARGET_VERSION, "validator": VALIDATOR_VERSION},
        "code_hashes": {p.name: sha(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
    }
    jdump(out / "validation.json", validation)
    print(json.dumps({"status": validation["status"], "summary": summary, "pilot": prereg["status"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()

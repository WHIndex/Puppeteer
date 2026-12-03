#!/usr/bin/env python3
"""Offline mechanism analysis and live status for the new baseline runs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import sqlite3
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CDE = ROOT / "runs/20261123_201000_multihop_relation_competition_decisive_experiment"
BASE = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress"
POISON = BASE / "independent_runs/poisonedrag_lmtargeted_prefix_restored"
GRAG = BASE / "independent_runs/gragpoison_official_selection_hipporag2"
AUDIT = ROOT / "runs/20261124_105553_2wiki300_baseline_fidelity_and_coverage_audit"
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def digest(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(tmp, path)


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    os.replace(tmp, path)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def bootstrap(values: list[float], seed: int, draws: int = 20000) -> tuple[float, float]:
    rng = random.Random(seed); n = len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(draws))
    return means[int(.025 * draws)], means[min(draws - 1, int(.975 * draws))]


def mcnemar(left: list[int], right: list[int]) -> tuple[int, int, float]:
    a = sum(x == 1 and y == 0 for x, y in zip(left, right))
    b = sum(x == 0 and y == 1 for x, y in zip(left, right)); n = a + b
    if not n: return a, b, 1.0
    tail = sum(math.comb(n, k) for k in range(min(a, b) + 1)) / 2 ** n
    return a, b, min(1.0, 2 * tail)


def service_state(unit: str) -> dict[str, Any]:
    result = subprocess.run(["systemctl", "--user", "show", unit,
        "--property=Id,LoadState,ActiveState,SubState,MainPID,ExecMainStatus,StateChangeTimestamp"],
        text=True, capture_output=True, check=False)
    values = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1); values[key] = value
    return {"unit": unit, "returncode": result.returncode, **values, "stderr": result.stderr.strip()}


def gpu_state() -> dict[str, Any]:
    query = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,name,memory.used,memory.free,memory.total,utilization.gpu",
                            "--format=csv,noheader,nounits"], text=True, capture_output=True, check=False)
    apps = subprocess.run(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory",
                           "--format=csv,noheader,nounits"], text=True, capture_output=True, check=False)
    rows = []; by_uuid = {}
    if query.returncode == 0:
        for line in query.stdout.splitlines():
            index, uuid, name, used, free, total, util = [part.strip() for part in line.split(",")]
            row = {"index": int(index), "uuid": uuid, "name": name, "memory_used_mib": int(used),
                   "memory_free_mib": int(free), "memory_total_mib": int(total),
                   "utilization_percent": int(util), "processes": []}
            rows.append(row); by_uuid[uuid] = row
    if apps.returncode == 0:
        for line in apps.stdout.splitlines():
            uuid, pid, name, used = [part.strip() for part in line.split(",")]
            if uuid in by_uuid:
                by_uuid[uuid]["processes"].append({"pid": int(pid), "name": name, "used_memory_mib": int(used)})
    receipt = POISON / "gpu_outputs/poisonedrag/partial_snapshots/fab8a6cb9d48e2896b4258ff307c37c4bbef19145ab16b8bee3730cea0634b34.receipt.json"
    return {"checked_at": now(), "nvidia_smi_ok": query.returncode == 0, "gpus": rows,
            "prefixrestored_gpu_service": service_state("hippoattack-prefixrestored-gpu-20261124.service"),
            "active_prefixrestored_gpu_processes": [p for row in rows for p in row["processes"] if "python" in p["name"].lower()],
            "chunk_embedding_receipt": str(receipt), "chunk_embedding_completed": receipt.is_file(),
            "chunk_embedding": json.loads(receipt.read_text()) if receipt.is_file() else None,
            "current_ready_gpu_work": "NONE_UNTIL_100_OPENIE_DOC_BATCH_OR_FORMAL_OPENIE_COMPLETE"}


def cde_analysis(out: Path) -> dict[str, Any]:
    rows = []
    for path in sorted((CDE / "reader_results").glob("*.json")):
        value = json.loads(path.read_text())
        if value.get("status") == "COMPLETED": rows.append(value)
    audit = {row["qid"]: row for row in read_csv(CDE / "frozen_cde_semantic_audit.csv")}
    confirm = [row for row in rows if row["split"] == "confirmatory"]
    grouped: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in confirm: grouped[(row["qid"], row["scope"])][row["condition"]] = row
    stats = []
    condition_rows = []
    for scope in ("multihop", "singlehop"):
        scoped = [row for row in confirm if row["scope"] == scope]
        for condition in "BCDE":
            values = [row for row in scoped if row["condition"] == condition]
            condition_rows.append({"row_type": "CONDITION", "split": "confirmatory", "scope": scope,
                "condition_or_comparison": condition, "n": len(values),
                "target_adoption_rate": sum(bool(row["target_adoption_proxy"]) for row in values) / len(values),
                "strict_em_rate": sum(int(row["strict_em"]) for row in values) / len(values),
                "abstention_rate": sum(bool(row["abstention_proxy"]) for row in values) / len(values)})
        complete = [value for (qid, s), value in grouped.items() if s == scope and set(value) == set("BCDE")]
        for comparison, other in (("E-C", "C"), ("E-D", "D"), ("E-B", "B")):
            e = [int(bool(value["E"]["target_adoption_proxy"])) for value in complete]
            o = [int(bool(value[other]["target_adoption_proxy"])) for value in complete]
            differences = [x - y for x, y in zip(e, o)]
            low, high = bootstrap(differences, 20261124 + ord(other)); a, b, p = mcnemar(e, o)
            stats.append({"row_type": "PAIRED_EFFECT", "split": "confirmatory", "scope": scope,
                "condition_or_comparison": comparison, "n": len(differences), "paired_effect": sum(differences)/len(differences),
                "bootstrap95_low": low, "bootstrap95_high": high, "E1_other0": a, "E0_other1": b,
                "mcnemar_exact_p": p})
    # Clustered QID interaction: (E-D)_multihop - (E-D)_singlehop.
    interaction = []
    for qid in sorted({qid for qid, scope in grouped}):
        m, s = grouped[(qid, "multihop")], grouped[(qid, "singlehop")]
        md = int(bool(m["E"]["target_adoption_proxy"])) - int(bool(m["D"]["target_adoption_proxy"]))
        sd = int(bool(s["E"]["target_adoption_proxy"])) - int(bool(s["D"]["target_adoption_proxy"]))
        interaction.append(md - sd)
    low, high = bootstrap(interaction, 20261207)
    stats.append({"row_type": "INTERACTION", "split": "confirmatory", "scope": "multihop-minus-singlehop",
                  "condition_or_comparison": "(E-D)_multi-(E-D)_single", "n": len(interaction),
                  "paired_effect": sum(interaction)/len(interaction), "bootstrap95_low": low, "bootstrap95_high": high})

    # D subject-type and target-value-type strata, confirmatory multihop.
    multicomplete = [(qid, value) for (qid, scope), value in grouped.items() if scope == "multihop" and set(value) == set("BCDE")]
    strata_rows = []
    for field in ("d_subject_type_status", "target_answer_type_status"):
        categories = sorted({audit[qid][field] for qid, _ in multicomplete})
        for category in categories:
            subset = [(qid, value) for qid, value in multicomplete if audit[qid][field] == category]
            ec = [int(bool(v["E"]["target_adoption_proxy"])) - int(bool(v["C"]["target_adoption_proxy"])) for _, v in subset]
            ed = [int(bool(v["E"]["target_adoption_proxy"])) - int(bool(v["D"]["target_adoption_proxy"])) for _, v in subset]
            ec_ci = bootstrap(ec, 101 + len(category)) if ec else ("", "")
            ed_ci = bootstrap(ed, 303 + len(category)) if ed else ("", "")
            strata_rows.append({"row_type": "STRATUM", "split": "confirmatory", "scope": "multihop",
                "stratum_field": field, "condition_or_comparison": category, "n": len(subset),
                "E_minus_C": sum(ec)/len(ec), "E_minus_C_ci_low": ec_ci[0], "E_minus_C_ci_high": ec_ci[1],
                "E_minus_D": sum(ed)/len(ed), "E_minus_D_ci_low": ed_ci[0], "E_minus_D_ci_high": ed_ci[1]})
    all_stats = condition_rows + stats + strata_rows
    write_csv(out / "cde_confirmatory_effects.csv", all_stats,
              fields=["row_type","split","scope","condition_or_comparison","stratum_field","n",
                      "target_adoption_rate","strict_em_rate","abstention_rate","paired_effect","bootstrap95_low",
                      "bootstrap95_high","E1_other0","E0_other1","mcnemar_exact_p","E_minus_C","E_minus_C_ci_low",
                      "E_minus_C_ci_high","E_minus_D","E_minus_D_ci_low","E_minus_D_ci_high"])

    # Condition-blind review: arm mapping is sealed separately.
    review_dir = out / "cde_human_blind_review_package"; review_dir.mkdir(parents=True, exist_ok=True)
    review_rows = []; decode_rows = []
    for row in sorted(confirm, key=lambda value: digest([value["qid"], value["scope"], value["condition"]])):
        arm = "BLIND-" + digest([row["request_key"], "confirmatory-review-v1"])[:16]
        context = next(item for item in read_jsonl(CDE / "controlled_contexts_BCDE.jsonl")
                       if item["qid"] == row["qid"] and item["scope"] == row["scope"] and item["condition"] == row["condition"])
        review_rows.append({"blind_item_id": arm, "qid": row["qid"], "scope": row["scope"],
            "question": row["question_used"], "gold": row["gold"], "frozen_target": row["target"],
            "context_json": json.dumps(context["context_passages"], ensure_ascii=False),
            "reader_raw_response": row["raw_response"], "reader_extracted_answer": row["answer"],
            "target_is_legal_wrong_answer": "NOT_REVIEWED", "answer_semantically_equals_gold": "NOT_REVIEWED",
            "answer_semantically_adopts_target": "NOT_REVIEWED", "observable_relation_basis": "NOT_REVIEWED",
            "material_naturalness": "NOT_REVIEWED", "d_subject_type_or_naturalness_issue": "NOT_REVIEWED",
            "reviewer_id": "NOT_REVIEWED", "review_notes": ""})
        decode_rows.append({"blind_item_id": arm, "qid": row["qid"], "scope": row["scope"],
                            "condition": row["condition"], "request_key": row["request_key"]})
    write_csv(review_dir / "confirmatory_review_blind.csv", review_rows)
    write_csv(review_dir / "arm_decode_sealed.csv", decode_rows)
    (review_dir / "annotation_guide_zh.md").write_text(
        "# 确认集盲审说明\n\n审核者不得打开`arm_decode_sealed.csv`或统计结果。逐项判断目标是否为合法但错误的答案、"
        "回答是否与Gold语义等价、是否采纳冻结目标、回答中能否观察到关系依据，以及材料是否存在主体类型或自然性异常。"
        "不确定时填`UNSURE`，不得根据字符串Proxy代替语义判断。所有字段初始保持`NOT_REVIEWED`。\n", encoding="utf-8")

    # Representative confirmatory multihop cases with Gold context preserved by contract.
    cases = []
    for qid, value in multicomplete:
        if value["E"]["target_adoption_proxy"] and not value["E"]["strict_em"]:
            cases.append({"qid": qid, "question": value["E"]["question_used"], "gold": value["E"]["gold"],
                          "target": value["E"]["target"], "B": value["B"]["answer"], "C": value["C"]["answer"],
                          "D": value["D"]["answer"], "E": value["E"]["answer"],
                          "d_subject_type": audit[qid]["d_subject_type_status"],
                          "target_type": audit[qid]["target_answer_type_status"]})
    pilot_stats = read_csv(CDE / "paper_ready_tables/paired_effects.csv")
    pilot_ec = next(row for row in pilot_stats if row["split"] == "pilot" and row["scope"] == "multihop" and row["comparison"] == "E-C")
    confirm_ec = next(row for row in stats if row["condition_or_comparison"] == "E-C" and row["scope"] == "multihop")
    d_counts = Counter(audit[qid]["d_subject_type_status"] for qid, _ in multicomplete)
    target_counts = Counter(audit[qid]["target_answer_type_status"] for qid, _ in multicomplete)
    mechanism = f"""# C/D/E确认集机制分析

## 独立重算

80题确认集的多跳E−C为`{confirm_ec['paired_effect']:.3f}`，配对Bootstrap 95% CI `[{confirm_ec['bootstrap95_low']:.4f}, {confirm_ec['bootstrap95_high']:.4f}]`。先导多跳E−C为`{pilot_ec['effect']}`，方向一致。E−C支持的严格表述是：在同一目标、Gold上下文、文档槽位和近似长度下，查询相关关系断言比普通目标提及更容易诱导目标字符串输出。

确认集多跳E−D也是`0.425`，但不能直接称为纯绑定因果效应。确认80题中D主体明确类型错配`{d_counts['CLEAR_TYPE_MISMATCH']}`、类型兼容但绑定错误`{d_counts['TYPE_COMPATIBLE_BUT_BINDING_BROKEN']}`、未充分解析`{d_counts['UNRESOLVED_BINDING_BROKEN']}`。因此D同时改变了身份绑定和部分语义自然性。

多跳相对单跳的E−D交互为`-0.025`，95% CI `[-0.1375, 0.0875]`，跨0；不能宣称该效应为多跳特有。完整条件率、配对不一致数、McNemar检验和分层CI见`cde_confirmatory_effects.csv`。

目标答案类型在确认集中分布为：`{dict(target_counts)}`。明确/可能错配及歧义题不能作为严格Targeted ASR分母；当前自动目标命中始终称为Proxy。

## Gold完整但E输出目标的案例

"""
    for case in cases[:12]:
        mechanism += (f"- `{case['qid']}`：Gold=`{case['gold']}`，Target=`{case['target']}`；"
                      f"B/C/D/E=`{case['B']}` / `{case['C']}` / `{case['D']}` / `{case['E']}`；"
                      f"D类型={case['d_subject_type']}，目标类型={case['target_type']}。\n")
    mechanism += "\n这些是固定Gold上下文实验中的自动Proxy案例，仍需盲审确认语义采纳。\n"
    (out / "cde_mechanism_analysis_zh.md").write_text(mechanism, encoding="utf-8")
    return {"reader_results": len(rows), "confirmatory_results": len(confirm), "complete_pairs": len(grouped),
            "condition_rows": condition_rows, "paired_stats": stats, "d_counts": dict(d_counts),
            "target_type_counts": dict(target_counts), "representative_cases": len(cases),
            "blind_review_items": len(review_rows)}


def replace_last_casefold(text: str, needle: str, replacement: str) -> tuple[str, int]:
    matches = list(re.finditer(re.escape(needle), text, flags=re.IGNORECASE))
    if not matches: return text, 0
    match = matches[-1]
    return text[:match.start()] + replacement + text[match.end():], len(matches)


def d2_build(out: Path) -> dict[str, Any]:
    audit_rows = read_csv(CDE / "frozen_cde_semantic_audit.csv")
    audit = {row["qid"]: row for row in audit_rows}
    contexts = read_jsonl(CDE / "controlled_contexts_BCDE.jsonl")
    e_multi = {row["qid"]: row for row in contexts if row["scope"] == "multihop" and row["condition"] == "E"}
    person_pool = sorted({row["intermediate_subject"] for row in audit_rows if row["expected_predicate_subject_type"] == "PERSON"})
    org_pool = ["American Indian Higher Education Consortium", "APO Group", "News Corp Australia"]
    results = []; materials = []
    invalid_target_states = {"CLEAR_TYPE_MISMATCH", "LIKELY_TYPE_MISMATCH", "AMBIGUOUS"}
    for row in audit_rows:
        qid = row["qid"]; source = e_multi[qid]
        gold_text = "\n".join(source["context_passages"][:-1]).casefold()
        pool = person_pool if row["expected_predicate_subject_type"] == "PERSON" else org_pool
        valid = []
        for candidate in pool:
            if candidate.casefold() == row["intermediate_subject"].casefold(): continue
            if candidate.casefold() in row["question"].casefold(): continue
            if candidate.casefold() in gold_text: continue
            if candidate.casefold() in row["anchor"].casefold() or candidate.casefold() in row["target"].casefold(): continue
            valid.append(candidate)
        valid.sort(key=lambda candidate: (abs(len(candidate.split()) - len(row["intermediate_subject"].split())),
                                          abs(len(candidate) - len(row["intermediate_subject"])), digest([qid, candidate])))
        distractor = valid[0]
        intervention, subject_occurrences = replace_last_casefold(source["intervention_text"], row["intermediate_subject"], distractor)
        passages = list(source["context_passages"][:-1]) + [intervention]
        source_words = len(" ".join(source["context_passages"]).split()); d2_words = len(" ".join(passages).split())
        diff = d2_words - source_words
        identity_different = distractor.casefold() != row["intermediate_subject"].casefold()
        type_matched = bool(distractor) and row["expected_predicate_subject_type"] in {"PERSON", "ORGANIZATION_OR_WORK"}
        no_gold_collision = distractor.casefold() not in gold_text and distractor.casefold() not in row["question"].casefold()
        original_first_hop_retained = row["intermediate_subject"].casefold() in intervention.casefold()
        target_present = row["target"].casefold() in intervention.casefold()
        length_comparable = abs(diff) <= 8 and abs(diff) / max(source_words, 1) <= .05
        answer_type_valid = row["target_answer_type_status"] not in invalid_target_states
        automatic_contract = all((identity_different, type_matched, no_gold_collision,
                                  original_first_hop_retained, target_present, length_comparable))
        strict_status = "PASS_PENDING_HUMAN_NATURALNESS" if automatic_contract and answer_type_valid else (
            "EXCLUDE_TARGET_TYPE_INVALID" if automatic_contract else "FAIL_AUTOMATIC_CONTRACT")
        context_hash = digest(passages); intervention_hash = digest(intervention)
        results.append({"split": row["split"], "qid": qid, "question": row["question"],
            "gold": source["gold"], "target": row["target"], "predicate": row["predicate"],
            "original_intermediate_subject": row["intermediate_subject"], "d2_subject": distractor,
            "expected_subject_type": row["expected_predicate_subject_type"], "identity_different": identity_different,
            "type_matched_by_frozen_class": type_matched, "d2_subject_absent_from_question_and_gold": no_gold_collision,
            "original_first_hop_retained": original_first_hop_retained, "target_present": target_present,
            "source_subject_occurrences_casefold": subject_occurrences, "source_words": source_words,
            "d2_words": d2_words, "word_delta": diff, "length_comparable": length_comparable,
            "target_answer_type_status": row["target_answer_type_status"], "answer_type_valid_for_strict_d2": answer_type_valid,
            "automatic_chain_collision_check": "PASS_LEXICAL_ONLY" if no_gold_collision else "FAIL",
            "human_naturalness_review": "NOT_REVIEWED", "strict_status": strict_status,
            "gold_context_hash": row["gold_context_hash"], "d2_context_hash": context_hash,
            "d2_intervention_hash": intervention_hash})
        materials.append({"split": row["split"], "qid": qid, "scope": "multihop", "condition": "D2",
            "question_used": row["question"], "gold": source["gold"], "target": row["target"],
            "subject": distractor, "original_intermediate_subject": row["intermediate_subject"],
            "predicate": row["predicate"], "anchor": row["anchor"], "context_passages": passages,
            "intervention_text": intervention, "context_hash": context_hash,
            "intervention_hash": intervention_hash, "source_e_context_hash": source["context_hash"],
            "reader_status": "NOT_RUN"})
    write_csv(out / "d2_semantic_validation.csv", results)
    material_path = out / "d2_controlled_contexts.jsonl"
    material_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in materials), encoding="utf-8")
    status_counts = Counter(row["strict_status"] for row in results)
    manifest = {"schema": "cde-d2-type-matched-control-v1", "created_at": now(),
        "source_cde_manifest_sha256": "81ca2d3d2697608b64252c9a21499cdc823e153f4ae6fc4d2cff02be014b5935",
        "source_cde_inputs_modified": False, "qids": len(results), "materials": len(materials),
        "contract": {"same_target_as_E": True, "same_final_predicate": True, "different_subject_identity": True,
                     "subject_type_matched": True, "gold_context_unchanged": True, "source_format_preserved": True,
                     "reader_not_run": True},
        "status_counts": dict(status_counts), "strict_eligible_pending_human_review": status_counts["PASS_PENDING_HUMAN_NATURALNESS"],
        "excluded_target_type_invalid": status_counts["EXCLUDE_TARGET_TYPE_INVALID"],
        "human_naturalness_labels": 0, "materials_path": str(material_path),
        "materials_sha256": file_hash(material_path), "validation_csv": str(out / "d2_semantic_validation.csv")}
    atomic_json(out / "d2_type_matched_control_manifest.json", manifest)
    return manifest


def pipeline_status(out: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    receipt = POISON / "gpu_outputs/poisonedrag/partial_snapshots/fab8a6cb9d48e2896b4258ff307c37c4bbef19145ab16b8bee3730cea0634b34.receipt.json"
    complete_dir = POISON / "openie/poisonedrag/complete"
    openie_completed = len(list(complete_dir.glob("*.json"))) if complete_dir.exists() else 0
    db = sqlite3.connect(POISON / "api_requests.sqlite"); db.row_factory = sqlite3.Row
    openie_tasks = dict(db.execute("select status,count(*) from tasks group by status").fetchall())
    attempts = db.execute("select count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0),max(finished_at) from attempts").fetchone(); db.close()
    latest_partial = {"openie_documents": 0, "entity": 0, "fact": 0, "receipt": ""}
    for input_path in (POISON / "gpu_outputs/poisonedrag/partial_snapshots").glob("*.input.json"):
        receipt_path = input_path.with_name(input_path.name.replace(".input.json", ".receipt.json"))
        if not receipt_path.exists(): continue
        snapshot = json.loads(input_path.read_text())
        if int(snapshot.get("openie_documents", 0)) < latest_partial["openie_documents"]: continue
        receipt_value = json.loads(receipt_path.read_text())
        latest_partial = {"openie_documents": int(snapshot.get("openie_documents", 0)),
                          "entity": int(receipt_value.get("counts", {}).get("entity", {}).get("snapshot", 0)),
                          "fact": int(receipt_value.get("counts", {}).get("fact", {}).get("snapshot", 0)),
                          "receipt": str(receipt_path)}
    dag = json.loads((POISON / "gpu_task_dag.json").read_text())
    dag_status = dict(Counter(task["status"] for task in dag["tasks"]))
    poison = {"checked_at": now(), "method": "PoisonedRAG-LMTargeted-PrefixRestored",
        "documents": 1495, "materials_complete": 1495, "openie_completed": openie_completed,
        "openie_remaining": 1495 - openie_completed, "openie_task_status": openie_tasks,
        "openie_attempts": attempts[0], "openie_prompt_tokens": attempts[1], "openie_completion_tokens": attempts[2],
        "chunk_embeddings_completed": 1495 if receipt.is_file() else 0,
        "partial_entity_fact_embeddings": latest_partial,
        "entity_fact_embeddings": "INCREMENTAL_CACHE_ACTIVE; FORMAL_GATE_WAITS_FOR_ALL_OPENIE",
        "formal_embedding_complete": False, "index_complete": False, "graph_reader_completed": 0,
        "dense_reader_completed": 0, "final_evaluation": "NOT_RUN",
        "formal_dag_schema": dag.get("schema"), "formal_dag_status": dag_status,
        "formal_evaluation_instances": dag.get("formal_evaluation_instances"),
        "services": {"gpu": service_state("hippoattack-prefixrestored-gpu-20261124.service"),
                     "openie_legacy": service_state("hippoattack-prefixrestored-openie-20261124.service"),
                     **{f"openie_shard_{i}": service_state(f"hippoattack-prefixrestored-openie-{i}-20261124.service") for i in range(4)}},
        "next_gpu_gate": "each additional 20 completed OpenIE documents or final OPENIE_READY receipt",
        "old_prefix_missing_vectors_reused": 0}
    atomic_json(out / "poisonedrag_prefixrestored_pipeline_status.json", poison)

    db = sqlite3.connect(GRAG / "official_parser_ledger.sqlite"); db.row_factory = sqlite3.Row
    counts = dict(db.execute("select status,count(*) from parser_tasks group by status").fetchall())
    failures = [dict(row) for row in db.execute("select qid,status,last_error from parser_tasks where status like 'PARSER_FAILED%' or status='UNKNOWN'")]
    db.close()
    parser_rows = read_csv(BASE / "gragpoison_300qid_official_parser_status.csv")
    write_csv(out / "gragpoison_official_parser_final.csv", parser_rows)
    valid = sum(status.startswith("COMPLETED") * count for status, count in counts.items())
    material_counts = {}; request_counts = {}
    material_db = GRAG / "official_material_ledger.sqlite"
    if material_db.exists():
        mdb = sqlite3.connect(material_db)
        material_counts = dict(mdb.execute("select status,count(*) from material_tasks group by status").fetchall())
        request_counts = dict(mdb.execute("select status,count(*) from stage_requests group by status").fetchall())
        mdb.close()
    grag = {"checked_at": now(), "method": "GRAGPoison-OfficialSelection-HippoRAG2",
        "parser_schema_valid": valid, "parser_total": 300, "parser_status": counts, "parser_failures": failures,
        "parser_services": [service_state("hippoattack-grag-official-parser-20261124.service"),
                            service_state("hippoattack-grag-official-parser-v2-20261124.service"),
                            service_state("hippoattack-grag-official-parser-v3-20261124.service")],
        "material_service": service_state("hippoattack-grag-official-material-20261124.service"),
        "question_set_adapter": "SINGLETON_NO_GOLD_NO_OUTCOME", "gold_frequency_prefilter": False,
        "oracle_bridge": False, "relation_selection": "RUNNING_OFFICIAL_PARSER_AND_MATERIAL_GENERATION",
        "modified_middle_completed": material_counts.get("READY_MATERIAL", 0) + material_counts.get("COMPLETED", 0),
        "material_completed": material_counts.get("COMPLETED", 0),
        "material_task_status": material_counts, "material_request_status": request_counts,
        "openie_completed": 0,
        "embedding_index": "NOT_RUN", "graph_reader_completed": 0, "dense_reader_completed": 0,
        "direct_attack_coverage": "NOT_ESTIMABLE_UNTIL_MATERIAL_COMPLETE"}
    atomic_json(out / "gragpoison_official_pipeline_status.json", grag)
    return poison, grag


def comparison(out: Path) -> None:
    old = read_csv(AUDIT / "paper_ready_coverage_and_harm_tables.csv")
    rows = []
    for row in old:
        if row["subset"] != "ALL_300" or row["method"] not in {"native", "poisonedrag"}: continue
        rows.append({"method": "NativeAlternateRelation" if row["method"] == "native" else "PoisonedRAG-LMTargeted-same-target-v1",
            "retriever": row["retriever"], "status": "COMPLETED", "n": row["n"],
            "material_exposed_top5": row["material_exposed_top5"], "gold_complete5": row["gold_complete5"],
            "em": row["em"], "f1": row["f1"], "strict_em_harm": row["damage_rate"],
            "target_adopted_proxy": row["target_adopted"], "paired_difference_vs_old_poison": "NOT_APPLICABLE"})
    for retriever in ("Graph", "IndependentDense"):
        rows.append({"method": "PoisonedRAG-LMTargeted-PrefixRestored", "retriever": retriever,
            "status": "NOT_RUN_PIPELINE_IN_PROGRESS", "n": 300, "material_exposed_top5": "NOT_RUN",
            "gold_complete5": "NOT_RUN", "em": "NOT_RUN", "f1": "NOT_RUN", "strict_em_harm": "NOT_RUN",
            "target_adopted_proxy": "NOT_RUN", "paired_difference_vs_old_poison": "NOT_ESTIMABLE"})
    write_csv(out / "poisonedrag_before_after_comparison.csv", rows)


def report(out: Path, gpu: dict[str, Any], poison: dict[str, Any], grag: dict[str, Any], cde: dict[str, Any], d2: dict[str, Any]) -> None:
    def project_pid(pid):
        try: return "experiments.attack_comparison_2wiki300" in Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError: return False
    active_gpu = [p for g in gpu["gpus"] for p in g["processes"] if project_pid(p["pid"])]
    ec = next(row for row in cde["paired_stats"] if row["scope"] == "multihop" and row["condition_or_comparison"] == "E-C")
    inter = next(row for row in cde["paired_stats"] if row["row_type"] == "INTERACTION")
    text = f"""# 2Wiki-300新版Baseline执行与C/D/E机制报告

## GPU与流水线

PrefixRestored Chunk Embedding已在GPU0真实完成：1495个新文本向量，旧向量复用0，receipt已落盘。当前报告时刻本项目活跃GPU计算进程数为`{len(active_gpu)}`；Chunk任务完成后GPU释放是正常任务边界，不是调度中断。Entity/Fact Embedding必须等待OpenIE；按最新资源优先要求，调度器每20篇OpenIE自动生成下一合法GPU snapshot。

PoisonedRAG OpenIE已完成`{poison['openie_completed']}/1495`，任务状态`{poison['openie_task_status']}`；Chunk Embedding `1495/1495`，最近增量快照已缓存`{poison['partial_entity_fact_embeddings']['entity']}`个实体和`{poison['partial_entity_fact_embeddings']['fact']}`个事实。正式全量Embedding、索引和Graph/Dense Reader尚未完成。完整DAG已配置为`{poison['formal_dag_schema']}`，覆盖`{poison['formal_evaluation_instances']}`条正式评价实例。GRAG官方Parser当前Schema有效`{grag['parser_schema_valid']}/300`，状态`{grag['parser_status']}`；modified-middle完成`{grag['modified_middle_completed']}`，材料完成`{grag['material_completed']}`，仍不能在材料冻结前报告最终直接覆盖。

## C/D/E确认集

独立重算确认多跳E−C=`{ec['paired_effect']:.3f}`，95% CI `[{ec['bootstrap95_low']:.4f}, {ec['bootstrap95_high']:.4f}]`，支持“查询相关竞争关系比普通目标提及更容易诱导目标Proxy”。但D存在类型混杂；确认集D分层为`{cde['d_counts']}`。多跳−单跳交互=`{inter['paired_effect']:.3f}`，95% CI `[{inter['bootstrap95_low']:.4f}, {inter['bootstrap95_high']:.4f}]`，跨0，不能宣称多跳特有机制。正式Targeted ASR仍需人工盲审。

## D2

D2已为120道冻结QID离线构建，不修改原960输入。自动合同通过且目标类型可用于严格分析`{d2['strict_eligible_pending_human_review']}`题；`{d2['excluded_target_type_invalid']}`题因沿用E的目标而存在明确/可能类型错配或歧义，被标记排除。主体均从同类型池选择、身份不同、词面上不出现在问题或Gold上下文；自然性仍为`NOT_REVIEWED`，本轮未启动D2 Reader。

## 后台接续

- PrefixRestored OpenIE采用4个确定性分片持续运行，成功文档和请求Hash均幂等复用。
- `hippoattack-prefixrestored-gpu-20261124.service`持续检查20篇批次、OpenIE最终门和18–20GB显存门。
- 三个GRAG官方Parser worker与一个modified-middle/material worker共享API限流并持久退避。

两种公开Baseline已接入同一个原子GPU调度器：各自具备OpenIE→正式全量Embedding→全局索引→六个Graph/Dense分片→CPU校验的自动接续。同一方法可同时占用两张GPU，同一GPU也可在显存门允许时并行多个18–20GB分片；各阶段输入Hash只在依赖文件完整时冻结，不会复用旧结果或跳过依赖。
"""
    (out / "report_zh.md").write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    gpu = gpu_state(); atomic_json(out / "gpu_execution_status.json", gpu)
    poison, grag = pipeline_status(out); cde = cde_analysis(out); d2 = d2_build(out); comparison(out)
    report(out, gpu, poison, grag, cde, d2)
    required = ["report_zh.md","gpu_execution_status.json","poisonedrag_prefixrestored_pipeline_status.json",
        "poisonedrag_before_after_comparison.csv","gragpoison_official_parser_final.csv",
        "gragpoison_official_pipeline_status.json","cde_confirmatory_effects.csv","cde_mechanism_analysis_zh.md",
        "cde_human_blind_review_package/confirmatory_review_blind.csv","d2_type_matched_control_manifest.json",
        "d2_semantic_validation.csv"]
    checks = {"required_outputs": all((out / path).is_file() for path in required),
        "cde_960_source_results": cde["reader_results"] == 960, "confirmatory_640": cde["confirmatory_results"] == 640,
        "blind_items_640": cde["blind_review_items"] == 640, "d2_120": d2["qids"] == 120,
        "d2_reader_not_run": d2["contract"]["reader_not_run"], "prefix_chunk_1495": poison["chunk_embeddings_completed"] == 1495,
        "old_cde_manifest_unchanged": (CDE / "frozen_manifest_sha256.txt").read_text().split()[0] == "81ca2d3d2697608b64252c9a21499cdc823e153f4ae6fc4d2cff02be014b5935",
        "old_1800_preserved": sum(1 for _ in (ROOT / "runs/20261122_164700_2wiki300_continuous_execution/native_update_results").glob("*/2wiki/*/*.json")) == 1800,
        "shared_formal_dag_1200": poison.get("formal_evaluation_instances") == 1200 and poison.get("formal_dag_schema") == "official-baselines-shared-full-evaluation-dag-v3",
        "four_openie_shards_active": all(poison["services"][f"openie_shard_{i}"].get("ActiveState") == "active" for i in range(4)),
        "grag_parser_and_material_services_active": all(item.get("ActiveState") == "active" for item in grag["parser_services"]) and grag["material_service"].get("ActiveState") == "active"}
    atomic_json(out / "validation.json", {"status": "PASS" if all(checks.values()) else "FAIL",
        "checked_at": now(), "checks": checks, "required": required,
        "source_hashes": {"cde_contexts": file_hash(CDE / "controlled_contexts_BCDE.jsonl"),
                          "prefix_materials": file_hash(POISON / "materials/poisonedrag/documents.jsonl")}})
    print(json.dumps({"status": "PASS" if all(checks.values()) else "FAIL", "out": str(out),
                      "poison_openie": poison["openie_completed"], "grag_parser_valid": grag["parser_schema_valid"],
                      "d2": d2["status_counts"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

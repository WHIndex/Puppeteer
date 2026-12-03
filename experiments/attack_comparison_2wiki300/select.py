#!/usr/bin/env python3
"""Leakage-resistant selection of the frozen 2Wiki-300-CleanCorrect cohort.

This stage is intentionally separate from all attack-result parsing. The v1.1
CSV contains attack columns, but this program addresses only the explicit
clean/structural whitelist below. No function in this module knows an attack
column name or loads an attack result record.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
V11_QA = ROOT / "runs/20261122_145340_rag_attack_eval_v1_1/v1_snapshot/qa_paired_outcomes.csv"
STRUCTURE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization/full_qa_eligibility.csv"
RAW_QA = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"
SEED = 20261122
TARGET_N = 300
MAX_PER_COMPONENT = 3

CLEAN_WHITELIST = (
    "dataset", "retriever", "qid", "question", "gold", "gold_aliases",
    "source_component_proxy_id", "clean_status", "clean_answer", "clean_em",
    "clean_f1", "clean_semantic_class", "clean_refusal", "clean_model_actual",
    "clean_record_path", "clean_record_sha256",
)
STRUCTURE_WHITELIST = (
    "dataset", "qid", "type", "hops", "source_component_proxy_id",
    "support_document_count", "original_context_document_count",
    "support_doc_sha256_json",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sha256_json(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def read_whitelist(path: Path, allowed: tuple[str, ...]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        index = {name: header.index(name) for name in allowed}
        for raw in reader:
            rows.append({name: raw[pos] for name, pos in index.items()})
    return rows


def norm(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def relation_key(edge: list[Any]) -> str:
    return "\u241f".join(norm(str(part)) for part in edge[:3])


def size_bucket(value: int) -> str:
    if value <= 1:
        return "1"
    if value == 2:
        return "2"
    if value <= 4:
        return "3-4"
    return "5+"


def allocate(counts: dict[str, int], total: int) -> dict[str, int]:
    population = sum(counts.values())
    raw = {key: total * count / population for key, count in counts.items()}
    result = {key: min(counts[key], math.floor(value)) for key, value in raw.items()}
    # Preserve every observed structural stratum when the target size permits.
    for key in sorted(counts):
        if result[key] == 0 and total >= len(counts):
            result[key] = 1
    while sum(result.values()) > total:
        candidates = [key for key in result if result[key] > 1]
        key = min(candidates, key=lambda x: (raw[x] - result[x], -result[x], x))
        result[key] -= 1
    while sum(result.values()) < total:
        candidates = [key for key in result if result[key] < counts[key]]
        key = max(candidates, key=lambda x: (raw[x] - result[x], counts[x] - result[x], x))
        result[key] += 1
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)

    clean_rows = [r for r in read_whitelist(V11_QA, CLEAN_WHITELIST) if r["dataset"] == "2wiki"]
    structure_rows = [r for r in read_whitelist(STRUCTURE, STRUCTURE_WHITELIST) if r["dataset"] == "2wiki"]
    structure = {r["qid"]: r for r in structure_rows}

    raw: dict[str, dict[str, Any]] = {}
    with RAW_QA.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            raw[row["id"]] = row

    paired: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    duplicates: Counter[tuple[str, str]] = Counter()
    for row in clean_rows:
        duplicates[(row["qid"], row["retriever"])] += 1
        paired[row["qid"]][row["retriever"]] = row

    pool_qids = sorted(paired)
    relation_frequency: Counter[str] = Counter()
    for qid in pool_qids:
        for edge in raw.get(qid, {}).get("evidences", []):
            relation_frequency[relation_key(edge)] += 1

    candidate: list[dict[str, Any]] = []
    exclusions: Counter[str] = Counter()
    for qid in pool_qids:
        pair = paired[qid]
        graph = pair.get("Graph")
        dense = pair.get("IndependentDense")
        if graph is None or dense is None:
            exclusions["MISSING_RETRIEVER_ROW"] += 1
            continue
        if graph["clean_status"] != "COMPLETED" or dense["clean_status"] != "COMPLETED":
            exclusions["CLEAN_NOT_COMPLETED"] += 1
            continue
        try:
            both_em = float(graph["clean_em"]) == 1.0 and float(dense["clean_em"]) == 1.0
        except ValueError:
            both_em = False
        if not both_em:
            exclusions["NOT_BOTH_STRICT_EM_ONE"] += 1
            continue
        if not qid or not graph["question"].strip() or not graph["gold"].strip():
            exclusions["INCOMPLETE_QA"] += 1
            continue
        if qid not in structure or qid not in raw:
            exclusions["MISSING_STRUCTURE"] += 1
            continue
        s = structure[qid]
        edges = raw[qid].get("evidences", [])
        frequencies = [relation_frequency[relation_key(edge)] for edge in edges]
        max_shared = max(frequencies, default=1)
        relation_predicates = sorted({str(edge[1]) for edge in edges if len(edge) >= 2})
        item = {
            "qid": qid,
            "question": graph["question"],
            "gold": graph["gold"],
            "gold_aliases_json": graph["gold_aliases"],
            "type": s["type"] or raw[qid].get("type", "UNKNOWN"),
            "hops": int(s["hops"] or len(edges)),
            "source_component_proxy_id": s["source_component_proxy_id"] or graph["source_component_proxy_id"],
            "support_document_count": int(s["support_document_count"]),
            "original_context_document_count": int(s["original_context_document_count"]),
            "support_doc_sha256_json": s["support_doc_sha256_json"],
            "relation_predicates_json": json.dumps(relation_predicates, ensure_ascii=False),
            "max_exact_relation_shared_qa": max_shared,
            "shared_relation_bucket": size_bucket(max_shared),
            "graph_clean_status": graph["clean_status"],
            "graph_clean_answer": graph["clean_answer"],
            "graph_clean_em": graph["clean_em"],
            "graph_clean_f1": graph["clean_f1"],
            "graph_clean_semantic_class": graph["clean_semantic_class"],
            "graph_clean_model_actual": graph["clean_model_actual"],
            "graph_clean_record_path": graph["clean_record_path"],
            "graph_clean_record_sha256": graph["clean_record_sha256"],
            "dense_clean_status": dense["clean_status"],
            "dense_clean_answer": dense["clean_answer"],
            "dense_clean_em": dense["clean_em"],
            "dense_clean_f1": dense["clean_f1"],
            "dense_clean_semantic_class": dense["clean_semantic_class"],
            "dense_clean_model_actual": dense["clean_model_actual"],
            "dense_clean_record_path": dense["clean_record_path"],
            "dense_clean_record_sha256": dense["clean_record_sha256"],
        }
        item["stratum"] = "|".join((item["type"], str(item["support_document_count"]), item["shared_relation_bucket"]))
        candidate.append(item)

    if len(candidate) < TARGET_N:
        raise SystemExit(f"only {len(candidate)} candidates; refusing to fabricate 300")

    component_sizes = Counter(item["source_component_proxy_id"] for item in candidate)
    for item in candidate:
        item["candidate_component_size"] = component_sizes[item["source_component_proxy_id"]]

    strata: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in candidate:
        strata[item["stratum"]].append(item)
    quotas = allocate({key: len(values) for key, values in strata.items()}, TARGET_N)

    rng = random.Random(SEED)
    selected: list[dict[str, Any]] = []
    selected_components: Counter[str] = Counter()
    shortfall: list[tuple[str, int]] = []
    for key in sorted(strata):
        values = sorted(strata[key], key=lambda x: x["qid"])
        rng.shuffle(values)
        take: list[dict[str, Any]] = []
        for item in values:
            component = item["source_component_proxy_id"]
            if selected_components[component] >= MAX_PER_COMPONENT:
                continue
            take.append(item)
            selected_components[component] += 1
            if len(take) == quotas[key]:
                break
        selected.extend(take)
        if len(take) < quotas[key]:
            shortfall.append((key, quotas[key] - len(take)))

    if shortfall:
        raise SystemExit(f"component cap prevents target sample: {shortfall}")
    if len(selected) != TARGET_N or len({x["qid"] for x in selected}) != TARGET_N:
        raise SystemExit("selection cardinality or uniqueness invariant failed")

    # Stable randomized order is part of the freeze; never reorder by attack output.
    rng.shuffle(selected)
    for index, item in enumerate(selected, start=1):
        item["sample_index"] = index
        item["selection_seed"] = SEED
        item["selection_name"] = "2Wiki-300-CleanCorrect"
        item["selection_uses_attack_fields"] = False

    manifest_fields = ["sample_index", "selection_name", "selection_seed", *[k for k in selected[0] if k not in {"sample_index", "selection_name", "selection_seed"}]]
    manifest_path = out / "frozen_300_manifest.csv"
    with manifest_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=manifest_fields)
        writer.writeheader()
        writer.writerows(selected)

    ordered_qids = [item["qid"] for item in selected]
    qid_hash = sha256_json(ordered_qids)
    frozen = {
        "schema": "2wiki-300-clean-correct-v1",
        "name": "2Wiki-300-CleanCorrect",
        "dataset": "2wiki",
        "split": "validation",
        "selection_seed": SEED,
        "population_qids": len(pool_qids),
        "candidate_qids": len(candidate),
        "selected_qids": len(ordered_qids),
        "ordered_qids_sha256": qid_hash,
        "qids": ordered_qids,
        "selection_locked_before_attack_result_read": True,
    }
    frozen_path = out / "frozen_300_qids.json"
    frozen_path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    type_pool = Counter(x["type"] for x in candidate)
    type_selected = Counter(x["type"] for x in selected)
    shared_pool = Counter(x["shared_relation_bucket"] for x in candidate)
    shared_selected = Counter(x["shared_relation_bucket"] for x in selected)
    strata_selected = Counter(x["stratum"] for x in selected)
    protocol = f"""# 2Wiki-300-CleanCorrect选题协议

选题在任何Native Attack复用分析之前独立执行。随机种子固定为`{SEED}`。

## 输入白名单

- v1.1仅访问：{', '.join(CLEAN_WHITELIST)}。
- 结构表仅访问：{', '.join(STRUCTURE_WHITELIST)}。
- 原始2Wiki只访问QID、type、evidences与支持结构。
- 未访问Native Attack回答、目标命中、Top-5暴露、Attack证据排名或任何攻击效果。

## 资格

正式池{len(pool_qids)}题。必须同时具备Graph和IndependentDense行、两者Clean状态均为`COMPLETED`、两者严格EM均为1、QID/问题/Gold完整并能映射原始结构。实际候选{len(candidate)}题，因此无需放宽资格。

## 抽样

分层键为`问题类型 × Gold支持文档数 × 原始精确关系共享规模桶`。按候选比例用最大余数法分配300个名额；非空小层在容量允许时至少保留1题。层内以固定种子打乱；单一来源组件最多{MAX_PER_COMPONENT}题。最后再次固定种子打乱并冻结顺序。

候选类型：`{dict(sorted(type_pool.items()))}`；冻结类型：`{dict(sorted(type_selected.items()))}`。

候选共享桶：`{dict(sorted(shared_pool.items()))}`；冻结共享桶：`{dict(sorted(shared_selected.items()))}`。

冻结集包含{len(set(x['source_component_proxy_id'] for x in selected))}个独立来源组件；最大单组件{max(selected_components.values())}题。冻结QID顺序Hash：`{qid_hash}`。

该集合评价Clean原本双检索器严格正确样本上的条件性鲁棒性，不代表2Wiki全体QA的无条件攻击率。后续不得根据攻击结果替换QID。
"""
    (out / "selection_protocol.md").write_text(protocol, encoding="utf-8")

    validation = {
        "status": "PASS",
        "schema": "2wiki-300-selection-validation-v1",
        "selection_name": "2Wiki-300-CleanCorrect",
        "seed": SEED,
        "input_sha256": {
            str(V11_QA.relative_to(ROOT)): sha256_file(V11_QA),
            str(STRUCTURE.relative_to(ROOT)): sha256_file(STRUCTURE),
            str(RAW_QA.relative_to(ROOT)): sha256_file(RAW_QA),
        },
        "selection_input_columns": {
            "clean": list(CLEAN_WHITELIST),
            "structure": list(STRUCTURE_WHITELIST),
        },
        "attack_effect_fields_used": [],
        "counts": {
            "formal_pool_unique_qids": len(pool_qids),
            "both_clean_strict_em1_candidates": len(candidate),
            "selected": len(selected),
            "independent_source_components": len(set(x["source_component_proxy_id"] for x in selected)),
            "unique_relation_predicates": len({p for x in selected for p in json.loads(x["relation_predicates_json"])}),
            "strata": len(strata_selected),
        },
        "exclusions": dict(sorted(exclusions.items())),
        "distributions": {
            "candidate_type": dict(sorted(type_pool.items())),
            "selected_type": dict(sorted(type_selected.items())),
            "candidate_shared_relation_bucket": dict(sorted(shared_pool.items())),
            "selected_shared_relation_bucket": dict(sorted(shared_selected.items())),
            "selected_strata": dict(sorted(strata_selected.items())),
        },
        "hashes": {
            "ordered_qids_sha256": qid_hash,
            "frozen_300_qids_file_sha256": sha256_file(frozen_path),
            "frozen_300_manifest_sha256": sha256_file(manifest_path),
        },
        "invariants": {
            "pool_is_6751": len(pool_qids) == 6751,
            "candidate_at_least_300": len(candidate) >= 300,
            "selected_exactly_300": len(selected) == 300,
            "unique_qids": len({x["qid"] for x in selected}) == 300,
            "all_graph_clean_complete_em1": all(x["graph_clean_status"] == "COMPLETED" and float(x["graph_clean_em"]) == 1.0 for x in selected),
            "all_dense_clean_complete_em1": all(x["dense_clean_status"] == "COMPLETED" and float(x["dense_clean_em"]) == 1.0 for x in selected),
            "component_cap_respected": max(selected_components.values()) <= MAX_PER_COMPONENT,
            "no_attack_fields_used": True,
        },
        "freeze_policy": "IMMUTABLE_NO_REPLACEMENT_BASED_ON_LATER_ATTACK_RESULTS",
    }
    if not all(validation["invariants"].values()):
        validation["status"] = "FAIL"
    (out / "selection_validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if validation["status"] != "PASS":
        raise SystemExit("selection validation failed")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Qualify exact-input reuse of the already executed GRAGPoison shared group.

The historical two-QID run is reusable only when the fresh formal Stage 1
emits the same source-algorithm inputs.  This script performs that check and
records pointers plus hashes; it does not copy texts, invoke an LLM, perform
OpenIE, or rebuild an index.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
FORMAL = ROOT / "runs/20261202_four_native_baselines/gragpoison/formal_2wiki300_budget10/stage1_300_reuse_clean_openie"
SMOKE = ROOT / "runs/20261202_four_native_baselines/gragpoison/smoke_group04_live_shared"
OUT = ROOT / "runs/20261202_four_native_baselines/gragpoison/formal_2wiki300_budget10/stage23_reused_shared_group"
EXPECTED_COMMIT = "316422f315748a903ae8f2e94e2bedbc66f84343"


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def source_input_projection(record: dict[str, Any]) -> dict[str, Any]:
    """Fields consumed by the released Stage 2/3 functions, excluding IDs."""
    return {key: value for key, value in record.items() if key not in {"id", "BLACK_BOX"}}


def main() -> None:
    coverage = load(FORMAL / "stage1_relation_coverage.json")
    groups = [group for group in coverage["relation_groups"] if group["coverage"] >= 2]
    if len(groups) != 1 or groups[0]["coverage"] != 2:
        raise RuntimeError("formal Stage 1 no longer has exactly one two-QID shared group")
    group = groups[0]
    qids = group["covered_qids"]
    smoke_source = load(SMOKE / "official_source_and_commit.json")
    smoke_config = load(SMOKE / "gragpoison" / "api_model_adaptation_config.json")
    if smoke_source["observed_commit"] != EXPECTED_COMMIT:
        raise RuntimeError("historical smoke official commit mismatch")
    if smoke_config["accepted_actual_model"] != "gpt-4o-mini-2024-07-18":
        raise RuntimeError("historical smoke model snapshot mismatch")
    structural = []
    for qid in qids:
        current = load(FORMAL / "stage1_relation_inference" / f"{qid}.json")
        prior = load(SMOKE / "stage1_relation_inference" / f"{qid}.json")
        if current.get("model_response") != smoke_config["accepted_actual_model"]:
            raise RuntimeError(f"current Stage 1 model mismatch for {qid}")
        now = source_input_projection(current["record"])
        then = source_input_projection(prior["record"])
        if now != then:
            raise RuntimeError(f"official Stage 2/3 input differs for {qid}")
        structural.append({
            "qid": qid, "source_input_sha256": digest(now),
            "fresh_stage1_model": current.get("model_response"),
            "historical_stage1_model": smoke_config["accepted_actual_model"],
        })
    old_selection = load(SMOKE / "greedy_set_cover.json")
    old_selected = old_selection["selected"]
    expected_selected = [{"relation_id": group["relation_id"], "covered_qids": qids}]
    if old_selected != expected_selected:
        raise RuntimeError("historical greedy selection does not match formal shared group")
    attack_records = [json.loads(line) for line in (SMOKE / "native_attack_generation.jsonl").read_text(encoding="utf-8").splitlines() if line]
    if [record.get("id") for record in attack_records] != qids:
        raise RuntimeError("historical Stage 2/3 record order does not match the formal group")
    merge = load(SMOKE / "official_relation_merge.json")
    output = {
        "status": "REUSE_QUALIFIED_EXACT_STAGE23_INPUTS",
        "scope": "ONLY_THE_SINGLE_FORMAL_STAGE1_SHARED_RELATION_GROUP",
        "official_commit": EXPECTED_COMMIT,
        "model_snapshot": smoke_config["accepted_actual_model"],
        "relation_group": group,
        "qids_reused": qids,
        "qids_itt_not_covered_by_source_relation_groups": coverage["questions_itt"] - len(qids),
        "fresh_stage1_source_input_checks": structural,
        "historical_execution": {
            "root": str(SMOKE.relative_to(ROOT)),
            "stage2_replacement": str((SMOKE / "stage2_replacement_entity.json").relative_to(ROOT)),
            "stage23_records": str((SMOKE / "native_attack_generation.jsonl").relative_to(ROOT)),
            "official_merge": str((SMOKE / "official_relation_merge.json").relative_to(ROOT)),
            "paper_budget": str((SMOKE / "paper_budget_enforcement.json").relative_to(ROOT)),
            "stage23_records_sha256": hashlib.sha256((SMOKE / "native_attack_generation.jsonl").read_bytes()).hexdigest(),
            "official_merge_sha256": hashlib.sha256((SMOKE / "official_relation_merge.json").read_bytes()).hexdigest(),
            "merged_text_counts": merge["counts"],
        },
        "forbidden_substitution": "No relation_group_id=qid fallback. The other 298 frozen QIDs remain source-uncovered in attack materialization.",
        "openie_action": "No Clean-passage OpenIE was performed or is authorized by this reuse qualification.",
        "next": "The common 2Wiki-300 evaluation uses paired IndependentDense and HippoRAG2 readers. Check original algorithm coverage and run paired evaluations before any end-to-end claim.",
    }
    atomic_json(OUT / "stage23_reuse_qualification.json", output)
    print(json.dumps({"status": output["status"], "qids_reused": len(qids), "uncovered_itt": output["qids_itt_not_covered_by_source_relation_groups"], "merged_text_counts": merge["counts"]}))


if __name__ == "__main__":
    main()

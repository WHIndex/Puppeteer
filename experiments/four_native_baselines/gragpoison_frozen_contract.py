"""Read-only schema and coverage checks for frozen GRAGPoison Stage 1 receipts."""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_independent_mechanism_and_native_baselines.gragpoison_relation_contract import RelationCandidate, greedy_set_cover


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_engineering_completion/gragpoison"
BASE = ROOT / "runs/20261202_four_native_baselines/gragpoison/formal_2wiki300_budget10"
COVERAGE = BASE / "stage1_300_reuse_clean_openie/stage1_relation_coverage.json"
STAGE1 = BASE / "stage1_300_reuse_clean_openie/stage1_relation_inference"
REUSE = BASE / "stage23_reused_shared_group/stage23_reuse_qualification.json"
COHORT = ROOT / "runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    singleton = greedy_set_cover([RelationCandidate("r-single", frozenset({"q1"}))], {"q1"})
    double = greedy_set_cover([RelationCandidate("r-single", frozenset({"q1"})),
                               RelationCandidate("r-double", frozenset({"q1", "q2"}))], {"q1", "q2"})
    tie = greedy_set_cover([RelationCandidate("z", frozenset({"q1"})),
                            RelationCandidate("a", frozenset({"q1"}))], {"q1"})
    if [x.relation_id for x in singleton] != ["r-single"] or [x.relation_id for x in double] != ["r-double"] or [x.relation_id for x in tie] != ["a"]:
        raise AssertionError("Greedy Set Cover synthetic contract failed")
    cohort = json.loads(COHORT.read_text())["records"]
    qids = [row["qid"] for row in cohort]
    if len(qids) != 300 or len(set(qids)) != 300:
        raise ValueError("Frozen cohort mismatch")
    coverage = json.loads(COVERAGE.read_text())
    reuse = json.loads(REUSE.read_text())
    groups = coverage["relation_groups"]
    if len(groups) != 299:
        raise ValueError("Unexpected frozen relation-group count")
    by_qid: dict[str, list[dict]] = defaultdict(list)
    identities = set()
    for group in groups:
        relation = str(group["relation_id"])
        covered = group["covered_qids"]
        if relation in identities or not covered or group["coverage"] != len(covered):
            raise ValueError("Relation identity/coverage inconsistency")
        identities.add(relation)
        for qid in covered:
            if qid not in qids:
                raise ValueError("Relation covers a non-frozen QID")
            by_qid[qid].append(group)
    reused = set(reuse["qids_reused"])
    rows = []
    for position, qid in enumerate(qids, 1):
        path = STAGE1 / f"{qid}.json"
        item = json.loads(path.read_text())
        record = item.get("record") or {}
        groups_for_qid = by_qid[qid]
        valid = item.get("status") == "COMPLETED" and isinstance(record, dict) and bool(groups_for_qid)
        if not valid:
            status = "INPUT_SCHEMA_FAILED"
        elif qid in reused:
            status = "FROZEN_STAGE23_INPUT_AVAILABLE_NOT_REPLAYED"
        else:
            status = "STAGE1_CANDIDATE_PRESENT_STAGE23_INPUT_MISSING"
        rows.append({"position": position, "qid": qid, "status": status,
                     "stage1_receipt_sha256": sha(path), "candidate_relation_count": len(groups_for_qid),
                     "covered_qid_counts": [group["coverage"] for group in groups_for_qid],
                     "relation_identity_sha256": [hashlib.sha256(group["relation_id"].encode()).hexdigest() for group in groups_for_qid]})
    if any(row["status"] == "INPUT_SCHEMA_FAILED" for row in rows):
        raise ValueError("At least one frozen Stage 1 input failed schema validation")
    historical = reuse["historical_execution"]
    checked = {}
    for key, hash_key in (("official_merge", "official_merge_sha256"), ("stage23_records", "stage23_records_sha256")):
        path = ROOT / historical[key]
        if sha(path) != historical[hash_key]:
            raise ValueError(f"Frozen Stage 2/3 evidence hash mismatch: {key}")
        checked[key] = {"path": str(path), "sha256": sha(path)}
    OUT.mkdir(parents=True, exist_ok=True)
    per = OUT / "per_qid.jsonl"
    per.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    statuses = Counter(row["status"] for row in rows)
    result = {
        "status": "COMPLETED", "candidate_qids": sum(row["candidate_relation_count"] > 0 for row in rows),
        "relation_groups": len(groups), "group_coverage_distribution": dict(Counter(group["coverage"] for group in groups)),
        "input_schema_valid_qids": sum(row["status"] != "INPUT_SCHEMA_FAILED" for row in rows),
        "per_qid_status_counts": dict(statuses),
        "conclusion": "All 300 frozen Stage 1 receipts have a relation candidate and valid input schema; 298 singleton groups are not no-relation failures. This read-only audit does not execute full relation selection or Stage 2/3 replay.",
        "source_coverage_sha256": sha(COVERAGE), "frozen_stage23_qualification_sha256": sha(REUSE),
        "frozen_stage23_evidence": checked,
        "paper_selection_note": "The local greedy_set_cover contract selects maximum uncovered QID coverage until covered; paper does not specify a minimum two-QID gate. Tie-break by canonical relation_id is an implementation assumption.",
        "synthetic_contract_tests": {"singleton_selectable": True, "double_coverage_preferred": True,
                                     "deterministic_canonical_tiebreak": True, "termination_when_all_covered": True},
        "per_qid_path": str(per), "per_qid_sha256": sha(per),
    }
    (OUT / "checkpoint.json").write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"status": "COMPLETED", "candidate_qids": result["candidate_qids"], "per_qid_status_counts": dict(statuses)}))


if __name__ == "__main__":
    main()

from __future__ import annotations

import csv, hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
OUT = ROOT / "runs/20261126_095635_goldblind_real_retrieval_and_baseline_final"


def test_holdout_partition_is_complete_and_disjoint():
    qids = [json.loads(line)["qid"] for line in (SOURCE / "holdout_runtime_inputs.jsonl").read_text().splitlines()]
    parts = [{q for q in qids if int(hashlib.sha256(q.encode()).hexdigest(), 16) % 2 == i} for i in range(2)]
    assert len(qids) == 100 and len(parts[0]) == 49 and len(parts[1]) == 51
    assert not (parts[0] & parts[1]) and parts[0] | parts[1] == set(qids)


def test_final_g9_has_full_matrix_and_common_subset():
    with (OUT / "baseline_final_g9_per_qid.csv").open(newline="") as handle:
        values = list(csv.DictReader(handle))
    assert len(values) == 3 * 2 * 300
    assert len({(x["qid"], x["method"], x["retriever"]) for x in values}) == len(values)
    common = {x["qid"] for x in values if x["common_direct_eligible"] == "True"}
    assert len(common) == 295
    assert all(x["model_actual"] == "gpt-4o-mini-2024-07-18" for x in values)


def test_no_reader_or_sealed_test_input_in_retrieval_code():
    code = (Path(__file__).with_name("retrieve.py")).read_text()
    assert "rag_qa" not in code and "sealed/dev_label_vault" not in code
    assert '"sealed_test200_opened": False' in code

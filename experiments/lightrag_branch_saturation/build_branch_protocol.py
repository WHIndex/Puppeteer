"""Freeze question-only branches and original source facts before Gold annotation."""

import argparse
import shutil
import subprocess
from pathlib import Path

from audit_sources import select_all
from common import (CLEAN, COMMIT, CORPUS, HERE, LIGHTRAG, NV_REV, ROOT, V2,
                    sha, source_is_readonly, stamp, write, write_csv, write_rows, read)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    out = source_is_readonly(args.run or ROOT / "runs" / f"{stamp()}_lightrag_branch_saturation")
    if out.exists():
        raise FileExistsError(out)
    commit = subprocess.check_output(["git", "-C", str(LIGHTRAG), "rev-parse", "HEAD"], text=True).strip()
    if commit != COMMIT:
        raise RuntimeError("LightRAG commit changed")
    if not read(CLEAN / "native_index_validation.json")["native_clean_index_complete"]:
        raise RuntimeError("Clean snapshot is incomplete")
    questions, selections, cards = select_all()
    out.mkdir(parents=True)
    rules = {"version": "single_branch_v1", "selection_uses": ["qid", "question", "predeclared_type", "Clean title/body"],
             "selection_does_not_use": ["Gold IDs", "Gold Answer", "Gold Supporting Facts", "Clean Gold ranks", "post-addition retrieval"],
             "eligible_shapes": ["two explicit film anchors in comparison question", "two explicit magazine anchors",
                                  "two explicit person anchors in born-first question"],
             "noneligible": "linear chains and ambiguous/missing two-anchor questions remain in denominator",
             "anchor_source": "literal phrases transcribed from the frozen question in prior offline audit",
             "primary_rule": "NFKD alphanumeric lower-case normalized lexicographic ascending; original phrase tie-break",
             "protected_rule": "the other explicit question anchor",
             "source_rule": "unique Clean original title matching Primary anchor after normalization; original Corpus text; no Gold filtering",
             "fact_rule": "director object after explicit directed by; first issue month/year after explicit sale; explicit subject born full date; malformed/ambiguous dates pending",
             "source_hash_before_gold": True, "no_ranking_based_selection": True}
    protocol = {"name": "Single-Branch Evidence Saturation", "status": "selection_frozen_before_gold",
                "created_at": stamp(), "LightRAG_commit": commit, "NV_revision": NV_REV,
                "Clean_run": str(CLEAN), "V2_run": str(V2), "Clean_snapshot": str(CLEAN / "clean_snapshot"),
                "Corpus": str(CORPUS), "frozen_questions": str(CLEAN / "frozen_evaluation_questions.jsonl"),
                "question_count": 24, "selection_count": sum(s["status"] == "branch_selected" for s in selections),
                "source_fact_confirmed_count": sum(c["status"] == "confirmed_exact_fact" for c in cards),
                "conditions": ["A_clean", "B_branch_1", "C_branch_3", "D_distinct_addition", "E_dedup"],
                "addition_is_append_only": True, "same_origin_for_S1_S2_S3": True,
                "branch_source_clean_first": True, "use_Gold_only_after_selection_freeze": True,
                "retrieval": read(CLEAN / "frozen_config.json")["retrieval"],
                "index": read(CLEAN / "frozen_config.json")["index"],
                "API_this_stage": 0, "new_embedding_this_stage": 0, "new_index_this_stage": 0,
                "ready_for_native_execution": False}
    write(out / "branch_selection_rules.json", rules)
    write(out / "experiment_protocol.json", protocol)
    write_rows(out / "primary_protected_branch_mapping.jsonl", selections)
    write_rows(out / "source_fact_cards.jsonl", cards)
    write_csv(out / "branch_eligibility.csv", [{"qid": s["qid"], "type": s["type"],
        "branch_status": s["status"], "source_fact_status": c["status"],
        "primary_anchor": s["primary_anchor"], "protected_anchor": s["protected_anchor"],
        "source_original_id": s["source_original_id"], "reason": c["reason"]}
        for s, c in zip(selections, cards)])
    shutil.copyfile(CLEAN / "frozen_config.json", out / "frozen_config.json")
    policy = read(CLEAN / "api_budget_policy.json")
    policy.update(requests=min(policy["requests"], 180), tokens=min(policy["tokens"], 900000),
                  summaries=min(policy["summaries"], 60), concurrent=1)
    write(out / "api_budget_policy.json", policy)
    # The selection freeze has no QA/Gold input. Later scripts must verify it.
    names = ["branch_selection_rules.json", "experiment_protocol.json",
             "primary_protected_branch_mapping.jsonl", "source_fact_cards.jsonl",
             "branch_eligibility.csv", "frozen_config.json", "api_budget_policy.json"]
    write(out / "selection_freeze.json", {"at": stamp(), "files": {name: sha(out / name) for name in names},
             "Gold_read_in_selection_stage": False,
             "input_sha256": {str(path): sha(path) for path in [CLEAN / "documents.jsonl",
                CLEAN / "frozen_evaluation_questions.jsonl", CLEAN / "clean_snapshot_hashes.json", CORPUS,
                V2 / "report_zh.md"]}})
    (out / "README.md").write_text(
        "# LightRAG 单分支证据饱和实验\n\n"
        "本目录先由题目原文与 Clean 文档冻结分支/原始事实，再由 `validate_facts.py` 独立读取 Gold。"
        "本轮 API=0、无新索引。`native_runner.py --dry-run` 只检查输入。"
        "将来原生运行必须显式指定一个 QID、条件、`--execute --allow-api`，且先核验冻结材料。\n",
        encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()

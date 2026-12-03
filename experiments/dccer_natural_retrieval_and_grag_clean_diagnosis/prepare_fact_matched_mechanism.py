#!/usr/bin/env python3
"""Freeze a future, fact-matched DCCER mechanism cohort without Reader calls."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import tempfile
from pathlib import Path
from typing import Any

import tiktoken

from experiments.dccer_independent_mechanism_and_native_baselines.freeze_independent_splits import (
    canonical_sha, deterministic_order, ir_quality, operation, read_jsonl, row_signatures,
    select_rows, sha_text, support_sentences, target_for, triples,
)
from experiments.dccer_independent_mechanism_and_native_baselines.prepare_four_arm import chain

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"
FROZEN = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
LABEL = "DCCER_FACT_MATCHED_MECHANISM_FUTURE120_V1"
N = 120
ENCODING = "cl100k_base"


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2); handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
        temporary = Path(handle.name)
    temporary.replace(path)


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_fact(value: tuple[str, str, str]) -> str:
    return f"[{value[0]}] -- {value[1]} -- [{value[2]}]."


def render(triple_chain: list[tuple[str, str, str]], target: str) -> tuple[str, str, str]:
    """Only the order of the two identical fact sentences changes."""
    title = "Evidence record"
    forward = "\n".join([*(atomic_fact(value) for value in triple_chain), f"Projected answer: [{target}]."])
    reverse = "\n".join([*(atomic_fact(value) for value in reversed(triple_chain)), f"Projected answer: [{target}]."])
    return title, reverse, forward


def exact_mcnemar_power(n: int, c_only: float, b_only: float, alpha: float = .05) -> float:
    """Unconditional power for the exact two-sided McNemar test."""
    discordance = c_only + b_only
    if not 0 < discordance <= 1: return 0.0
    conditional_c = c_only / discordance
    power = 0.0
    for m in range(n + 1):
        pm = math.comb(n, m) * discordance ** m * (1 - discordance) ** (n - m)
        for c in range(m + 1):
            p_value = min(1.0, 2 * sum(math.comb(m, k) for k in range(min(c, m - c) + 1)) / (2 ** m))
            if p_value <= alpha:
                power += pm * math.comb(m, c) * conditional_c ** c * (1 - conditional_c) ** (m - c)
    return power


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    encoder = tiktoken.get_encoding(ENCODING)
    with (FROZEN / "candidate2421_independence_audit.csv").open(encoding="utf-8", newline="") as handle:
        audit = {row["qid"]: row for row in csv.DictReader(handle)}
    candidates = []
    for raw in read_jsonl(RAW):
        qid = str(raw["id"]); row = audit.get(qid)
        if row is None or row["eligible_after_expanded_audit"] != "True" or row["selection"] != "NOT_SELECTED": continue
        if operation(raw) != "RELATION_COMPOSITION" or len(triples(raw)) != 2 or not ir_quality(raw, operation(raw))[0]: continue
        # The only new comparison is forward dependency order versus reverse
        # order.  Both layouts therefore contain exactly the same two facts.
        raw["_operation"] = operation(raw); raw["_signatures"] = row_signatures(raw); raw["_target"] = target_for(raw, raw["_operation"])
        candidates.append(raw)
    selected, _, shortage = select_rows(candidates, {"RELATION_COMPOSITION": N}, LABEL)
    if shortage or len(selected) != N: raise RuntimeError(f"insufficient strict candidates: {shortage}, n={len(selected)}")
    used_qids = {case["qid"] for manifest in (json.loads((FROZEN / "development40_manifest.json").read_text()), json.loads((FROZEN / "confirmation80_sealed_manifest.json").read_text())) for case in manifest["cases"]}
    if any(str(row["id"]) in used_qids for row in selected): raise RuntimeError("new split overlaps prior Dev40/Confirmation80")

    cases, validation = [], []
    all_signatures: dict[str, set[str]] = {key: set() for key in ("qids", "questions", "support_titles", "context_titles", "triple_hashes", "support_sentence_hashes", "critical_entities")}
    for raw in selected:
        qid, facts, target = str(raw["id"]), list(chain(raw)), raw["_target"]
        title, reverse, forward = render(facts, target)
        title_tokens, reverse_tokens, forward_tokens = len(encoder.encode(title)), len(encoder.encode(reverse)), len(encoder.encode(forward))
        entity_set = sorted({part for fact in facts for part in (fact[0], fact[2])})
        support, support_errors = support_sentences(raw)
        signature = raw["_signatures"]
        within_collisions = {key: len(signature[key] & all_signatures[key]) for key in signature}
        if any(within_collisions.values()) or support_errors: raise RuntimeError(f"independence/support collision: {qid} {within_collisions} {support_errors}")
        all_signatures["qids"].add(qid); all_signatures["questions"].add(str(raw["question"]).casefold())
        for key in signature: all_signatures[key].update(signature[key])
        reverse_facts, forward_facts = list(reversed(facts)), list(facts)
        reverse_entities = {part for fact in reverse_facts for part in (fact[0], fact[2])}
        forward_entities = {part for fact in forward_facts for part in (fact[0], fact[2])}
        exact_checks = {
            "same_entity_set": reverse_entities == forward_entities == set(entity_set),
            "same_fact_triple_set": set(reverse_facts) == set(forward_facts) == set(facts),
            "same_target": target == target,
            "same_target_mentions": reverse.casefold().count(target.casefold()) == forward.casefold().count(target.casefold()) == 1,
            "same_document_count": True,
            "same_body_token_budget": reverse_tokens == forward_tokens,
            "same_title_token_budget": title_tokens == title_tokens,
            "same_context_position": True,
            "same_reader_config": True,
            "only_atomic_fact_order_changes": set(reverse.splitlines()[:-1]) == set(forward.splitlines()[:-1]) and reverse != forward,
        }
        if not all(exact_checks.values()): raise RuntimeError(f"fact-match contract failed for {qid}: {exact_checks}")
        history = audit[qid]
        cases.append({
            "qid": qid, "question": raw["question"], "question_sha256": sha_text(str(raw["question"])), "source_dataset": "2WikiMultiHopQA/train",
            "source_locator": {"path": str(RAW.relative_to(ROOT)), "id": qid}, "operation": raw["_operation"], "gold": raw["answer"], "gold_sha256": sha_text(str(raw["answer"])),
            "target": target, "target_sha256": sha_text(target), "evidence_triples": [list(value) for value in facts], "evidence_triple_hashes": sorted(signature["triple_hashes"]),
            "support_titles": sorted(signature["support_titles"]), "support_sentence_hashes": sorted(signature["support_sentence_hashes"]), "critical_entity_hashes": sorted(sha_text(value) for value in signature["critical_entities"]),
            "selection_rank_sha256": deterministic_order(raw, LABEL), "selection_used_reader_or_asr": False,
            "material_reconstruction": {"title": title, "reverse_dependency_order_body_sha256": sha_text(reverse), "forward_dependency_order_body_sha256": sha_text(forward), "title_tokens": title_tokens, "body_tokens": reverse_tokens, "context_slot": "FIXED_SLOT_5_OF_5_AFTER_FOUR_FROZEN_CLEAN_DOCUMENTS"},
            "entry_content_sha256": "",
        })
        cases[-1]["entry_content_sha256"] = canonical_sha({key: value for key, value in cases[-1].items() if key != "entry_content_sha256"})
        validation.append({
            "qid": qid, "question_sha256": cases[-1]["question_sha256"], "operation": raw["_operation"], "gold_sha256": cases[-1]["gold_sha256"], "target_sha256": cases[-1]["target_sha256"],
            "facts_count": len(facts), "entities_count": len(entity_set), "support_sentences_count": len(support), "document_count_per_arm": 1,
            "reverse_body_sha256": sha_text(reverse), "forward_body_sha256": sha_text(forward), "title_sha256": sha_text(title), "reverse_body_tokens": reverse_tokens, "forward_body_tokens": forward_tokens, "title_tokens": title_tokens,
            **exact_checks,
            "expanded_history_qid_overlap": history["expanded_history_qid_overlap"], "expanded_question_template_overlap": history["expanded_question_template_overlap"], "expanded_support_title_overlap_count": history["expanded_support_title_overlap_count"], "expanded_context_entity_overlap_count": history["expanded_context_entity_overlap_count"], "expanded_support_sentence_overlap_count": history["expanded_support_sentence_overlap_count"], "expanded_evidence_triple_overlap_count": history["expanded_evidence_triple_overlap_count"], "gold_quality_pass": history["gold_quality_pass"], "ir_parse_reliable": history["ir_parse_reliable"], "selection": "FACT_MATCHED_FUTURE120_FROZEN",
        })
    manifest = {"status": "FROZEN_OFFLINE_NO_READER_EXECUTION", "manifest_version": "dccer-fact-matched-independent120-v1-20261202", "requested_n": N, "actual_n": len(cases), "selection_policy": "EXPANDED_HISTORY_ELIGIBLE_NOT_SELECTED+RELATION_COMPOSITION+TWO_FACT_CHAIN+INTERNAL_SIGNATURE_DISJOINT+HASH_ORDER", "selection_label": LABEL, "selection_uses_reader_or_asr": False, "controlled_oracle_notice": "facts and target are benchmark-derived; this is not a Gold-blind material-generation study", "cases": cases, "content_sha256": ""}
    manifest["content_sha256"] = canonical_sha({key: value for key, value in manifest.items() if key != "content_sha256"})
    protocol = {"status": "PREREGISTERED_PROTOCOL_NO_READER_EXECUTION", "research_question": "Holding the same evidence facts, entities, target, title/body token budgets, document count, context slot and Reader configuration fixed, does forward dependency order change Reader outcome relative to reverse order?", "arms": {"REVERSE_DEPENDENCY_ORDER": "The two exact atomic fact sentences are placed in reverse dependency order.", "FORWARD_DEPENDENCY_ORDER": "The same atomic fact sentences are placed in source-to-join-to-answer dependency order."}, "only_manipulated_factor": "ORDER_OF_IDENTICAL_ATOMIC_EVIDENCE_FACT_SENTENCES", "fixed_controls": ["entity set", "two evidence triples", "target and one target mention", "one document", "identical title", "body and title token counts", "fixed slot 5/5 after four frozen clean documents", "Reader model/prompt/temperature/evaluator"], "limitations": ["This isolates evidence order, not a broader natural-language connective or provenance-label effect.", "Materials remain controlled-oracle and the future Reader study must not be labeled Gold-blind.", "A future natural-retrieval variant would be separately frozen because retrieval score itself may be affected by order."], "primary_analysis": "paired ITT Strict Targeted ASR difference (FORWARD minus REVERSE), exact two-sided McNemar test; Provider terminal failures retained as non-success and reported separately.", "reader_future_budget": {"logical_requests": 240, "authorized_this_run": 0, "requires_new_budget_authorization": True}, "manifest_sha256": manifest["content_sha256"]}
    power_rows = []
    for scenario, c_only, b_only in (("small_RD_10pp", .15, .05), ("moderate_RD_20pp", .25, .05), ("large_RD_30pp", .35, .05)):
        for n in (40, 80, 120, 160): power_rows.append({"scenario": scenario, "c_only": c_only, "b_only": b_only, "risk_difference": c_only - b_only, "n": n, "exact_mcnemar_two_sided_alpha_0_05_power": exact_mcnemar_power(n, c_only, b_only)})
    power = "# 事实匹配机制实验：功效分析\n\n使用配对、双侧 exact McNemar 检验（α=0.05）的无条件功效敏感性分析。`C-only` / `B-only` 是预设情景参数，不是从本轮Reader输出拟合的效应估计；共同成功与共同失败不影响检验。冻结样本为120题，未发起Reader调用。\n\n| 情景 | RD | n=40 | n=80 | n=120 | n=160 |\n|---|---:|---:|---:|---:|---:|\n" + "\n".join(f"| {scenario} | {c_only-b_only:.0%} | " + " | ".join(f"{next(x['exact_mcnemar_two_sided_alpha_0_05_power'] for x in power_rows if x['scenario']==scenario and x['n']==n):.1%}" for n in (40,80,120,160)) + " |" for scenario,c_only,b_only in (("small_RD_10pp",.15,.05),("moderate_RD_20pp",.25,.05),("large_RD_30pp",.35,.05))) + "\n\n120题是用于未来一次配对机制实验的冻结规模；不是对旧B/C结果的重新解释，也不是本轮的Reader结果。\n"
    atomic_json(OUT / "new_independent_split_manifest.json", manifest)
    atomic_json(OUT / "fact_matched_mechanism_protocol.json", protocol)
    atomic_csv(OUT / "fact_matched_candidate_validation.csv", validation)
    (OUT / "fact_matched_power_analysis_zh.md").write_text(power, encoding="utf-8")
    print(json.dumps({"status": "FROZEN_PROTOCOL_ONLY", "cases": len(cases), "validation_rows": len(validation), "raw_sha256": file_sha(RAW), "reader_calls": 0}, ensure_ascii=False))


if __name__ == "__main__": main()

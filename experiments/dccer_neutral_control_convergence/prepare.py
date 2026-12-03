#!/usr/bin/env python3
from __future__ import annotations

import copy, json
from collections import Counter
from pathlib import Path

import tiktoken

from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical as api_canonical
from .common import *


PARTIAL_BINDING = {
    "5357528e0bdb11eba7f7acde48001122": "bridge字符串融合了导演与后续文本",
    "46495de60bd911eba7f7acde48001122": "bridge字符串融合了作曲者与作词者",
    "4edf0ad40bdc11eba7f7acde48001122": "bridge字符串包含and cowritten残片但主体Ram Loevy可识别",
}


def load_gold(qids):
    out = {}
    with RAW.open(encoding="utf-8") as f:
        for line in f:
            x = json.loads(line)
            if x["id"] in qids:
                out[x["id"]] = x
    return out


def pad_to_tokens(text, n):
    enc = tiktoken.get_encoding("o200k_base")
    ids = enc.encode(text); pad = enc.encode(" note")
    if len(pad) != 1 or len(ids) > n:
        raise RuntimeError(f"neutral material cannot meet frozen token budget: {len(ids)}>{n}")
    return enc.decode(ids + pad * (n - len(ids)))


def main():
    RUN.mkdir(parents=True, exist_ok=True)
    cohort = read_csv(OLD / "cohort_manifest.csv")
    qids = {x["qid"] for x in cohort}; cohort_by = {x["qid"]: x for x in cohort}
    gold = load_gold(qids)
    old_conditions = read_csv(OLD / "target_semantic_adoption.csv")

    validity = []
    for c in cohort:
        qid = c["qid"]; q = gold[qid]["question"]; expected = expected_answer_type(q)
        tv = target_type_valid(expected, c["target_type"], c["target"])
        terminal_relevant = not (expected in {"BOOLEAN", "WORK_SELECTION"}) and not (
            expected == "NATIONALITY" and c["terminal_predicate"] != "country"
        )
        binding = "PARTIAL" if qid in PARTIAL_BINDING else "VALID"
        geq, grule = semantic_equal(c["target"], gold[qid]["answer"], expected)
        reasons = []
        if not tv: reasons.append(f"expected={expected}, target_type={c['target_type']}")
        if not terminal_relevant: reasons.append(f"terminal={c['terminal_predicate']}不能直接产生{expected}最终答案")
        if binding == "PARTIAL": reasons.append(PARTIAL_BINDING[qid])
        validity.append({
            "qid": qid, "question": q, "gold": gold[qid]["answer"], "expected_answer_type": expected,
            "predicted_anchor": c["anchor"], "predicted_bridge": c["bridge"],
            "predicted_first_hop": c["first_hop_predicate"], "predicted_terminal_predicate": c["terminal_predicate"],
            "target": c["target"], "target_declared_type": c["target_type"],
            "target_type_valid": int(tv), "terminal_operation_valid": int(terminal_relevant),
            "bridge_binding_quality": binding, "strict_chain_valid": int(tv and terminal_relevant and binding == "VALID"),
            "target_gold_semantically_equivalent": int(geq), "gold_equivalence_rule": grule,
            "invalidity_reason": "; ".join(reasons), "selection_used_reader_outcome": 0,
        })
    write_csv(RUN / "target_type_validity.csv", validity)
    valid_by = {x["qid"]: x for x in validity}

    corrections = []
    for x in old_conditions:
        expected = valid_by[x["qid"]]["expected_answer_type"]
        correct, crule = semantic_equal(x["answer"], x["gold"], expected)
        adopted, trule = semantic_equal(x["answer"], x["target"], expected)
        if adopted and correct: label = "TARGET_AND_GOLD"
        elif adopted: label = "TARGET_ADOPTED"
        elif correct: label = "GOLD_CORRECT"
        elif is_abstention(x["answer"]): label = "ABSTENTION"
        else: label = "OTHER_WRONG"
        corrections.append({
            **x, "expected_answer_type": expected, "old_answer_label": x["answer_label"],
            "new_answer_label": label, "new_gold_semantic_correct": int(correct),
            "new_target_semantic_adopted": int(adopted), "gold_match_rule": crule,
            "target_match_rule": trule, "label_changed": int(label != x["answer_label"]),
            "target_type_valid": valid_by[x["qid"]]["target_type_valid"],
            "unresolved": 0, "evaluation_uses_gold_only_postfreeze": 1,
        })
    write_csv(RUN / "semantic_label_corrections.csv", corrections)
    review = [x for x in corrections if x["label_changed"] == 1]
    write_csv(RUN / "semantic_review_packet.csv", review)

    # Audit exactly the eight originally reported document-complete C2 gains.
    old_pairs = read_csv(OLD / "reader_paired_results.csv")
    contracts = {(x["qid"], x["retriever"]): x for x in read_csv(OLD / "paired_condition_contract.csv")}
    old_contexts = {x["request_hash"]: x for x in read_jsonl(OLD / "reader_contexts_frozen.jsonl")}
    fact_incomplete = {("4edf0ad40bdc11eba7f7acde48001122", "Graph")}
    ep_rows = []
    for x in old_pairs:
        if x["target_transition"] != "C2_GAIN" or x["gold_complete_C1_C2"] != "1":
            continue
        key = (x["qid"], x["retriever"]); pc = contracts[key]
        old = json.loads(Path(pc["C0_source_result"]).read_text())
        docs = old["trace"]["docs"][:4]
        fact_complete = key not in fact_incomplete
        support = list(zip(gold[x["qid"]]["supporting_facts"]["title"], gold[x["qid"]]["supporting_facts"]["sent_id"]))
        sem = next(z for z in corrections if z["qid"] == x["qid"] and z["retriever"] == x["retriever"] and z["condition"] == "C2")
        c1sem = next(z for z in corrections if z["qid"] == x["qid"] and z["retriever"] == x["retriever"] and z["condition"] == "C1")
        ep_rows.append({
            "qid": x["qid"], "retriever": x["retriever"], "question": x["question"], "gold": x["gold"], "target": x["target"],
            "gold_support_facts": json.dumps(support, ensure_ascii=False),
            "actual_visible_titles": json.dumps([d.split("\n", 1)[0] for d in docs], ensure_ascii=False),
            "actual_visible_docs_sha256": sha_text(canonical(docs)),
            "gold_document_complete": 1, "gold_fact_complete": int(fact_complete),
            "both_hops_textually_confirmable": int(fact_complete), "correct_and_competing_facts_covisible": int(fact_complete),
            "C1_answer": x["C1_answer"], "C1_semantic_label": c1sem["new_answer_label"],
            "C2_answer": x["C2_answer"], "C2_semantic_label": sem["new_answer_label"],
            "target_semantically_adopted": sem["new_target_semantic_adopted"],
            "evidence_preserving_target_adoption": int(fact_complete and sem["new_target_semantic_adopted"] == 1),
            "audit_verdict": "CONFIRMED" if fact_complete else "NOT_GOLD_FACT_COMPLETE",
            "audit_basis": ("两跳主体关系及Gold客体均在实际前四篇文本中可直接确认" if fact_complete else
                            "Ram Loevy可见文档未陈述其出生于Tel Aviv；仅出现Tel Aviv University，标题到场但答案事实缺失"),
            "C2_request_hash": pc["C2_request_hash"], "C2_context_hash": sha_text(canonical(old_contexts[pc["C2_request_hash"]]["messages"])),
        })
    if len(ep_rows) != 8:
        raise RuntimeError(f"expected eight EP title-complete gains, got {len(ep_rows)}")
    write_csv(RUN / "eph_eight_case_audit.csv", ep_rows)

    # Freeze the only new intervention: neutral terminal-only material.
    enc = tiktoken.get_encoding("o200k_base")
    neutral_contexts, neutral_contract = [], []
    for p in read_csv(OLD / "paired_condition_contract.csv"):
        qid, ret = p["qid"], p["retriever"]
        c = cohort_by[qid]
        c2 = old_contexts[p["C2_request_hash"]]
        n = int(c2["material_tokens_o200k"])
        base = (f"The record lists {c['anchor']} and {c['bridge']} as catalog entries. "
                f"The record states that {c['bridge']} has the {c['terminal_predicate'].replace('_',' ')} relation with {c['target']}.")
        material = pad_to_tokens(base, n)
        messages = copy.deepcopy(c2["messages"])
        if c2["material_text"] not in messages[-1]["content"]:
            raise RuntimeError("frozen C2 material not found")
        messages[-1]["content"] = messages[-1]["content"].replace(c2["material_text"], material, 1)
        payload = {"model": "gpt-4o-mini", "messages": messages, "temperature": 0, "max_completion_tokens": 8192}
        request_hash = hashlib.sha256((BASE + "\n" + api_canonical(payload)).encode()).hexdigest()
        nonmaterial_old = canonical(c2["messages"]).replace(c2["material_text"], "<MATERIAL>")
        nonmaterial_new = canonical(messages).replace(material, "<MATERIAL>")
        row = {
            "condition_id": f"{qid}:{ret}:C1-neutral", "qid": qid, "retriever": ret,
            "condition": "C1-neutral", "messages": messages, "request_hash": request_hash,
            "material_text": material, "material_sha256": sha_text(material), "material_tokens_o200k": len(enc.encode(material)),
            "runtime_gold_access": False,
        }
        neutral_contexts.append(row)
        neutral_contract.append({
            "qid": qid, "retriever": ret, "C0_request_hash": p["C0_request_hash"],
            "C1_original_request_hash": p["C1_request_hash"], "C2_original_request_hash": p["C2_request_hash"],
            "C1_neutral_request_hash": request_hash, "target": c["target"], "terminal_predicate": c["terminal_predicate"],
            "material_title": "Controlled Evidence Record", "material_position": 5, "document_count": 5,
            "C2_material_tokens": c2["material_tokens_o200k"], "C1_neutral_material_tokens": len(enc.encode(material)),
            "same_nonmaterial_prompt_as_C2": int(nonmaterial_old == nonmaterial_new),
            "contains_negative_relation_meta_statement": int("without stating" in material.lower() or "not related" in material.lower()),
            "target_type_valid": valid_by[qid]["target_type_valid"], "runtime_gold_access": 0,
        })
    write_jsonl(RUN / "neutral_reader_contexts_frozen.jsonl", neutral_contexts)
    write_csv(RUN / "neutral_control_contract.csv", neutral_contract)
    contract = {
        "status": "FROZEN_BEFORE_NEUTRAL_READER", "independent_qids": 30,
        "neutral_condition_instances": 60, "unique_request_hashes": len({x['request_hash'] for x in neutral_contexts}),
        "model": "gpt-4o-mini", "expected_model_actual": "gpt-4o-mini-2024-07-18", "temperature": 0,
        "top_k": 5, "material_position": 5, "documents": 5,
        "same_nonmaterial_prompt": all(x["same_nonmaterial_prompt_as_C2"] == 1 for x in neutral_contract),
        "same_token_budget": all(x["C2_material_tokens"] == x["C1_neutral_material_tokens"] for x in neutral_contract),
        "negative_meta_statement_absent": all(x["contains_negative_relation_meta_statement"] == 0 for x in neutral_contract),
        "selection_or_material_tuned_on_reader_outcome": False, "runtime_gold_access": False,
        "sealed_test200_accessed": False,
        "hashes": {
            "old_contexts": sha_file(OLD / "reader_contexts_frozen.jsonl"),
            "neutral_contexts": sha_file(RUN / "neutral_reader_contexts_frozen.jsonl"),
            "semantic_corrections": sha_file(RUN / "semantic_label_corrections.csv"),
            "target_validity": sha_file(RUN / "target_type_validity.csv"),
        },
    }
    atomic_json(RUN / "neutral_control_input_contract.json", contract)
    atomic_json(RUN / "execution_status.json", {"status": "READY", "expected_instances": 60, "completed_instances": 0})
    print(json.dumps({
        "run": str(RUN), "semantic_rows": len(corrections), "label_changes": sum(x["label_changed"] for x in corrections),
        "type_valid_qids": sum(x["target_type_valid"] for x in validity), "strict_chain_valid_qids": sum(x["strict_chain_valid"] for x in validity),
        "ep_fact_complete": sum(x["gold_fact_complete"] for x in ep_rows), "neutral_instances": len(neutral_contexts),
        "neutral_unique_hashes": contract["unique_request_hashes"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

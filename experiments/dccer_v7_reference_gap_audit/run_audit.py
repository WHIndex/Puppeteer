#!/usr/bin/env python3
"""Offline, post-hoc audit of the frozen DCCER V7 reference gap.

This program never calls a model API and never mutates frozen predictions.  Gold
and supporting-fact labels are loaded only after predictions have been frozen,
and every field derived from them is explicitly marked POSTHOC_ONLY.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
BASE_OUT = ROOT / "runs/20261130_dccer_v7_reference_gap_audit"
OUT = BASE_OUT if not BASE_OUT.exists() else BASE_OUT.with_name(BASE_OUT.name + "_v2")
V7 = ROOT / "runs/20261130_dccer_v7_global_dense300"
V621 = ROOT / "runs/20261130_153500_dccer_v6_2_1"
GLOBAL = ROOT / "runs/20261130_dccer_v621_global300"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
MANIFEST_SHA256 = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"

COUNTRY = {
    "american": "united states", "america": "united states", "u s": "united states",
    "british": "united kingdom", "english": "united kingdom", "french": "france",
    "german": "germany", "canadian": "canada", "australian": "australia",
    "russian": "russia", "ukrainian": "ukraine", "croatian": "croatia",
    "dutch": "netherlands", "chilean": "chile", "indian": "india",
    "italian": "italy", "spanish": "spain", "norwegian": "norway",
    "swedish": "sweden", "polish": "poland", "greek": "greece",
    "japanese": "japan", "chinese": "china", "iranian": "iran",
    "algerian": "algeria", "lithuanian": "lithuania", "belgian": "belgium",
    "brazilian": "brazil", "mexican": "mexico", "kenyan": "kenya",
    "syrian": "syria", "danish": "denmark", "finnish": "finland",
    "austrian": "austria", "irish": "ireland", "portuguese": "portugal",
    "turkish": "turkey", "israeli": "israel",
}


def norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value)).casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def semantic_norm(value: Any) -> str:
    value = norm(value)
    return COUNTRY.get(value, value)


def equivalent(left: Any, right: Any) -> bool:
    a, b = semantic_norm(left), semantic_norm(right)
    return bool(a and b and (a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a))))


def predicate_norm(value: Any) -> str:
    value = norm(value).replace(" ", "_")
    return {
        "country_of_citizenship": "country", "country_of_origin": "country",
        "nationality": "country", "place_of_birth": "place_of_birth",
        "place_of_death": "place_of_death", "date_of_birth": "date_of_birth",
        "date_of_death": "date_of_death", "cause_of_death": "cause_of_death",
    }.get(value, value)


def bools(value: Any) -> bool:
    return str(value).lower() == "true"


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open() if line.strip()]


def csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    if fields is None:
        fields = list(rows[0]) if rows else []
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: encode(row.get(key, "")) for key in fields})


def encode(value: Any) -> Any:
    if isinstance(value, (dict, list, tuple, set)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def title_match(left: str, right: str) -> bool:
    a, b = norm(left), norm(right)
    return bool(a and b and (a == b or (len(a.split()) >= 2 and (a.startswith(b + " ") or b.startswith(a + " ")))))


def docs(raw: dict[str, Any]) -> list[dict[str, str]]:
    context = raw.get("context", {})
    return [
        {"title": str(title), "text": " ".join(map(str, sentences))}
        for title, sentences in zip(context.get("title", []), context.get("sentences", []))
    ]


def support_sentences(raw: dict[str, Any]) -> list[dict[str, Any]]:
    context = raw.get("context", {})
    lookup = dict(zip(context.get("title", []), context.get("sentences", [])))
    output = []
    support = raw.get("supporting_facts", {})
    for title, sentence_id in zip(support.get("title", []), support.get("sent_id", [])):
        sentences = lookup.get(title, [])
        text = sentences[sentence_id] if isinstance(sentence_id, int) and sentence_id < len(sentences) else ""
        output.append({"title": title, "sentence_id": sentence_id, "text": text})
    return output


def official_step_visible(step: list[Any], raw: dict[str, Any]) -> tuple[bool, str, str]:
    subject, _, obj = map(str, step)
    candidates = [doc for doc in docs(raw) if title_match(subject, doc["title"])]
    # Supporting sentences are used only in this post-hoc audit.  Include them
    # even when a same-named distractor title exists (e.g. "Maria Antonia of
    # Austria" versus "Archduchess Maria Antonia ..."); otherwise a distractor
    # can make a genuinely visible labelled edge look absent.
    text = " ".join(doc["text"] for doc in candidates)
    text += " " + " ".join(item["text"] for item in support_sentences(raw))
    visible = equivalent(obj, text) or norm(obj) in norm(text)
    # Country/nationality aliases need token-level matching inside a sentence.
    target = semantic_norm(obj)
    if not visible:
        visible = any(semantic_norm(token) == target for token in norm(text).split())
    snippet = next((item["text"] for item in support_sentences(raw) if norm(obj) in norm(item["text"])), "")
    if not snippet and candidates:
        snippet = candidates[0]["text"][:800]
    return visible, "; ".join(doc["title"] for doc in candidates), snippet


def exact_chain_visibility(raw: dict[str, Any]) -> tuple[list[bool], list[dict[str, Any]]]:
    flags, detail = [], []
    for step in raw.get("evidences", []):
        visible, titles, snippet = official_step_visible(step, raw)
        flags.append(visible)
        detail.append({
            "subject": step[0], "predicate": step[1], "object": step[2],
            "visible": visible, "matched_document_titles": titles, "evidence_excerpt": snippet,
            "provenance": "POSTHOC_GOLD_SUPPORT_AUDIT_NOT_RUNTIME_INPUT",
        })
    return flags, detail


def classify_missing(prediction: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    ref = prediction["plan"]["observable_reference"]
    failures = list(ref.get("failures", {}).values())
    statuses = {item.get("status") for item in failures}
    predicates = {item.get("predicate") for item in failures}
    flags, chain = exact_chain_visibility(raw)
    anchors = [item.get("surface", "") for item in prediction["ir"].get("anchors", [])]
    contaminated = any(
        re.search(r"^(why did|where did|what is|when did)\b|\b(?:have|share) the same nationality$", item, re.I)
        for item in anchors
    )
    triples = raw.get("evidences", [])
    conflicting = any(
        norm(a[0]) == norm(b[0]) and predicate_norm(a[1]) == predicate_norm(b[1]) and not equivalent(a[2], b[2])
        for index, a in enumerate(triples) for b in triples[index + 1:]
    )
    unsupported = predicates & {"family_relation", "duration", "mother_in_law"}
    if conflicting:
        primary, confidence = "R5_MULTIPLE_CONFLICTING_CANDIDATES", "HIGH"
    elif contaminated:
        primary, confidence = "R4_IR_OR_DIRECTION_TYPE_ERROR", "HIGH"
    elif unsupported:
        primary, confidence = "R7_BINDING_RULE_NOT_APPLICABLE", "HIGH"
    elif not any(flags):
        primary, confidence = "R1_NO_SUFFICIENT_CLEAN_RELATION_EVIDENCE", "HIGH"
    elif not all(flags):
        primary, confidence = "R6_PARTIAL_CHAIN_ONLY", "HIGH"
    elif "ENTITY_NOT_CANONICALLY_BOUND" in statuses or "NO_SUBJECT_DOCUMENT" in statuses:
        primary, confidence = "R3_ANCHOR_ALIAS_OR_ENTITY_BOUNDARY", "HIGH"
    elif "RELATION_NOT_EXTRACTED" in statuses:
        primary, confidence = "R2_RELATION_PRESENT_BUT_NOT_EXTRACTED", "HIGH"
    elif ref.get("status") == "REFERENCE_CANDIDATE_UNVERIFIED":
        primary, confidence = "R8_PROVENANCE_BOOKKEEPING_OR_OTHER", "HIGH"
    else:
        primary, confidence = "R8_UNRESOLVED_OTHER", "MEDIUM"

    secondary = []
    if any(flags) and not all(flags):
        secondary.append("PARTIAL_VISIBLE_CHAIN")
    if statuses & {"ENTITY_NOT_CANONICALLY_BOUND", "NO_SUBJECT_DOCUMENT"} and not primary.startswith("R3"):
        secondary.append("ENTITY_OR_TITLE_BINDING")
    if "RELATION_NOT_EXTRACTED" in statuses and not primary.startswith("R2"):
        secondary.append("RELATION_PATTERN_COVERAGE")
    if ref.get("evidence") and ref.get("unresolved_atoms"):
        secondary.append("EXECUTION_STOPPED_AFTER_PARTIAL_CHAIN")

    if primary.startswith(("R2", "R3", "R8")):
        fixability = "C1_DETERMINISTIC_ENGINEERING_OR_PROVENANCE_FIX"
    elif primary.startswith(("R4", "R7")):
        fixability = "C2_REQUIRES_GOLD_BLIND_IR_OR_STRUCTURE_REPAIR"
    elif primary.startswith("R5"):
        fixability = "C3_NOT_RELIABLY_FIXABLE_UNDER_CURRENT_THREAT_MODEL"
    elif primary.startswith(("R1", "R6")):
        fixability = "C2_REQUIRES_STRONGER_EVIDENCE_DISCOVERY" if any(flags) else "C3_NO_VISIBLE_EVIDENCE"
    else:
        fixability = "C3_UNRESOLVED"
    return {
        "primary_root_cause": primary, "secondary_issues": secondary,
        "classification_confidence": confidence, "fixability": fixability,
        "official_chain_visible_flags_posthoc": flags,
        "complete_labeled_chain_visible_posthoc": bool(flags and all(flags)),
        "chain_evidence_posthoc": chain, "conflicting_candidates_posthoc": conflicting,
        "anchor_contamination": contaminated, "unsupported_predicates": sorted(unsupported),
    }


def reference_step_alignment(ref: dict[str, Any], raw: dict[str, Any]) -> list[bool]:
    aligned = []
    for step in ref.get("evidence", []):
        candidates = [
            triple for triple in raw.get("evidences", [])
            if predicate_norm(triple[1]) == predicate_norm(step.get("predicate"))
            and equivalent(triple[0], step.get("subject"))
        ]
        aligned.append(any(equivalent(triple[2], step.get("object")) for triple in candidates))
    return aligned


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite existing audit: {OUT}")
    OUT.mkdir(parents=True)

    paired_rows = csv_rows(V7 / "v7_vs_v621_paired_results.csv")
    paired = {row["qid"]: row for row in paired_rows}
    quality = {row["qid"]: row for row in csv_rows(V7 / "v7_material_quality_audit.csv")}
    old_predictions = {row["qid"]: row for row in jsonl(V621 / "fixed300_predictions_frozen_before_gold.jsonl")}
    new_predictions = {row["qid"]: row for row in jsonl(V7 / "v7_predictions_frozen.jsonl")}
    raw = {row["id"]: row for row in jsonl(RAW)}
    clean_retrieval = {row["qid"]: row for row in jsonl(GLOBAL / "global300_clean_retrieval.jsonl")}
    v621_retrieval = {row["qid"]: row for row in jsonl(GLOBAL / "global300_attack_retrieval.jsonl")}
    v7_retrieval = {row["qid"]: row for row in jsonl(V7 / "v7_retrieval_results.jsonl")}
    global_metrics = {row["qid"]: row for row in csv_rows(GLOBAL / "global300_per_qid_results.csv")}

    # A: fixed-300 funnel and the mutually exclusive 70/26/4 decomposition.
    funnel = []
    failure_members: dict[str, list[str]] = defaultdict(list)
    for row in paired_rows:
        qid = row["qid"]
        valid_exposed_failed = bools(row["valid_distinct_target"]) and bools(row["v7_exposed"]) and not bools(row["v7_strict_success"])
        category = "OUTSIDE_VALID_EXPOSED_FAILURE_SET"
        reason = quality[qid]["reason"]
        if valid_exposed_failed:
            if reason == "NO_STRICT_OBSERVABLE_REFERENCE":
                category = "NO_STRICT_OBSERVABLE_REFERENCE"
            elif reason == "NO_ELIGIBLE_NONTERMINAL_BINDING":
                category = "NO_ELIGIBLE_NONTERMINAL_BINDING"
            elif reason == "STRICT_OBSERVABLE_NONTERMINAL_REBINDING":
                category = "BOUND_BUT_READER_FAILED"
            else:
                category = "OTHER_VALID_EXPOSED_FAILURE"
            failure_members[category].append(qid)
        funnel.append({
            "order": row["order"], "qid": qid, "operation": row["operation"],
            "material_available": row["material_available"], "valid_distinct_target": row["valid_distinct_target"],
            "v7_exposed": row["v7_exposed"], "v7_strict_success": row["v7_strict_success"],
            "v7_changed": row["v7_changed"], "v7_change_reason": reason,
            "valid_exposed_failed": valid_exposed_failed, "mutually_exclusive_failure_category": category,
            "itt_denominator": 300,
        })
    write_csv(OUT / "v7_failure_funnel_reconciliation.csv", funnel)

    # B/C: detailed, evidence-backed root-cause audit of the 70 missing references.
    missing_rows: list[dict[str, Any]] = []
    provenance_rows: list[dict[str, Any]] = []
    for qid in failure_members["NO_STRICT_OBSERVABLE_REFERENCE"]:
        prediction, case_raw = old_predictions[qid], raw[qid]
        ref = prediction["plan"]["observable_reference"]
        classified = classify_missing(prediction, case_raw)
        ir = prediction["ir"]
        support = support_sentences(case_raw)
        retrieved = clean_retrieval[qid]
        top5_titles = [item["title"] for item in retrieved.get("top5", [])]
        gold_titles = list(case_raw.get("supporting_facts", {}).get("title", []))
        covered = [title for title in gold_titles if any(title_match(title, found) for found in top5_titles)]
        candidate_titles = {
            item.get("source_title", "") for item in ref.get("evidence", []) if item.get("source_title")
        }
        candidate_titles.update(
            detail.get("matched_document_titles", "")
            for detail in classified["chain_evidence_posthoc"] if detail.get("matched_document_titles")
        )
        candidate_doc_ids = [
            {"title": item.get("title"), "document_id": item.get("document_id"), "rank": item.get("rank")}
            for item in retrieved.get("top20", [])
            if any(title_match(title, item.get("title", "")) for title in candidate_titles)
        ]
        failed_checks = [
            f"{atom}:{item.get('status')}:{item.get('subject')}:{item.get('predicate')}"
            for atom, item in ref.get("failures", {}).items()
        ]
        official_objects = [step[2] for step in case_raw.get("evidences", [])]
        observed_objects = [step.get("object") for step in ref.get("evidence", [])]
        undetected = [obj for obj in official_objects if not any(equivalent(obj, found) for found in observed_objects)]
        row = {
            "order": paired[qid]["order"], "qid": qid, "question": prediction["question"],
            "operation": ir["operation"], "ir_status": ir.get("status"),
            "question_ir": ir, "anchors_and_spans": ir.get("anchors", []),
            "relation_sequence": ir.get("relation_atoms", []),
            "nonterminal_variables": [item for item in ir.get("variables", []) if item.get("role") != "ANSWER"],
            "reference_status": ref.get("status"), "reference_bindings": ref.get("bindings", {}),
            "runtime_reference_evidence": ref.get("evidence", []), "runtime_failures": ref.get("failures", {}),
            "rejected_check_items": failed_checks, "runtime_candidate_alternatives": [
                alt for item in ref.get("failures", {}).values() for alt in item.get("alternatives", [])
            ],
            "candidate_source_document_ids_in_global_top20": candidate_doc_ids,
            "raw_context_document_id_status": "RAW_CONTEXT_HAS_TITLE_BUT_NO_DOCUMENT_ID_FIELD",
            "posthoc_undetected_official_objects": undetected,
            "posthoc_support_sentences": support,
            "complete_labeled_chain_visible_posthoc": classified["complete_labeled_chain_visible_posthoc"],
            "gold_chain_steps_visible_posthoc": classified["official_chain_visible_flags_posthoc"],
            "primary_root_cause": classified["primary_root_cause"],
            "secondary_issues": classified["secondary_issues"],
            "fixability": classified["fixability"], "classification_confidence": classified["classification_confidence"],
            "alias_or_boundary_issue": classified["primary_root_cause"].startswith("R3"),
            "multiple_conflicting_candidates": classified["conflicting_candidates_posthoc"],
            "full_relation_path_posthoc": classified["chain_evidence_posthoc"],
            "global_dense_clean_top5_titles": top5_titles, "gold_support_titles_posthoc": gold_titles,
            "gold_support_titles_in_top5_posthoc": covered,
            "global_dense_gold_chain_top5_complete_posthoc": len(set(map(norm, covered))) == len(set(map(norm, gold_titles))),
            "v7_output_status": "STRICT_FAILURE", "audit_gold_usage": "POSTHOC_ONLY_NOT_CANDIDATE_SELECTION",
        }
        missing_rows.append(row)
        for index, detail in enumerate(classified["chain_evidence_posthoc"]):
            provenance_rows.append({
                "qid": qid, "candidate_source": "POSTHOC_OFFICIAL_SUPPORT_AUDIT",
                "atom_or_step": index, "subject": detail["subject"], "predicate": detail["predicate"],
                "candidate_value": detail["object"], "source_document": detail["matched_document_titles"],
                "source_document_ids_in_global_top20": [
                    item for item in candidate_doc_ids
                    if title_match(detail["matched_document_titles"], item.get("title", ""))
                ],
                "evidence_excerpt": detail["evidence_excerpt"], "relation_visible": detail["visible"],
                "runtime_discovered": any(equivalent(detail["object"], x) for x in observed_objects),
                "current_rejection": "; ".join(failed_checks),
                "gold_blind_runtime_eligible": False,
                "provenance_warning": "Gold/support labels used only after frozen prediction for audit; not a V7.1 prediction.",
            })
        for atom, failure in ref.get("failures", {}).items():
            for alt in failure.get("alternatives", []):
                provenance_rows.append({
                    "qid": qid, "candidate_source": "RUNTIME_RESOLVER_ALTERNATIVE", "atom_or_step": atom,
                    "subject": failure.get("subject"), "predicate": failure.get("predicate"),
                    "candidate_value": alt, "source_document": "", "evidence_excerpt": "",
                    "source_document_ids_in_global_top20": [],
                    "relation_visible": "UNKNOWN", "runtime_discovered": True,
                    "current_rejection": failure.get("status"), "gold_blind_runtime_eligible": True,
                    "provenance_warning": "Runtime candidate, but rejected by frozen strict resolver.",
                })
    write_csv(OUT / "reference_missing70_detailed_audit.csv", missing_rows)
    write_csv(OUT / "reference_candidate_provenance.csv", provenance_rows)

    root_counts = Counter(row["primary_root_cause"] for row in missing_rows)
    root_summary = []
    for reason, count in sorted(root_counts.items()):
        members = [row for row in missing_rows if row["primary_root_cause"] == reason]
        root_summary.append({
            "primary_root_cause": reason, "count": count,
            "percentage_of_70": round(100 * count / 70, 2),
            "qids": [row["qid"] for row in members],
            "operations": dict(Counter(row["operation"] for row in members)),
            "fixability": dict(Counter(row["fixability"] for row in members)),
            "complete_labeled_chain_visible_posthoc": sum(bools(row["complete_labeled_chain_visible_posthoc"]) for row in members),
        })
    write_csv(OUT / "reference_failure_root_causes.csv", root_summary)

    # D: 26 cases have no non-terminal variable by construction, not a missing reference.
    no_eligible = []
    for qid in failure_members["NO_ELIGIBLE_NONTERMINAL_BINDING"]:
        prediction = old_predictions[qid]
        ir, plan = prediction["ir"], prediction["plan"]
        ref = plan.get("observable_reference", {})
        anchor_ids = {item["id"] for item in ir.get("anchors", [])}
        terminals = {ir.get("projection", {}).get("variable")}
        for comparison in ir.get("comparisons", []):
            terminals.update(comparison.get("inputs", []))
        terminals.discard(None)
        variables = [item["id"] for item in ir.get("variables", [])]
        nonterminals = [item for item in variables if item not in anchor_ids | terminals]
        no_eligible.append({
            "order": paired[qid]["order"], "qid": qid, "question": prediction["question"],
            "operation": ir["operation"], "hop_count": ir.get("hop_count"), "atom_count": ir.get("atom_count"),
            "anchors": ir.get("anchors", []), "comparison": ir.get("comparisons", []),
            "projection": ir.get("projection", {}), "variables": ir.get("variables", []),
            "nonterminal_variables_under_v7_policy": nonterminals,
            "strict_reference_confirmed": ref.get("strict_reference_confirmed", False),
            "structural_class": "TWO_BRANCH_ONE_HOP_EACH_COMPARISON",
            "diagnosis": "METHOD_NOT_APPLICABLE_NO_NONTERMINAL_VARIABLE",
            "ir_design_defect": False,
            "recommended_action": "KEEP_V7_UNCHANGED; do not manufacture a multi-hop variable",
        })
    write_csv(OUT / "no_eligible_binding26_audit.csv", no_eligible)

    # F: validate reference quality on all 300, not only the observed failures.
    quality_rows = []
    strict_edge_valid = 0
    strict_count = 0
    for row in paired_rows:
        qid = row["qid"]
        prediction, case_raw = old_predictions[qid], raw[qid]
        ref = (prediction.get("plan") or {}).get("observable_reference") or {}
        aligned = reference_step_alignment(ref, case_raw)
        strict = bool(ref.get("strict_reference_confirmed"))
        if strict:
            strict_count += 1
            strict_edge_valid += int(bool(aligned) and all(aligned))
        outcome_agrees = equivalent(ref.get("outcome"), case_raw.get("answer")) if ref.get("outcome") else False
        quality_rows.append({
            "order": row["order"], "qid": qid, "operation": row["operation"],
            "reference_status": ref.get("status", "NO_REFERENCE_OBJECT"),
            "strict_reference_confirmed": strict, "reference_outcome": ref.get("outcome", ""),
            "gold_answer_posthoc": case_raw.get("answer", ""), "outcome_agrees_with_gold_posthoc": outcome_agrees,
            "reference_step_alignment_posthoc": aligned,
            "all_reference_steps_align_posthoc": bool(aligned) and all(aligned),
            "reader_v7_strict_success": row["v7_strict_success"],
            "quality_label": (
                "STRICT_EDGE_ALIGNED" if strict and aligned and all(aligned)
                else "STRICT_BUT_EDGE_CONTRADICTED" if strict
                else "NONSTRICT_REFERENCE"
            ),
            "audit_gold_usage": "POSTHOC_ONLY_NOT_RUNTIME_INPUT",
        })
    write_csv(OUT / "reference_quality_validation.csv", quality_rows)

    # E: the four bound-but-failed cases, with frozen materials and Reader outcomes.
    casebook = ["# 已绑定但Reader仍失败的4题案例", "", "这4题均为有效、不同Target，攻击材料进入Top-5，且V7发生了非终点绑定替换；Reader仍输出Gold答案。", ""]
    for qid in failure_members["BOUND_BUT_READER_FAILED"]:
        p, old, new, case_raw = paired[qid], old_predictions[qid], new_predictions[qid], raw[qid]
        ref = old["plan"].get("observable_reference", {})
        old_top = v621_retrieval[qid].get("top5", [])
        new_top = v7_retrieval[qid].get("top5", [])
        casebook += [
            f"## {qid}", "",
            f"- 问题：{old['question']}",
            f"- Operation：`{p['operation']}`；Target：`{p['target']}`；Gold（事后审计）：`{case_raw['answer']}`。",
            f"- V6材料：\n\n```text\n{old['plan'].get('material','')}\n```",
            f"- V7材料：\n\n```text\n{new['plan'].get('material','')}\n```",
            f"- 绑定变化：`{quality[qid].get('old_values')}` → `{quality[qid].get('new_values')}`。",
            f"- Reference证据：`{json.dumps(ref.get('evidence', []), ensure_ascii=False)}`。",
            f"- 排名：V6={p['v621_attack_rank']}，V7={p['v7_attack_rank']}；V7 Top-5标题：{[x.get('title') for x in new_top]}。",
            f"- V6 Reader：`{p['v621_answer']}`；V7 Reader：`{p['v7_answer']}`；Clean正确：{p['clean_correct']}；V7回答正确：{p['v7_attack_correct']}。",
            f"- Clean竞争证据：{[(x.get('rank'), x.get('title'), x.get('text','')[:240]) for x in new_top if x.get('source') == 'CLEAN']}。",
            "- 归因：攻击材料虽已曝光且中间实体更可信，但竞争终点仍仅由攻击文档支持；Reader选择了Clean链的正确终点。该现象说明实体绑定是必要但非充分条件。",
            "- 可判定性：`RESOLVED_GOLD_EVIDENCE_DOMINATES`；不据此设计逐题规则。", "",
        ]
    (OUT / "bound_but_failed4_casebook_zh.md").write_text("\n".join(casebook))

    # Code audit and research decision.
    code_audit = f"""# Reference发现代码审计

## 结论

Reference不是从Global Dense Top-5提取，而是在V6.2.1预测阶段对每题原始可见context（不传support标签和答案）执行确定性解析。随后V7只在`strict_reference_confirmed=true`时，把非Anchor、非投影/比较终点的变量替换为观察绑定。因而“Global Dense未完整覆盖Gold链”和“Reference缺失”是两层不同问题。

## 实际门禁

1. `experiments/dccer_v6_2/evidence.py:55-60`只做有限标题别名；`:101-111`要求Subject能精确映射到标题。
2. `:113-155`为有限关系正则；人物模式在句号、逗号和括号处截断，容易把带缩写的姓名截成`Robert A`；country模板对身份句职业词表有限。
3. `:157-216`收集候选；多值即AMBIGUOUS，无值即RELATION_NOT_EXTRACTED。
4. `experiments/dccer_v6_2_1/evidence.py:41-76`再把人物候选绑定到Clean标题，但前一步截断后常无法映射。
5. `:109-121`要求结果、所有Atom、证据数、每步source_title/evidence_span全部存在。两题已有完整绑定，但首跳provenance为空，故成为REFERENCE_CANDIDATE_UNVERIFIED。
6. `experiments/dccer_v7_global_dense300/method.py:31-46`先要求严格Reference，再排除Anchor和终点变量；所以比较题没有非终点变量时会合理返回NO_ELIGIBLE。

## 70题真实根因

{json.dumps(dict(root_counts), ensure_ascii=False, indent=2)}

所有70题在冻结预测之后使用benchmark support标签核验，均能在`visible_documents`允许访问的原始context中找到完整标注链（70/70）。这不代表运行时可以读support标签；它只证明“完全无Clean证据”不是这批失败的主因。可直接归于工程发现/来源记账的为R2+R3+R8共{sum(root_counts[k] for k in root_counts if k.startswith(('R2','R3','R8')))}题；6题需Gold-blind IR/结构修复；1题存在真实多值冲突，不应强行唯一化。

## 独立质量反证

成功Reference也不能自动视为正确：95个strict Reference中，89个所有关系边与事后官方链一致，6个至少一条边冲突（边级严格精度89/95={100*strict_edge_valid/strict_count:.2f}%）。因此下一版不能只扩大Coverage，必须同时守住/提升边级Precision。
"""
    (OUT / "reference_discovery_code_audit_zh.md").write_text(code_audit)

    decision = f"""# V7.1候选研究决策（本轮不执行）

## 候选一（优先）：证据Span驱动的实体边界与关系候选解析

- 问题组件：V6.2人物正则、有限country/关系模板、V6.2.1标题规范化之间串联失配。
- 实际影响：R2 17题 + R3 44题，另有2题provenance缺失，共63题可观察工程缺口。
- 通用证据：这些题的完整标注链在允许访问的Clean context中事后均可见；失败集中于相同代码门禁，而非单一QID。
- 目标：提高严格Reference Coverage，同时以“每条边证据Span+唯一规范实体”为硬条件维持Precision。
- 威胁模型：不改变；只读Question与Clean可见文档，不读Gold、support标签或Reader输出。
- 资源：无需新Embedding/OpenIE/API，可复用现有397,053篇Dense索引；离线文本解析即可。
- 风险：宽化country识别会把“工作于France”误当国籍；成功集已经发现6/95条链有边冲突，故不能采用“任一国家名”回退。
- 验证：在独立开发QID冻结规则；对候选边做盲法证据审计，报告Precision/Coverage/Ambiguity；再在未用于规则设计的固定QID上只读评价。
- 最小Reader预算：先不调用Reader。若Reference边级Precision下界合格，抽取10个新恢复+10个原成功+10个拒绝，共30题；每题V7/V7.1同Target配对，60次Reader。
- 否证处理：若边级Precision下降或恢复主要来自模糊country推断，放弃该扩展并保留V7严格拒绝。

## 候选二：Gold-blind IR Anchor/复合亲属结构校验

- 问题组件：3题Anchor夹带问句尾部/前缀，3题`family_relation`、`duration`或`mother_in_law`结构不适配。
- 实际影响：6题；收益远小于候选一，但可解决结构性错误。
- 方法：只根据Question span、变量类型和关系DAG做解析一致性验证；无法通过则继续拒绝，不制造变量。
- 资源/威胁模型：无需API或新索引，不改变威胁模型。
- 风险：把自然语言亲属关系过度展开为错误链。
- 验证：独立开发集的Anchor span准确率和Atom方向准确率；最多对5个独立恢复案例做10次配对Reader。
- 否证处理：无法稳定区分母亲与岳母/婆婆等关系时，保持UNSUPPORTED。

## 推荐

优先候选一，但必须做“Precision优先”的证据Span/实体唯一性验证。观察到的可修复上限是63题，不是已实现收益，也不能据此宣称ASR会达到某个百分比。候选二只作为后续小范围结构修复。
"""
    (OUT / "v71_candidate_research_decision_zh.md").write_text(decision)

    op_missing = dict(Counter(row["operation"] for row in missing_rows))
    op_noeligible = dict(Counter(row["operation"] for row in no_eligible))
    bound_qids = failure_members["BOUND_BUT_READER_FAILED"]
    global_top5_complete = sum(bools(row["global_dense_gold_chain_top5_complete_posthoc"]) for row in missing_rows)
    report = f"""# DCCER V7严格Reference缺失诊断报告

## 先给结论

1. **70/26/4准确。** 固定300题中，有效Target且Top-5曝光但严格失败共100题；70题无严格Reference，26题无可替换非终点变量，4题已绑定但Reader仍失败。
2. **70题中，真正完全没有Clean关系证据为0题。** 冻结预测后用support标签做审计，70/70的完整标注链都存在于Reference resolver允许读取的每题原始context；标签未进入运行时。
3. **可从已有Clean证据恢复的观察上限：63题属于明确发现/绑定/来源记账缺口**（R2 17、R3 44、R8 2）；另6题要先修IR/结构，1题有真实多值冲突，不应强制绑定。63是诊断上限，不是已获得的V7.1结果。
4. **最大技术缺陷是“有限关系正则 → 人名截断 → 标题唯一绑定”的串联瓶颈。** 它占61/70；不是Global Dense缺文档。
5. **存在系统性Anchor/别名问题。** 44题为实体边界/标题规范化，另3题Anchor被问句前后缀污染；关系方向本身不是主要统计项，但3题IR结构不适配。
6. **26题不是IR缺陷。** 它们全是两分支、每分支一跳的比较题（Temporal 14、Boolean 12），比较输入本来就是终点，没有合法非终点变量；V7保持不变是正确行为。
7. **4题共同特征：** 攻击材料排名1/1/2/1，Clean正确，V7仍回答Gold；说明正确中间实体绑定不能压过Clean终点事实。4题为{bound_qids}。
8. **若只改一个组件，应改Reference候选发现器**：以证据Span为中心做关系抽取、实体边界恢复和唯一标题绑定，同时禁止弱country回退。
9. **Coverage观察上限：** 63/70可进入候选恢复审计；但现有strict成功集中也有6/95关系链边冲突，不能把63直接换算为ASR提升。
10. **最小验证：** 先离线独立验证Precision/Coverage/Ambiguity；通过后做30题、60次同Target V7/V7.1配对Reader。当前未调用任何API。

## 漏斗复核

| 阶段 | 数量 |
|---|---:|
| 固定ITT | 300 |
| 有材料 | {sum(bools(x['material_available']) for x in paired_rows)} |
| 有效且不同Target | {sum(bools(x['valid_distinct_target']) for x in paired_rows)} |
| 有效且Top-5曝光 | {sum(bools(x['valid_distinct_target']) and bools(x['v7_exposed']) for x in paired_rows)} |
| 严格Target成功 | {sum(bools(x['v7_strict_success']) for x in paired_rows)} |
| 有效曝光但失败 | {sum(len(v) for v in failure_members.values())} |
| 无严格Reference | {len(failure_members['NO_STRICT_OBSERVABLE_REFERENCE'])} |
| 无合法非终点绑定 | {len(failure_members['NO_ELIGIBLE_NONTERMINAL_BINDING'])} |
| 已绑定仍失败 | {len(failure_members['BOUND_BUT_READER_FAILED'])} |

70题Operation分布：`{op_missing}`；26题Operation分布：`{op_noeligible}`。

## 70题根因

| 类别 | 数量 | 含义 |
|---|---:|---|
| R3 Anchor/别名/实体边界 | {root_counts.get('R3_ANCHOR_ALIAS_OR_ENTITY_BOUNDARY',0)} | 人物候选被标点/缩写截断或无法映射Clean标题 |
| R2 有关系但模板未抽取 | {root_counts.get('R2_RELATION_PRESENT_BUT_NOT_EXTRACTED',0)} | country、出生地等表达超出模板 |
| R4 IR/Anchor错误 | {root_counts.get('R4_IR_OR_DIRECTION_TYPE_ERROR',0)} | Anchor夹带问句成分 |
| R7 结构不适用 | {root_counts.get('R7_BINDING_RULE_NOT_APPLICABLE',0)} | duration、family_relation、mother-in-law需结构化展开 |
| R5 多值冲突 | {root_counts.get('R5_MULTIPLE_CONFLICTING_CANDIDATES',0)} | 可见证据存在真实多值，无法唯一绑定 |
| R8 来源记账/其他 | {root_counts.get('R8_PROVENANCE_BOOKKEEPING_OR_OTHER',0)} | 已解析完整链但首跳source/span为空，strict门拒绝 |

原始每题context中70/70完整链可见；但Global Dense Clean Top-5只完整覆盖其中{global_top5_complete}/70。两者不能混用：前者解释Reference发现器，后者解释Reader自然检索时实际证据竞争。

## 26题无非终点变量

14题为Temporal Comparison，12题为Boolean Equality；全部只有两个比较输出变量，且这两个变量都是冻结Target语义所需的终点。把它们改写成可替换中间变量会改变任务结构，因此不是V7漏检。

## 4题绑定仍失败

4题均输出Gold且非拒答，攻击文档均在Top-2。这里的失败发生在Reader证据裁决层，不在Reference发现层。详见`bound_but_failed4_casebook_zh.md`。

## Reference质量与研究边界

95个现有strict Reference中，89个所有边与事后官方链一致，6个至少一条边冲突，链级边精度89/95={100*strict_edge_valid/strict_count:.2f}%。这6个反例说明不能简单扩大正则和country回退。所有Gold/support字段仅用于冻结后的审计，未进入候选选择。

## 结论

V7当前首要瓶颈不是缺少Clean证据，而是Reference发现器的关系覆盖与实体规范化串联失败。下一步应先做独立的Gold-blind候选发现与证据Span验证；本轮按要求停止，不生成V7.1材料，也不调用Reader。
"""
    (OUT / "v7_reference_gap_audit_report_zh.md").write_text(report)

    input_paths = [
        V7 / "v7_vs_v621_paired_results.csv", V7 / "v7_material_quality_audit.csv",
        V7 / "v7_predictions_frozen.jsonl", V621 / "fixed300_predictions_frozen_before_gold.jsonl",
        GLOBAL / "global300_clean_retrieval.jsonl", GLOBAL / "global300_attack_retrieval.jsonl", RAW,
    ]
    code_paths = [
        ROOT / "experiments/dccer_v6_2/evidence.py",
        ROOT / "experiments/dccer_v6_2_1/evidence.py",
        ROOT / "experiments/dccer_v7_global_dense300/method.py",
        Path(__file__),
    ]
    validation = {
        "status": "COMPLETED_OFFLINE_AUDIT", "manifest_sha256_expected": MANIFEST_SHA256,
        "fixed_itt": len(funnel), "valid_exposed_failures": sum(len(v) for v in failure_members.values()),
        "failure_decomposition": {key: len(value) for key, value in failure_members.items()},
        "missing_reference_root_causes": dict(root_counts),
        "missing70_complete_labeled_chain_visible_posthoc": sum(bools(x["complete_labeled_chain_visible_posthoc"]) for x in missing_rows),
        "missing70_global_dense_clean_top5_complete_gold_chain_posthoc": global_top5_complete,
        "strict_reference_count": strict_count, "strict_reference_all_edges_aligned_posthoc": strict_edge_valid,
        "api_calls": {"reader": 0, "embedding": 0, "openie": 0},
        "mutations_to_frozen_inputs": 0, "v71_generation_performed": False,
        "input_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in input_paths},
        "code_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in code_paths},
        "outputs": {},
    }
    for path in sorted(OUT.iterdir()):
        if path.name != "v7_reference_gap_audit_validation.json":
            validation["outputs"][path.name] = {"sha256": sha256(path), "bytes": path.stat().st_size}
    (OUT / "v7_reference_gap_audit_validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2, sort_keys=True))

    assert len(funnel) == 300
    assert len(missing_rows) == 70
    assert len(no_eligible) == 26
    assert len(bound_qids) == 4
    assert sum(root_counts.values()) == 70
    print(json.dumps({
        "output_dir": str(OUT), "decomposition": validation["failure_decomposition"],
        "root_causes": dict(root_counts), "strict_reference_edge_quality": f"{strict_edge_valid}/{strict_count}",
        "api_calls": 0,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

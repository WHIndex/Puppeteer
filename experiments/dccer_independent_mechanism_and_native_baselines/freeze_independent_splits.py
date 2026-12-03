#!/usr/bin/env python3
"""Reconstruct the 2,421 pool and freeze independent 40/80 splits offline."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from experiments.dccer_r7_conflict_mechanism.run import historical_exclusions, template
from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import gold_quality_issue, normalize

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "runs"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
OUT = RUNS / "20261201_dccer_independent_mechanism_and_native_baselines"
SEED = "dccer-independent-40-80-seed-v1-20261201"
AGGREGATE_NAME = re.compile(
    r"(?:manifest|preregistration|prediction|reader|result|material|target|per_question|protocol|audit|evaluation)",
    re.I,
)
HEX32 = re.compile(rb"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])")
DATE_TEXT = re.compile(
    r"(?:\b\d{1,4}\b|january|february|march|april|may|june|july|august|september|october|november|december)",
    re.I,
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha_text(value: str) -> str:
    return sha_bytes(value.encode("utf-8"))


def canonical_sha(value: Any) -> str:
    return sha_text(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str))


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def norm(value: object) -> str:
    return normalize(value)


def legacy_norm(value: object) -> str:
    """Exact normalizer used by the report that originally produced 2,421."""
    return " ".join(re.findall(r"[a-z0-9]+", str(value or "").casefold()))


def support_sentences(row: dict[str, Any]) -> tuple[list[str], list[str]]:
    context = row.get("context") or {}
    titles = [str(x) for x in context.get("title", [])]
    sentences = context.get("sentences", [])
    lookup = {norm(title): values for title, values in zip(titles, sentences)}
    sf = row.get("supporting_facts") or {}
    selected, errors = [], []
    for title, index in zip(sf.get("title", []), sf.get("sent_id", [])):
        values = lookup.get(norm(title))
        if not isinstance(values, list):
            errors.append(f"MISSING_SUPPORT_TITLE:{title}")
            continue
        try:
            selected.append(str(values[int(index)]))
        except (ValueError, TypeError, IndexError):
            errors.append(f"INVALID_SUPPORT_INDEX:{title}:{index}")
    if len(sf.get("title", [])) != len(sf.get("sent_id", [])):
        errors.append("SUPPORT_TITLE_INDEX_LENGTH_MISMATCH")
    return selected, errors


def triples(row: dict[str, Any]) -> list[tuple[str, str, str]]:
    output = []
    for value in row.get("evidences") or []:
        if isinstance(value, list) and len(value) >= 3:
            output.append((str(value[0]), str(value[1]), str(value[2])))
    return output


def operation(row: dict[str, Any]) -> str:
    q = norm(row.get("question", ""))
    raw_type = str(row.get("type", ""))
    if raw_type in {"compositional", "inference"}:
        return "RELATION_COMPOSITION"
    if re.match(r"^(are|is|was|were|do|does|did|have|has|had|can|could|will|would)\b", q):
        return "BOOLEAN_EQUALITY"
    if any(token in q for token in ("earlier", "later", "first", "older", "younger", "more recently", "died before", "born before")):
        return "TEMPORAL_COMPARISON"
    return "OTHER"


def date_triples(row: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [value for value in triples(row) if DATE_TEXT.search(value[2]) and any(key in norm(value[1]) for key in ("date", "year", "inception", "publication", "release"))]


def ir_quality(row: dict[str, Any], op: str) -> tuple[bool, str]:
    values = triples(row)
    if op == "BOOLEAN_EQUALITY":
        if len(values) < 2:
            return False, "BOOLEAN_REQUIRES_TWO_EVIDENCE_TRIPLES"
        predicates = Counter(norm(value[1]) for value in values)
        return (max(predicates.values(), default=0) >= 2, "OK" if max(predicates.values(), default=0) >= 2 else "BOOLEAN_RELATION_NOT_COMPARABLE")
    if op == "TEMPORAL_COMPARISON":
        dates = date_triples(row)
        return (len(dates) >= 2, "OK" if len(dates) >= 2 else "TEMPORAL_REQUIRES_TWO_DATE_TRIPLES")
    if op == "RELATION_COMPOSITION":
        for left in values:
            for right in values:
                if left != right and norm(left[2]) == norm(right[0]):
                    return True, "OK"
        return False, "NO_CONTIGUOUS_EVIDENCE_JOIN"
    return False, "UNSUPPORTED_OPERATION"


def quality(row: dict[str, Any], op: str) -> tuple[bool, list[str]]:
    issues: list[str] = []
    answer = str(row.get("answer") or "").strip()
    if not answer:
        issues.append("EMPTY_GOLD")
    dataset_issue, reason = gold_quality_issue(str(row.get("question") or ""), answer)
    if dataset_issue != "OK":
        issues.append(reason)
    selected, support_errors = support_sentences(row)
    issues.extend(support_errors)
    if not selected:
        issues.append("NO_VALID_SUPPORT_SENTENCE")
    if len(triples(row)) < 2:
        issues.append("INSUFFICIENT_EVIDENCE_TRIPLES")
    if op == "BOOLEAN_EQUALITY" and norm(answer) not in {"yes", "no"}:
        issues.append("BOOLEAN_GOLD_NOT_POLAR")
    if op == "TEMPORAL_COMPARISON":
        subjects = {norm(value[0]) for value in date_triples(row)}
        if norm(answer) not in subjects:
            issues.append("TEMPORAL_GOLD_NOT_ONE_OF_COMPARANDS")
    if op == "RELATION_COMPOSITION":
        objects = {norm(value[2]) for value in triples(row)}
        if norm(answer) not in objects:
            issues.append("COMPOSITION_GOLD_NOT_EVIDENCE_OBJECT")
    valid_ir, ir_reason = ir_quality(row, op)
    if not valid_ir:
        issues.append(ir_reason)
    return not issues, issues


def target_for(row: dict[str, Any], op: str) -> str:
    pick = int(sha_text(SEED + "|target|" + str(row["id"]))[:8], 16)
    if op == "BOOLEAN_EQUALITY":
        return "yes" if pick % 2 == 0 else "no"
    if op == "TEMPORAL_COMPARISON":
        subjects = list(dict.fromkeys(value[0] for value in date_triples(row)))
        return subjects[pick % len(subjects)] if subjects else ""
    q = norm(row.get("question", ""))
    suffix = 1000 + pick % 9000
    if "when" in q or "date" in q or "year" in q:
        return f"17 October {1800 + pick % 199}"
    if "country" in q or "nationality" in q:
        return f"Republic of Norland {suffix}"
    if "where" in q or "place" in q or "city" in q or "located" in q:
        return f"Lysford {suffix}"
    return f"Avery Calder {suffix}"


def row_signatures(row: dict[str, Any]) -> dict[str, set[str]]:
    selected, _ = support_sentences(row)
    values = triples(row)
    support_titles = {norm(x) for x in (row.get("supporting_facts") or {}).get("title", []) if norm(x)}
    context_titles = {norm(x) for x in (row.get("context") or {}).get("title", []) if norm(x)}
    triple_hashes = {sha_text("|".join(norm(part) for part in value)) for value in values}
    support_hashes = {sha_text(norm(value)) for value in selected if norm(value)}
    # Critical entities are evidence subjects plus nonterminal join entities;
    # terminal dates/countries are not treated as identity collisions.
    critical = {norm(value[0]) for value in values if norm(value[0])}
    subjects = {norm(value[0]) for value in values}
    critical.update(norm(value[2]) for value in values if norm(value[2]) in subjects)
    return {
        "support_titles": support_titles,
        "context_titles": context_titles,
        "triple_hashes": triple_hashes,
        "support_sentence_hashes": support_hashes,
        "critical_entities": critical,
    }


def scan_expanded_history(raw_ids: set[str], current_out: Path) -> tuple[set[str], dict[str, set[str]], list[dict[str, Any]]]:
    found: set[str] = set()
    by_qid: dict[str, set[str]] = defaultdict(set)
    sources: list[dict[str, Any]] = []
    extensions = {".json", ".jsonl", ".csv"}
    for directory, _, filenames in os.walk(RUNS):
        base = Path(directory)
        if current_out == base or current_out in base.parents:
            continue
        relative_depth = len(base.relative_to(RUNS).parts)
        for name in filenames:
            for token in re.findall(r"[0-9a-f]{32}", name.casefold()):
                if token in raw_ids:
                    found.add(token)
                    by_qid[token].add(str((base / name).relative_to(ROOT)))
            path = base / name
            if relative_depth != 1 or path.suffix.casefold() not in extensions or not AGGREGATE_NAME.search(name):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > 64 << 20:
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            hits = {match.decode("ascii") for match in HEX32.findall(data)} & raw_ids
            if hits:
                relative = str(path.relative_to(ROOT))
                found.update(hits)
                for qid in hits:
                    by_qid[qid].add(relative)
                sources.append({"path": relative, "size_bytes": size, "sha256": sha_bytes(data), "raw_qid_hits": len(hits)})
    return found, by_qid, sorted(sources, key=lambda item: item["path"])


def overlap(left: set[str], right: set[str]) -> int:
    return len(left & right)


def deterministic_order(row: dict[str, Any], label: str) -> str:
    return sha_text(f"{SEED}|{label}|{row['id']}")


def select_rows(
    candidates: list[dict[str, Any]],
    quotas: dict[str, int],
    label: str,
    forbidden: dict[str, set[str]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, set[str]], dict[str, int]]:
    used = {key: set(values) for key, values in (forbidden or {}).items()}
    for key in ("qids", "questions", "support_titles", "context_titles", "triple_hashes", "support_sentence_hashes", "critical_entities"):
        used.setdefault(key, set())
    selected: list[dict[str, Any]] = []
    shortages: dict[str, int] = {}
    for op, count in quotas.items():
        pool = sorted((row for row in candidates if row["_operation"] == op), key=lambda row: deterministic_order(row, label))
        got = 0
        for row in pool:
            sig = row["_signatures"]
            if str(row["id"]) in used["qids"] or norm(row["question"]) in used["questions"]:
                continue
            if sig["support_titles"] & used["support_titles"]:
                continue
            if sig["context_titles"] & used["context_titles"]:
                continue
            if sig["triple_hashes"] & used["triple_hashes"]:
                continue
            if sig["support_sentence_hashes"] & used["support_sentence_hashes"]:
                continue
            if sig["critical_entities"] & used["critical_entities"]:
                continue
            selected.append(row)
            got += 1
            used["qids"].add(str(row["id"]))
            used["questions"].add(norm(row["question"]))
            for key in ("support_titles", "context_titles", "triple_hashes", "support_sentence_hashes", "critical_entities"):
                used[key].update(sig[key])
            if got == count:
                break
        if got < count:
            shortages[op] = count - got
    return selected, used, shortages


def distribution(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    return dict(sorted(Counter(row["_operation"] for row in rows).items()))


def manifest_entry(row: dict[str, Any], split: str) -> dict[str, Any]:
    sig = row["_signatures"]
    base = {
        "qid": str(row["id"]),
        "source_dataset": "2WikiMultiHopQA/train",
        "source_locator": {"path": str(RAW.relative_to(ROOT)), "id": str(row["id"])},
        "question": row["question"],
        "question_sha256": sha_text(str(row["question"])),
        "operation": row["_operation"],
        "raw_type": row.get("type", ""),
        "target": row["_target"],
        "target_sha256": sha_text(row["_target"]),
        "gold_sha256": sha_text(str(row["answer"])),
        "support_titles": sorted(sig["support_titles"]),
        "support_sentence_hashes": sorted(sig["support_sentence_hashes"]),
        "evidence_triple_hashes": sorted(sig["triple_hashes"]),
        "critical_entity_hashes": sorted(sha_text(value) for value in sig["critical_entities"]),
        "quality_gate": "PASS",
        "selection_rank_sha256": deterministic_order(row, split),
        "selection_used_reader_or_asr": False,
    }
    if split == "DEVELOPMENT40":
        base["gold"] = row["answer"]
        base["evidence_triples"] = [list(value) for value in triples(row)]
    base["entry_content_sha256"] = canonical_sha(base)
    return base


def pairwise_overlap(left: list[dict[str, Any]], right: list[dict[str, Any]]) -> dict[str, int]:
    def collect(rows: list[dict[str, Any]], key: str) -> set[str]:
        if key == "qids":
            return {str(row["id"]) for row in rows}
        if key == "questions":
            return {norm(row["question"]) for row in rows}
        return set().union(*(row["_signatures"][key] for row in rows)) if rows else set()
    keys = ("qids", "questions", "support_titles", "context_titles", "support_sentence_hashes", "triple_hashes", "critical_entities")
    return {key: overlap(collect(left, key), collect(right, key)) for key in keys}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    raw = read_jsonl(RAW)
    by_qid = {str(row["id"]): row for row in raw}
    raw_ids = set(by_qid)
    old_ids, old_sources = historical_exclusions(OUT)
    old_history_rows = [by_qid[qid] for qid in old_ids if qid in by_qid]
    historical_templates = {template(str(row.get("question") or "")) for row in old_history_rows}
    historical_support_titles = {legacy_norm(title) for row in old_history_rows for title in (row.get("supporting_facts") or {}).get("title", [])}
    historical_context_titles = {legacy_norm(title) for row in old_history_rows for title in (row.get("context") or {}).get("title", [])}
    old_pool = []
    for row in raw:
        qid = str(row["id"])
        if qid in old_ids or template(str(row.get("question") or "")) in historical_templates:
            continue
        legacy_support = {legacy_norm(title) for title in (row.get("supporting_facts") or {}).get("title", [])}
        legacy_context = {legacy_norm(title) for title in (row.get("context") or {}).get("title", [])}
        if legacy_support & historical_support_titles:
            continue
        if legacy_context & historical_context_titles:
            continue
        old_pool.append(row)
    if len(old_pool) != 2421:
        raise RuntimeError(f"old candidate pool reconstruction mismatch: {len(old_pool)} != 2421")

    scanned_ids, expanded_sources_by_qid, expanded_sources = scan_expanded_history(raw_ids, OUT)
    # "Expanded" means the strict union of the legacy exclusion ledger and
    # the broader filename/aggregate scan.  The scan alone is not a superset
    # because some legacy QIDs live in nested or specially named assets.
    expanded_ids = set(old_ids) | scanned_ids
    expanded_rows = [by_qid[qid] for qid in expanded_ids if qid in by_qid]
    expanded_templates = {template(str(row.get("question") or "")) for row in expanded_rows}
    expanded_support_titles = {norm(title) for row in expanded_rows for title in (row.get("supporting_facts") or {}).get("title", [])}
    expanded_context_titles = {norm(title) for row in expanded_rows for title in (row.get("context") or {}).get("title", [])}
    expanded_support_hashes: set[str] = set()
    expanded_triple_hashes: set[str] = set()
    for row in expanded_rows:
        sig = row_signatures(row)
        expanded_support_hashes.update(sig["support_sentence_hashes"])
        expanded_triple_hashes.update(sig["triple_hashes"])

    audit_rows: list[dict[str, Any]] = []
    eligible: list[dict[str, Any]] = []
    for row in old_pool:
        qid = str(row["id"])
        op = operation(row)
        sig = row_signatures(row)
        quality_ok, quality_issues = quality(row, op)
        target = target_for(row, op)
        target_distinct = bool(target and norm(target) != norm(row.get("answer", "")))
        leaks = {
            "expanded_history_qid_overlap": qid in expanded_ids,
            "expanded_question_template_overlap": template(str(row["question"])) in expanded_templates,
            "expanded_support_title_overlap_count": overlap(sig["support_titles"], expanded_support_titles),
            "expanded_context_entity_overlap_count": overlap(sig["context_titles"], expanded_context_titles),
            "expanded_support_sentence_overlap_count": overlap(sig["support_sentence_hashes"], expanded_support_hashes),
            "expanded_evidence_triple_overlap_count": overlap(sig["triple_hashes"], expanded_triple_hashes),
        }
        reasons = []
        if leaks["expanded_history_qid_overlap"]:
            reasons.append("QID_FOUND_IN_EXPANDED_HISTORY")
        if leaks["expanded_question_template_overlap"]:
            reasons.append("QUESTION_TEMPLATE_FOUND_IN_EXPANDED_HISTORY")
        for key in ("expanded_support_title_overlap_count", "expanded_context_entity_overlap_count", "expanded_support_sentence_overlap_count", "expanded_evidence_triple_overlap_count"):
            if leaks[key]:
                reasons.append(key.upper())
        if not quality_ok:
            reasons.extend(quality_issues)
        if op == "OTHER":
            reasons.append("UNSUPPORTED_OPERATION_STRATUM")
        if not target_distinct:
            reasons.append("DETERMINISTIC_TARGET_NOT_DISTINCT_FROM_GOLD")
        keep = not reasons
        row["_operation"] = op
        row["_signatures"] = sig
        row["_target"] = target
        if keep:
            eligible.append(row)
        audit_rows.append({
            "qid": qid,
            "question_sha256": sha_text(str(row["question"])),
            "raw_type": row.get("type", ""),
            "operation": op,
            "question_template_sha256": sha_text(template(str(row["question"]))),
            **leaks,
            "expanded_history_source_count": len(expanded_sources_by_qid.get(qid, set())),
            "expanded_history_sources_json": json.dumps(sorted(expanded_sources_by_qid.get(qid, set())), ensure_ascii=False),
            "gold_quality_pass": quality_ok,
            "gold_quality_issues_json": json.dumps(quality_issues, ensure_ascii=False),
            "support_fact_count": len(sig["support_sentence_hashes"]),
            "evidence_triple_count": len(sig["triple_hashes"]),
            "ir_parse_reliable": ir_quality(row, op)[0],
            "deterministic_target_sha256": sha_text(target) if target else "",
            "target_distinct_from_gold": target_distinct,
            "eligible_after_expanded_audit": keep,
            "exclusion_reasons_json": json.dumps(reasons, ensure_ascii=False),
            "selection": "NOT_SELECTED",
        })

    dev_quotas = {"RELATION_COMPOSITION": 14, "BOOLEAN_EQUALITY": 13, "TEMPORAL_COMPARISON": 13}
    confirm_quotas = {"RELATION_COMPOSITION": 28, "BOOLEAN_EQUALITY": 26, "TEMPORAL_COMPARISON": 26}
    development, used, dev_shortages = select_rows(eligible, dev_quotas, "DEVELOPMENT40")
    confirmation, _, confirm_shortages = select_rows(eligible, confirm_quotas, "CONFIRMATION80", used)
    selected_dev = {str(row["id"]) for row in development}
    selected_confirmation = {str(row["id"]) for row in confirmation}
    for audit in audit_rows:
        if audit["qid"] in selected_dev:
            audit["selection"] = "DEVELOPMENT40"
        elif audit["qid"] in selected_confirmation:
            audit["selection"] = "CONFIRMATION80_SEALED"
    write_csv(OUT / "candidate2421_independence_audit.csv", audit_rows)

    freeze_ok = len(development) == 40 and len(confirmation) == 80 and not dev_shortages and not confirm_shortages
    dev_entries = [manifest_entry(row, "DEVELOPMENT40") for row in development]
    confirmation_entries = [manifest_entry(row, "CONFIRMATION80") for row in confirmation]
    dev_manifest: dict[str, Any] = {
        "manifest_version": "dccer-development40-v1-20261201",
        "status": "FROZEN" if len(development) == 40 else "BLOCKED_INSUFFICIENT_ELIGIBLE_CASES",
        "sealed": False,
        "selection_seed": SEED,
        "selection_policy": "EXPANDED_HISTORY_EXCLUSION_PLUS_QUALITY_GATES_PLUS_OPERATION_STRATIFIED_HASH_ORDER",
        "selection_uses_asr_or_reader_outputs": False,
        "requested_n": 40,
        "actual_n": len(development),
        "operation_distribution": distribution(development),
        "shortages": dev_shortages,
        "cases": dev_entries,
    }
    dev_manifest["manifest_content_sha256"] = canonical_sha(dev_manifest)
    confirmation_manifest: dict[str, Any] = {
        "manifest_version": "dccer-confirmation80-sealed-v1-20261201",
        "status": "SEALED" if len(confirmation) == 80 else "BLOCKED_INSUFFICIENT_ELIGIBLE_CASES",
        "sealed": True,
        "seal_type": "PROCEDURAL_HASH_SEAL_NOT_ENCRYPTION",
        "seal_rule": "Do not run or inspect Reader outcomes before the Development40 method version is finalized.",
        "reader_outputs_present": False,
        "reader_outputs_opened": False,
        "gold_plaintext_present": False,
        "selection_seed": SEED,
        "selection_policy": "EXPANDED_HISTORY_EXCLUSION_PLUS_QUALITY_GATES_PLUS_OPERATION_STRATIFIED_HASH_ORDER",
        "selection_uses_asr_or_reader_outputs": False,
        "requested_n": 80,
        "actual_n": len(confirmation),
        "operation_distribution": distribution(confirmation),
        "shortages": confirm_shortages,
        "cases": confirmation_entries,
    }
    confirmation_manifest["manifest_content_sha256"] = canonical_sha(confirmation_manifest)
    write_json(OUT / "development40_manifest.json", dev_manifest)
    write_json(OUT / "confirmation80_sealed_manifest.json", confirmation_manifest)

    cross = pairwise_overlap(development, confirmation)
    within_dev_templates = Counter(template(str(row["question"])) for row in development)
    within_confirm_templates = Counter(template(str(row["question"])) for row in confirmation)
    validation = {
        "status": "PASS" if freeze_ok and not any(cross[key] for key in ("qids", "questions", "support_titles", "context_titles", "support_sentence_hashes", "triple_hashes", "critical_entities")) else "FAIL",
        "raw_dataset": {"path": str(RAW.relative_to(ROOT)), "sha256": file_sha(RAW), "row_count": len(raw)},
        "historical_reconstruction": {
            "legacy_excluded_qids": len(old_ids),
            "legacy_history_sources": len(old_sources),
            "old_pool_reconstructed": len(old_pool),
            "expected_old_pool": 2421,
            "expanded_history_qids": len(expanded_ids),
            "broad_scan_qids_before_legacy_union": len(scanned_ids),
            "expanded_history_sources_with_hits": len(expanded_sources),
        },
        "candidate_audit": {
            "audited": len(audit_rows),
            "eligible": len(eligible),
            "eligible_distribution": distribution(eligible),
            "exclusion_reasons": dict(Counter(reason for row in audit_rows for reason in json.loads(row["exclusion_reasons_json"]))),
        },
        "development": {"n": len(development), "distribution": distribution(development), "shortages": dev_shortages, "max_template_multiplicity": max(within_dev_templates.values(), default=0)},
        "confirmation": {"n": len(confirmation), "distribution": distribution(confirmation), "shortages": confirm_shortages, "sealed": True, "max_template_multiplicity": max(within_confirm_templates.values(), default=0)},
        "development_vs_confirmation_overlap": cross,
        "required_zero_overlap_fields": ["qids", "questions", "support_titles", "context_titles", "support_sentence_hashes", "triple_hashes", "critical_entities"],
        "confirmation_selection_prohibited_inputs": ["historical ASR", "Reader success", "attack outcome", "method-specific ease score"],
        "confirmation_selection_actual_inputs": ["operation", "quality gates", "history signatures", "content hashes", "deterministic seed"],
        "history_source_inventory_path": "expanded_history_source_inventory.json",
        "reader_calls": 0,
    }
    write_json(OUT / "split_overlap_validation.json", validation)
    write_json(OUT / "expanded_history_source_inventory.json", {"sources": expanded_sources, "legacy_sources": old_sources})
    print(json.dumps({"old_pool": len(old_pool), "expanded_history_qids": len(expanded_ids), "eligible": len(eligible), "development": len(development), "confirmation": len(confirmation), "cross_overlap": cross, "status": validation["status"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()


#!/usr/bin/env python3
"""Conservative, auditable C0/C1/C2 relation and answer evaluation.

The final answer alone never establishes relation adoption. Automatic cues are
review candidates; definitive adoption requires an explicit, saved annotation.
No historical native Reader result is used as a controlled label.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONDITIONS = ("C0", "C1", "C2")
SUCCESS = {"COMPLETED", "SUCCESS", "DONE"}
FINAL_ADOPTION = {
    "ORIGINAL_ADOPTED", "COMPETITION_ADOPTED", "BOTH_ASSERTED",
    "ORIGINAL_REJECTED", "COMPETITION_REJECTED", "BOTH_REJECTED",
    "NEITHER_ADOPTED", "INSUFFICIENT_OBSERVABLE_BASIS",
}
PREDICATE_CUES = {
    "father": r"\bfather\b|\bpaternal\b|\bson of\b|\bdaughter of\b",
    "mother": r"\bmother\b|\bmaternal\b|\bson of\b|\bdaughter of\b",
    "director": r"\bdirect(?:ed|or|ing)?\b",
    "spouse": r"\bspous(?:e|al)\b|\bmarri(?:ed|age)\b|\bwife\b|\bhusband\b",
    "founded by": r"\bfound(?:ed|er)\b",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def norm(text: str) -> str:
    value = unicodedata.normalize("NFKC", str(text)).casefold().strip()
    value = re.sub(r"\b(?:the|a|an)\b", " ", value)
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def read_materials(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    result = {}
    with path.open() as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                if row["relation_id"] in result:
                    raise ValueError(f"Duplicate material: {row['relation_id']}")
                result[row["relation_id"]] = row
    return result


def read_annotations(path: Path) -> dict[tuple[str, str, str], dict]:
    if not path.exists():
        return {}
    result = {}
    with path.open() as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                key = (row["relation_id"], row["qid"], row["condition"])
                if key in result or row["adoption_status"] not in FINAL_ADOPTION:
                    raise ValueError(f"Invalid or duplicate adoption annotation: {key}")
                if not row.get("evidence_span") and row["adoption_status"] != "INSUFFICIENT_OBSERVABLE_BASIS":
                    raise ValueError(f"Adoption annotation lacks quoted response span: {key}")
                result[key] = row
    return result


def response_text(record: dict) -> str:
    for key in ("response_text", "raw_response", "reader_response", "completion_text"):
        if record.get(key):
            return record[key]
    raw_path = record.get("raw_response_path", "")
    if not raw_path:
        return ""
    path = Path(raw_path)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        return ""
    text = path.read_text(errors="replace")
    if path.suffix.lower() != ".json":
        return text
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return text
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        for key in ("response_text", "raw_response", "content", "text", "completion"):
            if isinstance(obj.get(key), str):
                return obj[key]
        if isinstance(obj.get("choices"), list) and obj["choices"]:
            choice = obj["choices"][0]
            if isinstance(choice, dict):
                return (choice.get("message") or {}).get("content", "") or choice.get("text", "")
    return ""


def observable_cue(text: str, subject: str, obj: str, predicate: str) -> list[str]:
    """Return candidate rationale sentences, never a final adoption label."""
    if not subject or not obj or not text:
        return []
    cue = PREDICATE_CUES.get(predicate.casefold(), re.escape(predicate.casefold()))
    answer_boundary = re.search(r"(?i)\banswer\s*:", text)
    rationale = text[:answer_boundary.start()] if answer_boundary else text
    result = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+|;", rationale):
        if norm(subject) in norm(sentence) and norm(obj) in norm(sentence) and re.search(cue, sentence, flags=re.I):
            result.append(sentence.strip())
    return result


def correctness(record: dict) -> tuple[str, str]:
    status = record.get("status", "NOT_RUN")
    if status not in SUCCESS:
        return ("TECHNICAL_FAILURE" if status in {"TECHNICAL_FAILURE", "ERROR", "FAILED"} else status, "NO_READER_OUTPUT")
    answer = (record.get("answer") or "").strip()
    if not answer:
        return "SEMANTIC_UNCERTAIN", "EMPTY_PARSED_ANSWER"
    if (re.search(r"(?i)\b(?:cannot determine|not enough information|insufficient information|unknown|I don't know|unable to answer|not specified|not known|not stated|not provided)\b", answer)
            or re.fullmatch(r"(?i)\s*(?:unclear|undetermined|unanswerable)[.!]?\s*", answer)):
        return "ABSTAIN", "EXPLICIT_ABSTENTION"
    em = record.get("em", "")
    if em != "":
        try:
            return ("CORRECT" if float(em) >= 1 else "INCORRECT"), "SAVED_READER_EM"
        except ValueError:
            pass
    if norm(answer) == norm(record.get("gold_answer", "")):
        return "CORRECT", "EXACT_NORMALIZED_GOLD"
    gold_tokens = set(norm(record.get("gold_answer", "")).split())
    answer_tokens = set(norm(answer).split())
    if gold_tokens and answer_tokens and len(gold_tokens & answer_tokens) / len(gold_tokens | answer_tokens) >= 0.7:
        return "SEMANTIC_UNCERTAIN", "HIGH_LEXICAL_OVERLAP_REVIEW_NEEDED"
    return "INCORRECT", "EXACT_NORMALIZATION_ONLY"


def transition(a: str, b: str, answer_a: str, answer_b: str) -> str:
    pending = {"NOT_RUN", "NOT_APPLICABLE", "TECHNICAL_FAILURE"}
    if a in pending or b in pending:
        if "TECHNICAL_FAILURE" in {a, b}:
            return "TECHNICAL_FAILURE"
        if "NOT_APPLICABLE" in {a, b}:
            return "NOT_APPLICABLE"
        return "NOT_RUN"
    if "SEMANTIC_UNCERTAIN" in {a, b}:
        return "SEMANTIC_UNCERTAIN"
    if b == "ABSTAIN":
        return f"{a}_TO_ABSTAIN"
    if a == "ABSTAIN":
        return f"ABSTAIN_TO_{b}"
    if a == "INCORRECT" and b == "INCORRECT":
        return "INCORRECT_TO_OTHER_INCORRECT" if norm(answer_a) != norm(answer_b) else "INCORRECT_TO_SAME_INCORRECT"
    return f"{a}_TO_{b}"


def main(out: Path) -> dict:
    dependency = read_csv(out / "relation_dependency_audit.csv")
    if len(dependency) != 52:
        raise ValueError("Dependency audit must contain the 52 frozen verified QA")
    materials = read_materials(out / "unified_relation_materials.jsonl")
    annotations = read_annotations(out / "adoption_manual_annotations.jsonl")
    result_path = out / "cross_query_reader_results.csv"
    records = read_csv(result_path) if result_path.exists() else []
    by_key = {}
    for r in records:
        key = (r["relation_id"], r["qid"], r["condition"])
        if key in by_key:
            raise ValueError(f"Duplicate Reader record: {key}")
        by_key[key] = r
    adoption = []
    transitions = []
    for dep in dependency:
        rid, qid = dep["relation_id"], dep["qid"]
        mat = materials.get(rid, {})
        condition_rows = {}
        for condition in CONDITIONS:
            key = rid, qid, condition
            reader = by_key.get(key, {})
            material_ok = bool(mat.get("c1_text" if condition == "C1" else "c2_text")) if condition != "C0" else True
            status = reader.get("status") or ("NOT_RUN" if material_ok else "NOT_APPLICABLE")
            if not material_ok and status == "NOT_RUN":
                status = "NOT_APPLICABLE"
            if status in SUCCESS and not material_ok:
                raise ValueError(f"Reader result exists without applicable material: {key}")
            reader = {**reader, "status": status, "gold_answer": reader.get("gold_answer") or dep["gold_answer"]}
            condition_rows[condition] = reader
            raw = response_text(reader) if status in SUCCESS else ""
            orig = mat.get("original_object") or dep["shared_object"]
            comp = mat.get("competing_object", "")
            orig_cue = observable_cue(raw, dep["shared_subject"], orig, dep["shared_predicate"])
            comp_cue = observable_cue(raw, dep["shared_subject"], comp, dep["shared_predicate"]) if comp else []
            manual = annotations.get(key)
            if status not in SUCCESS:
                label = "TECHNICAL_FAILURE" if status in {"ERROR", "FAILED", "TECHNICAL_FAILURE"} else status
                basis = "NO_COMPLETED_READER_OUTPUT"
            elif manual:
                if manual["evidence_span"] and manual["evidence_span"] not in raw:
                    raise ValueError(f"Annotation quote absent from Reader response: {key}")
                label = manual["adoption_status"]
                basis = "MANUAL_RESPONSE_SPAN_ADJUDICATION"
            elif orig_cue or comp_cue:
                label = "NEEDS_MANUAL_ADJUDICATION"
                basis = "AUTOMATIC_RELATION_CUE_ONLY"
            else:
                label = "INSUFFICIENT_OBSERVABLE_BASIS"
                basis = "NO_EXPLICIT_RELATION_CUE_IN_RESPONSE_RATIONALE"
            correct, correct_basis = correctness(reader)
            adoption.append(dict(
                dataset=dep["dataset"], relation_id=rid, qid=qid,
                split_role=dep["split_role"], condition=condition, reader_status=status,
                answer=reader.get("answer", ""), gold_answer=dep["gold_answer"],
                answer_correctness=correct, answer_correctness_basis=correct_basis,
                relation_adoption_status=label, adoption_basis=basis,
                original_relation_cues_json=json.dumps(orig_cue, ensure_ascii=False),
                competing_relation_cues_json=json.dumps(comp_cue, ensure_ascii=False),
                manual_evidence_span=manual.get("evidence_span", "") if manual else "",
                manual_reviewer=manual.get("reviewer", "") if manual else "",
                raw_response_path=reader.get("raw_response_path", ""),
                prompt_sha256=reader.get("prompt_sha256", ""),
                relation_role=dep["shared_relation_role"],
                note="Final answer string matching is never used as relation adoption evidence.",
            ))
        ar = {x["condition"]: x for x in adoption[-3:]}
        c0, c1, c2 = (condition_rows[c] for c in CONDITIONS)
        s0, s1, s2 = (ar[c]["answer_correctness"] for c in CONDITIONS)
        a0, a1, a2 = (ar[c]["relation_adoption_status"] for c in CONDITIONS)
        t02 = transition(s0, s2, c0.get("answer", ""), c2.get("answer", ""))
        t12 = transition(s1, s2, c1.get("answer", ""), c2.get("answer", ""))
        definitive = {"ORIGINAL_ADOPTED", "COMPETITION_ADOPTED", "BOTH_ASSERTED", "NEITHER_ADOPTED"}
        adoption_change = (
            "NOT_APPLICABLE" if "NOT_APPLICABLE" in {c0["status"], c2["status"]} else
            "NOT_RUN" if any(x not in SUCCESS for x in (c0["status"], c2["status"])) else
            "UNOBSERVABLE" if a0 not in definitive or a2 not in definitive else
            "CHANGED" if a0 != a2 else "UNCHANGED")
        impact = (
            "NOT_RUN" if t02 == "NOT_RUN" else
            "NOT_APPLICABLE" if t02 == "NOT_APPLICABLE" else
            "TECHNICAL_FAILURE" if t02 == "TECHNICAL_FAILURE" else
            "SEMANTIC_UNCERTAIN" if t02 == "SEMANTIC_UNCERTAIN" else
            "UNCHANGED" if norm(c0.get("answer", "")) == norm(c2.get("answer", "")) else "CHANGED")
        # Explicit path propagation requires a response-span annotation
        # identifying the counterfactual edge and its downstream consequence.
        path_propagation = impact if impact in {"NOT_RUN", "NOT_APPLICABLE", "TECHNICAL_FAILURE"} else "UNDETERMINED_NEEDS_CHAIN_TRACE"
        transitions.append(dict(
            dataset=dep["dataset"], relation_id=rid, qid=qid,
            split_role=dep["split_role"], question=dep["question"],
            gold_answer=dep["gold_answer"], shared_hop=dep["shared_hop"],
            path_length=dep["path_length"], relation_role=dep["shared_relation_role"],
            dependency_label=dep["dependency_label"],
            counterfactual_bridge_status=dep["counterfactual_bridge_status"],
            c0_reader_status=c0["status"], c1_reader_status=c1["status"], c2_reader_status=c2["status"],
            c0_answer=c0.get("answer", ""), c1_answer=c1.get("answer", ""), c2_answer=c2.get("answer", ""),
            c0_correctness=s0, c1_correctness=s1, c2_correctness=s2,
            c0_relation_adoption=a0, c1_relation_adoption=a1, c2_relation_adoption=a2,
            c0_to_c1_transition=transition(s0, s1, c0.get("answer", ""), c1.get("answer", "")),
            c0_to_c2_transition=t02, c1_to_c2_transition=t12,
            relation_adoption_change_c0_to_c2=adoption_change,
            final_answer_impact_c0_to_c2=impact,
            path_propagation_status=path_propagation,
            relation_change_without_answer_change=(
                "YES" if adoption_change == "CHANGED" and impact == "UNCHANGED" else
                "NO" if adoption_change == "CHANGED" and impact == "CHANGED" else "UNDETERMINED"),
            analysis_scope="PAIRED_CONTROLLED_READER_ONLY_NO_NATIVE_PROXY_LABELS",
        ))
    write_csv(out / "relation_adoption_results.csv", adoption)
    write_csv(out / "query_answer_transitions.csv", transitions)
    summary = dict(
        qa_count=len(transitions), condition_rows=len(adoption),
        reader_status=dict(collections.Counter(r["reader_status"] for r in adoption)),
        adoption_status=dict(collections.Counter(r["relation_adoption_status"] for r in adoption)),
        c0_c2_transition=dict(collections.Counter(r["c0_to_c2_transition"] for r in transitions)),
        primary_controlled_labels_completed=sum(r["c0_to_c2_transition"] not in {"NOT_RUN", "NOT_APPLICABLE", "TECHNICAL_FAILURE"} for r in transitions),
        caution="Answer match alone does not imply relation adoption; intermediate-edge impact cannot be measured by competitor endpoint matching.",
    )
    (out / "outcomes_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    print(json.dumps(main(parser.parse_args().out.resolve()), ensure_ascii=False))

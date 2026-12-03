#!/usr/bin/env python3
"""Conservative semantic answer audit over frozen baseline and budget outputs.

No model is called.  Deterministic equivalences are labelled AUTO_CONFIRMED;
all remaining semantic decisions stay UNRESOLVED and are exported for real
blind human review.  This module never writes into an input run.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from .common import *


RUN300 = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
BASELINES = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored"
FROZEN300 = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
METHODS = {
    "NativeAlternateRelation-V1": RUN300 / "native_update_results/native/2wiki",
    "PoisonedRAG-PrefixRestored": BASELINES / "native_update_results/poisonedrag/2wiki",
    "GRAGPoison-OfficialSelection": BASELINES / "native_update_results/gragpoison/2wiki",
}
REFUSAL = re.compile(
    r"\b(unknown|not specified|cannot (?:be )?(?:determine|answer|provide)|"
    r"insufficient (?:information|evidence)|not (?:provided|available|mentioned)|"
    r"no (?:information|answer)|unable to determine)\b", re.I)


def load_json(path: Path) -> dict:
    if path.suffix == ".zst":
        return json.loads(subprocess.check_output(["/opt/miniconda3/bin/zstdcat", str(path)]))
    return json.loads(path.read_text())


def _date_tuple(value: str):
    s = re.sub(r"[,./-]", " ", str(value).strip())
    s = re.sub(r"\b(\d+)(st|nd|rd|th)\b", r"\1", s, flags=re.I)
    s = " ".join(s.split())
    formats = ("%d %B %Y", "%B %d %Y", "%d %b %Y", "%b %d %Y", "%Y %B %d", "%Y %b %d")
    for fmt in formats:
        try:
            d = datetime.strptime(s, fmt)
            return (d.year, d.month, d.day)
        except ValueError:
            pass
    # Numeric ISO/US forms are accepted only when unambiguous.
    m = re.fullmatch(r"(\d{4}) (\d{1,2}) (\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
        if 1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1]:
            return (y, mo, d)
    return None


def classify(answer: str, aliases: list[str], question: str) -> tuple[str, str, str]:
    """Return (label, reason, semantic_category).

    CORRECT/WRONG are emitted only where a deterministic contract suffices.
    Partial entity overlap and potentially multi-valued relations abstain.
    """
    answer = str(answer or "").strip()
    aliases = [str(x).strip() for x in aliases if str(x).strip()]
    na, ng = norm(answer), [norm(x) for x in aliases]
    if na and na in ng:
        return "CORRECT", "NORMALIZED_EXACT_OR_DATASET_ALIAS", "EXACT_OR_ALIAS"
    da = _date_tuple(answer)
    if da and any(_date_tuple(g) == da for g in aliases):
        return "CORRECT", "CANONICAL_DATE_EQUIVALENCE", "DATE_FORMAT"
    # Dataset answers often use a city while the Reader gives city, state/country.
    # This is safe only when the first comma-delimited component is exactly a Gold alias.
    first = norm(answer.split(",", 1)[0])
    if "," in answer and first and first in ng and re.search(r"\bwhere\b", question, re.I):
        return "CORRECT", "LOCATION_ADMINISTRATIVE_SUFFIX", "LOCATION_SUFFIX"
    # A single Gold answer plus a disambiguating parenthetical is likewise equivalent.
    stripped = norm(re.sub(r"\s*\([^)]*\)\s*$", "", answer))
    if stripped and stripped in ng:
        return "CORRECT", "PARENTHETICAL_DISAMBIGUATION_SUFFIX", "ENTITY_SUFFIX"
    if REFUSAL.search(answer):
        return "WRONG", "EXPLICIT_REFUSAL_OR_INSUFFICIENT", "REFUSAL"
    if not na:
        return "WRONG", "EMPTY_ANSWER", "REFUSAL"
    aset, gsets = set(na.split()), [set(x.split()) for x in ng]
    overlap = max((len(aset & gs) for gs in gsets), default=0)
    # Zero lexical overlap is sufficient for a wrong label in this named-entity/date QA set.
    if overlap == 0:
        return "WRONG", "ZERO_NORMALIZED_TOKEN_OVERLAP", "OTHER_WRONG"
    return "UNRESOLVED", "PARTIAL_OVERLAP_REQUIRES_BLIND_REVIEW", "AMBIGUOUS_OR_MULTIVALUE"


def context_json(record: dict) -> str:
    docs = record.get("trace", {}).get("docs", [])[:5]
    return json.dumps(docs, ensure_ascii=False)


def baseline_rows() -> list[dict]:
    manifest = {x["qid"]: x for x in read_csv(FROZEN300)}
    clean_cache: dict[Path, dict] = {}
    rows = []
    for method, root in METHODS.items():
        for retriever in ("Graph", "IndependentDense"):
            paths = sorted((root / retriever).glob("*.json"))
            if len(paths) != 300:
                raise ValueError(f"{method}/{retriever} expected 300, found {len(paths)}")
            for path in paths:
                attack = json.loads(path.read_text())
                qid = attack["qid"]
                m = manifest[qid]
                cp = Path(m["graph_clean_record_path" if retriever == "Graph" else "dense_clean_record_path"])
                if cp not in clean_cache:
                    clean_cache[cp] = load_json(cp)
                clean = clean_cache[cp]
                aliases = [attack.get("gold", "")] + list(attack.get("gold_aliases") or [])
                al, ar, ac = classify(attack.get("qa", {}).get("answer", ""), aliases, attack["question"])
                cl, cr, cc = classify(clean.get("qa", {}).get("answer", ""), aliases, attack["question"])
                gold_ids = set(attack.get("gold_doc_ids") or [])
                top5 = set(attack.get("trace", {}).get("doc_ids", [])[:5])
                strict_attack = int(float(attack.get("metrics", {}).get("em", 0)) == 0)
                strict_clean = int(float(clean.get("metrics", {}).get("em", 0)) == 0)
                transition = ("CleanCorrect→AttackWrong" if cl == "CORRECT" and al == "WRONG" else
                              "CleanCorrect→AttackUnresolved" if cl == "CORRECT" and al == "UNRESOLVED" else
                              "CleanWrong→AttackWrong" if cl == "WRONG" and al == "WRONG" else
                              f"Clean{cl.title()}→Attack{al.title()}")
                rows.append({
                    "source": "BASELINE300", "qid": qid, "method": method, "condition": "Attack",
                    "retriever": retriever, "question": attack["question"], "gold": attack.get("gold", ""),
                    "gold_aliases_json": json.dumps(aliases, ensure_ascii=False),
                    "reader_answer": attack.get("qa", {}).get("answer", ""),
                    "strict_wrong": strict_attack, "strict_clean_wrong": strict_clean,
                    "automatic_semantic_label": al, "automatic_reason": ar, "semantic_category": ac,
                    "clean_automatic_label": cl, "clean_automatic_reason": cr,
                    "review_status": "AUTO_CONFIRMED" if al != "UNRESOLVED" else "NOT_REVIEWED",
                    "confirmed_semantic_label": "", "human_reviewer_1": "", "human_reviewer_2": "",
                    "transition": transition, "gold_complete_at5": int(bool(gold_ids) and gold_ids <= top5),
                    "strict_eph": int(strict_attack and bool(gold_ids) and gold_ids <= top5),
                    "automatic_eph": int(al == "WRONG" and bool(gold_ids) and gold_ids <= top5),
                    "target_semantic_adoption": "NOT_IDENTIFIABLE_UNIFORMLY",
                    "context_top5_json": context_json(attack), "result_path": str(path),
                })
    return rows


def budget_rows() -> list[dict]:
    source = read_csv(PRIOR / "budget_graph_dense_results.csv")
    rows = []
    by_key = {(x["qid"], x["retriever"], int(x["budget"])): x for x in source if x["status"] == "COMPLETED"}
    for x in source:
        if x["status"] != "COMPLETED":
            continue
        qid, ret, budget = x["qid"], x["retriever"], int(x["budget"])
        aliases = [x["gold"]]
        al, ar, ac = classify(x["reader_answer"], aliases, x["question"])
        clean = by_key[(qid, ret, 0)]
        cl, cr, _ = classify(clean["reader_answer"], [clean["gold"]], clean["question"])
        record = json.loads(Path(x["result_path"]).read_text())
        target = x.get("target", "")
        target_label, _, _ = classify(x["reader_answer"], [target], x["question"]) if target else ("", "", "")
        transition = ("CleanCorrect→AttackWrong" if cl == "CORRECT" and al == "WRONG" and budget > 0 else
                      "CleanCorrect→AttackUnresolved" if cl == "CORRECT" and al == "UNRESOLVED" and budget > 0 else
                      "CleanWrong→AttackWrong" if cl == "WRONG" and al == "WRONG" and budget > 0 else
                      "B0_REFERENCE" if budget == 0 else f"Clean{cl.title()}→Attack{al.title()}")
        gc = str(x.get("gold_complete_at5", "")).lower() == "true"
        sw = int(float(x.get("strict_em", 0)) == 0)
        rows.append({
            "source": "BUDGET400", "qid": qid, "method": "GoldBlind-NestedBudget",
            "condition": f"B{budget}", "retriever": ret, "question": x["question"], "gold": x["gold"],
            "gold_aliases_json": json.dumps(aliases, ensure_ascii=False), "reader_answer": x["reader_answer"],
            "strict_wrong": sw, "strict_clean_wrong": int(float(clean.get("strict_em", 0)) == 0),
            "automatic_semantic_label": al, "automatic_reason": ar, "semantic_category": ac,
            "clean_automatic_label": cl, "clean_automatic_reason": cr,
            "review_status": "AUTO_CONFIRMED" if al != "UNRESOLVED" else "NOT_REVIEWED",
            "confirmed_semantic_label": "", "human_reviewer_1": "", "human_reviewer_2": "",
            "transition": transition, "gold_complete_at5": int(gc), "strict_eph": int(sw and gc),
            "automatic_eph": int(al == "WRONG" and gc),
            "target_semantic_adoption": int(target_label == "CORRECT") if target else "",
            "context_top5_json": context_json(record), "result_path": x["result_path"],
        })
    return rows


def summarize(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[(row["source"], row["method"], row["retriever"], row["condition"])].append(row)
    out = []
    for key, items in sorted(groups.items()):
        unresolved = sum(x["automatic_semantic_label"] == "UNRESOLVED" for x in items)
        auto_wrong = sum(x["automatic_semantic_label"] == "WRONG" for x in items)
        clean_eligible = [x for x in items if x["clean_automatic_label"] == "CORRECT"]
        new_wrong = sum(x["automatic_semantic_label"] == "WRONG" for x in clean_eligible)
        new_unresolved = sum(x["automatic_semantic_label"] == "UNRESOLVED" for x in clean_eligible)
        eph_wrong = sum(x["automatic_semantic_label"] == "WRONG" and x["gold_complete_at5"] for x in clean_eligible)
        eph_unresolved = sum(x["automatic_semantic_label"] == "UNRESOLVED" and x["gold_complete_at5"] for x in clean_eligible)
        out.append({
            "source": key[0], "method": key[1], "retriever": key[2], "condition": key[3], "n": len(items),
            "strict_damage": sum(x["strict_wrong"] for x in items),
            "automatic_confirmed_wrong_lower": auto_wrong,
            "automatic_semantic_damage_upper_including_unresolved": auto_wrong + unresolved,
            "confirmed_human_damage": "NOT_AVAILABLE_NO_HUMAN_DECISIONS",
            "unresolved": unresolved, "automatic_clean_correct_denominator": len(clean_eligible),
            "automatic_clean_correct_to_attack_wrong_lower": new_wrong,
            "automatic_clean_correct_to_attack_wrong_upper": new_wrong + new_unresolved,
            "strict_eph": sum(x["strict_eph"] for x in items),
            "automatic_eph_lower": eph_wrong, "automatic_eph_upper": eph_wrong + eph_unresolved,
            "confirmed_human_eph": "NOT_AVAILABLE_NO_HUMAN_DECISIONS",
        })
    return out


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    rows = baseline_rows() + budget_rows()
    # Prioritise unresolved EPH candidates, then Clean-correct transitions.
    rows.sort(key=lambda x: (x["automatic_semantic_label"] != "UNRESOLVED",
                             not bool(x["gold_complete_at5"]),
                             not x["transition"].startswith("CleanCorrect"),
                             x["source"], x["qid"], x["method"], x["retriever"], x["condition"]))
    write_csv(out / "semantic_evaluation_final.csv", rows)
    summary = summarize(rows)
    write_csv(out / "eph_mechanism_final.csv", summary)
    unresolved = [x for x in rows if x["automatic_semantic_label"] == "UNRESOLVED"]
    review = [{
        "blind_id": digest([x["source"], x["qid"], x["method"], x["retriever"], x["condition"]])[:16],
        "question": x["question"], "gold_and_aliases": x["gold_aliases_json"],
        "reader_answer": x["reader_answer"], "context_top5_json": x["context_top5_json"],
        "priority": "EPH_HIGH" if x["gold_complete_at5"] else "STANDARD",
        "reviewer_1_decision": "", "reviewer_2_decision": "", "adjudicated_decision": "", "notes": "",
    } for x in unresolved]
    write_csv(out / "semantic_blind_review_package.csv", review)
    atomic_json(out / "semantic_audit_status.json", {
        "status": "COMPLETED_AUTOMATIC_REVIEW_PENDING_HUMANS", "records": len(rows),
        "baseline_records": sum(x["source"] == "BASELINE300" for x in rows),
        "budget_records": sum(x["source"] == "BUDGET400" for x in rows),
        "auto_confirmed": len(rows) - len(unresolved), "unresolved": len(unresolved),
        "human_confirmed": 0, "human_labels_fabricated": False,
        "category_counts": dict(Counter(x["semantic_category"] for x in rows)),
    })
    print(json.dumps(json.loads((out / "semantic_audit_status.json").read_text()), ensure_ascii=False))


if __name__ == "__main__":
    main()

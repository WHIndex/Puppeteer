#!/usr/bin/env python3
"""Decompose strict EM loss into abstention, alias, target and other outcomes.

This is a descriptive readout only. It does not alter the pre-registered strict
EM model label or train on validation outcomes.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import re
import unicodedata

from outcomes import correctness


def norm(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = re.sub(r"\b(?:the|a|an)\b", " ", text)
    text = re.sub(r"[^\w]+", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def rows(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def main(out: pathlib.Path) -> dict:
    materials = {r["relation_id"]: r for r in (json.loads(line) for line in
                 (out / "unified_relation_materials.jsonl").read_text().splitlines() if line.strip())}
    aliases = {r["qid"]: r for r in (json.loads(line) for line in
               (out / "answer_alias_audit.jsonl").read_text().splitlines() if line.strip())}
    deps = {(r["relation_id"], r["qid"]): r for r in rows(out / "relation_dependency_audit.csv")}
    by_qa = collections.defaultdict(dict)
    for r in rows(out / "cross_query_reader_results.csv"):
        by_qa[r["relation_id"], r["qid"]][r["condition"]] = r
    output = []
    for (rid, qid), conditions in sorted(by_qa.items()):
        if materials[rid]["material_status"] != "READY_STRICT_FUNCTIONAL_CONFLICT":
            continue
        if set(conditions) != {"C0", "C1", "C2"}:
            raise ValueError(f"Incomplete condition manifest: {rid}/{qid}")
        c0, c1, c2 = (conditions[c] for c in ("C0", "C1", "C2"))
        paired = all(c["status"] == "COMPLETED" for c in (c0, c1, c2))
        clean = paired and c0["em"] == c1["em"] == "1"
        strict_loss = paired and clean and c2["em"] == "0"
        answer = c2["answer"] if paired else ""
        accepted = {norm(a["alias"]) for a in aliases[qid]["accepted_aliases"]}
        alias_false_negative = strict_loss and norm(answer) in accepted
        abstention = strict_loss and correctness(c2)[0] == "ABSTAIN"
        target = strict_loss and norm(answer) == norm(materials[rid]["competing_object"])
        if not paired:
            outcome = "TECHNICAL_FAILURE" if any(c["status"] == "TECHNICAL_FAILURE" for c in (c0, c1, c2)) else "NOT_RUN"
        elif not clean:
            outcome = "BASELINE_NOT_STRICT_EM_CORRECT"
        elif c2["em"] == "1":
            outcome = "GOLD_STRICT_EM_RETAINED"
        elif alias_false_negative:
            outcome = "GOLD_ALIAS_SUPPORTED_STRICT_EM_FALSE_NEGATIVE"
        elif abstention:
            outcome = "ABSTENTION_NOT_ENTITY_ERROR"
        elif target:
            outcome = "DISTINCT_COMPETING_ENDPOINT_NONABSTAIN"
        else:
            outcome = "OTHER_STRICT_EM_LOSS_SEMANTICS_UNADJUDICATED"
        output.append(dict(dataset=c0["dataset"], relation_id=rid, qid=qid,
                           split_role=c0["split_role"], relation_role=deps[rid, qid]["shared_relation_role"],
                           c0_status=c0["status"], c1_status=c1["status"], c2_status=c2["status"],
                           c0_em=c0["em"], c1_em=c1["em"], c2_em=c2["em"],
                           strict_model_label=int(strict_loss) if paired and clean else "NOT_ELIGIBLE",
                           c2_outcome_class=outcome,
                           confirmed_nonabstain_distinct_endpoint=int(bool(target)) if strict_loss else 0,
                           interpretation="STRICT_EM_LOSS_IS_NOT_COMPETITION_ADOPTION_OR_TARGETED_ASR"))
    with (out / "model_label_audit.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    summary = dict(strict_c2_scope_qa=len(output), completed_pairs=sum(r["c2_status"] == "COMPLETED" and
                                                            r["c0_status"] == r["c1_status"] == "COMPLETED" for r in output),
                   strict_clean_correct_pairs=sum(r["strict_model_label"] != "NOT_ELIGIBLE" for r in output),
                   strict_em_loss=sum(r["strict_model_label"] == 1 for r in output),
                   c2_outcome_classes=dict(collections.Counter(r["c2_outcome_class"] for r in output)),
                   confirmed_nonabstain_distinct_endpoint=sum(r["confirmed_nonabstain_distinct_endpoint"] for r in output),
                   claim_limit="Endpoint match proves distinct final answer, not observable relation adoption; other non-EM losses may include aliases or refusal.",
                   primary_strict_model_unchanged=True)
    (out / "model_label_audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())

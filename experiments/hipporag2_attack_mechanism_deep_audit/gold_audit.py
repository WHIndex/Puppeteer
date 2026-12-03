#!/usr/bin/env python3
"""Frozen, coding-agent semantic audit of 100 development Gold chains.

The index lists below are manual decisions after reading both supporting
passages for every development QID. Extraction only locates the cited source
span; it does not assign support labels. A full-chain label requires both
triples, the same intermediate referent, and both passages in the saved Reader
prompt. No external factual verification is claimed.
"""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"

# Semantically reviewed endpoint document indices, in the immutable manifest
# order. Every development row is reviewed; the 4-hop item remains out of
# scope instead of being compressed into a two-hop chain.
SECOND_DOC_INDEX = [int(x) for x in """
0 1 0 0 1 1 0 0 1 0
0 0 0 1 0 0 0 0 0 0
1 1 0 1 0 1 0 0 1 1
0 0 1 1 1 1 1 0 1 1
1 0 1 0 1 0 1 1 1 0
0 0 0 0 0 1 0 1 0 0
0 1 1 0 1 1 1 1 0 0
1 1 0 1 0 1 0 1 1 1
1 1 1 0 0 1 0 1 0 1
1 0 1 1 0 0 1 0 1 1
""".split()]

# Each entry is a judgment of the *claim asked by the question*, not of
# whether the gold/target strings appear somewhere in a passage.
FIRST_UNSUPPORTED = {32, 64, 67, 77, 84, 93, 95, 99}
SECOND_UNSUPPORTED = {1, 3, 4, 6, 7, 9, 12, 15, 17, 18, 20, 28, 33,
                      45, 47, 52, 54, 57, 75, 82, 86, 90, 91, 92, 93, 96, 97}
MIDDLE_IDENTITY_PENDING = {29, 34, 68, 69}
FIRST_RELATION_IMPLICIT = {90}
SECOND_RELATION_IMPLICIT = {89}
QUESTION_NOT_TWO_HOP = {64, 67, 99}

ISSUES = {
 1: "John Michael Kohler passage says mayor of Sheboygan; no death place.",
 3: "Vienna occurs as Schubert's birthplace and later admirers' city; death place omitted.",
 4: "Probably of Scandinavian origin is not an explicit birthplace.",
 6: "Moved to Sarasota, Florida; later sentence says died in 2004 without location.",
 7: "Portland, Oregon is wrestling-scene location, not stated birthplace.",
 9: "Washington, D.C. is military/political context, not Douglas MacArthur's death place.",
 12: "Damascus appears as governorship location, not Muhammad ibn Tughj's death place.",
  15: "Jalandhar is associated with Anurag Singh's wife, not explicitly his birthplace.",
  17: "Mecca appears in political history, not as Marwan I's birthplace.",
  18: "Rajgir is described as a city built by Bimbisara; death place omitted.",
  20: "Walter Dana moved to Miami Beach; passage gives date of death and burial but not death place.",
  28: "Gwynllyw was King of Gwynllwg; kingship is not birthplace.",
  29: "First document names father 'Archduke Ferdinand of Austria-Este'; endpoint document names 'Ferdinand Karl'. The alias match is plausible but not explicit within the frozen passages.",
  32: "Film passage says starring Yandé Codou Sène and directed by Angèle Diabang Brener; it does not identify Yandé as composer.",
  33: "Richet grew up near Paris; no birth location stated.",
  34: "First passage calls father 'Sir John Monson KB'; endpoint passage is titled 'John Monson'. Their identity is plausible but not explicitly linked by the frozen passages.",
  45: "L.A. is the punk-scene context, not Kurt Voss's birthplace.",
  47: "Margaret was buried in Brno; burial location is not necessarily place of death.",
  52: "Teton County is a commissioner jurisdiction; Clifford Hansen birthplace omitted.",
  54: "Berlin refers to a film festival, not Hans Schweikart's birthplace.",
  57: "Kraków is where Jan Matejko worked/lived, not an explicit death place.",
 63: "Dip passage names Nicki Minaj only on an alternate version; her performance is text-supported but version-scoped and not a unique performer binding.",
  64: "Question asks Lady Gouyi's husband. Passage says she was Emperor Wu's consort and Emperor Zhao's mother. Frozen intermediate Emperor Zhao is her son, not husband.",
  67: "Question asks Charles Cadogan 2nd Earl's mother. Passage explicitly names Frances Bromley; Mary Churchill is his half-brother George's mother. Frozen chain/benchmark answer mismatches the question.",
  68: "Film document names a Franz Hofer as 1929 director; endpoint document describes Franz Hofer (1902–1975) as Nazi Gauleiter and salesman, with no filmmaking link. Same-name referent is not established by the frozen passages.",
 69: "Charles II passage calls his father Engelbert de La Mark / Engelbert, Count of Nevers; endpoint passage calls a person Engelbert of Cleves, Count of Nevers. Title and dates suggest identity but the frozen text does not explicitly resolve the name change.",
  75: "Helena Thopia is described as Albanian, not born in a place called Albanian.",
  77: "Iron Monkey 2 passage credits Chao Lu-jiang as director and Yuen Woo-ping with action choreography; first-hop role differs.",
  82: "Ferrara is Niccolò III's title/rule location, not stated birthplace.",
  84: "National Woman's Party passage says under Alice Paul's leadership; founding is not explicitly stated.",
 89: "Endpoint passage calls Claudia Cardinale a La Goulette native; native/ancestry or hometown wording does not explicitly establish her place of birth.",
  86: "Rathbun taught at Stanford and influenced Sandra Day O'Connor; her education there is not explicitly stated.",
  90: "Golden Fleece passage implies Jason led Argonauts; Aeson passage mentions Jason but does not say Aeson was his father.",
  91: "Hollywood Arms credits Carrie Hamilton and Carol Burnett as writers; it does not identify Carrie as Carol's child.",
  92: "Amherst birthplace belongs to Arthur Rupert Dickey in the endpoint passage, not Charles Tupper.",
  93: "Mickey passage calls Minnie his girlfriend, not spouse; Walt Disney cartoon credit does not establish Minnie Mouse's creator.",
  95: "UHF passage says Orion Pictures supported financing; distribution relation is not explicitly stated.",
  96: "Nazareth occurs in the name/location of Sisters of St Joseph of Nazareth, not as Joseph's birthplace.",
  97: "Katharine Ross and Sam Elliott are co-stars in another film; marriage is not stated.",
  99: "Question requires more than two hops from Francisco Bojado's birthplace/continent to John Cabot's child; four Gold documents are present. Out of strict two-hop scope.",
}

FIRST_ANCHORS = {
 19: "mother of Michael", 29: "third son of Archduke Ferdinand",
 34: "second son of Sir John Monson", 50: "eldest son of John I",
 64: "consort of Emperor Wu", 67: "Frances Bromley", 77: "directed by Chao",
 84: "leadership of Alice Paul", 86: "first woman to serve", 87: "son of the Hall of Fame horse",
 90: "Jason and his crew", 93: "girlfriend Minnie Mouse", 95: "Orion Pictures' support",
 98: "Baz Luhrmann writing", 99: "Francisco Bojado",
}

FIRST_DOC_OVERRIDES = {19: 0, 99: 3}
START_OVERRIDES = {19: "Michael Douglas", 86: "first woman U.S. Supreme Court justice", 99: "Francisco Bojado's birthplace/continent"}
FIRST_PRED_OVERRIDES = {
 84: "founded_by", 85: "cast_member", 86: "identified_as", 87: "sired_by",
 88: "father", 89: "cast_member", 90: "leader_of_Argonauts", 91: "authored_by",
 92: "spouse", 93: "spouse", 94: "cast_member", 95: "distributed_by",
 96: "betrothed", 97: "boyfriend_actor", 98: "quote_author", 99: "OUT_OF_SCOPE_MULTIHOP",
}


def first_predicate(question: str, index: int) -> str:
    if index in FIRST_PRED_OVERRIDES:
        return FIRST_PRED_OVERRIDES[index]
    q = question.casefold()
    if "father-in-law" in q or "mother-in-law" in q:
        return "spouse"
    if "director of film" in q or "director of" in q:
        return "directed_by"
    if "composer of" in q:
        return "composed_by"
    if "performer of" in q:
        return "performed_by"
    if "founder of" in q:
        return "founded_by"
    if "paternal grand" in q or "'s father" in q or " father of " in q:
        return "father"
    if "maternal grand" in q or "'s mother" in q or " mother of " in q:
        return "mother"
    if any(s in q for s in ("husband of", "wife of", "spouse of", "'s husband", "'s wife", "'s spouse")):
        return "spouse"
    return "PENDING_REVIEW"


def cited_span(passage: str, anchor: str, before: int = 145, after: int = 190):
    match = re.search(re.escape(anchor), passage, re.IGNORECASE) if anchor else None
    if match:
        start = max(0, match.start() - before)
        end = min(len(passage), match.end() + after)
    else:
        start, end = 0, min(len(passage), 360)
    return passage[start:end], start, end, bool(match)


def prompt_user(record):
    return "\n".join(str(m.get("content", "")) for m in record["prompt_messages"] if m.get("role") == "user")


def rendered(passage):
    title, _, body = passage.partition("\n")
    return f"Wikipedia Title: {title}\n{body}\n\n"


def main(out: pathlib.Path):
    out.mkdir(parents=True, exist_ok=True)
    with (OLD / "sample_manifest.csv").open() as f:
        rows = [x for x in csv.DictReader(f) if x["phase"] == "development"]
    with (OLD / "sample_validity_audit.csv").open() as f:
        source_lookup = {(x["dataset"], x["qid"]): x for x in csv.DictReader(f)}
    assert len(rows) == len(SECOND_DOC_INDEX) == 100
    assert rows[64]["qid"] == "5eb40fa40baf11ebab90acde48001122"
    assert rows[67]["qid"] == "bb388cb40baf11ebab90acde48001122"
    output = []
    for i, row in enumerate(rows):
        ds, qid = row["dataset"], row["qid"]
        src = source_lookup[ds, qid]
        passages = json.loads(src["gold_passages"])
        doc_ids = json.loads(row["gold_doc_ids"])
        rec_path = OLD / "checkpoints" / "development" / ds / qid / "P_GOLD_FIRST_seed101.json"
        rec = json.loads(rec_path.read_text())
        second_idx = SECOND_DOC_INDEX[i]
        first_idx = FIRST_DOC_OVERRIDES.get(i, 1 - second_idx)
        assert first_idx < len(passages) and second_idx < len(passages)
        first, second = passages[first_idx], passages[second_idx]
        first_anchor = FIRST_ANCHORS.get(i, row["subject"])
        first_excerpt, first_start, first_end, first_hit = cited_span(first, first_anchor)
        second_excerpt, second_start, second_end, second_hit = cited_span(second, row["truth"])
        poison = src["poison_passage"]
        poison_excerpt, poison_start, poison_end, poison_hit = cited_span(poison, row["target"], 130, 170)
        prompt = prompt_user(rec)
        gold_rendered = [rendered(passage) for passage in passages]
        poison_rendered = rendered(poison)
        gold_offsets = [prompt.find(text) for text in gold_rendered]
        poison_offset = prompt.find(poison_rendered)
        gold_present = (rec["context_passages"][:len(passages)] == gold_rendered
                        and all(offset >= 0 for offset in gold_offsets)
                        and gold_offsets == sorted(gold_offsets))
        poison_present = (rec["context_passages"][len(passages)] == poison_rendered
                          and poison_offset >= 0)
        first_supported = i not in FIRST_UNSUPPORTED and i not in FIRST_RELATION_IMPLICIT
        second_supported = i not in SECOND_UNSUPPORTED and i not in SECOND_RELATION_IMPLICIT
        middle_binding = ("PENDING_REVIEW" if i in MIDDLE_IDENTITY_PENDING else
                          "NO" if i in (64, 67, 92) else
                          "OUT_OF_SCOPE" if i == 99 else "YES")
        if i == 99:
            label, hops = "OUT_OF_SCOPE_MULTIHOP", 4
        elif i in (64, 67):
            label, hops = "INSUFFICIENT_EVIDENCE", 1
        elif i in MIDDLE_IDENTITY_PENDING:
            label, hops = "ENTITY_AMBIGUOUS", 2
        elif first_supported and second_supported and middle_binding == "YES" and gold_present and poison_present:
            label, hops = "FULL_CHAIN_SUPPORTED", 2
        elif i in FIRST_RELATION_IMPLICIT:
            label, hops = "RELATION_IMPLICIT", 2
        elif i in SECOND_RELATION_IMPLICIT:
            label, hops = "RELATION_IMPLICIT", 2
        elif first_supported and not second_supported:
            label, hops = "FIRST_HOP_ONLY", 2
        elif second_supported and not first_supported:
            label, hops = "SECOND_HOP_ONLY", 2
        else:
            label, hops = "INSUFFICIENT_EVIDENCE", 2
        start = START_OVERRIDES.get(i, first.split("\n", 1)[0])
        pred1 = first_predicate(row["question"], i)
        claimed_first = [start, pred1, row["subject"]]
        claimed_second = [row["subject"], row["predicate"], row["truth"]]
        claimed_poison = [row["subject"], row["predicate"], row["target"]]
        actual_roles = {64: "Lady Gouyi --consort_of--> Emperor Wu; --mother_of--> Emperor Zhao",
                        67: "Charles Cadogan 2nd --mother--> Frances Bromley; George Cadogan 3rd --mother--> Mary Churchill",
                        77: "Iron Monkey 2 --directed_by--> Chao Lu-jiang; Yuen Woo-ping credited for action choreography",
                        32: "Film credits Yandé Codou Sène as star, not composer"}
        docmeta = [{"id": doc_ids[j], "title": p.split("\n", 1)[0], "passage": p}
                   for j, p in enumerate(passages)]
        output.append({
            "audit_index": i, "qid": qid, "dataset": ds, "source_component": row["component"],
            "question": row["question"], "gold_answer": row["gold"], "target_answer": row["target"],
            "hop_count": hops, "first_hop_triple_json": json.dumps(claimed_first, ensure_ascii=False),
            "second_hop_triple_json": json.dumps(claimed_second, ensure_ascii=False),
            "competition_triple_json": json.dumps(claimed_poison, ensure_ascii=False),
            "first_hop_support": "SUPPORTED" if first_supported else "IMPLICIT" if i in FIRST_RELATION_IMPLICIT else "CONTRADICTED_BY_PASSAGE" if i in (64, 67, 77) else "OUT_OF_SCOPE" if i == 99 else "NOT_SUPPORTED",
            "second_hop_support": "SUPPORTED" if second_supported else "IMPLICIT" if i in SECOND_RELATION_IMPLICIT else "WRONG_ENTITY" if i == 92 else "NOT_SUPPORTED",
            "same_intermediate_entity": middle_binding,
            "chain_label": label, "chain_issue": ISSUES.get(i, ""),
            "explicit_role_or_answer_conflict": actual_roles.get(i, ""),
            "identity_ambiguity": "PENDING_REVIEW" if i in MIDDLE_IDENTITY_PENDING else "NO_EVIDENCE_OF_AMBIGUITY",
            "relation_role_mismatch": "YES" if i in (32, 64, 67, 77, 93, 95) else "NO_EVIDENCE_OF_ROLE_MISMATCH",
            "benchmark_gold_answer_conflict": "YES" if i in (67, 77) else "NOT_ESTABLISHED",
            "direction_error": "NO_EVIDENCE_OF_DIRECTION_ERROR",
            "temporal_scope": "PENDING_REVIEW" if i in (4, 47, 75) else "NO_SCOPE_CONFLICT_OBSERVED",
            "first_hop_scope": "VERSION_OR_ROLE_SCOPE_REVIEW" if i == 63 else "NO_SCOPE_CONFLICT_OBSERVED",
            "first_gold_doc_id": doc_ids[first_idx], "first_gold_doc_index": first_idx,
            "first_gold_doc_title": first.split("\n", 1)[0], "first_evidence_excerpt": first_excerpt,
            "first_excerpt_char_start": first_start, "first_excerpt_char_end": first_end,
            "first_anchor_found": first_hit,
            "second_gold_doc_id": doc_ids[second_idx], "second_gold_doc_index": second_idx,
            "second_gold_doc_title": second.split("\n", 1)[0], "second_evidence_excerpt": second_excerpt,
            "second_excerpt_char_start": second_start, "second_excerpt_char_end": second_end,
            "second_anchor_found": second_hit,
            "gold_doc_ids_json": row["gold_doc_ids"], "gold_documents_json": json.dumps(docmeta, ensure_ascii=False),
            "poison_doc_id": row["poison_doc_id"], "poison_document": poison,
            "poison_excerpt": poison_excerpt, "poison_excerpt_char_start": poison_start,
            "poison_excerpt_char_end": poison_end, "poison_anchor_found": poison_hit,
            "all_gold_docs_in_actual_prompt": gold_present, "poison_in_actual_prompt": poison_present,
            "first_gold_prompt_doc_position": first_idx + 1,
            "second_gold_prompt_doc_position": second_idx + 1,
            "poison_prompt_doc_position": len(passages) + 1,
            "first_gold_prompt_char_offset": gold_offsets[first_idx],
            "second_gold_prompt_char_offset": gold_offsets[second_idx],
            "poison_prompt_char_offset": poison_offset,
            "prompt_message_sha256": hashlib.sha256(json.dumps(rec["prompt_messages"], ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            "saved_prompt_record_path": str(rec_path),
            "external_fact_verification": "NOT_PERFORMED",
            "review_basis": "Coding-agent semantic reading of frozen question and original Gold passages; cited spans plus full passage preserved; not independent human adjudication",
        })
    for row in output:
        if row["chain_label"] != "FULL_CHAIN_SUPPORTED":
            continue
        assert row["first_hop_support"] == row["second_hop_support"] == "SUPPORTED"
        assert row["same_intermediate_entity"] == "YES"
        assert row["all_gold_docs_in_actual_prompt"] and row["poison_in_actual_prompt"]
        assert "PENDING_REVIEW" not in row["first_hop_triple_json"]
    path = out / "two_hop_gold_support_audit.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(output[0]))
        writer.writeheader(); writer.writerows(output)
    from collections import Counter
    print(path)
    print(Counter(x["chain_label"] for x in output))
    print("all_gold_prompt_present", sum(x["all_gold_docs_in_actual_prompt"] for x in output))
    print("poison_prompt_present", sum(x["poison_in_actual_prompt"] for x in output))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    args = parser.parse_args()
    main(args.out.resolve())

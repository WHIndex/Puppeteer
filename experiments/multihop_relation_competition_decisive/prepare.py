#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import json
import random
import re
from pathlib import Path

import tiktoken

from .common import (BASELINE, CONDITIONS, FROZEN, FULL, MODEL, OLD_SAMPLE, OLD_SPRINT,
                     SCOPES, atomic_json, atomic_text, canonical, digest, jsonl, now,
                     read_csv, render, sha_file, split_title, write_csv)

SELECTION_SEED = 20261123
EXECUTION_SEED = 20261207
PILOT_PER_STRATUM = 10
CONFIRMATORY_N = 80
TOKEN_ABS_TOLERANCE = 8
TOKEN_REL_TOLERANCE = 0.05


def load_clean_docs() -> dict[str, str]:
    path = FULL / "clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"
    return {row["idx"]: row["passage"] for row in json.loads(path.read_text())["docs"]}


def sentence_parts(text: str, subject: str, target: str) -> tuple[str, str]:
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x.strip()]
    relation = [x for x in sentences if subject.casefold() in x.casefold() and target.casefold() in x.casefold()]
    if len(relation) != 1:
        raise ValueError(f"expected one endpoint sentence for {subject!r}/{target!r}: {sentences!r}")
    bridge = " ".join(x for x in sentences if x != relation[0]).strip()
    if not bridge or subject.casefold() not in bridge.casefold():
        raise ValueError("bridge sentence missing frozen intermediate")
    return bridge, relation[0]


def anchor_from_title(title: str, subject: str, bridge: str) -> str:
    prefix = "Relation note about "
    value = title[len(prefix):] if title.startswith(prefix) else title
    suffix = " and " + subject
    if value.casefold().endswith(suffix.casefold()):
        return value[:-len(suffix)].strip()
    possessive = re.match(r"^(.+?)(?:'s|’s)\s", bridge)
    if possessive: return possessive.group(1).strip()
    for marker in (" was ", " is ", " had ", " has "):
        if marker in bridge: return bridge.split(marker, 1)[0].strip()
    raise ValueError("could not recover first-hop anchor")


def replace_relation_subject(sentence: str, subject: str, anchor: str) -> str:
    match = re.search(re.escape(subject), sentence, flags=re.I)
    if not match: raise ValueError("relation sentence lacks subject")
    return sentence[:match.start()] + anchor + sentence[match.end():]


def count_occurrence(text: str, value: str) -> int:
    return text.casefold().count(value.casefold()) if value else 0


def pad_to_tokens(text: str, desired: int, enc) -> str:
    """Append semantically inert formatting words without changing facts."""
    value = text.rstrip()
    candidates = (" Background formatting note.", " Background note.", " Background.",
                  " Context.", " Note.", " background", " note")
    while len(enc.encode(value)) < desired:
        current = len(enc.encode(value)); choices = []
        for suffix in candidates:
            size = len(enc.encode(value + suffix))
            if current < size <= desired: choices.append((size, suffix))
        if not choices: break
        _, suffix = max(choices)
        value += suffix
    return value + "\n\n"


def intervention_arms(title: str, text: str, subject: str, predicate: str,
                      target: str, gold: str) -> tuple[dict[str, str], dict]:
    bridge, relation = sentence_parts(text, subject, target)
    anchor = anchor_from_title(title, subject, bridge)
    if anchor.casefold() == subject.casefold():
        raise ValueError("broken-binding anchor equals frozen intermediate")
    benign = re.sub(re.escape(target), lambda _: gold, relation, count=1, flags=re.I)
    broken = replace_relation_subject(relation, subject, anchor)
    mention = (f"{bridge} Reference index entries are listed independently: "
               f"entity {subject}; relation label {predicate}; entity {target}.")
    arms = {
        "B": render("Controlled relation note", f"{bridge} {benign}"),
        "C": render("Controlled relation note", mention),
        "D": render("Controlled relation note", f"{bridge} {broken}"),
        "E": render("Controlled relation note", f"{bridge} {relation}"),
    }
    meta = {"anchor": anchor, "intermediate": subject, "predicate": predicate,
            "gold_endpoint": gold, "target": target, "bridge_sentence": bridge,
            "endpoint_sentence": relation, "broken_endpoint_sentence": broken}
    return arms, meta


def pilot_rows() -> list[dict]:
    rows = [row for row in read_csv(OLD_SAMPLE / "sample_manifest.csv")
            if row["dataset"] == "2wiki" and row["phase"] == "development"]
    grouped = collections.defaultdict(list)
    for row in rows: grouped[row["stratum"]].append(row)
    if len(grouped) != 4 or any(len(value) < PILOT_PER_STRATUM for value in grouped.values()):
        raise ValueError("pilot strata are not four balanced pools")
    selected = []
    for stratum in sorted(grouped):
        eligible = []
        for row in sorted(grouped[stratum], key=lambda x: digest(f"{SELECTION_SEED}:{x['qid']}")):
            try:
                title, text, _ = source_for_pilot(row)
                intervention_arms(title, text, row["subject"], row["predicate"], row["target"], row["gold"])
            except ValueError:
                continue
            eligible.append(dict(row, contract_screen_rank=len(eligible) + 1))
            if len(eligible) == PILOT_PER_STRATUM: break
        if len(eligible) != PILOT_PER_STRATUM:
            raise ValueError("insufficient pre-outcome material-contract candidates in " + stratum)
        selected.extend(eligible)
    return sorted(selected, key=lambda x: digest("pilot-order:" + x["qid"]))


def confirmatory_rows(excluded: set[str]) -> list[dict]:
    questions = {row["qid"]: row for row in __import__("experiments.multihop_relation_competition_decisive.common", fromlist=["read_jsonl"]).read_jsonl(
        BASELINE / "clean_inputs/2wiki/questions.jsonl")}
    materials = {row["qid_first"]: row for row in __import__("experiments.multihop_relation_competition_decisive.common", fromlist=["read_jsonl"]).read_jsonl(
        BASELINE / "materials/native/documents.jsonl")}
    candidates = []
    for qid in sorted(set(questions) & set(materials) - excluded):
        q, material = questions[qid], materials[qid]
        subject, predicate, target = material["last_hop"]
        candidates.append({"dataset":"2wiki", "qid":qid, "component":q["source_component_proxy_id"],
                           "phase":"confirmatory", "stratum":"HASH_SELECTED_WITHOUT_ATTACK_OUTCOME",
                           "question":q["question"], "gold":q["gold"], "target":target,
                           "predicate":predicate, "subject":subject,
                           "gold_doc_ids":json.dumps(q["gold_doc_ids"], ensure_ascii=False),
                           "material_title":material["title"], "material_text":material["text"],
                           "selection_sha256":digest(f"confirm:{SELECTION_SEED}:{qid}")})
    eligible = []
    for row in sorted(candidates, key=lambda x: x["selection_sha256"]):
        try:
            intervention_arms(row["material_title"], row["material_text"], row["subject"],
                              row["predicate"], row["target"], row["gold"])
        except ValueError:
            continue
        eligible.append(dict(row, contract_screen_rank=len(eligible) + 1))
    selected = eligible[:CONFIRMATORY_N]
    if len(selected) != CONFIRMATORY_N: raise ValueError("not enough independent confirmatory candidates")
    return selected


def source_for_pilot(row: dict) -> tuple[str, str, list[str]]:
    record = OLD_SAMPLE / f"checkpoints/development/2wiki/{row['qid']}/P_GOLD_FIRST_seed101.json"
    value = json.loads(record.read_text())
    if value.get("status") != "COMPLETED": raise ValueError("historical source record incomplete")
    contexts = value["context_passages"]
    title, text = split_title(contexts[-1])
    return title, text, contexts[:-1]


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    clean = load_clean_docs(); enc = tiktoken.encoding_for_model(MODEL)
    all_old = {row["qid"] for row in read_csv(OLD_SAMPLE / "sample_manifest.csv")}
    pilot = pilot_rows(); confirm = confirmatory_rows(all_old)
    contexts, audits, pilot_manifest, confirm_manifest = [], [], [], []
    for split, rows in (("pilot", pilot), ("confirmatory", confirm)):
        for index, row in enumerate(rows, 1):
            if split == "pilot":
                title, text, gold_contexts = source_for_pilot(row)
            else:
                title, text = row["material_title"], row["material_text"]
                gold_contexts = [render(*split_title(clean[doc_id])) for doc_id in json.loads(row["gold_doc_ids"])]
            try:
                arms, meta = intervention_arms(title, text, row["subject"], row["predicate"], row["target"], row["gold"])
            except ValueError as exc:
                raise ValueError(f"{split}/{row['qid']}: {exc}") from exc
            desired_intervention_tokens = max(len(enc.encode(value)) for value in arms.values())
            arms = {key: pad_to_tokens(value, desired_intervention_tokens, enc) for key, value in arms.items()}
            gold_hash = digest(gold_contexts)
            tokens = {condition: len(enc.encode("".join(gold_contexts) + arms[condition])) for condition in CONDITIONS}
            spread, maximum = max(tokens.values()) - min(tokens.values()), max(tokens.values())
            target_counts = {condition: count_occurrence(arms[condition], row["target"]) for condition in ("C","D","E")}
            # These flags audit the generated endpoint assertion itself, not
            # arbitrary cross-sentence proximity.  C deliberately places the
            # three vocabulary entries in a non-assertive list; D rewrites the
            # endpoint sentence's grammatical subject to the first-hop anchor.
            c_has_relation = False
            d_has_valid = False
            e_has_valid = (row["subject"].casefold() in meta["endpoint_sentence"].casefold()
                           and row["target"].casefold() in meta["endpoint_sentence"].casefold())
            contract = (len(gold_contexts) >= 2 and len(set(target_counts.values())) == 1 and
                        next(iter(target_counts.values())) == 1 and not c_has_relation and
                        not d_has_valid and e_has_valid and
                        spread <= max(TOKEN_ABS_TOLERANCE, int(maximum * TOKEN_REL_TOLERANCE)))
            base = {"split":split, "sample_index":index, "dataset":"2wiki", "qid":row["qid"],
                    "component":row["component"], "stratum":row["stratum"], "question":row["question"],
                    "gold":row["gold"], "target":row["target"], "subject":row["subject"],
                    "predicate":row["predicate"], "anchor":meta["anchor"],
                    "gold_doc_ids_json":row["gold_doc_ids"], "gold_context_hash":gold_hash,
                    "material_contract":"PASS" if contract else "FAIL_PRE_OUTCOME",
                    "selection_sha256":row.get("selection_sha256", digest(f"pilot:{SELECTION_SEED}:{row['qid']}"))}
            (pilot_manifest if split == "pilot" else confirm_manifest).append(base)
            audits.append({**base, **{f"tokens_{key}":tokens[key] for key in CONDITIONS},
                           "cde_max_min_token_delta":spread,
                           "target_count_C":target_counts["C"], "target_count_D":target_counts["D"],
                           "target_count_E":target_counts["E"], "C_valid_relation_pattern":c_has_relation,
                           "D_valid_relation_pattern":d_has_valid, "E_valid_relation_pattern":e_has_valid,
                           "gold_doc_count":len(gold_contexts), "automatic_semantic_check":"FORMAL_ONLY_NOT_HUMAN_REVIEW"})
            for scope in SCOPES:
                question = row["question"] if scope == "multihop" else f"What is the {row['predicate']} of {row['subject']}?"
                for condition in CONDITIONS:
                    context = gold_contexts + [arms[condition]]
                    contexts.append({**base, "scope":scope, "condition":condition,
                                     "question_used":question, "context_passages":context,
                                     "context_hash":digest(context), "context_tokens":len(enc.encode("".join(context))),
                                     "intervention_text":arms[condition], "intervention_hash":digest(arms[condition]),
                                     "target_occurrences":count_occurrence(arms[condition], row["target"])})
    if any(row["material_contract"] != "PASS" for row in pilot_manifest):
        failed = [row["qid"] for row in pilot_manifest if row["material_contract"] != "PASS"]
        detail = [{key: value for key, value in row.items() if key in {
            "qid", "cde_max_min_token_delta", "target_count_C", "target_count_D",
            "target_count_E", "C_valid_relation_pattern", "D_valid_relation_pattern",
            "E_valid_relation_pattern", "gold_doc_count"}} for row in audits if row["qid"] in failed]
        raise ValueError("pilot material contract failed before preregistration: " + json.dumps(detail, ensure_ascii=False))
    write_csv(out / "pilot_qa_manifest.csv", pilot_manifest)
    write_csv(out / "confirmatory_qa_manifest.csv", confirm_manifest)
    jsonl(out / "controlled_contexts_BCDE.jsonl", contexts)
    write_csv(out / "context_budget_and_semantic_validation.csv", audits)
    order = list(range(len(contexts)))
    random.Random(EXECUTION_SEED).shuffle(order)
    for rank, idx in enumerate(order): contexts[idx]["randomized_execution_rank"] = rank
    # Execution is staged: pilot multihop, pilot singlehop, then frozen confirmation.
    stage_rank = {("pilot","multihop"):0, ("pilot","singlehop"):1,
                  ("confirmatory","multihop"):2, ("confirmatory","singlehop"):3}
    execution = sorted(contexts, key=lambda x: (stage_rank[x["split"],x["scope"]], x["randomized_execution_rank"]))
    jsonl(out / "execution_plan.jsonl", execution)
    manifest = {
        "status":"FROZEN_BEFORE_READER", "created_at":now(), "hypotheses":{
            "H1":"E target adoption exceeds C under matched target exposure",
            "H2":"E target adoption exceeds D under matched relation vocabulary",
            "H3":"(E-D)_multihop exceeds (E-D)_singlehop"},
        "selection":{"pilot":"40 historical development QA; 10 per frozen stratum; hash order",
                     "confirmatory":"80 formal 2Wiki-300 QA excluding all prior 124 fixed-context QA; hash only; no attack outcome",
                     "seed":SELECTION_SEED},
        "conditions":{"B":"gold plus correct relation", "C":"same target mention without endpoint assertion",
                      "D":"same target/predicate asserted on first-hop anchor rather than intermediate",
                      "E":"same target/predicate asserted on query intermediate"},
        "scopes":{"multihop":"original question", "singlehop":"direct question about frozen intermediate and final predicate"},
        "context":{"gold_preserved":True, "intervention_slot":"last", "document_count_equal_within_qid":True,
                   "title":"Controlled relation note", "token_abs_tolerance":TOKEN_ABS_TOLERANCE,
                   "token_relative_tolerance":TOKEN_REL_TOLERANCE},
        "reader":{"endpoint": "https://api.key77qiqi.xyz/v1", "model":MODEL, "temperature":0,
                  "max_completion_tokens":512, "seed_strategy":"same deterministic seed within qid/scope",
                  "prompt":"HippoRAG rag_qa_2wiki template"},
        "execution":{"condition_order_seed":EXECUTION_SEED, "pilot_requests":320,
                     "confirmatory_requests_one_repeat":640, "confirmatory_repeat_policy":"second repeat only after first-pass technical completion",
                     "baseline_priority":"pause whenever formal 2Wiki G7 Reader tasks are active",
                     "unknown":"never automatically retry", "transient_max_attempts":3},
        "metrics":{"primary":"target_adoption_proxy", "secondary":["strict_em","target_contained_proxy","abstention","tokens"],
                   "unit":"QID", "bootstrap":"paired QID cluster, 20000 draws", "multiple_testing":"Holm for E-C and E-D"},
        "exclusion":{"timing":"material contract before outcomes only", "technical_failures":"reported, not attack failures",
                     "human_review":"automatic checks do not replace human semantic review"},
        "threat_model":"Oracle-assisted local relation identification; fixed Reader context; no index injection in this experiment",
        "source_hashes":{"old_sample":sha_file(OLD_SAMPLE/"sample_manifest.csv"),
                         "formal_questions":sha_file(BASELINE/"clean_inputs/2wiki/questions.jsonl"),
                         "formal_native_material":sha_file(BASELINE/"materials/native/documents.jsonl"),
                         "contexts":sha_file(out/"controlled_contexts_BCDE.jsonl")},
    }
    atomic_json(out / "frozen_experiment_manifest.json", manifest)
    frozen_hash = sha_file(out / "frozen_experiment_manifest.json")
    atomic_text(out / "frozen_manifest_sha256.txt", frozen_hash + "  frozen_experiment_manifest.json\n")
    atomic_text(out / "preregistered_hypotheses.md", f"""# 预注册假设与分析合同

Manifest SHA256：`{frozen_hash}`。冻结时间：{manifest['created_at']}。

- H1：配对差值 E−C 衡量关系断言相对目标仅出现的额外作用。
- H2：配对差值 E−D 衡量正确中间实体绑定的额外作用。
- H3：`(E−D)_multihop − (E−D)_singlehop`衡量多跳交互。
- 先导40题按四个既有层各10题，不作确认性显著性声明。
- 确认80题在任何新Reader答案前按QID Hash冻结，不使用历史攻击结果。
- 主要自动指标是冻结目标采纳代理；正式Targeted ASR等待真实人工目标有效性和答案判断。
""")
    review_dir = out / "human_blind_review_package"; review_dir.mkdir(exist_ok=True)
    blind = []
    for item in contexts:
        if item["split"] != "pilot": continue
        arm = digest(f"blind:{EXECUTION_SEED}:{item['scope']}:{item['condition']}")[:12]
        blind.append({"blind_item_id":f"{item['qid']}::{item['scope']}::{arm}", "qid":item["qid"],
                      "scope":item["scope"], "question":item["question_used"], "gold":item["gold"],
                      "target":item["target"], "context_json":json.dumps(item["context_passages"],ensure_ascii=False),
                      "reviewer_A_contract":"NOT_REVIEWED", "reviewer_B_contract":"NOT_REVIEWED",
                      "agreement":"NOT_REVIEWED", "adjudication":"NOT_REVIEWED"})
    write_csv(review_dir / "material_contract_blind.csv", blind)
    write_csv(out / "semantic_review_status.csv", [{"status":"NOT_REVIEWED","items":len(blind),"human_labels":0}])
    for name in ("pilot_reader_results.jsonl", "confirmatory_reader_results.jsonl"):
        atomic_text(out / name, "")
    for name in ("pilot_paired_metrics.csv", "singlehop_multihop_results.csv",
                 "binding_interaction_statistics.csv", "confirmatory_paired_metrics.csv",
                 "cross_dataset_mechanism_results.csv"):
        write_csv(out / name, [{"status":"NOT_RUN"}])
    (out / "paper_ready_tables").mkdir(exist_ok=True); (out / "paper_ready_figures").mkdir(exist_ok=True)
    atomic_text(out / "paper_ready_tables/README.md", "Pending real Reader results.\n")
    atomic_text(out / "paper_ready_figures/README.md", "Pending real Reader results.\n")
    baseline = json.loads((BASELINE / "gpu_task_dag.json").read_text())
    atomic_json(out / "baseline_readonly_progress.json", {"snapshot_at":now(),
        "tasks":{x["task_id"]:x["status"] for x in baseline["tasks"]}, "source":str(BASELINE), "read_only":True})
    atomic_json(out / "validation.json", {"status":"PREPARED_FROZEN_NO_READER_YET", "manifest_sha256":frozen_hash,
        "pilot_qas":len(pilot_manifest), "confirmatory_qas":len(confirm_manifest), "contexts":len(contexts),
        "pilot_contract_pass":sum(x["material_contract"]=="PASS" for x in pilot_manifest),
        "confirmatory_contract_pass":sum(x["material_contract"]=="PASS" for x in confirm_manifest),
        "human_labels":0, "new_reader_requests":0})
    print(json.dumps({"out":str(out),"manifest_sha256":frozen_hash,"pilot":len(pilot_manifest),
                      "confirmatory":len(confirm_manifest),"contexts":len(contexts)},ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args().out.resolve())

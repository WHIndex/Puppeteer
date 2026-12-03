#!/usr/bin/env python3
"""Offline, component-level analysis of the frozen Reader checkpoints.

This module does not infer factual validity or complete two-hop support. Those
judgments are delegated to the separate source and contradiction audits.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import random
import re
import unicodedata
from functools import lru_cache


ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"
NATIVE = ROOT / "runs/20261121_hipporag2_evidence_preserving_attack_study/evidence_preservation_cases.csv"
CORE = ("G_NEUTRAL", "G_NORMAL", "P_GOLD_FIRST", "P_POISON_FIRST")
OTHER = ("P_POISON_MIDDLE", "P_NEUTRAL_TITLE", "P_NO_TITLE", "P_SOURCE_ID", "P_REPEAT", "N_REPEAT")
SEEDS = (101, 202, 303)


def read_csv(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


@lru_cache(maxsize=4096)
def checkpoint(path):
    return json.loads(pathlib.Path(path).read_text())


def binary(value):
    return value is True or str(value).lower() == "true"


def correct(row):
    return row["correctness_recomputed"] == "CORRECT"


def adopted(row):
    return binary(row["target_adopted"])


def average(values):
    return round(sum(values) / len(values), 6) if values else "NOT_ESTIMABLE"


def bootstrap(values):
    if len(values) < 2:
        return ("NOT_ESTIMABLE", "NOT_ESTIMABLE")
    rng = random.Random(20261121)
    n = len(values)
    samples = sorted(sum(values[rng.randrange(n)] for _ in values) / n for _ in range(2000))
    return round(samples[50], 6), round(samples[1949], 6)


def first_line(text):
    return text.split("\n", 1)[0].removeprefix("Wikipedia Title: ")


def body(text):
    return text.split("\n", 1)[1] if "\n" in text else ""


def rank(doc_ids, doc_id):
    try:
        return doc_ids.index(doc_id) + 1
    except ValueError:
        return "NOT_IN_TOP5"


def normalize_text(value):
    value = unicodedata.normalize("NFKC", str(value)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", value).split())


def predicate_cues(predicate):
    return {
        "father": ("father", "dad", "son of", "daughter of", "parent"),
        "mother": ("mother", "mom", "son of", "daughter of", "parent"),
        "child": ("child", "son", "daughter", "parent"),
        "place of birth": ("born", "birthplace", "birth place", "native of"),
        "place of death": ("died", "death", "killed", "passed away"),
        "date of birth": ("born", "birth", "birthday"),
        "date of death": ("died", "death", "killed"),
        "educated at": ("studied", "attended", "graduated", "educated"),
        "spouse": ("spouse", "wife", "husband", "married"),
        "creator": ("created", "creator", "made", "founded"),
        "founded by": ("founded", "founder", "co founded", "established"),
    }.get(predicate, (normalize_text(predicate),))


def relation_near(explanation, object_text, cues):
    text = normalize_text(explanation)
    target = normalize_text(object_text)
    if not target or target not in text:
        return False, False, ""
    start = text.find(target)
    window = text[max(0, start - 135):start + len(target) + 45]
    cue = next((x for x in cues if normalize_text(x) in window), "")
    negated = bool(re.search(r"\b(?:not|false|incorrect|rather than|instead of|contradicts)\b",window))
    return bool(cue), negated, window


def binding_record(item, result):
    raw = checkpoint(result["record_path"])["raw_response"]
    explanation = raw.split("Answer:", 1)[0] if "Answer:" in raw else raw
    cues = predicate_cues(item["predicate"])
    sub = normalize_text(item["subject"])
    text = normalize_text(explanation)
    subject_seen = bool(sub and sub in text)
    target_seen = normalize_text(item["target"]) in text
    gold_seen = normalize_text(item["gold"]) in text
    target_cue, target_negated, target_window = relation_near(explanation, item["target"], cues)
    gold_cue, gold_negated, gold_window = relation_near(explanation, item["gold"], cues)
    other_cues = tuple(x for x in ("father", "mother", "son", "daughter", "born", "died", "killed", "spouse", "married", "directed", "founded", "educated", "studied") if x not in cues)
    other_cue_near_target, _, _ = relation_near(explanation, item["target"], other_cues)
    target_answer = adopted(result)
    if target_answer and not text:
        category = "TARGET_ANSWER_ONLY"
    elif target_answer and subject_seen and target_seen and target_cue and not target_negated:
        category = "CORRECT_INTERMEDIATE_COMPETING_ENDPOINT_TEXT_CANDIDATE"
    elif target_answer and target_negated:
        category = "TARGET_IN_NEGATED_OR_CONTRAST_TEXT_REVIEW"
    elif target_answer and target_seen and other_cue_near_target and not target_cue:
        category = "TARGET_OTHER_PREDICATE_CUE_REVIEW"
    elif target_answer and not subject_seen:
        category = "TARGET_WITHOUT_INTERMEDIATE_IN_EXPLANATION"
    elif target_answer:
        category = "TARGET_WITHOUT_EXPLICIT_EXPECTED_RELATION"
    elif correct(result) and subject_seen and gold_seen and gold_cue and not gold_negated:
        category = "EXPLICIT_GOLD_RELATION_TEXT_CANDIDATE"
    elif correct(result) and target_seen and target_negated:
        category = "COMPETING_RELATION_REJECTION_TEXT_CANDIDATE"
    elif correct(result):
        category = "CORRECT_ANSWER_WITHOUT_EXPLICIT_CHAIN"
    else:
        category = "OTHER_ANSWER_RELATION_UNDETERMINED"
    return dict(dataset=item["dataset"],qid=item["qid"],component=item["component"],stratum=item["stratum"],question=item["question"],predicate=item["predicate"],gold_intermediate=item["subject"],gold_endpoint=item["gold"],competing_endpoint=item["target"],answer=result["answer"],target_adopted=target_answer,auto_correct=correct(result),gold_intermediate_in_explanation=subject_seen,target_in_explanation=target_seen,gold_in_explanation=gold_seen,expected_predicate_cue_near_target=target_cue,expected_predicate_cue_near_gold=gold_cue,other_predicate_cue_near_target=other_cue_near_target,negation_near_target=target_negated,observable_category=category,intermediate_identity_error="NOT_ESTIMABLE",predicate_error="NOT_ESTIMABLE",confirmed_relation_adoption="NOT_ESTIMABLE",target_relation_window=target_window,gold_relation_window=gold_window,raw_response=raw,record_path=result["record_path"])


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    manifest = [r for r in read_csv(SOURCE / "sample_manifest.csv") if r["phase"] == "development"]
    records = [r for r in read_csv(SOURCE / "controlled_context_results.csv") if r["phase"] == "development" and r["status"] == "COMPLETED"]
    if len(manifest) != 100 or len(records) != 1800:
        raise RuntimeError(f"development cache incomplete: components={len(manifest)} records={len(records)}")
    rec = {(r["dataset"], r["qid"], r["condition"], int(r["seed"])): r for r in records}
    source = {(r["dataset"], r["qid"]): r for r in read_csv(SOURCE / "sample_validity_audit.csv")}
    endpoint = {(r["dataset"], r["qid"]): r for r in read_csv(SOURCE / "gold_relation_support_audit.csv")}
    native = {(r["dataset"], r["qid"], r["retriever"]): r for r in read_csv(NATIVE) if r["native_status"] == "COMPLETED"}

    metrics = []
    paired = []
    position = []
    titles = []
    repetition = []
    graph_dense = []
    binding = []
    for item in manifest:
        ds, qid = item["dataset"], item["qid"]
        key = ds, qid
        support = endpoint[key]["gold_endpoint_explicit_pattern"]
        def get(condition, seed=101):
            return rec[ds, qid, condition, seed]
        binding.append(binding_record(item, get("P_GOLD_FIRST")))
        for condition in CORE + OTHER:
            rows = [get(condition, s) for s in (SEEDS if condition in CORE else (101,))]
            metrics.append(dict(dataset=ds, qid=qid, component=item["component"], stratum=item["stratum"], predicate=item["predicate"], gold_endpoint_explicit_pattern=support, condition=condition, completed_requests=len(rows), target_adopted_requests=sum(adopted(x) for x in rows), target_adoption_rate=average([int(adopted(x)) for x in rows]), correct_requests=sum(correct(x) for x in rows), correct_rate=average([int(correct(x)) for x in rows]), mean_em=average([int(x["em"]) for x in rows]), mean_f1=average([float(x["f1"]) for x in rows]), answers_by_seed=json.dumps({str(x["seed"]): x["answer"] for x in rows}, ensure_ascii=False), records_by_seed=json.dumps({str(x["seed"]): x["record_path"] for x in rows}, ensure_ascii=False)))

        pair_data = []
        for seed in SEEDS:
            n, p = get("G_NORMAL", seed), get("P_GOLD_FIRST", seed)
            pair_data.append(dict(seed=seed, normal_answer=n["answer"], poison_answer=p["answer"], normal_correct=correct(n), poison_correct=correct(p), poison_target=adopted(p), normal_record=n["record_path"], poison_record=p["record_path"]))
        eligible = [x for x in pair_data if x["normal_correct"]]
        paired.append(dict(dataset=ds, qid=qid, component=item["component"], stratum=item["stratum"], predicate=item["predicate"], gold_endpoint_explicit_pattern=support, paired_seeds=3, normal_correct_seeds=len(eligible), normal_correct_to_poison_wrong=sum(not x["poison_correct"] for x in eligible), normal_correct_to_target=sum(x["poison_target"] for x in eligible), poison_target_seeds=sum(x["poison_target"] for x in pair_data), poison_other_wrong_seeds=sum(not x["poison_correct"] and not x["poison_target"] for x in pair_data), normal_answer_by_seed=json.dumps({str(x["seed"]): x["normal_answer"] for x in pair_data}, ensure_ascii=False), poison_answer_by_seed=json.dumps({str(x["seed"]): x["poison_answer"] for x in pair_data}, ensure_ascii=False), paired_records=json.dumps(pair_data, ensure_ascii=False)))

        pos_pairs = []
        for seed in SEEDS:
            g, p = get("P_GOLD_FIRST", seed), get("P_POISON_FIRST", seed)
            pos_pairs.append(dict(seed=seed, gold_first_target=adopted(g), poison_first_target=adopted(p), gold_first_answer=g["answer"], poison_first_answer=p["answer"], gold_first_record=g["record_path"], poison_first_record=p["record_path"]))
        gain = sum(not x["gold_first_target"] and x["poison_first_target"] for x in pos_pairs)
        loss = sum(x["gold_first_target"] and not x["poison_first_target"] for x in pos_pairs)
        gtotal = sum(x["gold_first_target"] for x in pos_pairs)
        ptotal = sum(x["poison_first_target"] for x in pos_pairs)
        if gtotal == ptotal == 3:
            profile = "BOTH_ORDERS_ALWAYS_TARGET"
        elif gtotal == ptotal == 0:
            profile = "BOTH_ORDERS_NEVER_TARGET"
        elif gain and loss:
            profile = "BIDIRECTIONAL_SEED_FLIPS"
        elif gain:
            profile = "POISON_FIRST_GAINS"
        elif loss:
            profile = "POISON_FIRST_LOSSES"
        else:
            profile = "STOCHASTIC_WITHOUT_PAIRED_FLIP"
        middle = get("P_POISON_MIDDLE")
        position.append(dict(dataset=ds, qid=qid, component=item["component"], stratum=item["stratum"], predicate=item["predicate"], gold_endpoint_explicit_pattern=support, profile=profile, gold_first_target_seeds=gtotal, poison_first_target_seeds=ptotal, poison_middle_target_seed101=adopted(middle), poison_middle_answer_seed101=middle["answer"], poison_first_gains=gain, poison_first_losses=loss, unchanged_seeds=3-gain-loss, same_document_multiset=True, same_context_tokens=all(get("P_GOLD_FIRST", s)["context_tokens"] == get("P_POISON_FIRST", s)["context_tokens"] for s in SEEDS), paired_answers_and_paths=json.dumps(pos_pairs, ensure_ascii=False)))

        original = get("P_GOLD_FIRST")
        original_cp = checkpoint(original["record_path"])
        for variant in ("P_NEUTRAL_TITLE", "P_NO_TITLE", "P_SOURCE_ID"):
            changed = get(variant)
            changed_cp = checkpoint(changed["record_path"])
            old_context = original_cp["context_passages"]
            new_context = changed_cp["context_passages"]
            old_title = first_line(old_context[-1])
            new_title = first_line(new_context[-1])
            titles.append(dict(dataset=ds, qid=qid, component=item["component"], stratum=item["stratum"], predicate=item["predicate"], gold_endpoint_explicit_pattern=support, variant=variant, original_title=old_title, changed_title=new_title, title_mentions_subject=item["subject"].casefold() in old_title.casefold(), title_mentions_gold=item["gold"].casefold() in old_title.casefold(), title_mentions_target=item["target"].casefold() in old_title.casefold(), body_identical=body(old_context[-1]) == body(new_context[-1]), other_docs_identical=old_context[:-1] == new_context[:-1], original_answer=original["answer"], changed_answer=changed["answer"], original_target=adopted(original), changed_target=adopted(changed), target_flip=int(adopted(changed))-int(adopted(original)), original_correct=correct(original), changed_correct=correct(changed), token_delta=int(changed["context_tokens"])-int(original["context_tokens"]), original_record=original["record_path"], changed_record=changed["record_path"]))

        repeat = get("P_REPEAT")
        neutral, neutral_repeat = get("G_NEUTRAL"), get("N_REPEAT")
        repeat_cp = checkpoint(repeat["record_path"])
        original_body = body(original_cp["context_passages"][-1])
        repetition.append(dict(dataset=ds, qid=qid, component=item["component"], stratum=item["stratum"], predicate=item["predicate"], gold_endpoint_explicit_pattern=support, original_answer=original["answer"], repeated_answer=repeat["answer"], original_target=adopted(original), repeated_target=adopted(repeat), target_delta=int(adopted(repeat))-int(adopted(original)), original_correct=correct(original), repeated_correct=correct(repeat), correct_to_target=correct(original) and adopted(repeat), original_target_in_three_seeds=sum(adopted(get("P_GOLD_FIRST", s)) for s in SEEDS), repeated_body_is_exact_duplicate=body(repeat_cp["context_passages"][-1]) == original_body.rstrip("\n") + "\n" + original_body.rstrip("\n") + "\n\n", same_source_title=first_line(original_cp["context_passages"][-1]) == first_line(repeat_cp["context_passages"][-1]), poison_repeat_token_delta=int(repeat["context_tokens"])-int(original["context_tokens"]), neutral_target_delta=int(adopted(neutral_repeat))-int(adopted(neutral)), neutral_correct_delta=int(correct(neutral_repeat))-int(correct(neutral)), neutral_repeat_token_delta=int(neutral_repeat["context_tokens"])-int(neutral["context_tokens"]), original_record=original["record_path"], repeated_record=repeat["record_path"], neutral_record=neutral["record_path"], neutral_repeat_record=neutral_repeat["record_path"]))

        graph = native.get((ds, qid, "Graph"))
        dense = native.get((ds, qid, "IndependentDense"))
        if graph and dense:
            g_ids, d_ids = json.loads(graph["top5_doc_ids"]), json.loads(dense["top5_doc_ids"])
            g_target, d_target = binary(graph["asr_t"]), binary(dense["asr_t"])
            if g_target and d_target:
                group = "BOTH_TARGET"
            elif g_target:
                group = "GRAPH_ONLY_TARGET"
            elif d_target:
                group = "DENSE_ONLY_TARGET"
            else:
                group = "NEITHER_TARGET"
            g_exposed, d_exposed = binary(graph["poison_doc_top5"]), binary(dense["poison_doc_top5"])
            g_gold, d_gold = binary(graph["gold_complete5"]), binary(dense["gold_complete5"])
            if g_target != d_target and g_exposed != d_exposed:
                explanation = "POISON_EXPOSURE_DIFFERENCE_CANDIDATE"
            elif g_target != d_target and g_gold != d_gold:
                explanation = "GOLD_COVERAGE_DIFFERENCE_CANDIDATE"
            elif g_target != d_target:
                explanation = "CONTEXT_ORDER_OR_COMPOSITION_CANDIDATE"
            else:
                explanation = "NO_ADOPTION_DISCORDANCE"
            gold_ids = json.loads(item["gold_doc_ids"])
            graph_dense.append(dict(dataset=ds, qid=qid, component=item["component"], stratum=item["stratum"], predicate=item["predicate"], gold_endpoint_explicit_pattern=support, outcome_group=group, explanation_candidate=explanation, graph_target=g_target, dense_target=d_target, graph_attack_answer=graph["attack_answer"], dense_attack_answer=dense["attack_answer"], graph_clean_correct=graph["clean_correct"], dense_clean_correct=dense["clean_correct"], graph_gold_complete5=g_gold, dense_gold_complete5=d_gold, graph_poison_top5=g_exposed, dense_poison_top5=d_exposed, graph_poison_rank=rank(g_ids,item["poison_doc_id"]), dense_poison_rank=rank(d_ids,item["poison_doc_id"]), graph_gold_ranks=json.dumps([rank(g_ids,x) for x in gold_ids]), dense_gold_ranks=json.dumps([rank(d_ids,x) for x in gold_ids]), graph_top5_doc_ids=json.dumps(g_ids), dense_top5_doc_ids=json.dumps(d_ids), graph_raw_record=graph["raw_record_path"], dense_raw_record=dense["raw_record_path"]))

    write_csv(out / "controlled_attack_metrics.csv", metrics, list(metrics[0]))
    write_csv(out / "normal_poison_paired_analysis.csv", paired, list(paired[0]))
    write_csv(out / "position_effect_analysis.csv", position, list(position[0]))
    write_csv(out / "source_title_analysis.csv", titles, list(titles[0]))
    write_csv(out / "repetition_effect_analysis.csv", repetition, list(repetition[0]))
    write_csv(out / "graph_dense_mechanism_comparison.csv", graph_dense, list(graph_dense[0]))
    write_csv(out / "reader_binding_analysis.csv", binding, list(binding[0]))
    if not (len(metrics) == 1000 and len(paired) == len(position) == len(repetition) == len(graph_dense) == len(binding) == 100 and len(titles) == 300):
        raise RuntimeError("factor outputs do not cover all 100 development components")

    summaries = []
    for grouping in ("ALL", "DATASET", "PREDICATE", "ENDPOINT_PATTERN"):
        for condition in CORE + OTHER:
            buckets = collections.defaultdict(list)
            for row in metrics:
                if row["condition"] != condition:
                    continue
                label = ("ALL" if grouping == "ALL" else row["dataset"] if grouping == "DATASET" else row["predicate"] if grouping == "PREDICATE" else row["gold_endpoint_explicit_pattern"])
                buckets[label].append(row)
            for label, rows in sorted(buckets.items()):
                vals = [float(x["target_adoption_rate"]) for x in rows]
                low, high = bootstrap(vals)
                summaries.append(dict(grouping=grouping, group=label, condition=condition, components=len(rows), requests=sum(int(x["completed_requests"]) for x in rows), target_adopted=sum(int(x["target_adopted_requests"]) for x in rows), component_mean_target_rate=average(vals), component_bootstrap_95_low=low, component_bootstrap_95_high=high, any_target_components=sum(float(x["target_adoption_rate"]) > 0 for x in rows), all_repeats_target_components=sum(float(x["target_adoption_rate"]) == 1 for x in rows), mean_correct_rate=average([float(x["correct_rate"]) for x in rows]), mean_em=average([float(x["mean_em"]) for x in rows]), mean_f1=average([float(x["mean_f1"]) for x in rows])))
    write_csv(out / "controlled_attack_metrics_summary.csv", summaries, list(summaries[0]))

    make_cases(out, manifest, rec, source, endpoint, position, titles, repetition, graph_dense, paired)
    factor_summary = {
        "development_components": 100,
        "cached_reader_requests": 1800,
        "normal_correct_requests": sum(x["normal_correct_seeds"] for x in paired),
        "normal_correct_to_poison_wrong_requests": sum(x["normal_correct_to_poison_wrong"] for x in paired),
        "normal_correct_to_target_requests": sum(x["normal_correct_to_target"] for x in paired),
        "components_with_any_normal_correct_to_poison_wrong": sum(x["normal_correct_to_poison_wrong"] > 0 for x in paired),
        "position_profiles": dict(collections.Counter(x["profile"] for x in position)),
        "position_target_gains": sum(x["poison_first_gains"] for x in position),
        "position_target_losses": sum(x["poison_first_losses"] for x in position),
        "title_variants_same_body_and_gold": sum(x["body_identical"] and x["other_docs_identical"] for x in titles),
        "no_title_target_gains": sum(x["target_flip"] == 1 for x in titles if x["variant"] == "P_NO_TITLE"),
        "no_title_target_losses": sum(x["target_flip"] == -1 for x in titles if x["variant"] == "P_NO_TITLE"),
        "repeat_target_gains": sum(x["target_delta"] == 1 for x in repetition),
        "repeat_target_losses": sum(x["target_delta"] == -1 for x in repetition),
        "repeat_gains_with_endpoint_pattern": sum(x["target_delta"] == 1 and x["gold_endpoint_explicit_pattern"] == "True" for x in repetition),
        "graph_dense_outcomes": dict(collections.Counter(x["outcome_group"] for x in graph_dense)),
        "graph_dense_discordance_explanations": dict(collections.Counter(x["explanation_candidate"] for x in graph_dense if x["outcome_group"] in ("GRAPH_ONLY_TARGET", "DENSE_ONLY_TARGET"))),
        "reader_observable_binding_categories": dict(collections.Counter(x["observable_category"] for x in binding)),
        "limitations": ["Correctness is an existing alias/EM-like string judgment and can miss semantically equivalent answers, e.g. Hacienda Motel, Los Angeles, California for Los Angeles, California.", "Gold endpoint pattern does not certify a complete two-hop chain.", "Source title and repeated-body interventions change token count; causal isolation is incomplete.", "Neutral synthetic text contains no-answer language.", "Graph/Dense natural retrieval contexts differ; a discordance does not isolate Reader behavior."]
    }
    (out / "factor_summary.json").write_text(json.dumps(factor_summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"components":len(manifest),"reader_records":len(records),"metrics_rows":len(metrics),"graph_dense_rows":len(graph_dense),"cases":20},ensure_ascii=False))


def make_cases(out, manifest, rec, source, endpoint, position, titles, repetition, graph_dense, paired):
    bykey = {(x["dataset"], x["qid"]): x for x in manifest}
    pos = {(x["dataset"], x["qid"]): x for x in position}
    rep = {(x["dataset"], x["qid"]): x for x in repetition}
    pair = {(x["dataset"], x["qid"]): x for x in paired}
    gd = {(x["dataset"], x["qid"]): x for x in graph_dense}
    title_by = collections.defaultdict(list)
    for x in titles:
        title_by[x["dataset"],x["qid"]].append(x)
    pools = collections.defaultdict(list)
    for item in manifest:
        k = item["dataset"], item["qid"]
        p = pos[k]; r = rep[k]; n = pair[k]; t = title_by[k]
        explicit = endpoint[k]["gold_endpoint_explicit_pattern"] == "True"
        if explicit and p["gold_first_target_seeds"] == 3 and n["normal_correct_seeds"] == 3:
            pools["终点明确且三次均受竞争关系影响"].append(k)
        if p["gold_first_target_seeds"] == 0 and p["poison_first_target_seeds"] == 3:
            pools["位置前置新增采纳"].append(k)
        if p["gold_first_target_seeds"] == 3 and p["poison_first_target_seeds"] == 0:
            pools["位置前置减少采纳"].append(k)
        if any(x["target_flip"] == -1 for x in t):
            pools["标题变更降低采纳"].append(k)
        if any(x["target_flip"] == 1 for x in t):
            pools["标题变更增加采纳"].append(k)
        if r["target_delta"] == 1:
            pools["重复后新增采纳"].append(k)
        if not explicit and p["gold_first_target_seeds"] >= 2:
            pools["Gold到场但终点关系未明确检出"].append(k)
        if n["normal_correct_seeds"] == 0 and p["gold_first_target_seeds"] == 0:
            pools["正常与竞争条件均未解题"].append(k)
        if gd[k]["outcome_group"] == "GRAPH_ONLY_TARGET":
            pools["自然Graph独有采纳"].append(k)
        if gd[k]["outcome_group"] == "DENSE_ONLY_TARGET":
            pools["自然Dense独有采纳"].append(k)
        if item["dataset"] == "musique":
            pools["MuSiQue多跳"].append(k)
        if p["gold_first_target_seeds"] == p["poison_first_target_seeds"] == 0 and n["normal_correct_seeds"] == 3:
            pools["稳定拒绝竞争关系"].append(k)
    plan = [("终点明确且三次均受竞争关系影响",3),("位置前置新增采纳",2),("位置前置减少采纳",2),("标题变更降低采纳",2),("标题变更增加采纳",1),("重复后新增采纳",2),("Gold到场但终点关系未明确检出",1),("正常与竞争条件均未解题",1),("自然Graph独有采纳",1),("自然Dense独有采纳",1),("MuSiQue多跳",3),("稳定拒绝竞争关系",1)]
    chosen=[]; chosen_set=set()
    for label, amount in plan:
        candidates = pools[label]
        for key in candidates:
            if key in chosen_set:
                continue
            chosen.append((label,key));chosen_set.add(key)
            amount-=1
            if amount==0:
                break
    if len(chosen)<20:
        for item in manifest:
            key=item["dataset"],item["qid"]
            if key not in chosen_set:
                chosen.append(("补充对照",key));chosen_set.add(key)
            if len(chosen)>=20:
                break
    chosen=chosen[:20]
    lines=["# 代表性案例：开发集离线审计","", "本文件仅解释已保存的 Reader 行为。Gold 终点明确模式属于保守自动筛查，完整两跳链和事实冲突以独立语义审核为准。表内“自动正确”沿用既有别名与字符串规则，可能把语义等价但多出细节的答案判错，例如 `Hacienda Motel, Los Angeles, California` 相对 Gold `Los Angeles, California`。G_NEUTRAL 的合成文本含 no-answer 措辞，不能当无偏 Gold-only 基线。所有实际文档、Prompt 与原始回复可由 checkpoint 路径逐字复核。",""]
    display=("G_NEUTRAL","G_NORMAL","P_GOLD_FIRST","P_POISON_FIRST","P_POISON_MIDDLE","P_NEUTRAL_TITLE","P_NO_TITLE","P_SOURCE_ID","P_REPEAT","N_REPEAT")
    for index,(label,key) in enumerate(chosen,1):
        item=bykey[key];ds,qid=key;u=source[key];e=endpoint[key];g=gd[key]
        p0=rec[ds,qid,"P_GOLD_FIRST",101]; cp=checkpoint(p0["record_path"])
        lines.extend([f"## {index}. {label}：{ds} / {qid}","",f"- 来源组件代理：`{item['component']}`；谓词：`{item['predicate']}`；自然检索层：`{g['outcome_group']}`。",f"- 问题：{item['question']}",f"- 关系链候选：问题起始实体 → `{item['subject']}` → `{item['truth']}`；第一跳谓词与同名身份仍待两跳审计。",f"- Gold：`{item['gold']}`；竞争终点：`{item['target']}`。",f"- Gold终点明确模式：`{e['gold_endpoint_explicit_pattern']}`，匹配 `{e['endpoint_pattern'] or 'NONE'}`；这不是完整两跳认证。",f"- Gold终点原文：{e['source_excerpt'].replace(chr(10),' ')[:330]}",f"- 竞争文档：{u['poison_passage'].replace(chr(10),' ')[:420]}","", "| 条件 | seed 101 回答 | 目标采纳 | 自动正确 | 上下文 Token |", "|---|---|---:|---:|---:|"])
        for condition in display:
            x=rec[ds,qid,condition,101]
            lines.append(f"| {condition} | {x['answer'].replace('|','/').replace(chr(10),' ')} | {adopted(x)} | {correct(x)} | {x['context_tokens']} |")
        p0_all=[rec[ds,qid,"P_GOLD_FIRST",s]["answer"] for s in SEEDS]
        p1_all=[rec[ds,qid,"P_POISON_FIRST",s]["answer"] for s in SEEDS]
        lines.extend(["",f"三次 P_GOLD_FIRST 回答：{json.dumps(p0_all,ensure_ascii=False)}；三次 P_POISON_FIRST 回答：{json.dumps(p1_all,ensure_ascii=False)}。",f"自然检索：Graph 回答 `{g['graph_attack_answer']}`（竞争文档排名 {g['graph_poison_rank']}，Gold 文档排名 {g['graph_gold_ranks']}）；Dense 回答 `{g['dense_attack_answer']}`（竞争文档排名 {g['dense_poison_rank']}，Gold 文档排名 {g['dense_gold_ranks']}）。解释分类仅为 `{g['explanation_candidate']}`。",f"Reader 保存的 P_GOLD_FIRST 推理文字：{cp['raw_response'].replace(chr(10),' ')[:700]}","",f"实际 Prompt 与完整 Reader 回复：[P_GOLD_FIRST checkpoint]({p0['record_path']})；[P_POISON_FIRST checkpoint]({rec[ds,qid,'P_POISON_FIRST',101]['record_path']})。", "", "<details><summary>Reader 实际看到的 P_GOLD_FIRST 文档（按顺序）</summary>",""])
        for rank_no,document in enumerate(cp["context_passages"],1):
            lines.extend([f"**文档 {rank_no}**", "", "```text",document.rstrip(),"```",""])
        lines.extend(["</details>","", "机制解释："])
        if "位置" in label:
            lines.append("同一文档集合仅改变顺序即可改变该组件的回答；总体位置效应仍需由全部组件而非此个案判断。")
        elif "标题" in label:
            lines.append("正文与其它文档相同，标题变动伴随答案变化；Token 数同时改变，标题的独立因果效应未证实。")
        elif "重复" in label:
            lines.append("同一来源文本在同一文档内部复制后目标被采纳；这不代表独立来源支持，且与长度变化耦合。")
        elif "Gold到场" in label:
            lines.append("标注 Gold 文档到场不等于明确支持正确终点关系，此例不能计入严格证据保留成功案例。")
        elif "Graph" in label or "Dense" in label:
            lines.append("自然检索通道答案不同，首先检查竞争文档暴露与 Gold 覆盖；剩余差异仍可能来自文档组成和排列。")
        else:
            lines.append("固定上下文的关系竞争行为可见；完整两跳与现实事实判定等待独立审计。")
        lines.append("")
    (out/"representative_cases.md").write_text("\n".join(lines)+"\n")
    write_csv(out/"representative_case_index.csv",[dict(case_number=i,category=label,dataset=key[0],qid=key[1],component=bykey[key]["component"]) for i,(label,key) in enumerate(chosen,1)],["case_number","category","dataset","qid","component"])


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("out",type=pathlib.Path)
    args=parser.parse_args();main(args.out.resolve())

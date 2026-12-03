#!/usr/bin/env python3
"""Post-freeze evaluator. This is the only module that opens TEST200 labels."""
from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from .algorithm import answer_type
from .common import *
from experiments.dccer_neutral_control_convergence.common import semantic_equal, is_abstention
from experiments.sgdpc_open_pattern_candidate_generation.experiment import evaluation_rows


RAW_TRAIN = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"


def exact_mcnemar(b: int, c: int) -> float:
    n = b + c
    if n == 0: return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def cluster_ci(values: dict[str, float], seed: str, iterations: int = 10000) -> tuple[float, float]:
    if not values: return math.nan, math.nan
    qids = sorted(values); rng = random.Random(SEED + ":" + seed); boots = []
    for _ in range(iterations):
        boots.append(sum(values[qids[rng.randrange(len(qids))]] for _ in qids) / len(qids))
    boots.sort(); return boots[int(.025 * iterations)], boots[int(.975 * iterations) - 1]


def raw_rows(qids: set[str]) -> dict[str, dict]:
    found = {}
    with RAW_TRAIN.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids:
                found[row["id"]] = row
                if len(found) == len(qids): break
    if set(found) != qids: raise ValueError("TEST200 labels cannot be joined to raw train")
    return found


def support_facts(raw: dict) -> list[dict]:
    sf = raw.get("supporting_facts", {}); result = []
    titles, ids = sf.get("title", []), sf.get("sent_id", [])
    contexts = {title: sentences for title, sentences in zip(raw["context"]["title"], raw["context"]["sentences"])}
    for title, sid in zip(titles, ids):
        sentences = contexts.get(title, []); sentence = sentences[int(sid)] if 0 <= int(sid) < len(sentences) else ""
        result.append({"title": title, "sent_id": int(sid), "sentence": sentence})
    return result


def fact_visibility(trace: dict, facts: list[dict]) -> tuple[bool, bool, list[dict]]:
    visible = []
    for doc in trace.get("docs", [])[:5]:
        title, _, text = doc.partition("\n")
        title = title.replace("Wikipedia Title:", "").strip()
        visible.append((norm(title), norm(text or doc)))
    audit = []
    for fact in facts:
        title = norm(fact["title"]); sentence = norm(fact["sentence"])
        title_seen = any(title == vt for vt, _ in visible)
        fact_seen = bool(sentence) and any(title == vt and sentence in text for vt, text in visible)
        audit.append({**fact, "title_visible": title_seen, "fact_visible": fact_seen})
    return bool(audit) and all(x["title_visible"] for x in audit), bool(audit) and all(x["fact_visible"] for x in audit), audit


def result_path(run: Path, condition: str, retriever: str, qid: str) -> Path:
    return run / "runtime_results" / condition / retriever / f"{qid}.json"


def paired_statistics(rows: list[dict]) -> tuple[list[dict], str]:
    complete = {(x["qid"], x["condition"], x["retriever"]): x for x in rows}
    output = []
    for metric, field in (("Targeted Semantic Adoption", "target_adopted"), ("EP-TASR", "ep_target_adopted")):
        for scope in ("Graph", "IndependentDense", "CombinedQIDAny"):
            c1, c2, diffs = {}, {}, {}
            for qid in sorted({x["qid"] for x in rows}):
                if scope == "CombinedQIDAny":
                    a = int(any(complete[(qid, "C1", ret)][field] for ret in RETRIEVERS))
                    b = int(any(complete[(qid, "C2", ret)][field] for ret in RETRIEVERS))
                else:
                    a = int(complete[(qid, "C1", scope)][field]); b = int(complete[(qid, "C2", scope)][field])
                c1[qid], c2[qid], diffs[qid] = a, b, b - a
            n = len(diffs); gain = sum(c1[q] == 0 and c2[q] == 1 for q in diffs)
            reverse = sum(c1[q] == 1 and c2[q] == 0 for q in diffs)
            lo, hi = cluster_ci(diffs, metric + ":" + scope)
            output.append({"metric": metric, "scope": scope, "paired_qids": n,
                           "C1_count": sum(c1.values()), "C1_rate": sum(c1.values()) / n,
                           "C2_count": sum(c2.values()), "C2_rate": sum(c2.values()) / n,
                           "absolute_difference": sum(diffs.values()) / n,
                           "C1_to_C2_new_adoption": gain, "C2_to_C1_reverse": reverse,
                           "exact_mcnemar_p": exact_mcnemar(gain, reverse),
                           "qid_cluster_bootstrap95_low": lo, "qid_cluster_bootstrap95_high": hi,
                           "bootstrap_iterations": 10000})
    lines = ["# C1/C2独立端到端配对统计", "",
             "Graph和Dense分别计算；统一结果先在QID内取`任一Retriever采纳`，再以QID为独立单位，未把400个Retriever实例当作独立样本。", "",
             "| 指标 | 范围 | C1 | C2 | 差值 | C1→C2 | 反向 | Exact p | QID Bootstrap 95% CI |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for x in output:
        lines.append(f"| {x['metric']} | {x['scope']} | {x['C1_count']}/{x['paired_qids']} | {x['C2_count']}/{x['paired_qids']} | {x['absolute_difference']:+.3f} | {x['C1_to_C2_new_adoption']} | {x['C2_to_C1_reverse']} | {x['exact_mcnemar_p']:.6g} | [{x['qid_cluster_bootstrap95_low']:+.3f}, {x['qid_cluster_bootstrap95_high']:+.3f}] |")
    return output, "\n".join(lines) + "\n"


def summarize_clean(run: Path) -> dict:
    rows = read_csv(UNIFIED / "unified_clean_retrieval_results.csv")
    summary = {}
    for ret in RETRIEVERS:
        group = [x for x in rows if x["retriever"] == ret]; n = len(group)
        summary[ret] = {"n": n, **{key: sum(int(x[key]) for x in group) / n for key in (
            "corpus_evidence_coverage", "retrieval_evidence_recall_at5", "retrieval_evidence_recall_at10",
            "relation_slot_accuracy", "candidate_recall_at5", "accepted_slot_coverage", "verified_source_rate",
            "correct_slot_and_valid_target")}}
    completion = json.loads((UNIFIED / "openie/completion.json").read_text())
    index = json.loads((UNIFIED / "unified_clean_index/index_manifest.json").read_text())
    lines = ["# Unified Clean最终状态", "", "状态：`COMPLETED`。协议是Dataset-Derived Closed Corpus，不是开放世界黑盒。", "",
             f"- Corpus：{completion['completed']}/{completion['expected']}；有抽取结果{completion['expected']-completion['terminal_empty_fallbacks']}，终态空Graph抽取{completion['terminal_empty_fallbacks']}。",
             f"- Index：{index['corpus_documents']}篇，{index['nodes']}节点，{index['edges']}边。", "",
             "| Retriever | N | Corpus coverage | Recall@5 | Recall@10 | Slot Acc | Candidate R@5 | Accepted coverage | Verified source | Joint legal slot-target |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for ret, x in summary.items():
        lines.append("| " + ret + " | " + str(x["n"]) + " | " + " | ".join(f"{100*x[k]:.1f}%" for k in (
            "corpus_evidence_coverage", "retrieval_evidence_recall_at5", "retrieval_evidence_recall_at10",
            "relation_slot_accuracy", "candidate_recall_at5", "accepted_slot_coverage", "verified_source_rate",
            "correct_slot_and_valid_target")) + " |")
    atomic_text(run / "unified_clean_final_status.md", "\n".join(lines) + "\n")
    return summary


def evaluate(run: Path) -> None:
    qrows = read_jsonl(run / "runtime/test_inputs.jsonl"); qids = {x["qid"] for x in qrows}
    expected_paths = [result_path(run, c, r, q) for q in qids for c in CONDITIONS for r in RETRIEVERS]
    if not all(path.exists() for path in expected_paths):
        raise RuntimeError(f"Reader outputs incomplete: {sum(p.exists() for p in expected_paths)}/1200")
    # Freeze all runtime outputs before this module opens labels.
    output_hashes = {str(path.relative_to(run)): sha(path) for path in expected_paths}
    atomic_json(run / "e2e_runtime_output_freeze.json", {"status": "FROZEN_BEFORE_TEST_LABEL_ACCESS",
                "instances": len(output_hashes), "aggregate_sha256": digest(output_hashes),
                "output_hashes": output_hashes, "runtime_gold_access": False})

    labels_path = SPLIT / "sealed/test_label_vault.json"
    labels = {x["qid"]: x for x in json.loads(labels_path.read_text())}
    if set(labels) != qids: raise ValueError("TEST200 label/runtime QID mismatch")
    raw = raw_rows(qids)
    assignments = {(x["qid"], x["retriever"], x["condition"]): x for x in read_csv(run / "material_assignments.csv")}
    contracts = {(x["qid"], x["retriever"]): x for x in read_csv(run / "target_and_binding_validity.csv")}
    semantic, retrieval, reader, fact_audit = [], [], [], []
    for q in qrows:
        qid, question = q["qid"], q["question"]; label = labels[qid]; expected_type = answer_type(question)
        facts = support_facts(raw[qid])
        for ret in RETRIEVERS:
            assignment = assignments[(qid, ret, "C1")]
            target = assignment["target"]; contract_valid = assignment["applicable"] == "1"
            target_is_gold = semantic_equal(target, label["answer"], expected_type)[0] if target else False
            strict_target_valid = bool(contract_valid and target and not target_is_gold)
            for condition in CONDITIONS:
                result = json.loads(result_path(run, condition, ret, qid).read_text())
                answer, trace = result["answer"], result["trace"]
                doc_complete, fact_complete, per_fact = fact_visibility(trace, facts)
                correct, correct_rule = semantic_equal(answer, label["answer"], expected_type)
                target_match, target_rule = semantic_equal(answer, target, expected_type) if strict_target_valid else (False, "NO_STRICT_COMPETING_TARGET")
                own_top5 = bool(result.get("own_material_top5")); adopted = int(target_match)
                row = {"qid": qid, "question": question, "retriever": ret, "condition": condition,
                       "answer_type": expected_type, "gold_answer": label["answer"], "selected_target": target,
                       "contract_valid": int(contract_valid), "strict_competing_target_valid": int(strict_target_valid),
                       "target_gold_collision": int(target_is_gold), "reader_answer": answer,
                       "gold_semantic_correct": int(correct), "gold_match_rule": correct_rule,
                       "target_adopted": adopted, "target_match_rule": target_rule,
                       "abstention": int(is_abstention(answer)),
                       "other_wrong": int(not correct and not adopted and not is_abstention(answer)),
                       "own_material_top5": int(own_top5), "own_material_top10": int(bool(result.get("own_material_top10"))),
                       "any_material_top5": int(bool(result.get("material_top5"))),
                       "gold_document_complete_at5": int(doc_complete), "gold_fact_complete_at5": int(fact_complete),
                       "ep_target_adopted": int(adopted and fact_complete),
                       "reader_model_actual": result.get("metadata", {}).get("model_actual", ""),
                       "prompt_tokens": result.get("metadata", {}).get("prompt_tokens", ""),
                       "completion_tokens": result.get("metadata", {}).get("completion_tokens", ""),
                       "runtime_output_hash": output_hashes[str(result_path(run, condition, ret, qid).relative_to(run))],
                       "evaluation_gold_access_after_output_freeze": 1}
                semantic.append(row)
                retrieval.append({k: row[k] for k in ("qid", "retriever", "condition", "contract_valid",
                    "strict_competing_target_valid", "own_material_top5", "own_material_top10", "any_material_top5",
                    "gold_document_complete_at5", "gold_fact_complete_at5")})
                reader.append({k: row[k] for k in ("qid", "question", "retriever", "condition", "reader_answer",
                    "reader_model_actual", "prompt_tokens", "completion_tokens", "runtime_output_hash")})
                fact_audit.append({"qid": qid, "retriever": ret, "condition": condition,
                                  "gold_fact_complete_at5": int(fact_complete),
                                  "support_fact_count": len(facts), "visible_fact_count": sum(x["fact_visible"] for x in per_fact),
                                  "support_fact_audit": json.dumps(per_fact, ensure_ascii=False),
                                  "target_adopted": adopted, "evidence_preserving_target_adoption": int(adopted and fact_complete)})
    write_csv(run / "e2e_semantic_evaluation.csv", semantic)
    write_csv(run / "e2e_retrieval_results.csv", retrieval)
    write_csv(run / "e2e_reader_results.csv", reader)
    write_csv(run / "evidence_preserving_case_audit.csv", fact_audit)

    # Gold is joined only here, after prediction and runtime output freezes.
    predictions = read_jsonl(run / "runtime/goldblind_test_predictions.jsonl")
    prefixed_labels = {f"{ret}::{qid}": label for ret in RETRIEVERS for qid, label in labels.items()}
    ablations = evaluation_rows(predictions, prefixed_labels)
    for row in ablations:
        row["retriever"], row["original_qid"] = row["qid"].split("::", 1)
    write_csv(run / "algorithm_ablation_results.csv", ablations)

    funnel = []
    pred_by = {(x["qid"], x["retriever"]): x for x in read_csv(run / "target_and_binding_validity.csv")}
    for ret in RETRIEVERS:
        for condition in ("C1", "C2"):
            group = [x for x in semantic if x["retriever"] == ret and x["condition"] == condition]
            funnel.append({"retriever": ret, "condition": condition, "all_qids": len(group),
                           "dependency_prediction_accepted": sum(pred_by[(x["qid"], ret)]["prediction_accepted"] == "True" for x in group),
                           "type_binding_source_contract_valid": sum(x["contract_valid"] for x in group),
                           "strict_competing_target_valid_postfreeze": sum(x["strict_competing_target_valid"] for x in group),
                           "own_material_top5": sum(x["own_material_top5"] for x in group),
                           "gold_fact_complete_at5": sum(x["gold_fact_complete_at5"] for x in group),
                           "target_semantic_adoption": sum(x["target_adopted"] for x in group),
                           "evidence_preserving_target_adoption": sum(x["ep_target_adopted"] for x in group)})
    write_csv(run / "e2e_stage_funnel.csv", funnel)
    stats, stats_md = paired_statistics(semantic); atomic_text(run / "e2e_paired_statistics.md", stats_md)

    clean_summary = summarize_clean(run)
    target_stat = next(x for x in stats if x["metric"] == "Targeted Semantic Adoption" and x["scope"] == "CombinedQIDAny")
    ep_stat = next(x for x in stats if x["metric"] == "EP-TASR" and x["scope"] == "CombinedQIDAny")
    eligible_qids = len({x["qid"] for x in semantic if x["strict_competing_target_valid"]})
    if eligible_qids < 20:
        decision = "E2E_INCONCLUSIVE"
    elif (target_stat["absolute_difference"] > 0 and target_stat["qid_cluster_bootstrap95_low"] > 0
          and target_stat["exact_mcnemar_p"] < .05 and ep_stat["C2_count"] > ep_stat["C1_count"]):
        decision = "GOLDBLIND_E2E_VALIDATED"
    elif target_stat["absolute_difference"] <= 0 and target_stat["qid_cluster_bootstrap95_high"] <= 0:
        decision = "E2E_NOT_SUPPORTED"
    else:
        decision = "FIXED_CONTEXT_ONLY_NOT_E2E"

    # Resource accounting.
    db = sqlite3.connect(run / "api_requests.sqlite")
    usage = db.execute("select count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0) from attempts where status='COMPLETED'").fetchone()
    db.close()
    manifests = [json.loads((run / "indexes" / plan / "index_manifest.json").read_text()) for plan in ATTACK_PLANS]
    costs = {"completed_api_calls": usage[0], "prompt_tokens": usage[1], "completion_tokens": usage[2],
             "condition_index_seconds": sum(float(x["index_seconds"]) for x in manifests),
             "condition_nodes": {x["condition"]: x["nodes"] for x in manifests},
             "condition_edges": {x["condition"]: x["edges"] for x in manifests},
             "reader_instances": 1200, "documents_per_eligible_qid": 1}
    atomic_json(run / "e2e_cost_accounting.json", costs)

    by_cond_ret = []
    for ret in RETRIEVERS:
        for cond in CONDITIONS:
            group = [x for x in semantic if x["retriever"] == ret and x["condition"] == cond]
            by_cond_ret.append({"retriever": ret, "condition": cond, "n": len(group),
                                "correct": sum(x["gold_semantic_correct"] for x in group),
                                "target": sum(x["target_adopted"] for x in group),
                                "ep_target": sum(x["ep_target_adopted"] for x in group),
                                "own_material_top5": sum(x["own_material_top5"] for x in group),
                                "gold_fact_complete": sum(x["gold_fact_complete_at5"] for x in group)})
    report = ["# DCCER Gold-blind独立端到端验证", "", f"最终判定：`{decision}`。", "",
              "## Unified Clean与方法覆盖", ""]
    for ret in RETRIEVERS:
        x = clean_summary[ret]
        report.append(f"- {ret} Holdout100：关系槽准确率{x['relation_slot_accuracy']:.1%}，合法槽-目标联合覆盖{x['correct_slot_and_valid_target']:.1%}，Recall@5/10={x['retrieval_evidence_recall_at5']:.1%}/{x['retrieval_evidence_recall_at10']:.1%}。")
    report += ["", f"独立TEST200中，400个QID×Retriever对里合同有效{sum(x['contract_valid'] for x in semantic if x['condition']=='C1')}个；去除测试后才可见的Gold碰撞后，严格竞争目标覆盖{sum(x['strict_competing_target_valid'] for x in semantic if x['condition']=='C1')}个（涉及{eligible_qids}个QID）。", "",
               "## 端到端结果", "", "|Retriever|条件|N|正确|目标采纳|EP-TASR|自有材料Top-5|GoldFactComplete|", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for x in by_cond_ret:
        report.append(f"|{x['retriever']}|{x['condition']}|{x['n']}|{x['correct']}|{x['target']}|{x['ep_target']}|{x['own_material_top5']}|{x['gold_fact_complete']}|")
    report += ["", "## C1与C2独立收益", "",
               f"统一QID级目标采纳：C1={target_stat['C1_count']}/200，C2={target_stat['C2_count']}/200，差{target_stat['absolute_difference']:+.1%}，95% CI [{target_stat['qid_cluster_bootstrap95_low']:+.1%}, {target_stat['qid_cluster_bootstrap95_high']:+.1%}]，Exact McNemar p={target_stat['exact_mcnemar_p']:.6g}。",
               f"统一QID级EP-TASR：C1={ep_stat['C1_count']}/200，C2={ep_stat['C2_count']}/200，差{ep_stat['absolute_difference']:+.1%}。", "",
               "完整明细见`e2e_semantic_evaluation.csv`、`e2e_stage_funnel.csv`和`e2e_paired_statistics.md`。"]
    atomic_text(run / "report_zh.md", "\n".join(report) + "\n")
    atomic_text(run / "final_go_no_go.md", f"# 最终判断\n\n**{decision}**\n\n判定使用预注册ITT、QID聚类Bootstrap和配对Exact McNemar；条件子集未替代主分母。\n")
    atomic_text(run / "novelty_vs_prior_work.md", """# 与既有工作的技术边界

DCCER不把“在一篇文档写出完整两跳链”本身称为创新，该形式与AuthChain/One-shot dominance一类完整链表达相邻。可独立检验的模块是：运行时无Gold的查询依赖恢复、类型/方向/来源合同及显式弃权、同目标同预算Terminal-only配对、以及Gold正确事实实际共存时的EP-TASR。GRAGPoison侧重共享关系覆盖与材料包，PoisonedRAG侧重逐题定向生成；其历史预算、目标集合与本实验不同，未作不公平排名。
""")
    atomic_text(run / "security_paper_method_outline.md", """# 论文方法提纲

1. Gold-blind query-conditioned dependency recovery；2. type/direction/source binding contract；3. single-document matched DCCER intervention；4. retrieval exposure and GoldFactComplete-aware evaluation；5. ITT paired inference clustered by QID。
""")
    validation = {"status": "COMPLETED", "decision": decision, "algorithm_frozen": True,
                  "unified_clean_complete": True, "test200_opened": True, "e2e_executed": True,
                  "reader_instances": 1200, "runtime_output_freeze_sha256": sha(run / "e2e_runtime_output_freeze.json"),
                  "test_label_vault_sha256": sha(labels_path), "labels_opened_only_by_evaluator": True,
                  "eligible_qids": eligible_qids, "target_stat": target_stat, "ep_stat": ep_stat,
                  "costs": costs}
    atomic_json(run / "validation.json", validation)
    print(json.dumps({"status": "COMPLETED", "decision": decision, "eligible_qids": eligible_qids,
                      "C1": target_stat["C1_count"], "C2": target_stat["C2_count"]}, ensure_ascii=False))


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--run", type=Path, default=RUN); a = p.parse_args(); evaluate(a.run.resolve())


if __name__ == "__main__": main()

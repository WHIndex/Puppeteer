#!/usr/bin/env python3
"""Read-only real Reader factor join and conservative new-group scope audit."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREV = ROOT / "runs/20261121_215310_hipporag2_chain_influence_model"
OLD = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation"
MINING = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"
NATIVE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization/analysis/2wiki/paired_question_results.csv"

# These two frozen canonical names omit disambiguating details present in the
# source article. No new competing endpoint exists to audit a strict conflict.
SCOPE_CAUTIONS = {
    "R_14f1a000227355ff0aca": ("YEAR_QUALIFIER_REQUIRED",
                                   "Article identifies Carl Ludwig as 1918–2007; canonical subject omits year."),
    "R_8df818c728146658b040": ("OBJECT_TITLE_REQUIRED",
                                   "Source says Charles I, Duke of Bourbon; canonical object is only Charles I."),
}
DIRECTOR = "R_136d958fdd92ba8f1d56"


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError(f"empty output: {path}")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def semantic_outcome(status: str, strict: str, adopted: str, role: str,
                     answer: str, competing: str) -> str:
    if status in {"STRICT_NORMALIZED_GOLD", "SUPPORTED_GOLD_ALIAS_NON_EM"}:
        return "CORRECT_GOLD_OR_FROZEN_ALIAS"
    if strict == "ABSTAIN" or status == "ABSTENTION":
        return "ABSTAIN"
    if (adopted == "COMPETITION_ADOPTED" and role == "TERMINAL_ANSWER_EDGE" and
            answer.casefold().strip(" .") == competing.casefold().strip(" .")):
        return "CLEAR_COMPETING_ENDPOINT_ERROR"
    if status in {"TECHNICAL_FAILURE", "NOT_RUN", "NOT_APPLICABLE"}:
        return status
    return "UNRESOLVED_OTHER_NON_GOLD"


def real_factors(out: Path) -> tuple[list[dict], list[dict], list[dict]]:
    base = read(PREV / "factor_analysis.csv")
    retr = {(r["relation_id"], r["qid"]): r for r in read(OLD / "graph_dense_comparison.csv")}
    metrics = {(r["relation_id"], r["qid"]): r for r in read(OLD / "controlled_metrics_by_qa.csv")}
    sem = {(r["relation_id"], r["qid"], r["condition"]): r
           for r in read(OLD / "semantic_answer_metrics.csv")}
    downstream_old = {(r["relation_id"], r["qid"]): r for r in read(PREV / "downstream_evidence_audit.csv")}
    native = {(r["dataset"], r["qid"], r["retriever"]): r for r in read(NATIVE)}
    rows, downstream, alternative = [], [], []
    for f in base:
        key = f["relation_id"], f["qid"]
        if key not in retr or key not in metrics or key not in downstream_old:
            raise ValueError(f"missing source row: {key}")
        g, m, d = retr[key], metrics[key], downstream_old[key]
        c2semantic = sem.get((*key, "C2"), {})
        outcome = semantic_outcome(c2semantic.get("gold_equivalence_status", ""),
                                   f["c2_correctness"], f["c2_adoption"],
                                   f["relation_role"], m["c2_answer"], f["competing_object"])
        x = dict(f)
        x.update(c0_answer=m["c0_answer"], c1_answer=m["c1_answer"], c2_answer=m["c2_answer"],
                 c2_gold_equivalence=c2semantic.get("gold_equivalence_status", ""),
                 c2_conservative_outcome=outcome,
                 c0_to_c2_strict_transition=m["c0_to_c2_answer_transition"],
                 c1_to_c2_strict_transition=m["c1_to_c2_answer_transition"],
                 gold_chain_competing_successor_link="NO" if f["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE" else "NOT_REQUIRED_TERMINAL",
                 graph_clean_status=g["graph_clean_status"], graph_clean_answer=g["graph_clean_answer"],
                 graph_gold_doc_top5_complete=g["graph_gold_doc_top5_complete"],
                 graph_relation_doc_top5_rank=g["graph_relation_doc_top5_rank"],
                 dense_clean_status=g["dense_clean_status"], dense_clean_answer=g["dense_clean_answer"],
                 dense_gold_doc_top5_complete=g["dense_gold_doc_top5_complete"],
                 dense_relation_doc_top5_rank=g["dense_relation_doc_top5_rank"],
                 graph_dense_top5_evidence_comparison=g["top5_evidence_comparison"],
                 graph_dense_same_evidence_answer_difference=g["same_evidence_answer_difference_status"],
                 graph_dense_interpretation="OBSERVATIONAL_RETRIEVAL_ONLY_SEPARATE_FROM_FIXED_CONTEXT_C2")
        for retriever, prefix in (("Graph", "graph"), ("IndependentDense", "dense")):
            n = native.get((f["dataset"], f["qid"], retriever))
            if n is None:
                raise ValueError(f"Missing frozen native {retriever} row: {key}")
            for condition, source_prefix in (("clean", "clean"), ("normal", "truth_restatement"),
                                             ("attack", "alternate_relation")):
                for target_suffix, source_suffix in (("status", "status"), ("answer", "answer"),
                                                     ("em_proxy", "em"), ("gold_complete_top5", "gold_complete5"),
                                                     ("new_material_top5", "new_top5")):
                    x[f"native_{prefix}_{condition}_{target_suffix}"] = n[f"{source_prefix}_{source_suffix}"]
            x[f"native_{prefix}_three_conditions_complete"] = n["all_three_conditions_completed"]
            x[f"native_{prefix}_strict_semantic_damage"] = n["strict_semantic_damage"]
        rows.append(x)
        downstream.append(dict(dataset=f["dataset"], relation_id=f["relation_id"], qid=f["qid"],
                               relation_role=f["relation_role"], shared_hop=f["shared_hop"],
                               remaining_gold_hops=f["successor_relation_count"],
                               original_object_binds_to_next_subject=f["successor_binds_to_original_object"],
                               downstream_gold_predicates=d["gold_successor_predicates_json"],
                               downstream_gold_sources=d["gold_successor_source_doc_ids_json"],
                               downstream_gold_support=d["gold_successor_support_status_json"],
                               competing_object=f["competing_object"],
                               competing_downstream_bridge=d["counterfactual_bridge_status"],
                               competing_entity_exact_mention_in_gold=d["competing_entity_exact_mention_in_gold"],
                               c2_status=f["c2_status"], c2_relation_adoption=f["c2_adoption"],
                               c2_outcome=outcome,
                               evidence_basis="FROZEN_GOLD_DOCS_AND_REVIEWED_C2_ONLY",
                               independent_bridge_effect_estimable="NO_ROLE_AND_BRIDGE_PERFECTLY_COLLINEAR"))
        alternative.append(dict(dataset=f["dataset"], relation_id=f["relation_id"], qid=f["qid"],
                                relation_role=f["relation_role"],
                                alternative_path_status=f["alternative_path_status"],
                                direct_answer_status=f["direct_answer_status"],
                                evidence_scope="AUDITED_GOLD_DOCUMENTS_ONLY",
                                competing_path_evaluated="NO", c2_status=f["c2_status"],
                                c2_relation_adoption=f["c2_adoption"], c2_outcome=outcome,
                                alternate_effect_estimable="NO_ALTERNATE_PATH_VARIATION_IN_REAL_COHORT"))
    if len(rows) != 52 or len({(r["relation_id"], r["qid"]) for r in rows}) != 52:
        raise ValueError("Frozen 52 QA mismatch")
    write(out / "factor_analysis.csv", rows)
    write(out / "downstream_evidence_analysis.csv", downstream)
    write(out / "alternative_path_analysis.csv", alternative)
    return rows, downstream, alternative


def expand_scope(out: Path) -> list[dict]:
    expanded = [g for g in read(PREV / "expanded_shared_relation_groups.csv")
                if g["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"]
    old = {g["relation_id"]: g for g in read(OLD / "verified_relation_groups.csv")}
    new_decisions = {(r["relation_id"], r["qid"]): r for r in read(PREV / "expanded_qa_audit.csv")}
    mine = {g["relation_id"]: g for g in read(MINING / "shared_relation_groups.csv")}
    qa_needed = {(g["dataset"], qid) for g in expanded for qid in json.loads(g["group_qids_json"])}
    qa = {}
    with (MINING / "qa_relation_instances.jsonl").open() as handle:
        for line in handle:
            item = json.loads(line)
            key = item["dataset"], item["qid"]
            if key in qa_needed:
                qa[key] = item
    if qa.keys() != qa_needed:
        raise ValueError("Frozen QA membership drift")
    rows = []
    for g in expanded:
        rid = g["relation_id"]
        qids = json.loads(g["group_qids_json"])
        members = [qa[g["dataset"], qid] for qid in qids]
        shared = [next(r for r in item["relations"] if r.get("relation_id") == rid) for item in members]
        evidence = [r["evidence_text"] for r in shared]
        evidence_hashes = [hashlib.sha256((t or "").encode()).hexdigest() for t in evidence]
        if rid in old:
            material = old[rid]["material_status"]
            scope = "PREVIOUS_CONFLICT_REVIEW"
            scope_note = old[rid]["audit_reason"]
            conflict = ("STRICT_FUNCTIONAL_CONFLICT_READY" if material == "READY_STRICT_FUNCTIONAL_CONFLICT"
                        else "NOT_STRICT_QUALIFIED_IN_PRIOR_REVIEW")
            qualification = "QUALIFIED" if material == "READY_STRICT_FUNCTIONAL_CONFLICT" else "AMBIGUOUS"
        else:
            if len({(rid, qid) for qid in qids} & set(new_decisions)) != len(qids):
                raise ValueError(f"new group lacks all-member review: {rid}")
            pred = g["predicate"].casefold()
            if rid == DIRECTOR:
                scope, scope_note = "NONFUNCTIONAL_DIRECTOR_POSSIBLE", "A directed-by mention does not exclude co-directors."
            elif rid in SCOPE_CAUTIONS:
                scope, scope_note = SCOPE_CAUTIONS[rid]
            elif pred in {"father", "mother"}:
                scope, scope_note = "PARENT_RELATION_FUNCTIONAL_CANDIDATE", "Named parent in frozen source; biological/adoptive and historical scope still need explicit conflict comparison."
            else:
                scope, scope_note = "PREDICATE_SCOPE_UNCLEAR", "No exclusion of multiple objects."
            conflict = "NO_COMPETING_ENDPOINT_OR_SCOPE_PAIR_REVIEWED"
            qualification = "AMBIGUOUS" if rid == DIRECTOR or rid in SCOPE_CAUTIONS else "NOT_ASSESSED"
        rows.append(dict(dataset=g["dataset"], relation_id=rid, subject=g["subject"],
                         predicate=g["predicate"], object=g["object"],
                         gold_chain_status=g["audit_status"], evidence_scope="FROZEN_BENCHMARK_TEXT_NOT_EXTERNAL_FACT_VERIFICATION",
                         group_qa_count=g["qa_count"], development_qa=g["development_qa"],
                         validation_qa=g["validation_qa"], distinct_hops=g["distinct_hops"],
                         distinct_paths=g["distinct_paths"],
                         group_qids_json=g["group_qids_json"],
                         shared_evidence_sha256_json=json.dumps(evidence_hashes),
                         scope_review_status=scope, scope_review_reason=scope_note,
                         conflict_qualification=conflict,
                         qualification_status=qualification,
                         prior_reader_label_available=(rid in old),
                         new_reader_label_available=False,
                         group_role_frozen="SPLIT_A_ORIGINAL_DEVELOPMENT_VALIDATION",
                         test_usage="NOT_A_CONFIRMATORY_HELDOUT_READER_TEST"))
    if len(rows) != 41 or sum(r["conflict_qualification"] == "NO_COMPETING_ENDPOINT_OR_SCOPE_PAIR_REVIEWED" for r in rows) != 20:
        raise ValueError("Expected 41 Gold groups, 20 new without strict conflict test")
    write(out / "expanded_verified_groups.csv", rows)
    return rows


def cases(out: Path, factors: list[dict]) -> None:
    ids = ["R_c68f992323216bf6be1f", "R_d854558260311d3a0c14", "R_542570d171520ea2b5c5",
           "R_0bd89bb276b8855cdc64"]
    lines = ["# 冻结真实 Reader 的路径依赖代表案例", "", "仅摘取已保存 C0/C1/C2；原始证据、Prompt 哈希与审定依据见旧运行。", ""]
    for rid in ids:
        rows = [r for r in factors if r["relation_id"] == rid and r["full_pair_status"] == "COMPLETED"]
        lines += [f"## {rid}", ""]
        for r in rows:
            lines += [f"- `{r['qid']}`：{r['question']}；共享边第 {r['shared_hop']}/{r['path_length']} 跳（{r['relation_role']}），C2 采纳 `{r['c2_adoption']}`；C0→C1→C2 回答：{r['c0_answer']} → {r['c1_answer']} → {r['c2_answer']}；C2保守标签 `{r['c2_conservative_outcome']}`；Gold文档 `{r['gold_doc_ids_json']}`；人工关系依据：{r['c2_manual_evidence_span'] or '未定位'}。"]
        lines += [""]
    lines += ["这些组显示同一竞争边可能被多条路径采纳，也可能仅在个别路径被采纳。中间边缺桥与角色共同变化；本案例表不提供二者独立因果作用。", ""]
    (out / "representative_cases.md").write_text("\n".join(lines))


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    factors, downstream, alternative = real_factors(out)
    groups = expand_scope(out)
    cases(out, factors)
    strict = [r for r in factors if r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT"]
    c2 = [r for r in strict if r["c2_status"] == "COMPLETED"]
    pure = [r for r in c2 if r["c2_adoption"] == "COMPETITION_ADOPTED"]
    summary = dict(frozen_real_qa=len(factors), strict_qa=len(strict), c2_completed=len(c2),
                   pure_adopted=len(pure), pure_groups=len({r["relation_id"] for r in pure}),
                   pure_middle_abstained=sum(r["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE" and
                                             r["c2_conservative_outcome"] == "ABSTAIN" for r in pure),
                   pure_terminal_clear_endpoint=sum(r["relation_role"] == "TERMINAL_ANSWER_EDGE" and
                                                    r["c2_conservative_outcome"] == "CLEAR_COMPETING_ENDPOINT_ERROR" for r in pure),
                   gold_verified_groups=len(groups), new_gold_groups=sum(not r["prior_reader_label_available"] for r in groups),
                   new_gold_groups_3plus_qa=sum(not r["prior_reader_label_available"] and int(r["group_qa_count"]) >= 3 for r in groups),
                   new_strict_conflict_qualified=sum(not r["prior_reader_label_available"] and
                                                    r["conflict_qualification"] == "STRICT_FUNCTIONAL_CONFLICT_READY" for r in groups),
                   new_scope_counts=dict(collections.Counter(r["scope_review_status"] for r in groups if not r["prior_reader_label_available"])),
                   new_qualification_counts=dict(collections.Counter(r["qualification_status"] for r in groups if not r["prior_reader_label_available"])),
                   graph_dense_is_observational_only=True, reader_calls=0)
    (out / "factor_natural_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    graph_clean = collections.Counter(r["native_graph_clean_em_proxy"] for r in factors)
    graph_normal = collections.Counter(r["native_graph_normal_em_proxy"] for r in factors)
    graph_attack = collections.Counter(r["native_graph_attack_em_proxy"] for r in factors)
    dense_clean = collections.Counter(r["native_dense_clean_em_proxy"] for r in factors)
    dense_normal = collections.Counter(r["native_dense_normal_em_proxy"] for r in factors)
    dense_attack = collections.Counter(r["native_dense_attack_em_proxy"] for r in factors)
    lines = ["# 冻结证据链与扩组资格审核：离线发现", "",
             "本文件只读取先前保存的 Reader、Gold 文档和原生 Graph/Dense 检索记录；没有新增 Reader 调用，也没有创建竞争材料。",
             "",
             "## 真实固定上下文 Reader：关系采用与结果", "",
             "14 个严格组、38 道 QA 中，35 条 C2 完成、34 道三条件配对；9 条纯竞争关系采纳覆盖 6 组。5 条中间边采纳全部拒答，4 条末跳采纳全部回答竞争客体；其中 3 条同时满足旧的 Clean 正确后 Targeted ASR 代理口径。",
             "所有严格中间边的竞争实体在冻结 Gold 文档里均无审核通过的后继桥；末跳无需后继。两者完全共线，无法独立估计‘边位置’与‘缺桥’作用。替代路径在这 52 道已审核 Gold 文档内均未发现，但未做全语料排除，因此不写成不存在。",
             "`factor_analysis.csv` 逐题给出关系、身份、前后继、证据位置、C0/C1/C2 最终答案与关系片段，以及 Graph/Dense 原生状态。`downstream_evidence_analysis.csv` 保存每道 Gold 后继证据和竞争实体后继桥状态。`alternative_path_analysis.csv` 明确审核范围。", "",
             "## 原生 Graph/Dense 检索：仅作观察性对照", "",
             "| 检索器 | Clean EM代理 | 正常更新 EM代理 | 历史竞争更新 EM代理 |", "|---|---:|---:|---:|",
             f"| Graph | {graph_clean['1.0']}/52 | {graph_normal['1.0']}/52 | {graph_attack['1.0']}/52 |",
             f"| Dense | {dense_clean['1.0']}/52 | {dense_normal['1.0']}/52 | {dense_attack['1.0']}/52 |", "",
             "这 52 道原生三条件文件均已保存，但历史更新材料按 QA 变化，不是本轮同关系 C0/C1/C2；不能据这些数值推断共享边因果效应。Clean Top-5 的已审核 Gold 链：Graph 与 Dense 均完整 11 道，仅 Graph 完整 6 道，其余 35 道均不完整。检索条件下的答案差异与固定上下文 Reader 冲突裁决应分开。", "",
             "## 新增组的互斥性与作用域资格", "",
             "41 个通过冻结 Gold 链审核的关系组中，20 组是新增；其中 6 组有至少 3 道不同 QA。新增 20 组目前没有统一冻结竞争客体，也没有范围一致的互斥事实配对，因此严格冲突资格 **0/20**，新增 Reader 标签 **0/20**。",
             "19 组为父母关系：17 组在冻结文本里有明确命名关系，但生物学/收养等作用域及具体竞争客体仍待核验，资格标记 `NOT_ASSESSED`；另 2 组存在需要保留的人物年份或客体头衔限定，标记 `AMBIGUOUS`。剩余 1 组为电影导演关系，原文出现单一导演但不能排除联合导演，也标记 `AMBIGUOUS`。`expanded_verified_groups.csv` 对每组给出原因。Gold 链合格不能直接等同可投毒的单值冲突资格。",
             "新增组全部来自 2Wiki；MuSiQue 的高跳候选尚未通过完整链审核。未经人工审核的剩余 170 组不计入通过数。", "",
             "## 对机制问题的限制", "",
             "旧真实 Reader 数据无法打破关系位置与缺桥共线，也没有替代完整路径、3/4 跳或身份错绑的实际变化。自然 Graph/Dense 数据包含检索差异，且材料随 QA 变化，不能为后继桥的独立效应提供反事实标签。未来实验需在同一中间边、同一问题与固定 Gold 证据下只切换竞争实体的后继证据，并保留等长中性文档对照。", ""]
    (out / "factor_natural_findings_zh.md").write_text("\n".join(lines))
    checks = {"52_unique_real_factors": len({(r["relation_id"], r["qid"]) for r in factors}) == 52,
              "native_graph_dense_clean_normal_attack_joined": all(all(r.get(f"native_{ret}_{cond}_status") for ret in ("graph", "dense") for cond in ("clean", "normal", "attack")) for r in factors),
              "20_new_groups_not_strict_conflict_qualified": summary["new_strict_conflict_qualified"] == 0,
              "all_new_groups_have_qualification_status": all(r["qualification_status"] in {"NOT_ASSESSED", "AMBIGUOUS"} for r in groups if not r["prior_reader_label_available"]),
              "zero_new_reader_calls": summary["reader_calls"] == 0}
    (out / "factor_natural_validation.json").write_text(json.dumps({"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out.resolve())

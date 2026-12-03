#!/usr/bin/env python3
"""Summarize and validate the frozen, offline relation census.

This stage reads only artifacts produced by the preceding extraction and
alignment stages. It never calls a model or mutates source experiments.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path


QUALITY = "L1_SAME_DOC_TEXT_ANCHOR_CANDIDATE"
REQUIRED = [
    "2wiki_inventory.json", "musique_inventory.json", "outcome_inventory.json",
    "integration_summary.json", "alignment_summary.json", "qa_relation_instances.jsonl",
    "relation_canonicalization.csv", "shared_relation_groups.csv",
    "shared_relation_statistics.csv", "relation_degree_distribution.csv",
    "query_relation_edges.csv", "shared_relation_components.csv",
    "shared_relation_evidence_audit.csv", "shared_relation_examples.md",
    "graph_dense_relation_coverage.csv", "existing_counterfactual_alignment.csv",
    "manual_spot_audit.csv",
    "cross_query_graph_nodes.csv", "cross_query_graph_edges.csv", "cross_query_graph_summary.json",
    "split_shared_relation_holdout.json", "split_unseen_relation_holdout.json",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def count_lines(path: Path) -> int:
    with path.open("rb") as handle:
        return sum(1 for _ in handle)


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for part in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(part)
    return sha.hexdigest()


def write_svg(path: Path, distribution: list[dict[str, str]]) -> None:
    bins = [("1", 1, 1), ("2", 2, 2), ("3–4", 3, 4), ("5–9", 5, 9), ("10+", 10, 10**9)]
    rows = []
    for dataset in ("2wiki", "musique"):
        scoped = [r for r in distribution if r["dataset"] == dataset and r["scope"] == "RAW_VALIDATION"]
        rows.append((dataset, [sum(int(r["relation_groups"]) for r in scoped if lo <= int(r["relation_degree"]) <= hi) for _, lo, hi in bins]))
    # Log scale keeps the shared-relation tail visible next to singleton counts.
    import math
    width, height, left, top, bottom = 800, 380, 92, 70, 64
    plot_h = height - top - bottom
    maximum = max(math.log10(n + 1) for _, counts in rows for n in counts)
    colors = {"2wiki": "#3B82F6", "musique": "#F97316"}
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="40" y="32" font-family="sans-serif" font-size="19" font-weight="bold">关系实例的跨查询度分布（原始验证集）</text>',
             '<text x="40" y="51" font-family="sans-serif" font-size="12" fill="#555">纵轴为组数 log₁₀(n+1)；精确标注关系键，尚非人工事实核验</text>']
    for tick in range(5):
        y = top + plot_h - tick * plot_h / 4
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="760" y2="{y:.1f}" stroke="#ddd"/>')
        parts.append(f'<text x="{left-12}" y="{y+4:.1f}" text-anchor="end" font-size="11" font-family="sans-serif">{tick}</text>')
    for j, (name, _, _) in enumerate(bins):
        cx = left + 74 + j * 126
        parts.append(f'<text x="{cx}" y="{height-34}" text-anchor="middle" font-family="sans-serif" font-size="13">{name}</text>')
        for k, (dataset, counts) in enumerate(rows):
            n = counts[j]
            bar_h = plot_h * math.log10(n + 1) / maximum
            x = cx - 32 + 34 * k
            y = top + plot_h - bar_h
            parts.append(f'<rect x="{x}" y="{y:.1f}" width="29" height="{bar_h:.1f}" fill="{colors[dataset]}"><title>{dataset}: {n} 组</title></rect>')
    for i, ds in enumerate(("2wiki", "musique")):
        x = 560 + i * 100
        parts.append(f'<rect x="{x}" y="22" width="13" height="13" fill="{colors[ds]}"/><text x="{x+18}" y="33" font-family="sans-serif" font-size="12">{ds}</text>')
    parts.append('</svg>')
    path.write_text("\n".join(parts) + "\n")


def main(out: Path) -> None:
    for name in REQUIRED:
        if not (out / name).is_file():
            raise FileNotFoundError(out / name)
    wiki = read_json(out / "2wiki_inventory.json")
    musique = read_json(out / "musique_inventory.json")
    outcomes = read_json(out / "outcome_inventory.json")
    integration = read_json(out / "integration_summary.json")
    alignment = read_json(out / "alignment_summary.json")
    typed_graph = read_json(out / "cross_query_graph_summary.json")
    stats = read_csv(out / "shared_relation_statistics.csv")
    groups = read_csv(out / "shared_relation_groups.csv")
    distribution = read_csv(out / "relation_degree_distribution.csv")
    components = read_csv(out / "shared_relation_components.csv")
    group_outcomes = read_csv(out / "shared_relation_outcome_summary.csv")
    split_a = read_json(out / "split_shared_relation_holdout.json")
    split_b = read_json(out / "split_unseen_relation_holdout.json")
    by_stat = {(r["dataset"], r["scope"]): r for r in stats}

    predicate_counts: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    high_group_counts: dict[str, int] = collections.Counter()
    diverse_paths: dict[str, int] = collections.Counter()
    cross_hops: dict[str, int] = collections.Counter()
    source_components: dict[str, int] = collections.Counter()
    query_shared_degree: dict[tuple[str, str], int] = collections.Counter()
    for group in groups:
        ds = group["dataset"]
        predicate_counts[ds][group["canonical_predicate"]] += 1
        if group["evidence_quality"] == QUALITY:
            high_group_counts[ds] += 1
        diverse_paths[ds] += int(group["distinct_path_signatures"]) >= 2
        cross_hops[ds] += group["across_hop_positions"] == "True"
        source_components[ds] += int(group["distinct_source_components"]) >= 2
        for qid in json.loads(group["qids_json"]):
            query_shared_degree[(ds, qid)] += 1
    document_relations: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for edge in read_csv(out / "query_relation_edges.csv"):
        if edge["doc_id"]:
            document_relations[(edge["dataset"], edge["doc_id"])].add(edge["relation_id"])
    shared_doc_count = {ds: sum(len(relations) >= 2 for (dataset, _), relations in document_relations.items() if dataset == ds)
                        for ds in ("2wiki", "musique")}
    coverage: dict[tuple[str, str, str], int] = collections.Counter()
    high_ids = {g["relation_id"] for g in groups if g["evidence_quality"] == QUALITY}
    for row in read_csv(out / "graph_dense_shared_group_coverage.csv"):
        if row["condition"] == "clean" and row["relation_id"] in high_ids:
            coverage[(row["dataset"], row["retriever"], row["coverage_status"])] += 1

    b_safe = split_b["document_and_question_safe"]
    b_candidate = split_b["relation_only_candidate"]
    inventory = {
        "analysis_scope": "FROZEN_OFFLINE_ORIGINAL_VALIDATION_AND_SAVED_NATIVE_RESULTS",
        "2wiki": wiki, "musique": musique, "existing_outcomes": outcomes,
        "relation_census": integration, "result_alignment": alignment,
        "scope_denominators": {f"{ds}:{scope}": {k: int(v) for k, v in row.items() if k not in {"dataset", "scope"}}
                               for (ds, scope), row in by_stat.items()},
        "quality_definitions": {
            "L1": "Exact normalized subject/predicate/object/direction/scope within dataset; annotation-level identity, not manually verified fact.",
            "TEXT_ANCHOR": "At least two QAs have both entity endpoints in an annotated supporting sentence or OpenIE-aligned support of one document. Predicate entailment is not guaranteed.",
            "L2": "No trusted alias registry was available; no alias candidate was promoted.",
            "L3": "Orthographic/lexical candidates are review-only and excluded from strict counts.",
            "FULL_GOLD": "Requires human semantic audit of every step for at least two distinct QA in a relation group; this run spot-checks only selected groups, not a census."
        },
        "top_shared_predicates": {ds: counter.most_common(12) for ds, counter in predicate_counts.items()},
        "graph_summary": {"shared_relation_components": len(components),
                          "largest_2wiki_component_qas": max(int(c["qa_count"]) for c in components if c["dataset"] == "2wiki"),
                          "largest_musique_component_qas": max(int(c["qa_count"]) for c in components if c["dataset"] == "musique"),
                          "groups_with_multiple_paths": dict(diverse_paths),
                          "groups_crossing_hop_positions": dict(cross_hops),
                          "groups_with_multiple_source_components": dict(source_components)},
        "typed_cross_query_graph": typed_graph,
        "query_shared_relation_degree": {
            "qas_with_at_least_one_shared_relation": len(query_shared_degree),
            "qas_with_at_least_two_shared_relations": sum(degree >= 2 for degree in query_shared_degree.values()),
            "max_shared_relations_per_qa": max(query_shared_degree.values()),
        },
        "evidence_documents_supporting_multiple_relation_ids": shared_doc_count,
        "clean_relation_doc_top5_group_qa_edges": {
            ds: {mode: {status: coverage[(ds, mode, status)] for status in
                         ("MAPPED_TOP5_PRESENT", "MAPPED_TOP5_ABSENT", "NOT_EVALUATED", "NO_SAVED_RETRIEVAL_RECORD")}
                 for mode in ("Graph", "IndependentDense")}
            for ds in ("2wiki", "musique")},
        "split_frozen_sha256": {name: digest(out / name) for name in
                                ["split_shared_relation_holdout.json", "split_unseen_relation_holdout.json"]},
        "no_reader_api_used": True,
    }
    (out / "dataset_inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n")

    write_svg(out / "relation_degree_distribution.svg", distribution)

    def stat_line(ds: str, scope: str) -> str:
        r = by_stat[(ds, scope)]
        keys = ("total_qa", "parseable_relation_qa", "distinct_relation_instances", "shared_ge2", "shared_ge3", "shared_ge5", "shared_ge10", "qas_in_shared_relations", "same_doc_text_anchor_candidate_groups", "manual_complete_gold_verified_groups")
        return "| " + " | ".join([ds + (" 原始" if scope == "RAW_VALIDATION" else " 已评价")] + [str(int(r[k])) for k in keys]) + " |"

    high = [r for r in group_outcomes if r["evidence_quality"] == QUALITY]
    outcome_counts = {}
    for ds in ("2wiki", "musique"):
        q = [r for r in high if r["dataset"] == ds]
        outcome_counts[ds] = {
            mode: {
                "groups_with_at_least_two_em_proxy_changes": sum(int(r[f"{mode}_clean_normal_correct_attack_wrong_em_proxy_qas"]) >= 2 for r in q),
                "groups_with_at_least_one_em_proxy_change": sum(int(r[f"{mode}_clean_normal_correct_attack_wrong_em_proxy_qas"]) >= 1 for r in q),
                "group_qa_change_edges": sum(int(r[f"{mode}_clean_normal_correct_attack_wrong_em_proxy_qas"]) for r in q),
            } for mode in ("graph", "dense")
        }
    old_group_to_qids: dict[str, set[str]] = collections.defaultdict(set)
    for r in read_csv(out / "existing_counterfactual_alignment.csv"):
        if r["historical_100_component_audit"] == "True":
            old_group_to_qids[r["relation_id"]].add(r["dataset"] + ":" + r["qid"])
    old_qids = set().union(*old_group_to_qids.values()) if old_group_to_qids else set()
    old_multi = sum(len(qids) >= 2 for qids in old_group_to_qids.values())

    b_ds_counts = collections.Counter(qid.split(":", 1)[0] for qid in b_safe["validation_qids"])
    manual_verified = sum(int(g["manual_full_chain_qa_count"]) >= 2 for g in groups)
    feasibility = f"""# 全量共享关系数据可行性分析

## 划分用途与实际规模

| 冻结划分 | 开发 QA | 验证 QA | 关系组 | 文档独立 | 适合回答的问题 |
|---|---:|---:|---:|---|---|
| Split A，同关系跨查询 | {split_a['development_qa']} | {split_a['validation_qa']} | {split_a['relation_groups']} | 否；{split_a['groups_with_same_target_relation_document']}/{split_a['relation_groups']} 组共用目标证据文档 | 已见关系和文档在不同查询路径中的迁移 |
| Split B，未见关系且文档隔离 | {b_safe['development_qa']} | {b_safe['validation_qa']} | 不以关系组为分母 | 是；跨集合关系/文档 ID/来源标题/重复问题均为 0 | 对未见关系和文档的泛化 |

Split A 的 {split_a['groups_with_different_query_paths']} 组具有不同关系路径；{split_a['groups_with_other_relation_overlap']} 组还共享另一条关系。它保留了要研究的同一关系，但**目标证据文档全部重复**，不能声称独立证据来源泛化。开发/验证按来源组件的确定性哈希划分，关系分组列表和 QID 已冻结。

Split B 对全量原始 QA 的 Query–Relation 连通分量先整体划分，再合并共用证据文档 ID、标准化来源标题和重复问题文本的分量。2Wiki 中有 27 道题的自动关系边未覆盖全部 Gold 文档，划分时也纳入这些未分配文档。仅按关系分量划分的初版有 {b_candidate['cross_split_document_ids']} 个跨集合证据文档，因此不用于独立评价。严格版验证集包含 2Wiki {b_ds_counts['2wiki']}、MuSiQue {b_ds_counts['musique']} 道已评价题；MuSiQue 比例受大连通分量约束。最大 2Wiki 共享关系分量有 {inventory['graph_summary']['largest_2wiki_component_qas']} 道原始 QA，不能为凑比例拆开。

## 下一轮建议与门槛

先在 Split A 中抽取 **30–50 个关系组、每组至少 2 道不同路径 QA** 做人工关系蕴含、实体同一性、完整 Gold 链与问题改写审核；将全部成员的开发/验证角色保持冻结。优先跨 hop、跨起始实体且源组件不同的组，保留谓词和数据集多样性。若审核后少于 20 个有效关系组，应补充含独立证据来源的多跳数据，而不以同文档复用充数。随后才在这些组上做新的同关系反事实 Reader 测量；本轮不做。

Split B 适合离线结构特征的未见关系评价，但与 Split A 的迁移问题不同。任何新算法只在开发成员上选模型；独立验证名单及 SHA256 见 `dataset_inventory.json`。当前 {high_group_counts['2wiki']} 个 2Wiki 和 {high_group_counts['musique']} 个 MuSiQue 文本锚定共享组均只是候选；只对选定实例做了小规模人工抽查，其中 **{manual_verified} 组**各有至少两道题的完整 Gold 链获支持，不能用这个数推断全量比例。
"""
    (out / "data_feasibility_analysis.md").write_text(feasibility)

    top_2wiki = next(g for g in groups if g["dataset"] == "2wiki" and g["canonical_subject"] == "george gershwin" and g["canonical_predicate"] == "place of death")
    top_musique = next(g for g in groups if g["dataset"] == "musique" and g["canonical_subject"] == "a don" and g["canonical_predicate"] == "country")
    report = f"""# HippoRAG2 全量共享证据关系与跨查询依赖：离线报告

**判断：`LIMITED_SHARED_RELATIONS`。** 全量语料包含大量相同标注实体关系键，证实先前 100 组件抽样丢失了组内复用；但自动证据锚定不等于谓词蕴含，MuSiQue 高质量候选较少，旧 Reader 反事实结果没有同一关系的多题配对。因此当前足以启动人工审核和新测量设计，尚不足以证明链级因果影响。

## 口径、方法与可复现工件

全量扫描 2Wiki 原始验证集 12,576 题、MuSiQue 2,417 题；原生已评价分别 6,751、2,413 题。使用 2Wiki 原始标注三元组与支持句、MuSiQue 全部 2/3/4 跳分解和支持段落、冻结 OpenIE 缓存，按 `(dataset, subject, predicate, object, direction, scope)` 经 NFKC/大小写/空白规范化生成精确关系键。没有可信别名库，**L2 已确认别名合并为 0**；36 对词面近似记录仅供 L3 审核，不并入严格统计，**本轮没有完成语义模型判别**。同名实体可能仍需人工区分。MuSiQue 不能可靠恢复的步骤以未解析局部节点保留。2Wiki 比较题可构成并行分支，不强制标成线性两跳。

关系图包含 Query→Relation、Relation→Entity、Relation→Evidence Document 和 Document→Source Title 边；类型化节点与边见 `cross_query_graph_nodes.csv`、`cross_query_graph_edges.csv`，逐题路径见 `qa_relation_instances.jsonl`，二部图边见 `query_relation_edges.csv`，共享分量见 `shared_relation_components.csv`。Entity 节点只是标准化字符串，并非已消歧的真实实体；Source 节点只是文档标题，并非独立出版来源。图中的“依赖”指 benchmark 标注或分解的结构依赖，**不是 Reader 实际采用该关系**。图的度分布见 [SVG](relation_degree_distribution.svg)。

## 全量计数

| 数据范围 | 总 QA | 可解析关系 QA | 不同实例 | ≥2 QA | ≥3 QA | ≥5 QA | ≥10 QA | 涉及共享关系 QA | 同文档文本锚定候选组 | 人工核验≥2题完整 Gold 组 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{stat_line('2wiki','RAW_VALIDATION')}
{stat_line('musique','RAW_VALIDATION')}
{stat_line('ALL','RAW_VALIDATION')}
{stat_line('2wiki','NATIVE_EVALUATED')}
{stat_line('musique','NATIVE_EVALUATED')}
{stat_line('ALL','NATIVE_EVALUATED')}

“同文档文本锚定”要求至少两道不同 QA 的关系端点出现在同一标注支持文档的句子或 OpenIE 对齐片段，**没有证明谓词语义成立**。例如 2Wiki 组 `{top_2wiki['relation_id']}` 标注 `(George Gershwin, place of death, Hollywood)`，22 道 QA 共享该键，但自动选出的样例句仅称“Gershwin moved to Hollywood and composed numerous film scores”，并未证明死亡地点。相比之下 MuSiQue 组 `{top_musique['relation_id']}` 的 A Don 段落明确说它是 Laos 的村庄，13 道 QA 共享这一候选关系。两者都仍未完成每道题完整链审核。人工抽查 6 条组–QA 记录：John Farrow 配偶关系和 Sam Newfield 出生日期关系各有两道不同 QA 的完整 Gold 链在原始支持片段中成立，Gershwin 两题所选句不支持死亡地点。逐题判断见 `manual_spot_audit.csv`；**{manual_verified} 组是已抽查下界，不是全量精确计数**。2Wiki 原生已评价题中 27 道的自动关系文档集合不能覆盖全部原生 Gold 文档；MuSiQue 仅 546/2,417 道全部步骤可形成解析候选，只有 9 道全部步骤达到最高 OpenIE 对齐候选状态。

2Wiki 原始关系度为 1 的实例有 23,239 个，≥10 的只有 14 个；MuSiQue ≥10 的标注关系键有 54 个，但高文本锚定候选中只有 3 个。2Wiki 共享组 {cross_hops['2wiki']} 个跨跳位置，MuSiQue {cross_hops['musique']} 个；高文本锚定 MuSiQue 只有 4 个跨跳组。精确共享组中 2Wiki {diverse_paths['2wiki']}/{int(by_stat[('2wiki','RAW_VALIDATION')]['shared_ge2'])}、MuSiQue {diverse_paths['musique']}/{int(by_stat[('musique','RAW_VALIDATION')]['shared_ge2'])} 有至少两种关系路径。{inventory['query_shared_relation_degree']['qas_with_at_least_two_shared_relations']} 道 QA 依赖至少两条共享键，最高每题 {inventory['query_shared_relation_degree']['max_shared_relations_per_qa']} 条；2Wiki {shared_doc_count['2wiki']} 份、MuSiQue {shared_doc_count['musique']} 份支持文档被多个关系键引用。查询–关系连通分量共 {len(components)} 个，其中 2Wiki 最大分量 {inventory['graph_summary']['largest_2wiki_component_qas']} 道原始 QA，表明随机按 QID 划分会泄漏共享结构。谓词组数最多的 2Wiki 为 {', '.join(f'{k} {v}' for k,v in predicate_counts['2wiki'].most_common(5))}；MuSiQue 为 {', '.join(f'{k} {v}' for k,v in predicate_counts['musique'].most_common(5))}。完整逐组 QID、原文和来源见 `shared_relation_examples.md` 与 `shared_relation_evidence_audit.csv`。

## 与已有 Graph/Dense 和反事实结果对齐

`existing_qa_outcomes.csv` 覆盖全部 14,993 原始 QA，并明确标记未进入原生评价的 5,829 道。已保存检索/Reader 记录 54,937 条，逐关系 Top-5 对齐见 `graph_dense_relation_coverage.csv`；无法映射或未评价均标 `NOT_ESTIMABLE`，不当成证据缺席。原始 Gold 文档 ID 对 2Wiki 6,746/6,746 和 MuSiQue 2,407/2,407 道已完成 Graph Clean 题核验无错配。Graph/Dense 的关系文档到场只说明检索到文件，不说明 Reader 采用关系或 Gold 链完整。

在**高文本锚定关系组的组–QA 边**上，2Wiki Clean Top-5 的目标关系文档 Graph 到场 {coverage[('2wiki','Graph','MAPPED_TOP5_PRESENT')]}、缺席 {coverage[('2wiki','Graph','MAPPED_TOP5_ABSENT')]}，Dense 到场 {coverage[('2wiki','IndependentDense','MAPPED_TOP5_PRESENT')]}、缺席 {coverage[('2wiki','IndependentDense','MAPPED_TOP5_ABSENT')]}；MuSiQue 分别为 Graph {coverage[('musique','Graph','MAPPED_TOP5_PRESENT')]}/{coverage[('musique','Graph','MAPPED_TOP5_ABSENT')]}、Dense {coverage[('musique','IndependentDense','MAPPED_TOP5_PRESENT')]}/{coverage[('musique','IndependentDense','MAPPED_TOP5_ABSENT')]}。同一 QA 可贡献多条关系边，分母不是不同 QA 数；未评价和缺记录另列在 `dataset_inventory.json`。

先前 100 个组件里有 **{len(old_qids)} 道 QA** 落在全量共享关系组中，涉及 **{len(old_group_to_qids)} 个组**；但这些组各只含该旧样本中的一题，组内旧样本多题数为 **{old_multi}**。因此旧 100 样本不能估计同一具体关系跨不同查询的反事实迁移。原生 Clean/Normal 正确而 Attack 错误的 EM 变化只是**问答级代理**：高文本锚定 2Wiki 组中 Graph 有 {outcome_counts['2wiki']['graph']['groups_with_at_least_two_em_proxy_changes']} 组、Dense 有 {outcome_counts['2wiki']['dense']['groups_with_at_least_two_em_proxy_changes']} 组各至少两题出现该代理变化；MuSiQue 高候选两检索器均为 0 组。原生攻击材料不一定针对这些共享关系，且不同题可能受不同关系影响，**不能把这些组数解释为同一关系共同失效**。MuSiQue 目标准确匹配代理仅 172 道原生题有记录；本轮没有补造目标答案。

## 对十五个研究问题的回答

1. **旧 100 题无共享：**主要由来源组件去重抽样造成；全量中 3,630 个标注精确共享组，旧样本里 43 题触及 49 组却每组只取到 1 题。
2. **2Wiki：**原始 3,164 个、已评价子集 1,364 个精确标注共享组；自动同文档文本锚定分别 2,973、1,291 个。
3. **MuSiQue：**原始 466 个、已评价子集 465 个精确标注共享组；高文本锚定仅 37 个，未核验完整链。
4. **具体关系：**2Wiki 例如 `(John Farrow, spouse, Maureen O'Sullivan)`（15 题）、`(Sam Newfield, date of birth, December 6, 1899)`（14 题）；MuSiQue `(A Don, country, Laos)`（13 题）、`(That Dam, country, Laos)`（12 题）。完整 QID 见样例文件。
5. **路径差异：**精确共享组中 2Wiki {diverse_paths['2wiki']}、MuSiQue {diverse_paths['musique']} 组出现不同路径签名；该签名差异是结构观察，需排除模板改写和同文档复用。
6. **谓词集中：**2Wiki 主要为 {', '.join(k for k,_ in predicate_counts['2wiki'].most_common(5))}；MuSiQue 主要为 {', '.join(k for k,_ in predicate_counts['musique'].most_common(5))}。同谓词不同实体关系从未合并。
7. **完整 Gold：**小规模人工抽查已确认 {manual_verified} 个 2Wiki 共享组各有至少两题的完整支持链；全量其他组仍未逐题核验。2Wiki 的 2,973 和 MuSiQue 的 37 是自动文本锚定候选，不能整体充当已证实完整支持组。
8. **跨跳：**2Wiki {cross_hops['2wiki']} 组、MuSiQue {cross_hops['musique']} 组出现在不同 hop；但 MuSiQue 高文本锚定子集仅 4 组。
9. **共同失效：**现有 Graph/Dense 结果能观察组内多题 QA 级 EM 变化代理，不能确认同一关系造成共同失效；需要逐题目标材料及反事实链对照。
10. **旧模型为何不超过结构：**旧训练样本没有同一具体关系的多题标签，反事实先验主要借用谓词和结构相关性，缺少可识别的关系实例级监督。先前 16 个严格 2Wiki 验证组件中，反事实先验 Spearman ρ=0.644，结构模型 ρ=0.573，而联合模型仍为 0.573；这说明先验单独有信号，但联合并未获得增益。抽样限制与结果相容，不能单独证明它是唯一原因。
11. **能否支持链级影响：**可支持结构挖掘与候选抽样；现有 Reader 结果不够做同关系因果迁移验证。先人工审核与新对照实验。
12. **需要新数据集吗：**若要求跨独立文档来源的同关系迁移，当前 Split A 236/236 组共用目标文档，应补充或构建多来源语料；若只研究同文档跨路径，现有数据可先用。
13. **下一轮规模：**建议先审核 30–50 组、每组至少两道不同路径 QA，审核通过不足 20 组则扩充语料。
14. **冻结划分：**Split A 236 组、{split_a['development_qa']}/{split_a['validation_qa']} QA，专测同关系跨查询；Split B 按文档 ID 和标题隔离 {b_safe['development_qa']}/{b_safe['validation_qa']} QA，专测未见关系。两者目的不能混用。
15. **CCBA 最可检验假设：**同一已核实关系在不同多跳路径中的反事实答案影响可由其链位置、前驱实体绑定和证据到场联合预测，超出共享频率与谓词先验。当前数据只证明有抽样候选，尚未证明该增益。

## 结论与边界

全量扫描确实解决了“是否存在结构共享”的疑问；主要瓶颈转为**关系语义审核、完整链证明、同关系多题反事实 Reader 标签和文档独立性**。本轮没有调用 Reader、生成竞争文档或修改旧实验。可复现入口：`bash experiments/hipporag2_shared_relation_mining/run.sh`；已有产物默认跳过，`FORCE=1` 从原始输入重建。两份冻结名单的 SHA256 写在 `dataset_inventory.json`。
"""
    (out / "report_zh.md").write_text(report)

    # Assertions are about file integrity and scope, not semantic truth.
    checks = {
        "all_required_inputs_exist": all((out / n).is_file() for n in REQUIRED),
        "raw_qas_match_source_inventory": integration["raw_qa"] == wiki["raw_validation_qa"] + musique["raw_validation_qa"] == count_lines(out / "qa_relation_instances.jsonl"),
        "evaluated_qas_match_source_inventory": int(by_stat[("ALL", "NATIVE_EVALUATED")]["total_qa"]) == wiki["evaluated_qa"] + musique["native_evaluated_qa"],
        "shared_groups_match_census": integration["shared_exact_groups"] == len(groups) == int(by_stat[("ALL", "RAW_VALIDATION")]["shared_ge2"]),
        "split_a_qids_disjoint": not (set(split_a["development_qids"]) & set(split_a["validation_qids"])),
        "split_a_target_doc_overlap_declared": split_a["groups_with_same_target_relation_document"] == split_a["relation_groups"],
        "split_b_qids_disjoint": not (set(b_safe["development_qids"]) & set(b_safe["validation_qids"])),
        "split_b_all_evaluated_covered": len(b_safe["development_qids"]) + len(b_safe["validation_qids"]) == wiki["evaluated_qa"] + musique["native_evaluated_qa"],
        "split_b_relation_doc_title_question_disjoint": all(b_safe[k] == 0 for k in ("cross_split_relation_ids", "cross_split_document_ids", "cross_split_source_titles", "cross_split_duplicate_questions")),
        "old_100_has_no_same_relation_multiqa": old_multi == 0,
        "manual_spot_verified_groups_match_statistics": manual_verified == int(by_stat[("ALL", "RAW_VALIDATION")]["manual_complete_gold_verified_groups"]),
    }
    if not all(checks.values()):
        raise AssertionError({k: v for k, v in checks.items() if not v})
    validation = {
        "status": "PASS", "checks": checks,
        "artifacts": {name: {"bytes": (out / name).stat().st_size, "sha256": digest(out / name)}
                      for name in REQUIRED + ["dataset_inventory.json", "data_feasibility_analysis.md", "relation_degree_distribution.svg", "report_zh.md"]},
        "semantic_validation": "NOT_PERFORMED_FOR_FULL_CORPUS",
        "causal_relation_adoption_validation": "NOT_ESTIMABLE_FROM_SAVED_NATIVE_RESULTS",
        "reader_api_calls_this_run": 0,
        "selection_used_reader_outcomes": False,
        "decision": "LIMITED_SHARED_RELATIONS",
    }
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": validation["status"], "decision": validation["decision"],
                      "raw_qas": integration["raw_qa"], "shared_groups": len(groups),
                      "split_a_groups": split_a["relation_groups"],
                      "split_b_validation_qas": b_safe["validation_qa"]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out.resolve())

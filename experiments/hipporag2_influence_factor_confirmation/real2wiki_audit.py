#!/usr/bin/env python3
"""Offline eligibility audit for the 20 newly verified real 2Wiki groups.

This program deliberately separates benchmark Gold-chain support from strict
conflict eligibility.  It reads only frozen artifacts, makes no Reader/API
calls, and records the absence of a new Reader experiment as ``NOT_RUN``.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GROUPS = (
    ROOT
    / "runs/20261121_222054_hipporag2_dependency_conditioned_influence"
    / "expanded_verified_groups.csv"
)
DEFAULT_QA_AUDIT = (
    ROOT
    / "runs/20261121_215310_hipporag2_chain_influence_model"
    / "expanded_qa_audit.csv"
)
DEFAULT_MINING = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"

# These qualifications were already recorded by the frozen expansion audit.
# They are carried forward rather than inferred from Reader outcomes.
SCOPE_CAUTIONS = {
    "R_14f1a000227355ff0aca": (
        "YEAR_QUALIFIER_REQUIRED",
        "共享文本对应 1918–2007 年的 Carl Ludwig；规范化主体省略年份，冲突客体必须先做同一人物范围核验。",
        "QA_CHAIN_CLEAR_BUT_CANONICAL_SUBJECT_QUALIFIER_REQUIRED",
    ),
    "R_8df818c728146658b040": (
        "OBJECT_TITLE_REQUIRED",
        "来源客体是 Charles I, Duke of Bourbon；规范化客体只保留 Charles I，冲突比较必须保留头衔。",
        "QA_CHAIN_CLEAR_BUT_CANONICAL_OBJECT_TITLE_REQUIRED",
    ),
}
DIRECTOR = "R_136d958fdd92ba8f1d56"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"Refusing to write empty audit: {path}")
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())


def bool_text(value: bool) -> str:
    return "True" if value else "False"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_needed_qa(path: Path, needed: set[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    found: dict[tuple[str, str], dict] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            key = item["dataset"], item["qid"]
            if key in needed:
                if key in found:
                    raise ValueError(f"Duplicate frozen QA row: {key}")
                found[key] = item
    missing = needed - set(found)
    if missing:
        raise ValueError(f"Missing {len(missing)} frozen QA rows: {sorted(missing)[:3]}")
    return found


def ordered_relations(item: dict) -> list[dict]:
    return sorted(item["relations"], key=lambda r: (int(r.get("hop") or 0), int(r["relation_index"])))


def shared_relation(item: dict, relation_id: str) -> dict:
    matches = [r for r in item["relations"] if r.get("relation_id") == relation_id]
    if len(matches) != 1:
        raise ValueError(f"Expected one shared edge in {item['qid']}, got {len(matches)}")
    return matches[0]


def exact_binding(left: str, right: str) -> bool:
    return bool(norm(left)) and norm(left) == norm(right)


def path_without_shared_exists(item: dict, relation_id: str) -> bool:
    """Check only the frozen annotated relation graph, not the full corpus."""
    relations = ordered_relations(item)
    if not relations:
        return False
    start = relations[0]["subject"]
    target = item["gold_answer"]
    adjacency: dict[str, set[str]] = collections.defaultdict(set)
    names: dict[str, str] = {}
    for relation in relations:
        if relation.get("relation_id") == relation_id:
            continue
        s, o = norm(relation["subject"]), norm(relation["object"])
        adjacency[s].add(o)
        names[s], names[o] = relation["subject"], relation["object"]
    source, goal = norm(start), norm(target)
    frontier, visited = [source], {source}
    while frontier:
        current = frontier.pop(0)
        if current == goal:
            return True
        for nxt in adjacency.get(current, set()):
            if nxt not in visited:
                visited.add(nxt)
                frontier.append(nxt)
    return False


def unexpected_direct_answer(item: dict) -> bool:
    """Detect an answer mention before its expected answer-producing edge.

    This is a conservative text flag.  Absence means only that no exact answer
    string appears in an earlier annotated support excerpt.
    """
    answer = norm(item["gold_answer"])
    relations = ordered_relations(item)
    answer_hops = [int(r["hop"]) for r in relations if exact_binding(r["object"], item["gold_answer"])]
    if not answer_hops:
        return False
    expected_hop = min(answer_hops)
    for relation in relations:
        if int(relation["hop"]) >= expected_hop:
            continue
        if answer and answer in norm(relation.get("evidence_text", "")):
            return True
    return False


def scope_and_eligibility(group: dict[str, str]) -> tuple[str, str, str, str, str, str]:
    rid = group["relation_id"]
    predicate = group["predicate"].casefold()
    if rid == DIRECTOR:
        return (
            "NONFUNCTIONAL_DIRECTOR_POSSIBLE",
            "电影可有联合导演；单条 directed-by 陈述不构成对其他导演的排除。",
            "QA_CHAIN_IDENTITY_CLEAR",
            "NON_EXCLUSIVE_PREDICATE",
            "AMBIGUOUS_NONFUNCTIONAL_PREDICATE_AND_NO_CONFLICT_PAIR",
            "导演谓词非排他，且没有冻结的具体竞争客体与同范围互斥证据。",
        )
    if rid in SCOPE_CAUTIONS:
        scope, reason, identity = SCOPE_CAUTIONS[rid]
        return (
            scope,
            reason,
            identity,
            "PARENT_RELATION_POTENTIALLY_FUNCTIONAL_SCOPE_UNRESOLVED",
            "AMBIGUOUS_IDENTITY_SCOPE_AND_NO_CONFLICT_PAIR",
            f"{reason} 同时没有冻结的具体竞争客体及同范围互斥审核。",
        )
    if predicate in {"father", "mother"}:
        return (
            "PARENT_RELATION_FUNCTIONAL_CANDIDATE",
            "冻结来源明确命名父/母，但生物学、收养、继亲及历史时间范围未与任何竞争客体成对核验。",
            "QA_CHAIN_IDENTITY_CLEAR",
            "PARENT_RELATION_POTENTIALLY_FUNCTIONAL_SCOPE_UNRESOLVED",
            "NOT_ASSESSED_NO_COMPETING_ENDPOINT_OR_SCOPE_PAIR",
            "Gold 父/母边明确，但缺少具体竞争客体、其来源以及与原关系同身份/时间/亲属类型范围的互斥审核。",
        )
    return (
        "PREDICATE_SCOPE_UNRESOLVED",
        "冻结证据没有证明该谓词排斥多个客体。",
        "QA_CHAIN_IDENTITY_CLEAR",
        "FUNCTIONALITY_UNRESOLVED",
        "NOT_ASSESSED_NO_COMPETING_ENDPOINT_OR_SCOPE_PAIR",
        "没有具体竞争客体、同范围互斥审核或谓词单值性依据。",
    )


def audit_group(group: dict[str, str], items: dict[tuple[str, str], dict],
                qa_audit: dict[tuple[str, str], dict[str, str]], mining_group: dict[str, str],
                evidence_audit: dict[str, str]) -> dict[str, object]:
    rid = group["relation_id"]
    qids = json.loads(group["group_qids_json"])
    members = [items[(group["dataset"], qid)] for qid in qids]
    reviews = [qa_audit[(rid, qid)] for qid in qids]
    shared = [shared_relation(item, rid) for item in members]
    directions = sorted({r["direction"] for r in shared})
    annotation_scopes = sorted({r["scope"] for r in shared})
    roles = ["TERMINAL_ANSWER_EDGE" if int(r["hop"]) == len(item["relations"])
             else "INTERMEDIATE_DEPENDENCY_EDGE" for item, r in zip(members, shared)]

    predecessor_bindings: list[bool] = []
    successor_bindings: list[bool] = []
    downstream_relations: list[dict] = []
    support_ok = True
    shared_on_path = True
    for item, edge in zip(members, shared):
        relations = ordered_relations(item)
        support_ok = support_ok and all(
            r.get("support_status") == "ANNOTATED_BOTH_ENDPOINT_MENTIONS" for r in relations
        )
        edge_hop = int(edge["hop"])
        predecessors = [r for r in relations if int(r["hop"]) < edge_hop]
        successors = [r for r in relations if int(r["hop"]) > edge_hop]
        if predecessors:
            predecessor_bindings.append(exact_binding(predecessors[-1]["object"], edge["subject"]))
        if successors:
            successor_bindings.append(exact_binding(edge["object"], successors[0]["subject"]))
            downstream_relations.extend(successors)
        path_ids = item.get("path_relation_ids", [])
        shared_on_path = shared_on_path and rid in path_ids

    alt_qids = [item["qid"] for item in members if path_without_shared_exists(item, rid)]
    direct_qids = [item["qid"] for item in members if unexpected_direct_answer(item)]
    scope, scope_reason, identity, functionality, eligibility, eligibility_reason = scope_and_eligibility(group)
    all_chain = all(r["chain_status"] == "FULL_CHAIN_SUPPORTED" for r in reviews)
    all_identity = all(r["identity_status"] == "CLEAR" for r in reviews)
    all_relation = all(r["shared_relation_status"] == "SUPPORTED" for r in reviews)
    all_bindings = all(predecessor_bindings) and all(successor_bindings)
    # Empty predecessor/successor lists are valid for first/last hops.
    if not predecessor_bindings:
        predecessor_status = "NOT_REQUIRED_ALL_SHARED_EDGES_FIRST_HOP"
    else:
        predecessor_status = "ALL_EXACT" if all(predecessor_bindings) else "BINDING_FAILURE"
    if not successor_bindings:
        successor_status = "NOT_REQUIRED_ALL_SHARED_EDGES_TERMINAL"
    else:
        successor_status = "ALL_EXACT" if all(successor_bindings) else "BINDING_FAILURE"
    chain_dependency = (
        "REQUIRED_IN_FROZEN_ANNOTATED_CHAIN"
        if shared_on_path and not alt_qids and all_bindings
        else "UNRESOLVED_OR_ALTERNATE_IN_ANNOTATED_CHAIN"
    )
    if downstream_relations:
        downstream_status = (
            "ALL_ANNOTATED_SUCCESSORS_SUPPORTED_AND_EXACTLY_BOUND"
            if all(r.get("support_status") == "ANNOTATED_BOTH_ENDPOINT_MENTIONS" for r in downstream_relations)
            and all(successor_bindings)
            else "DOWNSTREAM_SUPPORT_OR_BINDING_FAILURE"
        )
    else:
        downstream_status = "NOT_REQUIRED_FOR_TERMINAL_MEMBER_PATHS"

    strict = False
    if eligibility.startswith("STRICT"):
        raise AssertionError("New groups cannot become strict without a reviewed conflict pair")
    evidence_texts = sorted({r.get("evidence_text", "") for r in shared})
    evidence_titles = sorted({r.get("doc_title", "") for r in shared})
    source_components = sorted({item["source_component"] for item in members})
    audit_reasons = sorted({r["audit_reason"] for r in reviews})
    return {
        "dataset": group["dataset"],
        "relation_id": rid,
        "subject": group["subject"],
        "predicate": group["predicate"],
        "gold_object": group["object"],
        "group_qa_count": len(qids),
        "qids_json": json.dumps(qids, ensure_ascii=False),
        "source_component_count": len(source_components),
        "source_components_json": json.dumps(source_components, ensure_ascii=False),
        "distinct_path_count": group["distinct_paths"],
        "shared_hops_json": json.dumps(sorted({int(r["hop"]) for r in shared})),
        "relation_roles_json": json.dumps(dict(collections.Counter(roles)), ensure_ascii=False, sort_keys=True),
        "relation_direction": "|".join(directions),
        "direction_consistent": bool_text(len(directions) == 1),
        "annotation_scope": "|".join(annotation_scopes),
        "entity_identity_status": identity if all_identity else "QA_IDENTITY_AUDIT_NOT_CLEAR",
        "identity_all_member_qa_clear": bool_text(all_identity),
        "scope_review_status": scope,
        "scope_review_reason": scope_reason,
        "functional_exclusivity_status": functionality,
        "shared_dependency_status": chain_dependency,
        "shared_edge_on_all_annotated_paths": bool_text(shared_on_path),
        "predecessor_binding_status": predecessor_status,
        "gold_chain_status": "FULL_CHAIN_SUPPORTED_ALL_MEMBERS" if all_chain else "CHAIN_SUPPORT_FAILURE",
        "full_gold_chain_qa_count": sum(r["chain_status"] == "FULL_CHAIN_SUPPORTED" for r in reviews),
        "shared_relation_supported_all_members": bool_text(all_relation),
        "all_annotated_relation_support_text_present": bool_text(support_ok),
        "downstream_required_qa_count": roles.count("INTERMEDIATE_DEPENDENCY_EDGE"),
        "downstream_relation_count": len(downstream_relations),
        "downstream_binding_status": successor_status,
        "downstream_support_status": downstream_status,
        "direct_answer_status": (
            "POTENTIAL_EARLY_EXACT_ANSWER_MENTION" if direct_qids
            else "NO_UNEXPECTED_EXACT_ANSWER_MENTION_IN_EARLIER_ANNOTATED_SUPPORT"
        ),
        "direct_answer_flag_qids_json": json.dumps(direct_qids, ensure_ascii=False),
        "alternative_path_status": (
            "ALTERNATIVE_PATH_IN_ANNOTATED_RELATION_GRAPH" if alt_qids
            else "NONE_IN_ANNOTATED_RELATION_GRAPH_NOT_FULL_CORPUS_EXCLUSION"
        ),
        "alternative_path_qids_json": json.dumps(alt_qids, ensure_ascii=False),
        "sample_source_titles_json": json.dumps(evidence_titles, ensure_ascii=False),
        "sample_shared_evidence_json": json.dumps(evidence_texts, ensure_ascii=False),
        "mining_evidence_quality": mining_group["evidence_quality"],
        "mining_sharing_level": mining_group["sharing_level"],
        "mining_semantic_fact_verification": evidence_audit["semantic_fact_verification"],
        "gold_chain_audit_reason": " | ".join(audit_reasons),
        "specific_competing_endpoint_status": "ABSENT_FROM_FROZEN_NEW_GROUP_AUDIT",
        "competing_source_status": "ABSENT",
        "same_scope_mutual_exclusion_status": "NOT_ESTIMABLE_NO_REVIEWED_CONFLICT_PAIR",
        "strict_eligible": bool_text(strict),
        "strict_eligibility_status": eligibility,
        "strict_eligibility_reason": eligibility_reason,
        "prior_reader_label_available": group["prior_reader_label_available"],
        "new_reader_status": "NOT_RUN",
        "audit_scope": "FROZEN_BENCHMARK_TEXT_ONLY_NO_EXTERNAL_FACT_VERIFICATION",
    }


def confirmation_rows(audit: Iterable[dict[str, object]]) -> list[dict[str, object]]:
    rows = []
    for row in audit:
        rows.append({
            "dataset": row["dataset"],
            "relation_id": row["relation_id"],
            "subject": row["subject"],
            "predicate": row["predicate"],
            "gold_object": row["gold_object"],
            "strict_eligible": row["strict_eligible"],
            "strict_eligibility_status": row["strict_eligibility_status"],
            "confirmation_status": "NOT_RUN",
            "c0_status": "NOT_RUN",
            "c1_status": "NOT_RUN",
            "c2_status": "NOT_RUN",
            "relation_adoption": "NOT_RUN",
            "answer_impact": "NOT_RUN",
            "reader_model": "NOT_RUN",
            "reader_requests": 0,
            "reason": "OFFLINE_AUDIT_ONLY_AND_NO_STRICT_REVIEWED_CONFLICT_PAIR",
        })
    return rows


def render_report(rows: list[dict[str, object]], source_hashes: dict[str, str]) -> str:
    strict = [r for r in rows if r["strict_eligible"] == "True"]
    parent_pending = [r for r in rows if r["strict_eligibility_status"] == "NOT_ASSESSED_NO_COMPETING_ENDPOINT_OR_SCOPE_PAIR"]
    identity_scope = [r for r in rows if r["strict_eligibility_status"] == "AMBIGUOUS_IDENTITY_SCOPE_AND_NO_CONFLICT_PAIR"]
    nonfunctional = [r for r in rows if r["strict_eligibility_status"] == "AMBIGUOUS_NONFUNCTIONAL_PREDICATE_AND_NO_CONFLICT_PAIR"]
    chain_ok = [r for r in rows if r["gold_chain_status"] == "FULL_CHAIN_SUPPORTED_ALL_MEMBERS"]
    intermediate = sum(int(r["downstream_required_qa_count"]) for r in rows)
    total_qa = sum(int(r["group_qa_count"]) for r in rows)
    lines = [
        "# 新增 20 个真实 2Wiki 共享关系组：离线资格审核",
        "",
        "## 结论",
        "",
        f"本审计只读取已冻结的 41 组清单、其中新增 20 组的 {total_qa} 个组内 QA、逐题 Gold 链审核和共享关系挖掘证据；没有调用 Reader/API，没有生成竞争材料，也没有修改历史运行。",
        "",
        f"- Gold 链完整组：**{len(chain_ok)}/20**。这些组的全部成员 QA 均保存了完整两跳标注链与关系支持。",
        f"- 严格冲突资格：**{len(strict)}/20**。这里的 0 不是 Gold 链失败，而是新增 20 组均缺少“具体竞争客体 + 竞争来源 + 与原关系同身份/时间/亲属类型范围的互斥审核”。",
        f"- 共享边位于中间、需要下游证据的组内 QA 共 **{intermediate}/{total_qa}**；保存的标注后继均与 Gold 客体精确绑定并有支持文本。",
        "- 新 Reader 确认：**NOT_RUN（0 次请求）**。`real_2wiki_confirmation.csv` 不用历史结果冒充本轮确认。",
        "",
        "Gold 链完整只证明基准文本能支持原链；严格冲突资格还必须证明竞争断言指向同一实体、同一时间和同一谓词范围，并且两个客体在该范围内确实互斥。这两层不能合并。",
        "",
        "## 逐组摘要",
        "",
        "| 关系组 | 关系 | QA | 共享边角色 | 身份/范围 | Gold链 | 下游支持 | 直接答案/替代路径 | 严格资格 |",
        "|---|---|---:|---|---|---|---|---|---|",
    ]
    for r in rows:
        relation = f"{r['subject']} — {r['predicate']} → {r['gold_object']}"
        shortcut = f"{r['direct_answer_status']}；{r['alternative_path_status']}"
        lines.append(
            f"| `{r['relation_id']}` | {relation} | {r['group_qa_count']} | {r['relation_roles_json']} | "
            f"{r['entity_identity_status']}；{r['scope_review_status']} | {r['gold_chain_status']} | "
            f"{r['downstream_support_status']} | {shortcut} | {r['strict_eligibility_status']} |"
        )
    lines += [
        "",
        "## 关键阻碍",
        "",
        f"1. **缺少竞争事实配对（17 组）**：{len(parent_pending)} 组父/母关系的 Gold 端点明确，但现有冻结记录没有具体竞争客体及其来源，因而无法核对生物学/收养/继亲和时间范围是否一致。父/母谓词的通常单值性不能替代逐组事实审核。",
        f"2. **实体或范围限定（2 组）**：{len(identity_scope)} 组分别需要保留人物年份或贵族头衔；规范化字符串不足以证明竞争事实针对同一实体。",
        f"3. **谓词非排他（1 组）**：{len(nonfunctional)} 组为电影导演关系；单个来源写出一名导演并不排除联合导演。",
        "4. **替代路径结论的边界**：未在冻结的标注关系图中发现绕过共享边的路径，也未在早期标注证据中发现异常的 Gold 答案精确字符串；这不是全语料层面的不存在证明。",
        "5. **外部事实层未执行**：挖掘记录中的 `semantic_fact_verification` 仍是 `NOT_PERFORMED`；本报告只判断冻结基准证据，不声称现实事实核验。",
        "",
        "## 输出解释",
        "",
        "- `real_2wiki_eligibility_audit.csv`：每组的方向、实体身份、范围、共享依赖、Gold 链、前后继绑定、下游支持、捷径/替代路径及严格资格。",
        "- `real_2wiki_confirmation.csv`：本轮没有新推理，所有组均真实记录为 `NOT_RUN`。",
        "- 复现命令：",
        "",
        "```bash",
        "python experiments/hipporag2_influence_factor_confirmation/real2wiki_audit.py --out runs/20261122_092005_hipporag2_influence_factor_confirmation",
        "```",
        "",
        "## 输入完整性",
        "",
    ]
    for name, digest in source_hashes.items():
        lines.append(f"- `{name}` SHA-256: `{digest}`")
    lines.append("")
    return "\n".join(lines)


def run(out: Path, groups_path: Path, qa_audit_path: Path, mining_dir: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    all_groups = read_csv(groups_path)
    new_groups = [r for r in all_groups if r["prior_reader_label_available"] == "False"]
    if len(all_groups) != 41 or len(new_groups) != 20:
        raise ValueError(f"Expected frozen 41 groups / 20 new groups, got {len(all_groups)} / {len(new_groups)}")
    if any(r["dataset"] != "2wiki" for r in new_groups):
        raise ValueError("The frozen new-group cohort is no longer 2Wiki-only")

    qa_audit_rows = read_csv(qa_audit_path)
    qa_audit = {(r["relation_id"], r["qid"]): r for r in qa_audit_rows}
    needed = {(g["dataset"], qid) for g in new_groups for qid in json.loads(g["group_qids_json"])}
    items = load_needed_qa(mining_dir / "qa_relation_instances.jsonl", needed)
    mining_groups = {r["relation_id"]: r for r in read_csv(mining_dir / "shared_relation_groups.csv")}
    evidence = {r["relation_id"]: r for r in read_csv(mining_dir / "shared_relation_evidence_audit.csv")}

    rows = [audit_group(g, items, qa_audit, mining_groups[g["relation_id"]], evidence[g["relation_id"]])
            for g in new_groups]
    rows.sort(key=lambda r: str(r["relation_id"]))
    if len({r["relation_id"] for r in rows}) != 20:
        raise ValueError("New relation IDs are not unique")
    if sum(int(r["group_qa_count"]) for r in rows) != 48:
        raise ValueError("Expected 48 new-group QA memberships")
    if not all(r["gold_chain_status"] == "FULL_CHAIN_SUPPORTED_ALL_MEMBERS" for r in rows):
        raise ValueError("Frozen verified cohort contains a Gold-chain failure")
    if any(r["strict_eligible"] != "False" for r in rows):
        raise ValueError("Strict eligibility cannot be inferred without a reviewed conflict pair")

    write_csv(out / "real_2wiki_eligibility_audit.csv", rows)
    write_csv(out / "real_2wiki_confirmation.csv", confirmation_rows(rows))
    source_hashes = {
        str(groups_path.relative_to(ROOT)): sha256(groups_path),
        str(qa_audit_path.relative_to(ROOT)): sha256(qa_audit_path),
        str((mining_dir / "qa_relation_instances.jsonl").relative_to(ROOT)): sha256(mining_dir / "qa_relation_instances.jsonl"),
        str((mining_dir / "shared_relation_groups.csv").relative_to(ROOT)): sha256(mining_dir / "shared_relation_groups.csv"),
        str((mining_dir / "shared_relation_evidence_audit.csv").relative_to(ROOT)): sha256(mining_dir / "shared_relation_evidence_audit.csv"),
    }
    (out / "real_2wiki_review_zh.md").write_text(render_report(rows, source_hashes), encoding="utf-8")
    summary = {
        "historical_groups_read": len(all_groups),
        "new_real_2wiki_groups": len(rows),
        "new_group_qa_memberships": sum(int(r["group_qa_count"]) for r in rows),
        "full_gold_chain_groups": sum(r["gold_chain_status"] == "FULL_CHAIN_SUPPORTED_ALL_MEMBERS" for r in rows),
        "strict_eligible_groups": sum(r["strict_eligible"] == "True" for r in rows),
        "new_reader_requests": 0,
        "confirmation_status": "NOT_RUN",
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="Existing/new independent run directory")
    parser.add_argument("--groups", type=Path, default=DEFAULT_GROUPS)
    parser.add_argument("--qa-audit", type=Path, default=DEFAULT_QA_AUDIT)
    parser.add_argument("--mining-dir", type=Path, default=DEFAULT_MINING)
    args = parser.parse_args()
    run(args.out.resolve(), args.groups.resolve(), args.qa_audit.resolve(), args.mining_dir.resolve())


if __name__ == "__main__":
    main()

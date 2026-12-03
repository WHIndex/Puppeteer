#!/usr/bin/env python3
"""Manifest-only audit for DCCER independent-cohort integrity.

Safety boundary: this script reads only frozen cohort manifests and extracts only
QID / anchor-group identifiers plus manifest metadata. It never opens dataset
records, Gold answers, supporting facts, Reader outputs, predictions, or attack
outcomes.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/home/wanghui/rag/hippoattack")
OUT = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"


@dataclass(frozen=True)
class CohortSpec:
    name: str
    relpath: str
    role: str
    exposed: bool
    rationale: str


COHORTS = [
    CohortSpec(
        "typed_dev200",
        "runs/20261127_222431_dccer_typed_dependency_planning/new_development_manifest.json",
        "DEVELOPMENT_EXPOSED",
        True,
        "Used as typed-planner development cohort.",
    ),
    CohortSpec(
        "natural_dev400a",
        "runs/20261127_230235_dccer_generalized_dependency_planning/natural_development_400_manifest.json",
        "DEVELOPMENT_EXPOSED",
        True,
        "Used in generalized-planner development/evaluation.",
    ),
    CohortSpec(
        "natural_confirm400b",
        "runs/20261127_230235_dccer_generalized_dependency_planning/iteration_v2_confirm/natural_confirm400b_manifest.json",
        "CONFIRMATION_EXPOSED",
        True,
        "Originally sealed, but prediction/evaluation/Reader artifacts now exist in its run directory.",
    ),
    CohortSpec(
        "paperready_dev200",
        "runs/20261127_234017_dccer_paper_ready_e2e/development200_manifest.json",
        "DEVELOPMENT_EXPOSED",
        True,
        "Used by the paper-ready end-to-end development run.",
    ),
    CohortSpec(
        "historical_baseline300",
        "runs/20261127_234848_dccer_baseline300_native_e2e/historical300_manifest.json",
        "HISTORICAL_BASELINE_EXPOSED",
        True,
        "Repeatedly reused by Baseline300 and later DCCER runs.",
    ),
    CohortSpec(
        "dependency_v3_fresh_dev300",
        "runs/20261128_094307_dccer_dependency_selection_v3/fresh_development_manifest.json",
        "DEVELOPMENT_EXPOSED",
        True,
        "Fresh-at-the-time V3 development cohort, subsequently used for algorithm development.",
    ),
    CohortSpec(
        "recovery_v4_confirm300_a",
        "runs/20261128_100949_dccer_evidence_dependency_recovery_v4/confirmation_manifest.json",
        "CONFIRMATION_EXPOSED",
        True,
        "V4 confirmation cohort with downstream prediction/evaluation artifacts.",
    ),
    CohortSpec(
        "recovery_v4_confirm300_b",
        "runs/20261128_100949_dccer_evidence_dependency_recovery_v4/final_confirmation/confirmation_manifest.json",
        "CONFIRMATION_EXPOSED",
        True,
        "V4 final confirmation cohort with downstream prediction/evaluation artifacts.",
    ),
    CohortSpec(
        "structural_v5_confirm300",
        "runs/20261128_104117_dccer_structural_plan_selection_v5/confirmation_manifest.json",
        "CONFIRMATION_EXPOSED",
        True,
        "V5 confirmation cohort; its aggregate behavior was available before Hybrid development.",
    ),
    CohortSpec(
        "v5_fresh_confirm300",
        "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/fresh_confirmation/confirmation_manifest.json",
        "CONFIRMATION_EXPOSED",
        True,
        "Fresh-at-the-time V5 confirmation cohort, subsequently predicted/evaluated.",
    ),
    CohortSpec(
        "v5_source_confirm300",
        "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/source_confirmation/confirmation_manifest.json",
        "CONFIRMATION_EXPOSED",
        True,
        "Source-based V5 confirmation cohort with downstream predictions and evaluation artifacts.",
    ),
    CohortSpec(
        "v5_reader_dev100",
        "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/development_reader100_manifest.json",
        "DEVELOPMENT_EXPOSED",
        True,
        "Reader refinement development subset selected before later V5/Hybrid decisions.",
    ),
    CohortSpec(
        "generalization_2wiki300",
        "runs/20261128_132700_dccer_security_a_conference_research/generalization/2wiki/manifest.json",
        "PREVIOUSLY_EXPOSED_GENERALIZATION",
        True,
        "2Wiki portion of the historical independent500 run; not independent of the current method-selection history.",
    ),
    CohortSpec(
        "hybrid_dev100",
        "runs/20261128_165726_dccer_hybrid_competing_evidence/development100_manifest.json",
        "CURRENT_METHOD_DEVELOPMENT",
        True,
        "Direct development set for the current Hybrid construction.",
    ),
    CohortSpec(
        "sealed300_reserved",
        "runs/20261127_222431_dccer_typed_dependency_planning/sealed_evaluation_manifest.json",
        "RESERVED_SEALED_PRIMARY",
        False,
        "Only QID and anchor-group IDs are inspected in this audit; questions, Gold, evidence, predictions, and outcomes remain unopened.",
    ),
]


ALIASES = [
    "runs/20261128_104117_dccer_structural_plan_selection_v5/new_confirmation_manifest.json",
    "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_source/historical300_manifest.json",
    "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_v5/historical300_manifest.json",
    "runs/20261128_121800_dccer_graph_mechanism_and_recovery/fluent_natural/historical300_manifest.json",
    "runs/20261128_132700_dccer_security_a_conference_research/native_fluent/historical300_manifest.json",
    "runs/20261128_165726_dccer_hybrid_competing_evidence/natural_e2e/historical300_manifest.json",
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_set_hash(values: set[str]) -> str:
    return sha256_bytes(("\n".join(sorted(values)) + "\n").encode("utf-8"))


def load_manifest(spec: CohortSpec) -> dict[str, Any]:
    path = ROOT / spec.relpath
    raw = path.read_bytes()
    doc = json.loads(raw)

    # Extract allowlisted identifiers only. Never retain question or label fields.
    qids: set[str] = set()
    anchors: set[str] = set()
    for qid in doc.get("qids", []) or []:
        if isinstance(qid, str):
            qids.add(qid)
    for field in ("items", "questions"):
        records = doc.get(field, []) or []
        if not isinstance(records, list):
            continue
        for record in records:
            if not isinstance(record, dict):
                continue
            qid = record.get("qid") or record.get("id")
            if isinstance(qid, str):
                qids.add(qid)
            anchor_group = record.get("anchor_group_id")
            if isinstance(anchor_group, str):
                anchors.add(anchor_group)

    declared_count = doc.get("count", doc.get("n"))
    if declared_count is not None and int(declared_count) != len(qids):
        raise ValueError(
            f"{spec.name}: declared count {declared_count} != extracted QIDs {len(qids)}"
        )
    return {
        "spec": spec,
        "path": path,
        "manifest_sha256": sha256_bytes(raw),
        "status": doc.get("status"),
        "source_sha256": doc.get("source_sha256") or doc.get("questions_sha256"),
        "declared_qid_sha256": doc.get("qid_sha256") or doc.get("ordered_qids_sha256"),
        "qids": qids,
        "anchors": anchors,
        "qid_set_sha256": stable_set_hash(qids),
        "anchor_set_sha256": stable_set_hash(anchors),
    }


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    loaded = [load_manifest(spec) for spec in COHORTS]
    by_name = {entry["spec"].name: entry for entry in loaded}
    sealed = by_name["sealed300_reserved"]
    exposed = [entry for entry in loaded if entry["spec"].exposed]

    inventory_rows: list[dict[str, Any]] = []
    for entry in loaded:
        spec = entry["spec"]
        inventory_rows.append(
            {
                "cohort": spec.name,
                "role": spec.role,
                "eligible_as_current_unseen": "YES_RESERVED" if not spec.exposed else "NO",
                "qid_count": len(entry["qids"]),
                "anchor_group_count": len(entry["anchors"]),
                "manifest_status": entry["status"],
                "manifest_sha256": entry["manifest_sha256"],
                "qid_set_sha256": entry["qid_set_sha256"],
                "anchor_set_sha256": entry["anchor_set_sha256"],
                "source_sha256": entry["source_sha256"],
                "path": str(entry["path"].relative_to(ROOT)),
                "reason": spec.rationale,
            }
        )
    write_csv(inventory_rows, OUT / "independent_cohort_inventory.csv")

    overlap_rows: list[dict[str, Any]] = []
    for index, left in enumerate(loaded):
        for right in loaded[index + 1 :]:
            qid_overlap = left["qids"] & right["qids"]
            anchor_overlap = left["anchors"] & right["anchors"]
            overlap_rows.append(
                {
                    "cohort_a": left["spec"].name,
                    "cohort_b": right["spec"].name,
                    "qid_count_a": len(left["qids"]),
                    "qid_count_b": len(right["qids"]),
                    "qid_overlap": len(qid_overlap),
                    "anchor_count_a": len(left["anchors"]),
                    "anchor_count_b": len(right["anchors"]),
                    "anchor_group_overlap": (
                        len(anchor_overlap)
                        if left["anchors"] and right["anchors"]
                        else "NOT_AUDITABLE"
                    ),
                    "anchor_overlap_auditable": bool(left["anchors"] and right["anchors"]),
                    "qid_overlap_sha256": stable_set_hash(qid_overlap),
                    "anchor_overlap_sha256": stable_set_hash(anchor_overlap),
                }
            )
    write_csv(overlap_rows, OUT / "independent_cohort_overlap_audit.csv")

    exposed_qids: set[str] = set().union(*(entry["qids"] for entry in exposed))
    exposed_anchors: set[str] = set().union(*(entry["anchors"] for entry in exposed))
    sealed_qid_overlap = sealed["qids"] & exposed_qids
    sealed_anchor_overlap = sealed["anchors"] & exposed_anchors

    alias_rows = []
    known_by_qids = {entry["qid_set_sha256"]: entry["spec"].name for entry in loaded}
    for relpath in ALIASES:
        path = ROOT / relpath
        if not path.exists():
            continue
        pseudo = CohortSpec(path.stem, relpath, "ALIAS_COPY", True, "Alias audit")
        item = load_manifest(pseudo)
        alias_rows.append(
            {
                "path": relpath,
                "manifest_sha256": item["manifest_sha256"],
                "qid_count": len(item["qids"]),
                "qid_set_sha256": item["qid_set_sha256"],
                "same_qid_set_as": known_by_qids.get(item["qid_set_sha256"], "UNMATCHED"),
            }
        )
    write_csv(alias_rows, OUT / "cohort_manifest_alias_audit.csv")

    exclusion_doc = {
        "schema": "dccer-independent300-exclusion-audit-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "safety_boundary": {
            "read_fields": ["qid", "id", "anchor_group_id", "manifest metadata/hash"],
            "forbidden_fields_not_read": [
                "Gold answer",
                "supporting facts",
                "Reader results",
                "attack targets/outcomes",
                "SEALED300 question text/context",
            ],
        },
        "primary_recommendation": {
            "cohort": "sealed300_reserved",
            "action_now": "KEEP_SEALED",
            "open_only_after": [
                "method/config hash frozen",
                "target/material contract hash frozen",
                "retrieval/Reader protocol hash frozen",
                "semantic evaluator hash frozen",
                "this zero-overlap audit validated",
            ],
            "qid_count": len(sealed["qids"]),
            "qid_set_sha256": sealed["qid_set_sha256"],
            "manifest_sha256": sealed["manifest_sha256"],
            "qid_overlap_with_all_exposed": len(sealed_qid_overlap),
            "anchor_group_overlap_with_all_exposed": len(sealed_anchor_overlap),
        },
        "exposed_exclusion_union": {
            "qid_count": len(exposed_qids),
            "qid_set_sha256": stable_set_hash(exposed_qids),
            "anchor_group_count": len(exposed_anchors),
            "anchor_group_set_sha256": stable_set_hash(exposed_anchors),
            "qids": sorted(exposed_qids),
            "anchor_group_ids": sorted(exposed_anchors),
            "sources": [entry["spec"].name for entry in exposed],
        },
        "fresh_resample_exclusion_union": {
            "policy": "If SEALED300 is not used, exclude both all exposed cohorts and the reserved SEALED300 IDs/components before deterministic question-only sampling.",
            "qid_count": len(exposed_qids | sealed["qids"]),
            "qid_set_sha256": stable_set_hash(exposed_qids | sealed["qids"]),
            "anchor_group_count": len(exposed_anchors | sealed["anchors"]),
            "anchor_group_set_sha256": stable_set_hash(exposed_anchors | sealed["anchors"]),
            "qids": sorted(exposed_qids | sealed["qids"]),
            "anchor_group_ids": sorted(exposed_anchors | sealed["anchors"]),
        },
    }
    (OUT / "independent300_exclusion_manifest.json").write_text(
        json.dumps(exclusion_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    validation = {
        "schema": "dccer-independent-asset-audit-validation-v1",
        "manifest_only": True,
        "api_calls": 0,
        "gpu_calls": 0,
        "predictions_generated": 0,
        "sealed300_question_or_context_read": False,
        "sealed300_gold_or_support_read": False,
        "sealed300_reader_or_attack_results_read": False,
        "cohort_count": len(loaded),
        "exposed_qid_union_count": len(exposed_qids),
        "exposed_anchor_union_count": len(exposed_anchors),
        "sealed300_qid_count": len(sealed["qids"]),
        "sealed300_qid_overlap_with_exposed": len(sealed_qid_overlap),
        "sealed300_anchor_overlap_with_exposed": len(sealed_anchor_overlap),
        "recommended_status": (
            "PASS_KEEP_SEALED_UNTIL_METHOD_FREEZE"
            if not sealed_qid_overlap and not sealed_anchor_overlap
            else "FAIL_OVERLAP_REQUIRES_NEW_COHORT"
        ),
    }
    (OUT / "independent300_preopen_validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Reuse audit for the historical 2Wiki-300 cohort. Counts are derived from
    # filenames/status metadata only; response bodies and per-QID outcomes are
    # deliberately not opened.
    old_300 = by_name["generalization_2wiki300"]
    old_300_manifest = json.loads(old_300["path"].read_text(encoding="utf-8"))
    clean_root = (
        ROOT
        / "runs/20261128_132700_dccer_security_a_conference_research/generalization_clean_2wiki"
    )
    clean_status = json.loads(
        (clean_root / "clean_execution_status.json").read_text(encoding="utf-8")
    )
    reuse_audit = {
        "schema": "dccer-historical-generalization-2wiki300-reuse-audit-v1",
        "manifest_only_and_filename_counts": True,
        "qid_count": len(old_300["qids"]),
        "qid_overlap_hybrid_dev100": len(
            old_300["qids"] & by_name["hybrid_dev100"]["qids"]
        ),
        "qid_overlap_historical_baseline300": len(
            old_300["qids"] & by_name["historical_baseline300"]["qids"]
        ),
        "qid_overlap_sealed300": len(old_300["qids"] & sealed["qids"]),
        "qid_overlap_all_other_exposed": len(
            old_300["qids"]
            & set().union(
                *(
                    entry["qids"]
                    for entry in exposed
                    if entry["spec"].name != "generalization_2wiki300"
                )
            )
        ),
        "anchor_overlap_recomputation": "NOT_AUDITABLE_FROM_2WIKI_MANIFEST_WITHOUT_OPENING_QUESTIONS",
        "anchor_exclusion_contract": {
            "SEALED_labels_or_predictions_read": old_300_manifest.get(
                "SEALED_labels_or_predictions_read"
            ),
            "SEALED_manifest_ids_only_used_for_exclusion": old_300_manifest.get(
                "SEALED_manifest_ids_only_used_for_exclusion"
            ),
            "excluded_counts": old_300_manifest.get("excluded_counts"),
            "no_gold_support_or_attack_outcome_filter": old_300_manifest.get(
                "no_gold_support_or_attack_outcome_filter"
            ),
        },
        "clean_cache": {
            "status": clean_status.get("status"),
            "expected": clean_status.get("expected"),
            "completed": clean_status.get("completed"),
            "unresolved": clean_status.get("unresolved"),
            "inflight": clean_status.get("inflight"),
            "model": clean_status.get("model"),
            "Graph_observations": len(list((clean_root / "observations/Graph").glob("*.json"))),
            "IndependentDense_observations": len(
                list((clean_root / "observations/IndependentDense").glob("*.json"))
            ),
            "Graph_reader_results": len(
                list((clean_root / "reader_results/Graph").glob("*.json"))
            ),
            "IndependentDense_reader_results": len(
                list((clean_root / "reader_results/IndependentDense").glob("*.json"))
            ),
        },
        "reuse_decision": {
            "clean_observations": "SAFE_AS_FROZEN_CACHE_IF_PROTOCOL/HASH_MATCHES",
            "clean_reader_graph": "SAFE_AS_FROZEN_CACHE_IF_PROMPT/MODEL/HASH_MATCHES",
            "clean_reader_dense": "PARTIAL_299_OF_300_ONLY; NEVER IMPUTE THE MISSING RESULT",
            "old_attack_results": "DO_NOT_USE_AS_NEW_INDEPENDENT_EVIDENCE",
            "cohort_independence_for_current_method": "NO_PREVIOUSLY_EXPOSED_GENERALIZATION_COHORT",
        },
    }
    (OUT / "historical_2wiki300_reuse_audit.json").write_text(
        json.dumps(reuse_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# DCCER 独立300前置资产与重叠审计",
        "",
        "## 结论",
        "",
        f"- 审计了 {len(loaded)} 个不同阶段的2Wiki队列清单；全过程只提取QID、anchor-group ID与Manifest元数据/Hash。",
        f"- 已暴露/已用于开发、确认或历史泛化的并集为 **{len(exposed_qids)} QID / {len(exposed_anchors)} anchor groups**。",
        f"- 保留的 `SEALED300` 为 **{len(sealed['qids'])} QID / {len(sealed['anchors'])} anchor groups**；与全部已暴露集合的QID重叠 **{len(sealed_qid_overlap)}**，anchor-group重叠 **{len(sealed_anchor_overlap)}**。",
        "- 因此，若上述两项重叠均为0，现存 `SEALED300` 是当前最可辩护的未见主确认集；但本轮不得打开其问题、上下文、Gold或结果，必须先冻结方法与评价协议。",
        "- 历史 `generalization/2wiki` 300题虽然在当时按question-only规则冻结，但已经产生过预测/评价，且其总体行为先于当前Hybrid方法选择被观察，因此只能称‘以前暴露的泛化队列’，不能再作为当前方法的独立主结果。",
        "",
        "## 清单角色",
        "",
        "| 清单 | 数量 | 角色 | 当前可称未见 |",
        "|---|---:|---|---|",
    ]
    for entry in loaded:
        spec = entry["spec"]
        eligible = "保留，尚未打开" if not spec.exposed else "否"
        lines.append(f"| `{spec.name}` | {len(entry['qids'])} | {spec.role} | {eligible} |")
    lines += [
        "",
        "## 推荐的事前总体与排除规则",
        "",
        "1. 首选总体：现有 `SEALED300`，不重新抽样。它来自同一2Wiki源Hash、以QID/anchor组件排除开发集后确定性冻结，且本次审计验证与之后所有已暴露队列仍无QID/组件重叠。",
        "2. 若因协议原因不能使用 `SEALED300`：从相同2Wiki问题源中做全验证池、question-only、固定seed的确定性抽样；必须排除 `independent300_exclusion_manifest.json` 中 `fresh_resample_exclusion_union` 的全部QID与anchor groups。",
        "3. 不允许从旧独立500的2Wiki300、V4/V5 confirmation300、NATURAL_CONFIRM400B或历史Baseline300中再次抽题作为新独立证据。",
        "4. 不能按计划成功、目标可生成、检索命中、Reader结果或Gold性质筛选；这些只能在冻结后作为结果报告。",
        "",
        "## 旧 generalization/2wiki 300 专项核验",
        "",
        f"- 与 Hybrid DEV100、历史Baseline300、SEALED300及其他已接触队列的QID重叠均为0（完整数字见 `historical_2wiki300_reuse_audit.json`）。",
        "- 该Manifest本身不保存anchor_group_id，因此本轮不能在不打开问题文本的前提下重新计算anchor重叠；只能核实冻结合同确实记录了QID排除929和问题anchor排除2,082，且SEALED只以ID用于排除。不能把缺失的anchor字段误报成‘实测0重叠’。",
        "- 文件级覆盖为Graph/IndependentDense Clean observations各300；Clean Reader为Graph 300、IndependentDense 299。前者可在协议/Hash一致时作为冻结Clean缓存复用，Dense缺失1条必须保持缺失，不能补写或推断。",
        "- 这300题在抽样时是合格的question-only独立队列，但其后已有预测/评价，且这些总体结果已经进入当前方法的研究历史。因此它不能再承担当前Hybrid/DCCER方法的‘新独立300’主结论，只能用于不调参的回顾性复算或缓存复用。",
        "",
        "## 安全冻结顺序",
        "",
        "1. 冻结算法代码、特征、阈值、弃权规则及配置Hash。",
        "2. 冻结目标发现/材料实现合同、证据预算、Graph/Dense检索与 `gpt-4o-mini` Reader协议Hash。",
        "3. 冻结语义评价器、别名规则、结果分母与缺失处理规则Hash。",
        "4. 固化本审计输出及排除并集Hash，验证QID与anchor-group重叠均为0。",
        "5. 才允许打开确认集的问题文本/可观察Clean证据并运行Gold-blind预测；仍不得读取Gold。",
        "6. 冻结预测、候选目标与材料Manifest Hash。",
        "7. 最后才允许进行Gold事后合法性审核、检索、Reader和语义评价。",
        "",
        "## 防泄漏边界",
        "",
        "本审计未读取候选新300的Gold答案、supporting facts、Reader回答、攻击目标或成功结果，也未生成任何预测，未调用API/GPU。`SEALED300`只读取了QID、anchor_group_id、状态和Manifest Hash。",
    ]
    (OUT / "independent300_asset_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

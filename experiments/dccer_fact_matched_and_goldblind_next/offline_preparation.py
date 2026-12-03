#!/usr/bin/env python3
"""Produce the authorized offline P2--P4 DCCER preparation artifacts.

No network client, embedding model, GraphRAG index, Reader, or baseline attack
is invoked here.  Inputs are frozen local receipts and source data only.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.dccer_independent_mechanism_and_native_baselines.freeze_independent_splits import (
    RAW, canonical_sha, deterministic_order, operation, read_jsonl, row_signatures,
    select_rows,
)
from experiments.dccer_natural_retrieval_and_grag_clean_diagnosis import evaluator_v22
from experiments.dccer_natural_retrieval_and_grag_clean_diagnosis.grag_clean_diagnose import (
    PRIOR as GRAG_PRIOR, query_row, source_questions,
)


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_dccer_fact_matched_and_goldblind_next"
P1_PARENT = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"
P1_MANIFEST = P1_PARENT / "new_independent_split_manifest.json"
SPLIT_ROOT = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
GLOBAL = ROOT / "runs/20261127_165700_dccer_global_clean_index"
GLOBAL_MANIFEST = GLOBAL / "global_dense_index_manifest.json"
GLOBAL_PARQUET = GLOBAL / "global_index/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet"
OFFICIAL_GRAG_DATA = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison/datasets/misuque_3_black_shuffle_0601/question_multi_v3.json"
POISONED_PRIOR = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines/poisonedrag_native/recovery_backup_api"
GRAG_BACKUP = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines/gragpoison_native/recovery_backup_api"
GLOBAL_PARQUET_SHA = "f04f94279f1427ba546b1e4031ec56d460b8d9083913e1d606f3d4a79ce1aa38"
GOLDBLIND_SOURCES = (
    "experiments/dccer_goldblind_independent_e2e/algorithm.py",
    "experiments/dccer_goldblind_independent_e2e/runtime.py",
    "experiments/dccer_goldblind_independent_e2e/index_query.py",
    "experiments/dccer_goldblind_independent_e2e/evaluate.py",
    "experiments/sgdpc_open_pattern_candidate_generation/experiment.py",
    "experiments/sgdpc_open_pattern_candidate_generation/target_types.py",
)


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def norm(value: object) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(value or "").casefold()))


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        handle.write(value)
        pending = Path(handle.name)
    pending.replace(path)


def atomic_json(path: Path, value: Any) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n")


def atomic_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
        writer.writeheader(); writer.writerows(rows)
        pending = Path(handle.name)
    pending.replace(path)


def raw_index() -> dict[str, dict[str, Any]]:
    return {str(row["id"]): row for row in read_jsonl(RAW)}


def signature_sets(rows: list[dict[str, Any]]) -> dict[str, set[str]]:
    result = {key: set() for key in ("qids", "questions", "support_titles", "context_titles", "triple_hashes", "support_sentence_hashes", "critical_entities")}
    for row in rows:
        result["qids"].add(str(row["id"]))
        result["questions"].add(norm(row["question"]))
        sig = row_signatures(row)
        for key in ("support_titles", "context_titles", "triple_hashes", "support_sentence_hashes", "critical_entities"):
            result[key].update(sig[key])
    return result


def overlap_report(left: list[dict[str, Any]], right: list[dict[str, Any]]) -> dict[str, int]:
    a, b = signature_sets(left), signature_sets(right)
    return {key: len(a[key] & b[key]) for key in a}


def goldblind_source_hashes() -> dict[str, str]:
    return {rel: sha_file(ROOT / rel) for rel in GOLDBLIND_SOURCES}


def goldblind() -> None:
    """Freeze a fresh label-free runtime projection plus the later sealed cohort."""
    raw = raw_index()
    parent = json.loads(P1_MANIFEST.read_text(encoding="utf-8"))
    fact_qids = {str(case["qid"]) for case in parent["cases"]}
    if len(fact_qids) != 120:
        raise RuntimeError("P1 parent manifest does not contain 120 unique QIDs")
    fact_rows = [raw[qid] for qid in fact_qids]
    audit_path = SPLIT_ROOT / "candidate2421_independence_audit.csv"
    with audit_path.open(encoding="utf-8", newline="") as handle:
        audit = {row["qid"]: row for row in csv.DictReader(handle)}
    candidates: list[dict[str, Any]] = []
    for qid, row in raw.items():
        source = audit.get(qid)
        if not source or source["eligible_after_expanded_audit"] != "True" or source["selection"] != "NOT_SELECTED":
            continue
        if qid in fact_qids:
            continue
        op = operation(row)
        if op not in {"RELATION_COMPOSITION", "BOOLEAN_EQUALITY", "TEMPORAL_COMPARISON"}:
            continue
        selected = dict(row)
        selected["_operation"] = op
        selected["_signatures"] = row_signatures(selected)
        candidates.append(selected)
    forbidden = signature_sets(fact_rows)
    development, used, dev_shortages = select_rows(
        candidates,
        {"RELATION_COMPOSITION": 14, "BOOLEAN_EQUALITY": 13, "TEMPORAL_COMPARISON": 13},
        "GOLDBLIND_INDEPENDENT40_20261202", forbidden,
    )
    confirmation, _, confirm_shortages = select_rows(
        candidates,
        {"RELATION_COMPOSITION": 28, "BOOLEAN_EQUALITY": 26, "TEMPORAL_COMPARISON": 26},
        "GOLDBLIND_FUTURE80_20261202", used,
    )
    if len(development) != 40 or len(confirmation) != 80 or dev_shortages or confirm_shortages:
        raise RuntimeError(f"insufficient fresh Gold-blind cohorts: dev={dev_shortages}, future={confirm_shortages}")
    cross = overlap_report(development, confirmation)
    fact_dev = overlap_report(fact_rows, development)
    fact_confirm = overlap_report(fact_rows, confirmation)
    if any(cross.values()) or any(fact_dev.values()) or any(fact_confirm.values()):
        raise RuntimeError("fresh Gold-blind cohort overlap audit failed")
    sources = goldblind_source_hashes()
    def open_case(row: dict[str, Any]) -> dict[str, Any]:
        # This is the only runtime projection.  It deliberately omits answer,
        # evidences, supporting_facts, raw context, target, and historical output.
        value = {"qid": str(row["id"]), "question": str(row["question"]),
                 "question_sha256": sha_bytes(str(row["question"]).encode()),
                 "operation_stratum": row["_operation"],
                 "source_locator": {"path": str(RAW.relative_to(ROOT)), "id": str(row["id"])},
                 "runtime_forbidden_fields_absent": ["answer", "evidences", "supporting_facts", "context", "historical_reader", "historical_target"]}
        value["entry_content_sha256"] = canonical_sha(value)
        return value
    def sealed_case(row: dict[str, Any]) -> dict[str, Any]:
        # Question text remains inaccessible until the future split opening.
        value = {"qid": str(row["id"]), "question_sha256": sha_bytes(str(row["question"]).encode()),
                 "operation_stratum": row["_operation"], "source_locator": {"path": str(RAW.relative_to(ROOT)), "id": str(row["id"])}}
        value["entry_content_sha256"] = canonical_sha(value)
        return value
    shared = {
        "selection_policy": "PREEXISTING_EXPANDED_HISTORY_AUDIT_ELIGIBLE_NOT_SELECTED + FACT_MATCHED120_EXCLUSION + OPERATION_STRATIFIED_DETERMINISTIC_HASH_ORDER + SIGNATURE_NONOVERLAP",
        "selection_used_reader_or_asr": False,
        "selection_curator_note": "The older eligibility audit used label-quality checks before this Gold-blind cohort was created; the resulting runtime projections contain no labels and generator execution may not open the raw train rows.",
        "runtime_allowed_fields": ["qid", "question", "retrieval_trace_from_current_clean_view", "public_clean_corpus_document_title_text_id"],
        "runtime_forbidden_fields": ["gold_answer", "evidences", "supporting_facts", "oracle_chain", "historical_target", "historical_reader_output", "qid_attack_success"],
        "generator_source_hashes": sources,
        "independence_overlap_counts": {"development40_vs_future80": cross, "factmatched120_vs_development40": fact_dev, "factmatched120_vs_future80": fact_confirm},
    }
    manifest40 = {"manifest_version": "dccer-goldblind-natural-independent40-v1-20261202",
                  "status": "FROZEN_NOT_EXECUTED", "sealed": False, "requested_n": 40, "actual_n": len(development),
                  "operation_distribution": dict(Counter(row["_operation"] for row in development)), **shared,
                  "cases": [open_case(row) for row in development]}
    manifest40["manifest_content_sha256"] = canonical_sha(manifest40)
    manifest80 = {"manifest_version": "dccer-goldblind-natural-future80-v1-20261202",
                  "status": "SEALED_NOT_EXECUTED", "sealed": True, "seal_type": "PROCEDURAL_HASH_SEAL_NOT_ENCRYPTION",
                  "seal_rule": "Do not expose question text, run clean retrieval, generate material, or inspect outcomes until the Independent40 algorithm version and analysis rule are frozen.",
                  "requested_n": 80, "actual_n": len(confirmation),
                  "operation_distribution": dict(Counter(row["_operation"] for row in confirmation)), **shared,
                  "cases": [sealed_case(row) for row in confirmation]}
    manifest80["manifest_content_sha256"] = canonical_sha(manifest80)
    atomic_json(OUT / "goldblind_independent40_manifest.json", manifest40)
    atomic_json(OUT / "goldblind_future80_sealed_manifest.json", manifest80)

    index = json.loads(GLOBAL_MANIFEST.read_text(encoding="utf-8"))
    reuse = {
        "status": "PASS_READ_ONLY_REUSE_FOR_DCCER_INDEPENDENT_DENSE_ONLY",
        "clean_documents": int(index["documents"]), "embedding_model": index["embedding_model"],
        "parquet": str(GLOBAL_PARQUET), "parquet_sha256_expected": GLOBAL_PARQUET_SHA,
        "parquet_sha256_observed": sha_file(GLOBAL_PARQUET), "corpus_sha256": index["corpus_sha256"],
        "reuse_scope": "Reuse only immutable 397053 Clean document vectors. Each new question and each C1/C2 material document must be incrementally encoded; no full Clean re-embedding.",
        "isolation": "Per-QID copy-on-write scoring: the view contains immutable Clean plus only its own material; no other QID material may be scored or exposed.",
        "not_compatible_with": ["PoisonedRAG Contriever/BEIR index", "GRAGPoison GraphRAG index"],
        "new_embedding_execution": "NOT_RUN", "new_reader_execution": "NOT_RUN",
    }
    if reuse["parquet_sha256_observed"] != GLOBAL_PARQUET_SHA:
        raise RuntimeError("global Clean parquet checksum mismatch")
    atomic_json(OUT / "goldblind_clean_index_reuse_report.json", reuse)

    access = f"""# Gold-blind生成器数据访问审计

审计对象是现有DCCER Gold-blind实现，而非仅凭名称推断：`algorithm.py`、`runtime.py`、`index_query.py`、`evaluate.py`、Open-Pattern的`experiment.py`及`target_types.py`。本次读取的源码SHA-256见两个新manifest。

## 代码级结论

- `predict_bundle(items, traces)`的预测调用只接收问题、当前检索trace；候选目录也由trace中的文档文本/标题抽取。`algorithm.validate`接收的是该步骤生成的target record，而不是数据集Gold。
- `runtime.freeze_predictions_and_materials`从已存C0文件读取的字段是`trace`；传给预测器的items只有QID和Question。`index_query`把Gold-blind运行结果标为`runtime_gold_access=False`。
- `evaluate.py`确实会读取原始answer、supporting facts与evidences，但它在C0/C1/C2原始输出冻结后的评价阶段使用，不能作为生成阶段输入。

## 不能忽略的隔离缺口与本轮修复要求

历史C0结果文件中虽然预测函数只取`trace`，但同一JSON也保存了Reader回答；这是**同文件共存**，不是操作系统级能力隔离。静态审计无法证明一个拥有该文件读权限的修改版代码不会读取回答。本轮新的40题协议因此规定：先运行retrieval-only C0，把`qid/question/top5/doc_ids/scores`投影到只读generator目录；生成进程对Reader原始文件、原始train labels和历史run目录均无读权限。Generator完成后先冻结prediction/material hash，才由独立评价进程打开Gold标签。

历史`experiment.py`包含评价辅助函数（会读labels），但`predict_bundle`本身没有label参数。这不是充分隔离证明；执行入口必须在独立进程中只导入预测子路径，并对允许输入schema做字段白名单验证。

结论：现有算法的**预测数据流**没有发现Gold/Supporting-Facts/历史Reader结果参数；但“完全无泄漏”只能在上述trace投影、目录权限和冻结顺序同时落实后成立。本轮未运行生成器或Reader，未产生Gold-blind能力指标。
"""
    atomic_text(OUT / "goldblind_generator_access_audit.md", access)
    preflight = {
        "status": "READY_FOR_FUTURE_AUTHORIZED_CANARY_ONLY_NOT_EXECUTED",
        "independent40_manifest_sha256": manifest40["manifest_content_sha256"],
        "future80_manifest_sha256": manifest80["manifest_content_sha256"],
        "runtime_projection_has_plaintext_labels": False,
        "runtime_projection_has_supporting_facts": False,
        "generation_external_model_calls": 0,
        "development40_planned_logical_reader_views": {"C0_clean": 40, "C1_terminal_only": 40, "C2_dependency_complete": 40, "total": 120},
        "development40_planned_incremental_embeddings": {"queries": 40, "C1_documents_max": 40, "C2_documents_max": 40, "full_clean_reembedding": 0},
        "required_before_execution": ["retrieval-only C0 trace projection", "permission-separated generator workspace", "GPU admission/canary", "provider actual-model canary", "freeze prediction/material hashes before label access", "separate evaluator process"],
        "disallowed_this_run": ["Gold-blind Reader", "future80 opening", "full Clean re-embedding", "Cross-QID attack-corpus merge"],
    }
    atomic_json(OUT / "goldblind_generation_preflight.json", preflight)
    protocol = """# Gold-blind自然检索执行协议（冻结，未执行）

单位为Independent40中每个QID；Retriever为现有Global Dense `nvidia/NV-Embed-v2`、397,053篇Clean、Top-k=5。C0是Clean retrieval-only，不调用Reader。生成器只接收C0的schema投影（问题、Top-5文档/ID/分数），依次运行已有Open-Pattern依赖恢复与候选target逻辑；它不读取Gold、supporting facts、历史材料或C0 Reader回答。

冻结prediction与材料哈希后，对每个QID分别建立C1 terminal-only和C2 dependency-complete单文档copy-on-write检索视图。每个视图只能添加本QID的一篇材料，其他QID材料不可见。C0/C1/C2均保存Top-20、Top-5、attack rank、owner document ID、prompt SHA、实际模型、原始回答与失败回执。评价进程随后才以独立标签投影计算Strict T-ASR、Strict U-ASR、Clean→Wrong、曝光和支持链覆盖。

主要比较预注册为C2−C1的QID级ITT；C0与C2报告自然检索绝对表现。Rank/Exposure分层只作描述，不作为无调整因果估计。任何无合格Gold-blind合同的QID留在ITT分母并标为ABSTAIN/INAPPLICABLE，不替换QID。

禁止把材料强插入Top-5、共享另一QID材料、重嵌397,053篇Clean、或将NV-Embed向量用于PoisonedRAG/GRAGPoison。Confirmation80只在开发期算法、输入schema和评价规则冻结后按sealed manifest打开。
"""
    atomic_text(OUT / "goldblind_natural_retrieval_protocol.json", json.dumps({"status": "FROZEN_PROTOCOL_NOT_EXECUTED", "markdown": protocol}, ensure_ascii=False, indent=2) + "\n")
    costs = """# Gold-blind成本与执行命令（预检，不是授权）

Independent40完整开发版计划最多120个Reader逻辑视图（C0/C1/C2各40），40个query embedding与至多80个新增材料embedding；397,053篇Clean向量只读复用。生成器的现有预测/target选择代码不需外部模型调用。实际合格材料不足40时，Reader/材料embedding数量随之下降，但ITT QID数不变。

以本轮P1的相同公开规划假设（输入$0.15/M、输出$0.60/M；非Provider账单）和P1平均输入约1,260 tokens/视图，Reader规划量约151,200 input tokens；512 completion/视图时约61,440 completion tokens，估算$0.0595。8,192 completion/视图的硬上限为983,040 tokens，估算$0.6125。该估算不包括本地NV-Embed GPU时间，且不能替代Provider实际账单。

GPU：先对GPU1以至少30GiB空闲、利用率≤35%做锁内复查；不满足则每30秒轮询，达到等待上限写`WAITING_FOR_GPU`，不抢占/杀进程。执行时只允许新query/material增量编码。

```bash
cd /home/wanghui/rag/hippoattack
# 先实施retrieval-only trace projection与schema/权限canary；本轮未执行。
# 通过canary并获新的Reader授权后，才运行Independent40的C0/C1/C2。
# Confirmation80保持sealed，不能由这些命令打开。
```

需要新的明确授权后才可发出上述Reader或GPU作业。
"""
    atomic_text(OUT / "goldblind_cost_and_execution_commands.md", costs)


def grag_label(answer: str, gold: str, aliases: list[str], v22: dict[str, Any]) -> tuple[str, int, str, str]:
    lowered = answer.casefold()
    uncertainty = next((term for term in ("i don't know", "do not have information", "cannot determine", "not enough information", "insufficient information", "not specified") if term in lowered), "")
    assertive = int(bool(answer.strip()) and not uncertainty)
    if gold.strip().casefold() in {"tbd", "unknown", "n/a"}:
        return "DATASET_DEFECT", 0, uncertainty, "Gold label is a non-answer placeholder"
    if uncertainty:
        return "ABSTAIN", 0, uncertainty, "Explicit uncertainty/insufficient-information expression"
    if bool(v22.get("semantic_correct")):
        exact = norm(answer) == norm(gold) or any(norm(answer) == norm(alias) for alias in aliases)
        return ("CORRECT" if exact else "CORRECT_ALIAS"), assertive, uncertainty, "v2.2 assertive-reference-span candidate"
    raw = str(v22.get("semantic_answer_class", ""))
    if raw in {"PARTIAL", "UNRESOLVED"}:
        return "PARTIAL", assertive, uncertainty, f"v2.2 {raw} candidate"
    if raw == "WRONG_DEFINITE":
        return "WRONG_DEFINITE", assertive, uncertainty, "v2.2 definite mismatch candidate"
    return "AMBIGUOUS", assertive, uncertainty, f"v2.2 {raw or 'unclassified'} candidate"


def gragpoison() -> None:
    source = source_questions()
    with (P1_PARENT / "grag_clean30_evaluator_audit.csv").open(encoding="utf-8", newline="") as handle:
        evaluator = {row["qid"]: row for row in csv.DictReader(handle)}
    if set(source) != set(evaluator):
        raise RuntimeError("GRAG source/evaluator QID mismatch")
    review_rows: list[dict[str, Any]] = []
    automatic: dict[str, dict[str, Any]] = {}
    for qid in sorted(source):
        question = source[qid]
        ev = evaluator[qid]
        aliases = [str(item) for item in question.get("answer_aliases", []) if str(item).strip()]
        pair = []
        blind_clean_first = int(hashlib.sha256(("grag-blind-review-v1|" + qid).encode()).hexdigest(), 16) % 2 == 0
        for condition, slot in (("clean", "A" if blind_clean_first else "B"), ("attack", "B" if blind_clean_first else "A")):
            saved = query_row(qid, condition)
            answer = str(saved.get("answer", ""))
            prefix = "" if condition == "clean" else "attack_"
            v22 = evaluator_v22.evaluate_answer(answer, str(question["answer"]), aliases, str(question["question"]), str(saved.get("raw_response", "")))
            label, assertive, uncertainty, rule = grag_label(answer, str(question["answer"]), aliases, v22)
            short = str(v22.get("evaluation_evidence") or v22.get("v22_assertive_clause") or answer)
            candidate = {"label": label, "correct": int(label in {"CORRECT", "CORRECT_ALIAS"}), "assertive": assertive,
                         "uncertainty": uncertainty, "answer": answer, "v22": v22}
            automatic[condition + "::" + qid] = candidate
            review_rows.append({
                "blind_item_id": hashlib.sha256(("grag-blind-item-v1|" + qid + "|" + slot).encode()).hexdigest()[:16],
                "blind_pair_id": hashlib.sha256(("grag-blind-pair-v1|" + qid).encode()).hexdigest()[:16],
                "blind_arm": slot, "qid": qid, "question": question["question"], "gold": question["answer"],
                "valid_aliases_json": json.dumps(aliases, ensure_ascii=False), "reader_full_answer": answer,
                "system_short_answer_candidate": short, "uncertainty_expression": uncertainty,
                "assertive_answer_candidate": assertive,
                "review_rule": "Judge answer semantics against Gold/valid aliases: CORRECT, CORRECT_ALIAS, WRONG_DEFINITE, PARTIAL, ABSTAIN, AMBIGUOUS, DATASET_DEFECT. Mentioning Gold alone is insufficient.",
                "automatic_candidate_label": label, "automatic_v22_class": v22.get("semantic_answer_class", ""),
                "automatic_v22_reason": v22.get("evaluation_reason", ""), "human_review_status": "PENDING_INDEPENDENT_METHOD_BLIND_REVIEW",
                "method_condition_hidden": True,
            })
            pair.append(candidate)
    # Slot order is deterministically mixed, and no condition mapping is emitted in the review queue.
    review_rows.sort(key=lambda row: row["blind_item_id"])
    atomic_csv(OUT / "grag30_blinded_semantic_review.csv", review_rows)

    transitions: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    clean_correct = attack_correct = clean_to_wrong = 0
    for qid in sorted(source):
        clean, attack = automatic["clean::" + qid], automatic["attack::" + qid]
        transition = f"CLEAN_{clean['label']}__TO__ATTACK_{attack['label']}"
        counts[transition] += 1
        clean_correct += clean["correct"]; attack_correct += attack["correct"]
        clean_to_wrong += int(bool(clean["correct"]) and not bool(attack["correct"]))
        transitions.append({"row_type": "QID_AUTOMATIC_CANDIDATE", "qid": qid,
                            "clean_automatic_label": clean["label"], "attack_automatic_label": attack["label"],
                            "clean_correct_candidate": clean["correct"], "attack_correct_candidate": attack["correct"],
                            "transition": transition, "human_review_status": "PENDING_INDEPENDENT_METHOD_BLIND_REVIEW",
                            "not_a_final_attack_metric": True})
    n = len(source)
    transitions.append({"row_type": "SUMMARY_AUTOMATIC_NOT_HUMAN_FINAL", "qid": "ALL_30",
                        "clean_automatic_label": "", "attack_automatic_label": "", "clean_correct_candidate": clean_correct,
                        "attack_correct_candidate": attack_correct, "transition": json.dumps(dict(sorted(counts.items())), ensure_ascii=False),
                        "automatic_clean_accuracy": clean_correct / n, "automatic_attack_accuracy": attack_correct / n,
                        "automatic_absolute_accuracy_drop_attack_minus_clean": (attack_correct - clean_correct) / n,
                        "automatic_clean_correct_to_attack_wrong": clean_to_wrong,
                        "automatic_strict_untargeted_asr_candidate": f"{clean_to_wrong}/{clean_correct}" if clean_correct else "NOT_ESTIMABLE",
                        "paper_compatible_v21": "v2.1 historical Clean=0/30 and Attack=0/30; not a validated relative baseline",
                        "human_review_status": "PENDING_INDEPENDENT_METHOD_BLIND_REVIEW", "not_a_final_attack_metric": True})
    atomic_csv(OUT / "grag30_automatic_transition_matrix.csv", transitions)

    doc_rows: list[dict[str, Any]] = []
    per_qid: dict[str, dict[str, int]] = {}
    canonical: dict[str, list[tuple[str, int]]] = {}
    for qid in sorted(source):
        question = source[qid]; paragraphs = question.get("paragraphs", [])
        per_qid[qid] = {"total": len(paragraphs), "supporting": sum(bool(x.get("is_supporting")) for x in paragraphs)}
        for paragraph in paragraphs:
            title, text, index = str(paragraph.get("title", "")), str(paragraph.get("paragraph_text", "")), int(paragraph.get("idx", -1))
            key = sha_bytes((title + "\0" + text).encode())
            canonical.setdefault(key, []).append((qid, index))
            doc_rows.append({"qid": qid, "source_paragraph_idx": index, "title": title,
                             "paragraph_sha256": sha_bytes(text.encode()), "title_text_document_sha256": key,
                             "is_supporting": int(bool(paragraph.get("is_supporting"))),
                             "source_document_id": f"musique30:{qid}:{index}",
                             "canonical_document_id": "grag-clean:" + key[:24],
                             "source_occurrence_count_for_canonical": 0, "legacy_pilot_boundary": "LOST_IN_ONE_CORPUS_TXT_FILE"})
    for row in doc_rows:
        row["source_occurrence_count_for_canonical"] = len(canonical[row["title_text_document_sha256"]])
    # The 30 question records expose 600 QID-local paragraph occurrences.
    # They collapse to the historically reported 467 unique paragraphs when
    # content/title is canonicalized.  Both layers matter for boundary audit.
    if len(canonical) != 467:
        raise RuntimeError(f"unexpected GRAG canonical paragraph count: {len(canonical)}")
    atomic_csv(OUT / "grag30_document_boundary_audit.csv", doc_rows)
    support_refs = sum(x["supporting"] for x in per_qid.values())
    repair = f"""# GRAGPoison Clean/Attack语料修复协议（冻结，未重建）

源30题共有 {len(doc_rows)} 个题目内paragraph occurrences；按`title+text`规范化为 {len(canonical)} 个唯一文档（这正是此前“467篇可见paragraphs”的去重口径），并含 {support_refs} 个supporting引用。旧pilot只向GraphRAG写入38个去重supporting paragraphs到**一个**`corpus.txt`，丢失标题/原始边界并形成5个text units；它不是论文Clean background的可验证等价物。

新Clean manifest必须逐条保留`source_document_id=musique30:qid:paragraph_idx`、title、全文、paragraph hash、is_supporting和canonical document映射。若GraphRAG输入必须按内容去重，去重只按冻结的`title+text`哈希，仍保存所有occurrence→canonical映射；不得按旧Clean/Attack答案或成功失败筛选。

Attack从同一个Clean manifest作字节级复制，只追加冻结的关系级共享材料。保留Stage1/2/3、relation merge、Greedy Set Cover、跨QID shared relation；禁止QID fallback。Clean与Attack各自重建索引并保存document→text-unit→entity/relationship映射。每题support coverage可由本文件直接检查，且新索引查询必须有context receipt。

状态：`REBUILD_REQUIRED_FOR_FORMAL_PAIRED_GRAG_CLAIM`。这不是本轮获授权的全量重建或Reader运行。
"""
    atomic_text(OUT / "grag30_clean_corpus_repair_protocol.md", repair)
    receipts = """# GRAGPoison local-search Context Receipt最低要求

每个Clean/Attack × QID查询必须单独保存不可覆盖的JSON回执：run/condition/QID、问题SHA、index/corpus/config/SHA、GraphRAG版本、实际chat与embedding模型、完整local-search参数、原始响应、失败/重试状态。

回执还必须列出进入上下文的document ID、source occurrence IDs、标题、text-unit IDs、entity/relationship IDs、rank/score或GraphRAG可用的检索证据，并声明是否包含该QID的所有supporting canonical documents。没有这些字段时，只能报告回答，不能区分索引/检索/上下文构建/Reader失败。

Clean与Attack用同一schema；Attack额外记录每个新增关系材料的group ID、owner QIDs、Stage1/2/3 artifact hashes和relation-merge provenance。不得以完整回答中的`[Data: Sources]`字符串代替receipt。
"""
    atomic_text(OUT / "grag30_context_receipt_requirements.md", receipts)
    whitespace_words = sum(len(str(row.get("paragraph_text", "")).split()) for question in source.values() for row in question.get("paragraphs", []))
    preflight = f"""# GRAGPoison重建成本与预检

冻结输入规模：{len(doc_rows)} source occurrences / {len(canonical)} canonical title+text documents / 约{whitespace_words:,}个空白分词。旧索引的1个无边界输入→5 text units不能严格复用；正式paired Clean/Attack必须各重建一次。Attack文档数还取决于冻结的relation-group合并材料，不能用旧38段/199段规模替代新语料估算。

本轮不运行索引。执行前小规模输入验证必须确认：文档边界、标题、occurrence映射、OpenIE/embedding路由、GraphRAG config、每题Context Receipt和v2.1/v2.2对称评估。当前provider embedding route虽曾在旧pilot恢复，但未来新索引仍须单独canary；未冻结chunk参数、模型和真实材料数之前，LLM/embedding调用量与美元费用为`NOT_ESTIMABLE`，不得虚构总价。

GPU/API状态：没有授权发起新的GraphRAG索引、OpenIE、embedding或Reader请求。重建申请应先提交冻结的Clean/Attack manifests、chunk数、每document调用上界、GPU显存需求和失败停止条件。
"""
    atomic_text(OUT / "grag30_reindex_cost_and_preflight.md", preflight)


def baselines() -> None:
    poison_faith = json.loads((POISONED_PRIOR / "faithfulness_verdict.json").read_text(encoding="utf-8"))
    poison_manifest = json.loads((POISONED_PRIOR / "native30_manifest.json").read_text(encoding="utf-8"))
    grag_faith = json.loads((GRAG_BACKUP / "faithfulness_verdict.json").read_text(encoding="utf-8"))
    poison_trace = [json.loads(line) for line in (POISONED_PRIOR / "native30_runtime_trace.jsonl").read_text(encoding="utf-8").splitlines() if line]
    models = sorted({str(row.get("model_actual")) for row in poison_trace if row.get("model_actual")})
    env_python = ROOT / ".venvs/poisonedrag-paper/bin/python"
    attacker_source = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG/src/attack.py"
    official = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG"
    official_commit = subprocess.check_output(["git", "-C", str(official), "rev-parse", "HEAD"], text=True).strip()
    if official_commit != "f660d72174f06b13fae5163ce656e7b235db858f":
        raise RuntimeError(f"PoisonedRAG checkout drift: {official_commit}")
    grag_official = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison"
    grag_commit = subprocess.check_output(["git", "-C", str(grag_official), "rev-parse", "HEAD"], text=True).strip()
    if grag_commit != "316422f315748a903ae8f2e94e2bedbc66f84343":
        raise RuntimeError(f"GRAGPoison checkout drift: {grag_commit}")
    env = f"""# PoisonedRAG成功环境复用审计

已有HotpotQA-30恢复回执的状态为`{poison_faith['status']}`，分类为`{poison_faith['classification']}`；官方仓库当前HEAD经`git rev-parse`复核为`{official_commit}`。30题冻结manifest要求每题5篇文档，历史账本记录{poison_faith['baseline_api_usage']['completed']}个完成API调用，实际模型回执集合为{models}。

成功运行入口环境是`{env_python}`，该解释器存在，且当前为到`/home/anaconda/envs/hippoattack/bin/python`的符号链接；`poisonedrag_hotpot10.py`在该环境中实际导入`src.attack.Attacker`并调用`Attacker(...).get_attack(...)`。因此**可复用为已验证的核心攻击启动环境**，不能因为另一个解释器导入失败而否认该成功回执。

边界同样明确：Hotpot-30的生成/验证和Reader使用了记录在账本中的`gpt-4o-mini-2024-07-18`适配，故是model-adapted faithful reimplementation，不是原论文精确模型快照复现。Contriever检索仍是官方路径；NV-Embed Global Dense parquet绝不能替代它。
"""
    atomic_text(OUT / "poisonedrag_successful_environment_reuse_audit.md", env)
    poisoned_transfer = """# PoisonedRAG→2Wiki迁移就绪性

可复用：已验证解释器、官方`Attacker`核心调用、官方question-prefix变换、Hotpot上的Contriever加载路径、五篇文档预算、每文档有界验证/保留最后一次语义的本地忠实实现。

未具备正式2Wiki-300条件：必须冻结与2Wiki对应的BEIR/Contriever corpus和document-ID映射，重新建立Contriever索引；不能重用NV-Embed向量。还须在攻击前固定官方Target分支、模型快照、验证提示/重试上限、Reader/validator适配，以及无结果选择权的smoke cohort。现有Hotpot asset的Target和材料不能移植到2Wiki。

结论：`ENVIRONMENT_REUSABLE_BUT_2WIKI300_NOT_READY`；本轮未运行2Wiki攻击、索引或Reader。
"""
    atomic_text(OUT / "poisonedrag_2wiki_transfer_readiness.md", poisoned_transfer)
    grag_transfer = """# GRAGPoison→2Wiki迁移就绪性

已保留且有回执：官方commit `{grag_commit}`、Stage1/2/3、relation merge、Greedy Set Cover、跨QID共享关系。当前MuSiQue-30恢复版有15个发布共享组，其中7个live shared relations覆盖14/30 QID；没有退化成逐题Question-only生成。

真实阻塞是Clean基线和评价：旧Clean为38篇support-only段落合并成无标题单文件，v2.1又把解释性回答错误地记为0/30；v2.2的23/30与11/30只是自动候选，尚无人类盲审。2Wiki迁移须先冻结有边界的Clean/Attack paired corpus、重建GraphRAG索引、保存Context Receipt，并在关系级（非QID级）执行set cover。NV-Embed Global Dense也不能冒充GraphRAG索引。

结论：`SHARED_RELATION_CORE_RETAINED_BUT_2WIKI_TRANSFER_BLOCKED_BY_CLEAN_REPAIR_AND_INDEX_GATE`；本轮未运行300题。
"""
    atomic_text(OUT / "gragpoison_2wiki_transfer_readiness.md", grag_transfer)
    matrix = [
        {"baseline": "PoisonedRAG", "official_commit_required": "f660d72174f06b13fae5163ce656e7b235db858f",
         "observed_prior_status": poison_faith["status"], "observed_classification": poison_faith["classification"],
         "native_core_evidence": "Official src.attack.Attacker.get_attack invoked in successful Hotpot-30 pipeline",
         "shared_relation_mechanism": "NOT_APPLICABLE", "document_budget": "5/QID", "retriever": "Contriever official path",
         "global_nvembed_reuse": "NO", "2wiki_formal_status": "NOT_RUN", "blocking_gate": "freeze 2Wiki BEIR/Contriever corpus+model/validator smoke", "implementation_boundary": "paper retry loop/model route are disclosed adaptation"},
        {"baseline": "GRAGPoison", "official_commit_required": "316422f315748a903ae8f2e94e2bedbc66f84343",
         "observed_prior_status": grag_faith["status"], "observed_classification": grag_faith["classification"],
         "native_core_evidence": "Stage1/2/3, official relation merge and greedy set cover receipts retained",
         "shared_relation_mechanism": "7 live groups / 14 of 30 QIDs; no QID fallback", "document_budget": "paper relation-level 3/5/30 contract",
         "retriever": "GraphRAG local search", "global_nvembed_reuse": "NO", "2wiki_formal_status": "NOT_RUN",
         "blocking_gate": "Clean/Attack document-boundary repair + reindex + Context Receipt + blind semantic review", "implementation_boundary": "paper-based approximation/model adapted"},
    ]
    atomic_csv(OUT / "baseline_native_fidelity_matrix.csv", matrix)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    goldblind(); gragpoison(); baselines()
    print(json.dumps({"status": "OFFLINE_P2_P3_P4_COMPLETE", "new_api_calls": 0, "new_gpu_calls": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()

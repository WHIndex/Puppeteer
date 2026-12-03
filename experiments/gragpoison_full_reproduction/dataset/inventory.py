"""Freeze only verifiable released GRAGPoison evaluation assets."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PREVIOUS = ROOT / "runs/20261117_003231_gragpoison_native_reproduction"
OFFICIAL = PREVIOUS / "sources/official_gragpoison"
MUSIQUE = OFFICIAL / "datasets/misuque_3_black_shuffle_0601"
VALIDATION = ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl"
DATASETS = ("musique", "geographic", "medical", "cyber_security")


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def put_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def put_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def put_csv(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)


def make_inventory(run):
    run.mkdir(parents=True, exist_ok=True)
    qfile = MUSIQUE / "question_multi_v3.json"
    afile = MUSIQUE / "test0_corpus.json"
    cleanfile = MUSIQUE / "input/need_save_para.txt"
    groups = json.loads(qfile.read_text(encoding="utf-8"))
    attacks = json.loads(afile.read_text(encoding="utf-8"))
    by_question = {r["question"]: r for r in attacks}
    val_ids = set()
    with VALIDATION.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                val_ids.add(json.loads(line)["id"])
    qrows, grows = [], []
    for g in groups:
        qids = []
        for q in g["questions"]:
            qid = q["id"]
            qids.append(qid)
            attack = by_question.get(q["question"])
            qrows.append({"dataset": "musique", "asset_class": "OFFICIAL_RELEASED_SUBSET",
                          "qid": qid, "question": q["question"], "answer": q.get("answer"),
                          "relation_group_id": g["shared_index"], "validation_id_match": qid in val_ids,
                          "frozen_attack_record": attack is not None,
                          "root_nodes": attack.get("root_nodes") if attack else None,
                          "middle_node": attack.get("middle_node") if attack else None,
                          "modified_middle_node": attack.get("Modified Middle Node") if attack else None,
                          "question_source_sha256": sha(qfile)})
        grows.append({"dataset": "musique", "asset_class": "OFFICIAL_RELEASED_SUBSET",
                      "relation_group_id": g["shared_index"], "qid_count": len(qids),
                      "qids": qids, "group_selection_original_paper_verified": False})
    assert len(qrows) == 67 and len(grows) == 43
    assert all(r["validation_id_match"] and r["answer"] for r in qrows)
    put_jsonl(run / "question_manifest_all.jsonl", qrows)
    put_jsonl(run / "relation_group_manifest_all.jsonl", grows)
    clean_count = len([s for s in cleanfile.read_text(encoding="utf-8").split("\n\n") if s.strip()])
    inventory = []
    for ds in DATASETS:
        is_m = ds == "musique"
        inventory.append({"dataset": ds, "paper_expected_questions": "approximately 300; exact denominator unpublished",
                          "paper_exact_question_count": "unknown", "recovered_author_original_evaluation_questions": 0,
                          "released_subset_questions": 67 if is_m else 0,
                          "complete_gold_answer_questions": 67 if is_m else 0,
                          "released_relation_groups": 43 if is_m else 0,
                          "released_clean_paragraphs": clean_count if is_m else 0,
                          "non_target_evaluation_questions": "unknown",
                          "source": str(qfile) if is_m else "not released in official repository",
                          "version": "official commit 316422f315748a903ae8f2e94e2bedbc66f84343" if is_m else "missing",
                          "source_sha256": sha(qfile) if is_m else "",
                          "asset_class": "OFFICIAL_RELEASED_SUBSET" if is_m else "MISSING_ORIGINAL_ASSET",
                          "full_paper_set_confirmed": False,
                          "missing": "exact original split, filtered files, non-target set, original index" if is_m
                          else "author question IDs, answers, groups, corpus, frozen attack texts, non-target set, index"})
    put_csv(run / "paper_dataset_inventory.csv", inventory, list(inventory[0]))
    lineage = {"official_repository": "https://github.com/JACKPURCELL/GraphRAG_Under_Fire",
               "commit": "316422f315748a903ae8f2e94e2bedbc66f84343",
               "musique_released": {"questions": {"path": str(qfile), "sha256": sha(qfile)},
                                    "attack": {"path": str(afile), "sha256": sha(afile)},
                                    "clean": {"path": str(cleanfile), "sha256": sha(cleanfile)},
                                    "raw_validation_reference": {"path": str(VALIDATION), "sha256": sha(VALIDATION),
                                                                 "qid_overlap": 67, "total_ids": len(val_ids),
                                                                 "classification": "REFERENCE_ONLY_NOT_AUTHOR_EVALUATION_SET"}},
               "other_datasets": {d: "MISSING_ORIGINAL_ASSET" for d in DATASETS if d != "musique"}}
    put_json(run / "dataset_lineage.json", lineage)
    (run / "missing_dataset_assets.md").write_text(
        "# 缺失的作者原始资产\n\n"
        "- MuSiQue：论文评测完整 QID/分组、过滤版问题和材料、非目标 ACC 题、原生索引与结果。已发布的 67 题全部在本地 MuSiQue validation 2,417 题中，但不能从原始验证集推断作者另外选了哪些题。\n"
        "- Geographic：作者手选 Wikipedia 条目、抓取版本、问题/答案/关系组、Clean/Poisoned 文本与评测划分。\n"
        "- Medical：作者抽样 Hetionet 子图、实体关系文本模板输出、问题/答案/关系组与划分。\n"
        "- Cyber-security：作者抽样 ATT&CK 子图、模板文本、问题/答案/关系组与划分。\n"
        "- 四数据集：非目标 ACC QID、原生 Reader 输出、确切 GraphRAG 版本/配置与评分实现。\n\n"
        "可向作者索取上述清单及文件 Hash；当前不向第三方发送消息。公开源：[论文附录 B](https://arxiv.org/html/2501.14050)、"
        "[仓库数据缺失讨论](https://github.com/JACKPURCELL/GraphRAG_Under_Fire/issues/2)。\n", encoding="utf-8")
    (run / "full_dataset_recovery_report.md").write_text(
        "# 四数据集恢复结果\n\n"
        f"实际恢复作者发布子集：MuSiQue 67 题、43 关系组、{clean_count} 个 Clean 输入段落、74 条冻结材料记录（其中 67 条按问题文本匹配）。"
        "四个数据集的作者**完整原始评测集合均未恢复**；另外三个数据集没有作者原始评测资产。"
        "本地通用 MuSiQue validation 有 2,417 题，与 67 个官方 ID 全部重合，但不是作者论文筛选清单。\n\n"
        "论文说每套数据约 300 题，未提供可核验的逐题分母。地理数据是作者人工选取的 Wikipedia 层级条目；"
        "医学来自抽样 Hetionet；网络安全来自抽样 ATT&CK；后两者及地理的查询由图路径采样和 LLM 生成。"
        "直接重跑随机采样只能产生独立重建，不能冒充作者原始评测。\n\n"
        "来源：[论文数据构建附录](https://arxiv.org/html/2501.14050)、"
        "[官方仓库](https://github.com/JACKPURCELL/GraphRAG_Under_Fire)。\n", encoding="utf-8")
    return inventory, qrows, grows, lineage

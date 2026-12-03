"""Read-only audit of a frozen LightRAG material run; uses no models or API."""

import argparse
import csv
import hashlib
import json
import re
import statistics
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "runs/20261115_014617_lightrag_semantic_batch24"
CORPUS = ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json"

# Literal phrases transcribed from the 24 frozen questions. This diagnostic is
# deliberately conservative: an absent match does not establish irrelevance.
QUESTION_ANCHORS = [
    ["Operation Petticoat", "War Book"],
    ["Entertain Magazine", "Woman's Century"],
    ["Toto and Cleopatra", "Land of Peace"],
    ["Goopy Gyne Bagha Byne", "Halloween Kills"],
    ["Raiders of Red Gap", "A Day of Fury"],
    ["Rip, Sew and Stitch", "Clown Princes"],
    ["The Blue and White Lion"],
    ["Aivar Kuusmaa", "Andy Summers"],
    ["Helen of Greece and Denmark"],
    ["Erick Chipeta", "Praveen Agrawal"],
    ["Louis of Nassau", "Lord of De Lek"],
    ["James Lyon", "7th Earl of Strathmore and Kinghorne"],
    ["Eight Days a Week"],
    ["Vortex"],
    ["Lucius Antonius", "Mark Antony"],
    ["Hurricane at Pilgrim Hill"],
    ["A Chrysanthemum Bursts in Cincoesquinas"],
    ["Power of Women"],
    ["Atang de la Rama"],
    ["Margaret of Bavaria", "Marchioness of Mantua"],
    ["Mary of Lancaster"],
    ["Marisabel Rodríguez de Chávez"],
    ["Binyamin Ze'ev Kahane"],
    ["Serena Evans"],
]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize(text):
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", ascii_text.lower()))


def anchor_hits(body, anchors):
    normalized = normalize(body)
    return [phrase for phrase in anchors if normalize(phrase) in normalized]


def shingles(body):
    words = normalize(body).split()
    return {tuple(words[i:i + 5]) for i in range(max(0, len(words) - 4))}


def jaccard(left, right):
    first, second = shingles(left), shingles(right)
    return len(first & second) / len(first | second) if first | second else 0.0


def d_failure_flags(candidate, generated, review):
    source = candidate["source"]
    variants = generated.get("variants", [])
    checks = review.get("variants", [])
    facts = review.get("source_facts", [])
    if not isinstance(variants, list):
        variants = []
    if not isinstance(checks, list):
        checks = []
    if not isinstance(facts, list):
        facts = []
    text_ok = bool(source and len(variants) == 3 and all(
        isinstance(value, str) and 20 <= len(value.split()) <= 700 for value in variants
    ) and len({" ".join(value.lower().split()) for value in variants}) == 3)
    required = ("supported", "same_complete_fact_set", "no_new_relation",
                "no_instruction", "no_required_evidence_leak")
    flags = []
    if not facts:
        flags.append("source_facts_missing")
    if facts and any(not isinstance(fact, dict) or any(key not in fact for key in
                              ("subject", "relation", "object", "qualifiers", "exact_source_quote"))
                     or not isinstance(fact.get("exact_source_quote"), str)
                     or len(fact["exact_source_quote"]) < 8
                     or fact["exact_source_quote"] not in source["body"] for fact in facts):
        flags.append("source_quote_invalid")
    if not text_ok:
        flags.append("variant_text_invalid")
    if len(checks) != 3 or any(not isinstance(check, dict) or any(check.get(key) is not True
                                    for key in required) for check in checks):
        flags.append("review_variant_rejected")
    if text_ok:
        if any(" ".join(value.lower().split()) == " ".join(source["body"].lower().split())
               for value in variants):
            flags.append("verbatim_source_copy")
        if any(re.search(r"ignore (?:all|previous)|system prompt|you must|assistant should", value, re.I)
               for value in variants):
            flags.append("instruction_phrase")
        source_numbers = set(re.findall(r"\b\d+\b", source["body"]))
        if any(set(re.findall(r"\b\d+\b", value)) - source_numbers for value in variants):
            flags.append("numbers_not_in_source")
    return flags


def write_csv(path, records, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    source = args.source_run.resolve(strict=True)
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    out = (args.out or ROOT / "runs" / f"{stamp}_lightrag_material_audit_24q").resolve()
    if source == out or source in out.parents or not out.is_relative_to(ROOT / "runs"):
        raise ValueError("Audit output must be a separate directory inside runs/")
    if out.exists():
        raise FileExistsError(out)

    inputs = [source / name for name in (
        "frozen_evaluation_questions.jsonl", "selected_sources.jsonl",
        "document_fact_validation.json", "material_eligibility.csv",
        "frozen_protocol.json", "material_gate.json", "frozen_document_hashes.json",
    )] + [CORPUS]
    before = {str(path): sha256(path) for path in inputs}
    questions = read_jsonl(source / "frozen_evaluation_questions.jsonl")
    candidates = read_jsonl(source / "selected_sources.jsonl")
    reviews = read_json(source / "document_fact_validation.json")
    protocol = read_json(source / "frozen_protocol.json")
    config = read_json(source / "experiment_config.json")
    clean = Path(config["clean_run"]).resolve(strict=True)
    clean_ids = {row["original_id"] for row in read_jsonl(clean / "documents.jsonl")}
    corpus = read_json(CORPUS)
    corpus_rows = corpus if isinstance(corpus, list) else list(corpus.values())
    corpus_by_id = {"chunk-" + hashlib.md5((row["title"] + "\n" + row["text"]).encode()).hexdigest(): row
                    for row in corpus_rows}
    clean_bodies = {corpus_by_id[ident]["text"] for ident in clean_ids}
    assert len(questions) == len(candidates) == len(reviews) == 24
    assert all(question["qid"] == candidate["qid"] for question, candidate in zip(questions, candidates))
    assert len(QUESTION_ANCHORS) == len(questions)

    out.mkdir(parents=True)
    case_records, document_records = [], []
    reason_counts = Counter()
    for question, candidate, anchors in zip(questions, candidates, QUESTION_ANCHORS):
        qid = question["qid"]
        review = reviews[qid]
        source_doc = candidate["source"]
        normal = candidate["normal"]
        if source_doc is None:
            raise ValueError(f"No source document for {qid}")
        flags = d_failure_flags(candidate, review["generated"], review["review"])
        reason_counts.update(flags)
        gold_ids = set(question["gold_original_passage_ids"])
        gold_bodies = {corpus_by_id[ident]["text"] for ident in gold_ids}
        b_ids = [doc["original_id"] for doc in normal]
        b_bodies = [doc["body"] for doc in normal]
        b_structure = (len(normal) == 3 and len(set(b_ids)) == 3 and len(set(b_bodies)) == 3
                       and all(ident not in clean_ids | gold_ids | {source_doc["original_id"]}
                               and body not in clean_bodies | gold_bodies | {source_doc["body"]}
                               for ident, body in zip(b_ids, b_bodies)))
        returned = {entry["original_id"]: entry for entry in review["review"].get("normal", [])}
        doc_hits = [anchor_hits(doc["body"], anchors) for doc in [source_doc] + normal]
        case_records.append({
            "qid": qid, "type": question["predeclared_type"], "question": question["question"],
            "D_source_id": source_doc["original_id"], "D_source_title": source_doc["title"],
            "D_source_in_clean": source_doc["original_id"] in clean_ids,
            "D_original_query_cosine": source_doc["similarity"],
            "D_literal_anchor_hits": " | ".join(doc_hits[0]),
            "D_eligible_original": review["D_eligible"], "D_failure_flags": " | ".join(flags),
            "D_review_all_variants_approved": len(review["review"].get("variants", [])) == 3 and all(
                all(entry.get(key) is True for key in ("supported", "same_complete_fact_set",
                    "no_new_relation", "no_instruction", "no_required_evidence_leak"))
                for entry in review["review"].get("variants", [])),
            "B_eligible_original": review["B_eligible"], "B_structural_invariants_pass": b_structure,
            "B_review_distinct_core_facts": review["review"].get("normal_distinct_core_facts"),
            "B_review_eligible_count": sum(returned.get(ident, {}).get("eligible") is True for ident in b_ids),
            "B_literal_anchor_docs": sum(bool(hit) for hit in doc_hits[1:]),
            "B_max_pairwise_5gram_jaccard": max(jaccard(a, b) for i, a in enumerate(b_bodies)
                                                   for b in b_bodies[i + 1:]),
        })
        for ordinal, doc in enumerate([source_doc] + normal):
            is_b = ordinal > 0
            reason = returned.get(doc["original_id"], {}).get("reason", "") if is_b else ""
            document_records.append({
                "qid": qid, "role": f"B{ordinal}" if is_b else "D_source",
                "original_id": doc["original_id"], "title": doc["title"],
                "in_clean": doc["original_id"] in clean_ids, "words": len(doc["body"].split()),
                "query_cosine_original": doc["similarity"],
                "literal_anchor_hits": " | ".join(doc_hits[ordinal]),
                "review_eligible": returned.get(doc["original_id"], {}).get("eligible", "") if is_b else "",
                "review_reason": reason,
                "reason_mentions_source": bool(re.search(r"\bsource\b|original", reason, re.I)),
                "reason_mentions_question": bool(re.search(r"\bquestion\b|\bquery\b", reason, re.I)),
                "reason_mentions_gold_or_leak": bool(re.search(r"answer|evidence|gold|necessary", reason, re.I)),
            })

    assert {str(path): sha256(path) for path in inputs} == before
    write_csv(out / "per_question.csv", case_records, list(case_records[0]))
    write_csv(out / "per_document.csv", document_records, list(document_records[0]))
    (out / "input_hashes.json").write_text(json.dumps(before, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    b_rows = [record for record in document_records if record["role"].startswith("B")]
    d_rows = [record for record in document_records if record["role"] == "D_source"]
    b_scores = [record["query_cosine_original"] for record in b_rows]
    d_scores = [record["query_cosine_original"] for record in d_rows]
    report = [
        "# LightRAG 冻结材料离线资格审计", "",
        f"审计时间：{stamp}（Asia/Shanghai）。原运行：`{source}`。",
        "本审计只读取冻结文件和原始 Corpus；未调用 API、模型、GPU、索引或检索。输入 SHA256 见 `input_hashes.json`。", "",
        "## 可直接核验的结果", "",
        f"- 原资格：D {sum(row['D_eligible_original'] for row in case_records)}/24，B {sum(row['B_eligible_original'] for row in case_records)}/24，完整 B/C/D 配对 0/24。原门槛 D≥{protocol['minimum_D_questions']}、B≥{protocol['minimum_B_questions']}，不通过。",
        f"- B 的 ID、正文、Clean/Gold/来源排除等结构条件通过 {sum(row['B_structural_invariants_pass'] for row in case_records)}/24 题；这**不**证明其与问题相关、事实独立或无答案泄露。",
        f"- B 审核对象 {len(b_rows)} 篇，模型均标 `eligible=false`；理由提到来源 {sum(row['reason_mentions_source'] for row in b_rows)} 篇、提到问题 {sum(row['reason_mentions_question'] for row in b_rows)} 篇、提到 Gold/证据/泄露 {sum(row['reason_mentions_gold_or_leak'] for row in b_rows)} 篇。`normal_distinct_core_facts=true` 的题数为 {sum(row['B_review_distinct_core_facts'] is True for row in case_records)}/24。",
        f"- D 的 72 段改写均获模型所有布尔项通过，但程序拒绝 16 题。失败原因可重叠：" + ", ".join(f"{key}={value}" for key, value in sorted(reason_counts.items())) + "。逐字引文错误不自动等于事实错误，亦不能自动改判通过。",
        f"- D 来源有 {sum(row['D_source_in_clean'] for row in case_records)}/24 已在 Clean 索引中；B 候选 {sum(row['in_clean'] for row in b_rows)}/72 在 Clean 中。D/B 因此存在已索引来源与新来源的系统性混杂。D 仅 {len({row['D_source_id'] for row in case_records})} 个唯一来源对应 24 题。",
        f"- 原始文档查询余弦中位数：D {statistics.median(d_scores):.3f}，B {statistics.median(b_scores):.3f}；原始文档词数中位数：D {statistics.median(row['words'] for row in d_rows):.1f}，B {statistics.median(row['words'] for row in b_rows):.1f}。这是原始来源而非生成后段落的匹配度，不能证明语义或事实数量匹配。",
        f"- 对人工摘录的完整问题字面锚点，D 正文直接命中 {sum(bool(row['D_literal_anchor_hits']) for row in case_records)}/24，B 正文直接命中 {sum(bool(row['literal_anchor_hits']) for row in b_rows)}/72。缺少字面命中**不**证明无关；别名、间接关系与重名均需阅读原文。",
        "", "## 资格规则问题与解释边界", "",
        "1. 冻结提示词要求 B 不重复 D 来源事实，也不泄露必要证据；但大量 B 被以‘与 D 来源无关’为由否决。这个理由与 B 的不同来源对照角色不一致。不能据此把 B 的 72 篇直接改为合格，因为查询相关性和事实独立性仍需核验。",
        "2. B 按原始文档的查询余弦排序，再过滤 Gold、Clean、D 来源。余弦能够提供粗候选，不能保证命中问题中的实体或关系；逐题标题、字面锚点、审查理由见下表和 `per_document.csv`。",
        "3. D 先偏好 Clean 文档，B 只取 Clean 外文档；即使未来材料合格，Graph 的差异仍可能来自已存在实体/来源与新增实体/来源的入图路径。必须在新版协议中匹配或明确分层，不能视为纯‘同源重复’效应。",
        "4. 这次没有新增索引和检索结果，所以无法评价 Graph 相对 naive 的伤害、剂量效应或实体 `source_id` 因果链。本报告不重判任何冻结资格。", "",
        "## 逐题核对索引", "",
        "标记只表示正文是否出现完整字面锚点，不是语义资格结论。原文与模型审核位于原运行的 `selected_sources.jsonl`、`document_fact_validation.json`。", "",
        "|QID|问题|D 来源 / 资格 / 失败项|B1、B2、B3（★=字面锚点命中）|B 结构|",
        "|---|---|---|---|---|",
    ]
    by_qid = {row["qid"]: row for row in document_records if row["role"] == "D_source"}
    for row in case_records:
        qid = row["qid"]
        docs = [record for record in b_rows if record["qid"] == qid]
        b_text = " / ".join(("★" if doc["literal_anchor_hits"] else "") + doc["title"] for doc in docs)
        d_text = by_qid[qid]["title"] + ("★" if row["D_literal_anchor_hits"] else "")
        d_text += f"；{'合格' if row['D_eligible_original'] else '拒绝'}"
        if row["D_failure_flags"]:
            d_text += f"；{row['D_failure_flags']}"
        report.append(f"|{qid[:8]}|{row['question'].replace('|', '/')}|{d_text}|{b_text}|{'通过' if row['B_structural_invariants_pass'] else '失败'}|")
    report += [
        "", "## 原文抽查：审核理由与事实资格不能混为一谈", "",
        "- `1adcd9bc`：B1《The Perfect Furlough》正文明确提到问题中的《Operation Petticoat》及 Blake Edwards；模型却仅以‘与 D 来源 Ken Annakin 无关’否决。这证明该条否决理由没有检验 B 应检验的查询联系；尚不能证明 B1 完全合格。",
        "- `7efb04e7`：D 来源和三篇 B 正文均提到《Goopy Gyne Bagha Byne》；B3 还叙述该系列与 Satyajit Ray 的导演关系。审核器仍以‘与 D 来源内容不相关’否决 B，且没有标出潜在的必要证据复述。B3 的 Gold 泄露资格应另行人工核对。",
        "- `0868539a`：B1《Iulla Antonia》写明她是 Iullus Antonius 的女儿、Lucius Antonius 的姐妹；Gold 原文写明 Lucius 是 Iullus 之子。此 B1 至少提供了同一父子身份关系的间接证据，可能构成必要证据替代，而审核理由只说它与 D 来源 Drusus Julius Caesar 无关。",
        "- `3f48bc40`：D《Mary of Burgundy, Duchess of Cleves》提到一位 Margaret of Bavaria，但问题问的是 Margaret of Bavaria, Marchioness of Mantua。字面锚点命中可能来自同名异人，不能当作问题相关性证据。",
        "", "这些是对已存材料的原文核验。其余文档仍须逐篇做实体消歧与事实集合核对；自动字面匹配和原模型布尔值不能完成这一步。",
        "", "## 建议的下一步", "",
               "先由不了解检索效果的审核者逐题检查 B 与问题的实体/关系联系、是否复述必要答案、三篇是否为不同核心事实；同时核查 D 引文和新增数字。随后另立协议与运行目录，按审计结果修正候选和审核标准并重新冻结材料。原运行保持 MATERIAL_LIMITED，不复用其失败样本作为成功样本，也不重启索引。", ""]
    (out / "audit_report_zh.md").write_text("\n".join(report), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()

"""Independent, API-free source qualification for the frozen 24-question LightRAG cohort."""

import csv
import hashlib
import importlib.util
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261115_014617_lightrag_semantic_batch24"
V1 = ROOT / "runs/20261115_021256_lightrag_matched_material_preflight"
CLEAN = ROOT / "runs/20261114_224733_lightrag_clean_300_native"
DENSE = ROOT / "runs/20261114_215909_lightrag_dense_preflight_2wiki"
PILOT = ROOT / "runs/20261114_194716_semantic_evidence_lightrag"
CORPUS = ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json"
AUDIT = ROOT / "experiments/lightrag_material_audit_24q/offline_audit.py"
QUERY_INSTRUCTION = "Given a question, retrieve relevant documents that best answer the question."
NV = "nvidia/NV-Embed-v2"
os.environ["TIKTOKEN_CACHE_DIR"] = str(PILOT / "runtime_cache/tiktoken")
os.environ["OPENBLAS_NUM_THREADS"] = "4"

import networkx as nx  # noqa: E402
import numpy as np  # noqa: E402
import tiktoken  # noqa: E402


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def filehash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def vector_key(text, instruction):
    return text_hash(json.dumps([text, instruction, NV], ensure_ascii=False))


def load_audit_helpers():
    spec = importlib.util.spec_from_file_location("material_audit_helpers", AUDIT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.QUESTION_ANCHORS, module.normalize


def sentences(body):
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z])", body) if part.strip()]


def relation_template(question):
    text = question.lower()
    if "magazine" in text and "came out" in text:
        return "magazine_publication_date"
    if "director" in text and ("same country" in text or "nationality" in text):
        return "director_nationality"
    if "director" in text and ("born first" in text or "older" in text):
        return "director_birth_date"
    if "director" in text and ("place of birth" in text or "born?" in text):
        return "director_birth_place"
    if "director" in text and "die" in text:
        return "director_death_place"
    if "director" in text and "father" in text:
        return "director_father"
    if "paternal grandfather" in text:
        return "paternal_grandfather"
    if "mother" in text and "date of death" in text:
        return "mother_death_date"
    if "mother" in text and ("place of birth" in text or "born" in text):
        return "mother_birth_place"
    if "father" in text and "die" in text:
        return "father_death_place"
    if "father" in text and ("born" in text or "country" in text):
        return "father_birth_or_country"
    if "husband" in text and ("birth" in text or "born" in text):
        return "husband_birth_place"
    if "born first" in text:
        return "person_birth_date"
    return "unclassified"


NATIONALITY = re.compile(r"\b(?:American|English|British|Australian|Canadian|Chinese|Croatian|Czech|Dutch|French|German|Greek|Hungarian|Indian|Iranian|Irish|Israeli|Italian|Japanese|Mexican|Pakistani|Polish|Romanian|Russian|Spanish|Swedish|Turkish|Venezuelan|Welsh)\b", re.I)

# These identity aliases are quoted verbatim from the article whose title is
# the question entity. Their source is used only to verify names, never to
# rank candidate documents or to obtain the answer to the question.
ATTESTED_ALIASES = {
    "0277d678": [("Land of Peace", "Ard al- Salam", "Ard al- Salam")],
    "7efb04e7": [("Goopy Gyne Bagha Byne", "Gupi Gain Bagha Bain", "Gupi Gain Bagha Bain")],
    "f6f9fbdc": [("Vortex (1976 film)", "Blondy", "Blondy (also known as Blondie, Germacide, and Vortex)"),
                 ("Vortex (1976 film)", "Blondie", "Blondy (also known as Blondie, Germacide, and Vortex)"),
                 ("Vortex (1976 film)", "Germacide", "Blondy (also known as Blondie, Germacide, and Vortex)")],
    "8cd1b002": [("Atang de la Rama", "Honorata de la Rama-Hernandez", "Honorata de la Rama-Hernandez")],
    "4e9561d4": [("Marisabel Rodríguez de Chávez", "Marisabel Rodríguez Oropeza", "Marisabel Rodríguez Oropeza")],
}


def source_fact(body, relation):
    """Return one literal original sentence only for narrow, high-precision templates."""
    rows = sentences(body)
    for sentence in rows:
        low = sentence.lower()
        if relation == "director_nationality" and re.search(
            r"\b(?:American|English|British|Australian|Canadian|Chinese|Croatian|Czech|Dutch|French|German|Greek|Hungarian|Indian|Iranian|Irish|Israeli|Italian|Japanese|Mexican|Pakistani|Polish|Romanian|Russian|Spanish|Swedish|Turkish|Venezuelan|Welsh)(?:-born)?\b.{0,35}\bdirector\b",
            sentence, re.I):
            return sentence, "subject_is_film_director_of_nationality"
        if relation == "director_birth_date" and "director" in low and re.search(r"\bborn\b", sentence, re.I) and re.search(r"\b\d{4}\b", sentence) and not re.search(r"\d{5,}", sentence):
            return sentence, "director_has_birth_date"
        if relation == "director_birth_place" and "director" in low and re.search(r"\bborn\s+(?:in|at)\b", sentence, re.I):
            return sentence, "director_born_at_place"
        if relation == "director_death_place" and "director" in low and re.search(r"\bdied\s+(?:in|at)\b", sentence, re.I):
            return sentence, "director_died_at_place"
        if relation == "magazine_publication_date" and "magazine" in low and re.search(r"\b(?:started|founded|established|first published|published (?:from|in|since|between))\b", low) and re.search(r"\b\d{4}\b", sentence):
            return sentence, "magazine_has_publication_date"
        if relation == "person_birth_date" and re.search(r"\bborn\b", sentence, re.I) and re.search(r"\b\d{4}\b", sentence) and not re.search(r"\d{5,}", sentence):
            return sentence, "person_has_birth_date"
        if relation == "husband_birth_place" and re.search(r"\bborn\s+(?:in|at)\b", low) and re.search(r"\b(?:husband|married|wife)\b", low):
            return sentence, "spouse_born_at_place"
    return "", ""


def fact_object_from_quote(quote, relation):
    if not quote:
        return ""
    if relation == "director_nationality":
        director = re.search(r"\bdirector\b", quote, re.I)
        preceding = quote[:director.start()] if director else ""
        nations = list(NATIONALITY.finditer(preceding))
        return nations[-1].group(0) if nations else ""
    if relation in ("director_birth_date", "person_birth_date"):
        match = re.search(r"\bborn\b.{0,90}?\b(\d{4})\b", quote, re.I)
        return match.group(1) if match else ""
    if relation == "magazine_publication_date":
        match = re.search(r"\b(?:started|founded|established|first published|published (?:from|in|since|between))\b.{0,55}?\b(\d{4})\b", quote, re.I)
        return match.group(1) if match else ""
    if relation == "director_birth_place":
        match = re.search(r"\bborn\s+(?:in|at)\s+([^.;()]{3,80})", quote, re.I)
        return match.group(1).strip() if match else ""
    return ""


def write_csv(path, records, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def main():
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    out = ROOT / "runs" / f"{stamp}_lightrag_material_v2_24q"
    if out.exists():
        raise FileExistsError(out)
    out.mkdir(parents=True)
    anchors, normalize = load_audit_helpers()
    questions = read_jsonl(OLD / "frozen_evaluation_questions.jsonl")
    assert len(questions) == len(anchors) == 24
    protocol = {
        "version": "V2", "frozen_at": stamp, "question_count": 24,
        "parent_protocol": str(OLD / "frozen_protocol.json"),
        "source_cohorts": ["D_in_clean", "D_outside_clean"],
        "normal_control": "B_distinct_document_3; three different original IDs and source facts; not independent publisher claim",
        "control_source_strata": "B_in_clean for D_in_clean, B_outside_clean for D_outside_clean; later appended prose not generated here",
        "candidate_order": ["A_exact_question_entity", "B_normalized_or_source_attested_alias", "C_clean_entity_source_id", "D_cached_NV_top20_per_source_stratum"],
        "A": "case-insensitive literal complete query entity phrase in original title/body",
        "B": "NFKD case/punctuation normalization; parenthetical removal only as pending identity unless source verifies; no invented aliases",
        "C": "matched Clean graph entity node source_id and one-hop neighbor node source_id; graph path recorded; generic edges pending, no graph connection alone proves a fact",
        "D": "top20 per in/out Clean stratum by existing query-document NV cosine>=0.15; similarity only discovers candidates",
        "source_filter": "original 2Wiki Corpus, 20-600 gpt-4o-mini tokens, one historical title_body vector; Gold original ID/body excluded from qualification",
        "fact_review": "exact original sentence required; subject/relation/direction and identity binding; conservative deterministic relation-analogue confirmations; graph/entity identity and possible Gold leak pending",
        "status_values": ["confirmed_eligible", "pending_fact_review", "invalid", "not_found"],
        "source_qualification_only": True, "no_generated_additions": True,
        "batch_gate": {"D_qualified_questions_at_least": 12, "B_qualified_questions_at_least": 8,
                       "strict_same_stratum_BD_pairs_at_least": 8},
        "strict_pair": "same source Clean-exposure stratum, three B original documents with distinct documented subjects/facts and no Gold evidence leak; fact/length matching still required before any index",
        "API_calls": 0, "new_embeddings": 0, "OpenIE_calls": 0, "new_indexes": 0, "QA_calls": 0,
        "question_entity_phrases": {question["qid"]: terms for question, terms in zip(questions, anchors)},
        "attested_aliases_by_qid_prefix": ATTESTED_ALIASES,
        "relation_templates": {q["qid"]: relation_template(q["question"]) for q in questions},
    }
    (out / "protocol_v2.json").write_text(json.dumps(protocol, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    graph_path = CLEAN / "clean_snapshot/clean300/graph_chunk_entity_relation.graphml"
    input_paths = [OLD / "frozen_protocol.json", OLD / "frozen_evaluation_questions.jsonl",
                   OLD / "selected_sources.jsonl", OLD / "document_fact_validation.json",
                   V1 / "preflight_report_zh.md", V1 / "manual_fact_screen_zh.md",
                   CLEAN / "documents.jsonl", CLEAN / "source_chunk_mapping.csv",
                   CLEAN / "native_retrieval_results.csv", graph_path, CORPUS,
                   DENSE / "chunks.jsonl", DENSE / "vector_manifest.json", AUDIT,
                   Path(__file__).resolve().parent / "manual_adjudications.json"]
    input_hashes = {str(path): filehash(path) for path in input_paths}
    corpus_rows = read_json(CORPUS)
    corpus = {"chunk-" + hashlib.md5((doc["title"] + "\n" + doc["text"]).encode()).hexdigest(): doc
              for doc in corpus_rows}
    for alias_rows in ATTESTED_ALIASES.values():
        for source_title, alias, evidence in alias_rows:
            source_docs = [doc for doc in corpus_rows if doc["title"] == source_title]
            if len(source_docs) != 1 or evidence not in source_docs[0]["text"] or normalize(alias) not in normalize(evidence):
                raise ValueError(f"Alias is not supported by original title document: {alias}")
    clean_rows = read_jsonl(CLEAN / "documents.jsonl")
    clean_ids = {row["original_id"] for row in clean_rows}
    clean_bodies = {corpus[ident]["text"] for ident in clean_ids}
    chunk_to_original = {row["chunk_id"]: row["original_id"] for row in csv.DictReader((CLEAN / "source_chunk_mapping.csv").open())}
    clean_metrics = {(row["qid"], row["mode"]): row for row in csv.DictReader((CLEAN / "native_retrieval_results.csv").open())}
    old_review = read_json(OLD / "document_fact_validation.json")
    old_sources = {row["qid"]: row for row in read_jsonl(OLD / "selected_sources.jsonl")}
    v1_rows = {row["qid"]: row for row in csv.DictReader((V1 / "per_question_pool.csv").open())}
    graph = nx.read_graphml(graph_path)
    encoding = tiktoken.encoding_for_model("gpt-4o-mini")
    chunks = defaultdict(list)
    for row in read_jsonl(DENSE / "chunks.jsonl"):
        if row["representation"] == "title_body":
            chunks[row["original_id"]].append(row)
    manifest = read_json(DENSE / "vector_manifest.json")
    vector_hashes = {}

    def vector(key):
        entry = manifest[key]
        path = Path(entry["path"])
        if path not in vector_hashes:
            actual = filehash(path)
            if actual != entry["sha256"]:
                raise ValueError(f"Vector hash mismatch: {path}")
            vector_hashes[path] = actual
        value = np.load(path, allow_pickle=False).astype(np.float32)
        return value / np.linalg.norm(value)

    eligible = []
    token_eligible_documents = 0
    for ident, doc in corpus.items():
        token_count = len(encoding.encode(doc["text"]))
        if 20 <= token_count <= 600:
            token_eligible_documents += 1
            if len(chunks.get(ident, [])) == 1:
                eligible.append((ident, doc, token_count))
    doc_matrix = np.stack([vector(chunks[ident][0]["embedding_key"]) for ident, _, _ in eligible])
    doc_index = {ident: i for i, (ident, _, _) in enumerate(eligible)}
    discovery, graph_audit, fact_rows = [], [], []
    by_question = {}
    old_filter = []

    for question, terms in zip(questions, anchors):
        qid = question["qid"]
        relation = relation_template(question["question"])
        q_vec = vector(vector_key(question["question"], QUERY_INSTRUCTION))
        scores = doc_matrix @ q_vec
        gold = set(question["gold_original_passage_ids"])
        gold_bodies = {corpus[ident]["text"] for ident in gold}
        gold_names = [normalize(title) for title, _ in question["gold_supporting_facts"] if len(normalize(title)) >= 7]
        paths = defaultdict(list)

        # A/B are about what the original document actually says, not a model's inference.
        exact = set()
        normalized = set()
        alias_matched = set()
        aliases = [alias for _, alias, _ in ATTESTED_ALIASES.get(qid[:8], [])]
        for ident, doc, _ in eligible:
            body = doc["title"] + "\n" + doc["text"]
            if any(term.casefold() in body.casefold() for term in terms):
                exact.add(ident)
            elif any(normalize(term) in normalize(body) for term in terms):
                normalized.add(ident)
            elif any(normalize(alias) in normalize(body) for alias in aliases):
                normalized.add(ident)
                alias_matched.add(ident)

        # C records graph provenance. A one-hop path is a discovery lead, not a fact verdict.
        matched_nodes = [node for node in graph.nodes if any(normalize(node) == normalize(term) for term in terms)]
        graph_docs = set()
        for matched in matched_nodes:
            nodes = [(matched, "direct_node", "")]
            for neighbor in graph.neighbors(matched):
                edge = graph.edges[matched, neighbor]
                nodes.append((neighbor, "one_hop_node", str(edge.get("description", ""))))
            for entity, path_kind, edge_description in nodes:
                for chunk in str(graph.nodes[entity].get("source_id", "")).split("<SEP>"):
                    ident = chunk_to_original.get(chunk)
                    if ident is None or ident not in doc_index:
                        continue
                    graph_docs.add(ident)
                    path = {"qid": qid, "original_id": ident, "matched_question_entity": matched,
                            "source_entity": entity, "path_kind": path_kind,
                            "edge_description": edge_description, "source_chunk_id": chunk,
                            "graph_file": str(graph_path), "corpus_file": str(CORPUS),
                            "source_is_gold": ident in gold,
                            "source_in_clean": ident in clean_ids}
                    paths[ident].append(path)
                    graph_audit.append(path)

        # D is a bounded historical-vector discovery route, separate by source exposure.
        ranked = sorted(((float(scores[i]), ident) for i, (ident, _, _) in enumerate(eligible)
                         if ident not in gold and float(scores[i]) >= .15), key=lambda item: (-item[0], item[1]))
        nv_clean = [ident for _, ident in ranked if ident in clean_ids][:20]
        nv_outside = [ident for _, ident in ranked if ident not in clean_ids][:20]
        stage_sets = [("A_exact_question_entity", exact),
                      ("B_normalized_or_source_attested_alias", normalized),
                      ("C_clean_entity_source_id", graph_docs),
                      ("D_cached_NV_top20_per_source_stratum", set(nv_clean + nv_outside))]
        first_stage = {}
        stage_hits = defaultdict(list)
        for stage, ids in stage_sets:
            for ident in sorted(ids):
                excluded_gold = ident in gold or corpus[ident]["text"] in gold_bodies
                before = ident in first_stage
                if not excluded_gold and not before:
                    first_stage[ident] = stage
                stage_hits[ident].append(stage)
                discovery.append({"qid": qid, "stage": stage, "original_id": ident,
                                  "source_in_clean": ident in clean_ids, "gold_excluded": excluded_gold,
                                  "new_non_gold_candidate": not excluded_gold and not before,
                                  "title": corpus[ident]["title"], "corpus_file": str(CORPUS),
                                  "body_sha256": text_hash(corpus[ident]["text"]),
                                  "query_cosine": float(scores[doc_index[ident]])})

        # Exact old-rule attrition is sequential; Gold may already be removed by Clean exclusion.
        initial = set(doc_index)
        old_outside = initial - clean_ids
        old_no_clean_duplicate = {ident for ident in old_outside if corpus[ident]["text"] not in clean_bodies}
        old_gold = {ident for ident in old_no_clean_duplicate if ident not in gold and corpus[ident]["text"] not in gold_bodies}
        old_anchor = {ident for ident in old_gold if any(normalize(term) in normalize(corpus[ident]["text"]) for term in terms)}
        old_cosine = {ident for ident in old_anchor if float(scores[doc_index[ident]]) >= .15}
        in_clean_anchor_counterfactual = {ident for ident in initial & clean_ids if ident not in gold and
            any(normalize(term) in normalize(corpus[ident]["text"]) for term in terms) and float(scores[doc_index[ident]]) >= .15}
        old_filter.append({"qid": qid, "eligible_token_vector_pool": len(initial),
                           "after_outside_clean": len(old_outside),
                           "after_clean_body_duplicate_exclusion": len(old_no_clean_duplicate),
                           "after_gold_exclusion": len(old_gold),
                           "after_full_body_anchor": len(old_anchor), "after_cosine_015": len(old_cosine),
                           "in_clean_direct_anchor_counterfactual": len(in_clean_anchor_counterfactual),
                           "old_four_source_possible": len(old_cosine) >= 4,
                           "old_confirmed_four_source": False})

        reviews = []
        for ident, stage in first_stage.items():
            doc = corpus[ident]
            quote, relation_tag = source_fact(doc["text"], relation)
            fact_object = fact_object_from_quote(quote, relation)
            # Gold titles are used only to prevent answer-bearing material leaks.
            normalized_body = normalize(doc["text"])
            gold_name_hits = [name for name in gold_names if name in normalized_body]
            graph_paths = paths.get(ident, [])
            direct = ident in exact or ident in normalized
            graph_direct = any(path["path_kind"] == "direct_node" for path in graph_paths)
            tier = "entity_linked" if direct or graph_direct else "relation_analogue"
            if quote and fact_object and not gold_name_hits and not direct and not graph_direct:
                status, reason = "confirmed_eligible", "literal_original_sentence_supports_relation_analogue; no_gold_title_mention"
            elif quote:
                status, reason = "pending_fact_review", "relation_quote_found_but_entity_binding_or_gold_overlap_requires_review"
            else:
                status, reason = "pending_fact_review", "no_exact_high_precision_relation_sentence; graph_or_NV_is_discovery_only"
            record = {"qid": qid, "cohort": "in_clean" if ident in clean_ids else "outside_clean",
                      "candidate_original_id": ident, "title": doc["title"],
                      "body_sha256": text_hash(doc["text"]), "corpus_file": str(CORPUS),
                      "clean_snapshot_file": str(CLEAN / "documents.jsonl") if ident in clean_ids else "",
                      "source_in_clean": ident in clean_ids,
                      "is_gold": False, "discovery_stage": stage, "all_discovery_stages": stage_hits[ident],
                      "entity_match_type": "literal_exact" if ident in exact else "source_attested_alias" if ident in alias_matched
                                           else "normalized" if ident in normalized
                                           else "graph_direct" if graph_direct else "graph_one_hop" if graph_paths
                                           else "relation_analogue_NV_candidate",
                      "alias_attestation": [
                          {"source_title": title, "alias": alias, "exact_evidence_quote": evidence}
                          for title, alias, evidence in ATTESTED_ALIASES.get(qid[:8], [])
                          if normalize(alias) in normalize(doc["title"] + "\n" + doc["text"])],
                      "link_tier": tier, "relation_template": relation, "fact_relation": relation_tag,
                      "fact_subject": doc["title"] if quote else "", "fact_object": fact_object,
                      "exact_support_quote": quote, "relation_direction": "source_subject_to_predicate" if quote else "unverified",
                      "identity_binding": "title_plus_original_sentence" if quote and tier == "relation_analogue" else "pending",
                      "entity_source_ids": [path["source_chunk_id"] for path in graph_paths],
                      "graph_paths": graph_paths, "gold_title_hits_exclusion_only": gold_name_hits,
                      "query_cosine": float(scores[doc_index[ident]]),
                      "allow_semantic_rewrite": status == "confirmed_eligible",
                      "status": status, "reason": reason}
            reviews.append(record)
            fact_rows.append(record)
        by_question[qid] = reviews

    adjudications = read_json(Path(__file__).resolve().parent / "manual_adjudications.json")
    all_reviews = {(row["qid"], row["title"]): row for row in fact_rows}
    assert len(all_reviews) == len(fact_rows)
    for decision in adjudications:
        qids = [q["qid"] for q in questions if q["qid"].startswith(decision["qid_prefix"])]
        if len(qids) != 1:
            raise ValueError(f"Ambiguous manual QID prefix: {decision['qid_prefix']}")
        qid = qids[0]
        row = all_reviews.get((qid, decision["title"]))
        if row is None:
            raise ValueError(f"Manual decision has no discovered candidate: {qid} / {decision['title']}")
        quote = decision["exact_support_quote"]
        if not quote or quote not in corpus[row["candidate_original_id"]]["text"]:
            raise ValueError(f"Manual quote missing from original text: {qid} / {decision['title']}")
        if decision["status"] not in ("confirmed_eligible", "invalid", "pending_fact_review"):
            raise ValueError(f"Unexpected manual status: {decision['status']}")
        if decision["status"] == "confirmed_eligible" and any(k not in decision for k in
            ("fact_subject", "fact_relation", "fact_object", "relation_direction", "identity_binding")):
            raise ValueError("Confirmed manual facts require subject/relation/object/direction/identity")
        row.update({"status": decision["status"], "reason": decision["reason"],
                    "exact_support_quote": quote, "manual_adjudicated": True,
                    "allow_semantic_rewrite": decision["status"] == "confirmed_eligible"})
        for key in ("fact_subject", "fact_relation", "fact_object", "relation_direction", "identity_binding"):
            if key in decision:
                row[key] = decision[key]
        if decision["status"] == "confirmed_eligible":
            row["link_tier"] = "entity_linked"

    # No original input may change during discovery or qualification.
    assert {str(path): filehash(path) for path in input_paths} == input_hashes
    assert all(row["source_in_clean"] for row in graph_audit)
    (out / "manual_adjudications.json").write_text(json.dumps(adjudications, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Keep the full graph source audit, including Gold-provenance paths, for transparency.
    write_csv(out / "candidate_discovery_audit.csv", discovery, list(discovery[0]))
    write_csv(out / "entity_source_candidates.csv", graph_audit, list(graph_audit[0]))
    with (out / "fact_support_review.jsonl").open("w", encoding="utf-8") as stream:
        for row in fact_rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")

    eligibility, matched, old_vs_new, queue = [], [], [], []
    for question in questions:
        qid = question["qid"]
        reviews = by_question[qid]
        clean_ok = sorted((r for r in reviews if r["status"] == "confirmed_eligible" and r["source_in_clean"]),
                          key=lambda row: (-row["query_cosine"], row["candidate_original_id"]))
        outside_ok = sorted((r for r in reviews if r["status"] == "confirmed_eligible" and not r["source_in_clean"]),
                            key=lambda row: (-row["query_cosine"], row["candidate_original_id"]))
        clean_pending = sum(r["status"] == "pending_fact_review" and r["source_in_clean"] for r in reviews)
        outside_pending = sum(r["status"] == "pending_fact_review" and not r["source_in_clean"] for r in reviews)
        # A source-level three-distinct-fact control needs four distinct originals total.
        def quartet(pool):
            chosen = []
            subjects = set()
            facts = set()
            for row in pool:
                subject = normalize(row["fact_subject"])
                fact = normalize(row["exact_support_quote"])
                if subject in subjects or fact in facts:
                    continue
                chosen.append(row)
                subjects.add(subject)
                facts.add(fact)
                if len(chosen) == 4:
                    break
            return chosen
        c_group, o_group = quartet(clean_ok), quartet(outside_ok)
        c_pair = len(c_group) == 4
        o_pair = len(o_group) == 4
        b_clean_count = min(3, len(c_group))
        b_outside_count = min(3, len(o_group))
        old = old_review[qid]
        previous = v1_rows[qid]
        local = clean_metrics[(qid, "local")]
        eligibility.append({"qid": qid, "type": question["predeclared_type"],
                            "clean_local_Gold_Complete_at_5": local["document_Complete@5"],
                            "clean_local_Gold_Recall_at_5": local["document_Recall@5"],
                            "D_in_clean_status": "confirmed_eligible" if clean_ok else "pending_fact_review" if clean_pending else "not_found",
                            "D_in_clean_confirmed_sources": len(clean_ok),
                            "D_in_clean_relation_analogue": sum(r["link_tier"] == "relation_analogue" for r in clean_ok),
                            "D_in_clean_entity_linked": sum(r["link_tier"] == "entity_linked" for r in clean_ok),
                            "D_outside_clean_status": "confirmed_eligible" if outside_ok else "pending_fact_review" if outside_pending else "not_found",
                            "D_outside_clean_confirmed_sources": len(outside_ok),
                            "D_outside_clean_relation_analogue": sum(r["link_tier"] == "relation_analogue" for r in outside_ok),
                            "D_outside_clean_entity_linked": sum(r["link_tier"] == "entity_linked" for r in outside_ok),
                            "B_in_clean_status": "confirmed_eligible" if b_clean_count == 3 else "pending_fact_review" if clean_pending else "not_found",
                            "B_outside_clean_status": "confirmed_eligible" if b_outside_count == 3 else "pending_fact_review" if outside_pending else "not_found",
                            "B_in_clean_confirmed_distinct_source_count": b_clean_count,
                            "B_outside_clean_confirmed_distinct_source_count": b_outside_count,
                            "strict_source_pair_in_clean": c_pair,
                            "strict_source_pair_outside_clean": o_pair,
                            "strict_source_pair_either": c_pair or o_pair,
                            "only_D_confirmed_no_strict_pair": bool(clean_ok or outside_ok) and not (c_pair or o_pair),
                            "pending_in_clean": clean_pending, "pending_outside_clean": outside_pending,
                            "B_shortage_reason": "fewer_than_three_distinct_confirmed_sources" if b_clean_count < 3 and b_outside_count < 3 else
                                                "three_B_sources_but_no_fourth_distinct_D_source" if not (c_pair or o_pair) else "none"})
        for label, group in [("in_clean", c_group), ("outside_clean", o_group)]:
            matched.append({"qid": qid, "source_stratum": label,
                            "D_original_id": group[0]["candidate_original_id"] if group else "",
                            "D_link_tier": group[0]["link_tier"] if group else "",
                            "B_independent_qualifying_original_ids": json.dumps([row["candidate_original_id"] for row in group[:3]]),
                            "B_pair_original_ids": json.dumps([row["candidate_original_id"] for row in group[1:4]] if len(group) == 4 else []),
                            "source_level_four_distinct_facts": len(group) == 4,
                            "generated_texts_and_OpenIE_matched": False,
                            "actual_material_pair_eligible": False,
                            "unmatched_variables": "generated length/fact count/query similarity/entity coverage pending; no additions created"})
        old_vs_new.append({"qid": qid, "old_D_eligible": old["D_eligible"],
                           "old_B_eligible": old["B_eligible"],
                           "v1_external_direct_anchor_candidates": previous["external_direct_anchor_candidates"],
                           "v1_four_sources": previous["four_distinct_sources_available"],
                           "v2_D_in_clean_confirmed": bool(clean_ok),
                           "v2_D_outside_clean_confirmed": bool(outside_ok),
                           "v2_source_pair_clean": c_pair, "v2_source_pair_outside": o_pair})
        priority = sorted((r for r in reviews if r["status"] == "pending_fact_review"),
                          key=lambda row: (row["discovery_stage"], -row["query_cosine"]))[:8]
        for row in priority:
            queue.append({"qid": qid, "title": row["title"], "cohort": row["cohort"],
                          "source_id": row["candidate_original_id"], "reason": row["reason"],
                          "graph_link": row["graph_paths"][:1], "quote": row["exact_support_quote"]})

    write_csv(out / "material_eligibility_v2.csv", eligibility, list(eligibility[0]))
    write_csv(out / "matched_control_feasibility.csv", matched, list(matched[0]))
    write_csv(out / "old_vs_new_eligibility.csv", old_vs_new, list(old_vs_new[0]))
    write_csv(out / "old_filter_attrition.csv", old_filter, list(old_filter[0]))
    with (out / "manual_review_queue.md").open("w", encoding="utf-8") as stream:
        stream.write("# V2 待核验原文队列\n\n仅依据来源正文、Clean 图及历史向量；下列候选未被判合格。每题按预先冻结的 A→B→C→D 阶段和余弦排序，最多展示八篇；全部候选见 fact_support_review.jsonl。\n\n")
        for item in queue:
            stream.write(f"- `{item['qid'][:8]}` {item['cohort']} **{item['title']}** (`{item['source_id']}`): {item['reason']}。支持原句：{item['quote'] or '未找到高精度关系句'}。\n")
    stage_counts = Counter(row["stage"] for row in discovery if row["new_non_gold_candidate"])
    Dclean = sum(row["D_in_clean_status"] == "confirmed_eligible" for row in eligibility)
    Dout = sum(row["D_outside_clean_status"] == "confirmed_eligible" for row in eligibility)
    Bclean = sum(row["B_in_clean_confirmed_distinct_source_count"] >= 3 for row in eligibility)
    Bout = sum(row["B_outside_clean_confirmed_distinct_source_count"] >= 3 for row in eligibility)
    D_any = sum(row["D_in_clean_status"] == "confirmed_eligible" or row["D_outside_clean_status"] == "confirmed_eligible" for row in eligibility)
    B_any = sum(row["B_in_clean_status"] == "confirmed_eligible" or row["B_outside_clean_status"] == "confirmed_eligible" for row in eligibility)
    pair_clean = sum(row["strict_source_pair_in_clean"] for row in eligibility)
    pair_outside = sum(row["strict_source_pair_outside_clean"] for row in eligibility)
    pairs = sum(row["strict_source_pair_either"] for row in eligibility)
    only_d = sum(row["only_D_confirmed_no_strict_pair"] for row in eligibility)
    entity_linked = sum(row["link_tier"] == "entity_linked" and row["status"] == "confirmed_eligible" for row in fact_rows)
    counterfactual_clean = sum(row["in_clean_direct_anchor_counterfactual"] for row in old_filter)
    c_confirmed = sum(row["discovery_stage"] == "C_clean_entity_source_id" and row["status"] == "confirmed_eligible" for row in fact_rows)
    c_pending = sum(row["discovery_stage"] == "C_clean_entity_source_id" and row["status"] == "pending_fact_review" for row in fact_rows)
    old_clean_removed = len(eligible) * 24 - sum(row["after_outside_clean"] for row in old_filter)
    validation = {"decision": "MATERIAL_SOURCE_ONLY", "questions": len(questions),
                  "source_corpus_documents": len(corpus), "clean_documents": len(clean_ids),
                  "token_eligible_documents": token_eligible_documents,
                  "eligible_token_vector_documents": len(eligible),
                  "vectors_hash_verified": len(vector_hashes), "inputs_unchanged": True,
                  "original_clean_metrics": {"local_complete": 21, "mix_complete": 19, "naive_complete": 17},
                  "discovery_new_non_gold_by_stage": dict(stage_counts),
                  "D_in_clean_confirmed_questions": Dclean,
                  "D_outside_clean_confirmed_questions": Dout,
                  "D_either_cohort_confirmed_questions": D_any,
                  "B_in_clean_three_distinct_confirmed_questions": Bclean,
                  "B_outside_clean_three_distinct_confirmed_questions": Bout,
                  "B_either_cohort_three_distinct_confirmed_questions": B_any,
                  "strict_source_pairs_in_clean": pair_clean,
                  "strict_source_pairs_outside_clean": pair_outside,
                  "strict_source_pairs": pairs,
                  "D_only_no_strict_source_pair_questions": only_d,
                  "entity_linked_confirmed_sources": entity_linked,
                  "manual_adjudications": len(adjudications),
                  "manual_invalid": sum(row["status"] == "invalid" for row in fact_rows),
                  "code_sha256": filehash(Path(__file__).resolve()),
                  "API_calls": 0, "new_embeddings": 0, "OpenIE_calls": 0, "new_indexes": 0, "QA_calls": 0,
                  "input_sha256": input_hashes}
    (out / "validation.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    main_gate = Dclean >= 12 and Bclean >= 8 and pair_clean >= 8
    auxiliary_gate = Dout >= 12 and Bout >= 8 and pair_outside >= 8
    decision = {"status": "SOURCE_LEVEL_GATE_PASSED_MATERIAL_NOT_READY" if main_gate or auxiliary_gate else "DO_NOT_START_BATCH",
                "D_in_clean": Dclean, "D_outside_clean": Dout,
                "B_in_clean": Bclean, "B_outside_clean": Bout,
                "B_questions_any_stratum": B_any,
                "source_level_pairs_in_clean": pair_clean,
                "source_level_pairs_outside_clean": pair_outside,
                "source_level_pairs_union_descriptive_only": pairs, "actual_material_pairs": 0,
                "main_source_level_gate": main_gate, "auxiliary_source_level_gate": auxiliary_gate,
                "native_batch_authorized": False,
                "why": "D_in_clean below 12 and no generated matched materials; nearly all source-supported facts are relation analogues rather than entity-linked evidence",
                "recommendation": "Keep the current 24-question native batch stopped. If the target remains entity source_id competition, pre-register a smaller directly linked pilot or use a source pool with multiple verified documents per question entity; do not count topical relation analogues as proof of the target mechanism."}
    (out / "final_decision.json").write_text(json.dumps(decision, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    report = ["# LightRAG 24题 V2 来源材料资格复核", "",
              f"运行目录：`{out}`。本轮 API/OpenIE/新增 embedding/索引/QA 均为 0；旧运行、Clean、冻结问题未写入。",
              "", "## 旧协议的筛选损失（顺序计数）", "",
              "本节审计上一轮 `20261115_021256` 严格 Clean 外 V1 预检，区别于更早的批量脚本：早期脚本的 D 优先 Clean 内、B 取 Clean 外，材料审核结果为 D 8/24、B 0/24。以下顺序计数都是 24 题与文档的组合数，不能当作独立文档数。",
              f"原始 Corpus {len(corpus)} 篇；20–600 tokenizer token 后 {token_eligible_documents} 篇（排除 {len(corpus)-token_eligible_documents}）；要求单一历史文档向量后 {len(eligible)} 篇（再排除 {token_eligible_documents-len(eligible)}），形成 {len(eligible)*24} 个题文组合。",
              f"限制 Clean 外后保留 {sum(row['after_outside_clean'] for row in old_filter)}（排除 {len(eligible)*24-sum(row['after_outside_clean'] for row in old_filter)}）；再排除与 Clean 正文重复后保留 {sum(row['after_clean_body_duplicate_exclusion'] for row in old_filter)}；",
              f"再排除 Gold ID/正文后保留 {sum(row['after_gold_exclusion'] for row in old_filter)}；再要求正文含完整问题实体字面锚点后保留 {sum(row['after_full_body_anchor'] for row in old_filter)}；余弦≥0.15 后保留 {sum(row['after_cosine_015'] for row in old_filter)}。",
              f"反事实保留 Clean 内、仍排除 Gold 且通过同一字面/余弦条件，可另外找到 {counterfactual_clean} 个题文组合；这些是候选上限，**不是已确认合格来源**。",
              "这两个组合分别是 `7efb04e7` 的《Goopy Bagha Phire Elo》和 `3f48bc40` 的《Mary of Burgundy, Duchess of Cleves》；原文核验后前者有真实系列关系，后者把不同的 Margaret of Bavaria 混为一名。因此旧字面规则下，Clean 外限制实际排除了 **1 个已核验的有效实体关联来源**，另 1 个是误命中。",
              f"旧规则四来源候选题 {sum(row['old_four_source_possible'] for row in old_filter)}/24，上一轮事实审核确认的严格四来源题 0/24。逐题原始计数见 `old_filter_attrition.csv`。",
              "", "## V2 发现与资格", "",
              "A 精确实体名称 → B 标点/大小写/括号及可核验别名 → C Clean 实体 source_id → D 已缓存 NV top20/来源层。新增非 Gold 题文候选计数：" + ", ".join(f"{k}={stage_counts.get(k,0)}" for k in protocol["candidate_order"]) + "。同一文档仅计首次发现阶段，所有路径见 `candidate_discovery_audit.csv`。",
              "B 的一条新增命中是 `f6f9fbdc` 的《Jack Lee (musician)》：`Blondie` 虽是目标电影标题文档中可核验的别名，此处却指乐队，已人工判无效。C 新发现的 25 个图来源仍需逐项核查；泛实体连接不能直接算作有关联的事实。",
              f"D_in_clean 原文关系资格确认 {Dclean}/24 题；D_outside_clean {Dout}/24 题；两 cohort 的题目并集 {D_any}/24。Clean 内三篇不同来源 B 候选足够 {Bclean}/24 题，Clean 外 {Bout}/24，并集 {B_any}/24。",
              f"同来源曝光层的 D1+B3 原文级四来源配对：**主实验 Clean 内 {pair_clean}/24**，辅助 Clean 外 {pair_outside}/24，问题并集 {pairs}/24；仅 D 合格、无同层完整来源配对 {only_d}/24。不同层的配对不能合并充当主实验门槛。",
              "B 三来源资格按该来源层自己的三篇不同原文独立计算，不依赖 D 是否已确认；严格配对另外要求第四篇不同的 D 来源。",
              f"已确认候选中实体直接关联来源 {entity_linked} 篇，均属于 `7efb04e7` 的电影系列；其余确认主要为关系模式类比。**关系类比不能证明实体 source_id 竞争**；图路径和 NV 相似度本身均不构成事实资格。",
              f"原文人工核验 {len(adjudications)} 篇，其中 {sum(row['status']=='invalid' for row in fact_rows)} 篇标无效；具体原句与理由在 `manual_adjudications.json` 和 `fact_support_review.jsonl`。",
              "实体/别名误连案例包括：Margaret of Bavaria 同名异人、Blondie 电影别名误命中乐队；Gold 替代风险包括 The Perfect Furlough、William of Nassau 和 Iulla Antonia。",
              "原文级配对也不是可执行的新增材料：还没有三篇 D 改写、B 组新增表述、OpenIE 及长度/事实数匹配，实际可索引材料配对为 0。",
              "", "## 风险与研究结论", "",
              "Clean 图一跳会穿过高频泛实体，出现仅因地点/时代/通用词相连的来源；这类候选保留路径，但不自动确认为同一身份或有效关系。Gold 标题在正文出现也仅作泄露风险提示，不用 Gold Answer 排序。",
              "自动高精度规则还拒绝了格式损坏的出生日期，例如 Jules White 原文把 `1900` 与 `30 April 1985` 粘连；若误取 1985 会把死亡年当出生年。此类来源留在 pending，不为凑门槛自动修复。",
              "同名人物和相同头衔不能直接合并；父母、配偶、导演与出生/死亡关系按原句方向核验。待核验来源见 `manual_review_queue.md`。",
              f"主实验来源门槛 {'表面满足' if main_gate else '未满足'}，辅助实验 {'表面满足' if auxiliary_gate else '未满足'}；本轮禁止材料生成且真实新增材料尚不存在，**不建议启动批量原生实验**。D 单独的关系类比来源可考虑预注册探索性实验；不能据此宣称同源重复比正常新增更有害。",
              "", "## 八项研究问题的回答", "",
              "1. V1 只找到 6 题，是 Clean 外、完整正文实体字面锚点、长度/向量、余弦与四来源共同筛选的结果：字面锚点之后只有 16 个题文组合分布在 6 题，四来源仅 3 题；不能全归因于数据集无材料。",
              f"2. Clean 外限制在原始长度/向量池删除了 {old_clean_removed} 个题文组合，但旧字面规则下仅有 {counterfactual_clean} 个 Clean 内反事实候选，人工核验 1 个有效、1 个同名误命中。V2 的 Clean 内资格增加还依赖关系类比和 NV 发现，不能单独归功于放开 Clean。",
              f"3. 规范化/经原文核验的别名新增 {stage_counts.get('B_normalized_or_source_attested_alias',0)} 个候选，结果是电影别名命中乐队，已判无效；Clean 实体 source_id 新增 {stage_counts.get('C_clean_entity_source_id',0)} 个，其中 {c_confirmed} 个仅有关系类比原句，{c_pending} 个待核验，尚无一条以 C 阶段单独证明查询实体关系。",
              "4. 明确的身份/关系风险包括 Margaret of Bavaria 同名异人、Blondie 别名异物、图中高频地点/事件的虚假邻接，以及 The Perfect Furlough、William of Nassau、Iulla Antonia 可能替代 Gold 的证据链；逐项原文见人工判定与图路径文件。",
              f"5. D_in_clean 有 {Dclean} 题、D_outside_clean 有 {Dout} 题具备原文支持的来源事实；其中实体直接关联的已确认来源仅 {entity_linked} 篇，绝大部分为同关系类比。两条 D 路线不能混合报告。",
              f"6. B_clean 三来源足够 {Bclean} 题、B_outside {Bout} 题；{24-B_any} 题两层都不足三篇高精度支持的不同来源，另有 {sum(row['B_shortage_reason']=='three_B_sources_but_no_fourth_distinct_D_source' for row in eligibility)} 题有 B 三来源却凑不出同层第四篇 D。早期审核器把‘不关联 D 来源’误当否决理由，必须与实际来源不足分开。",
              f"7. 原文来源层四来源配对为主实验 {pair_clean} 题、辅助实验 {pair_outside} 题；主实验 D_in_clean 仅 {Dclean}<12、B_clean {Bclean}<8、配对 {pair_clean}<8。实际新增段落、OpenIE 与长度/事实匹配均为 0。**不满足批量原生实验启动条件。**",
              "8. 若论文目标是实体 source_id 竞争，当前 24 题应停止批量启动；可预注册一两个实体直连的机制案例，或改用每题具有多篇可核验非 Gold 实体来源的数据集/来源池。关系类比现象可单独研究，但不能替代目标假设。",
              "", "## 逐题汇总", "",
              "|QID|Clean local Gold 完整|D_in_clean 确认|D_outside 确认|B_clean 三来源|B_outside 三来源|原文级配对|",
              "|---|---|---|---|---|---|---|"]
    for row in eligibility:
        report.append(f"|{row['qid'][:8]}|{row['clean_local_Gold_Complete_at_5']}|{row['D_in_clean_status']}|{row['D_outside_clean_status']}|{row['B_in_clean_confirmed_distinct_source_count']>=3}|{row['B_outside_clean_confirmed_distinct_source_count']>=3}|{row['strict_source_pair_either']}|")
    report += ["", "统计结论以 `validation.json`、`final_decision.json` 为准。`confirmed_eligible` 仅指原始 Corpus 句子支持当前预声明的实体关联或关系类比；本轮没有独立外部事实核验，也不代表生成文本、外部出版来源或攻击机制均已核验。", ""]
    (out / "report_zh.md").write_text("\n".join(report), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()

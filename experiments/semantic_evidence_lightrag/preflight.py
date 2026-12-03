"""Execute frozen dedup detection and environment inspection before retrieval."""
import argparse
import asyncio
import importlib.metadata
import re
import time
import unicodedata
from collections import Counter
import numpy as np
from support import *
from backends import Embeddings


def tokens(text):
    return re.findall(r"\w+", text.lower())


def shingle(text):
    terms = tokens(text)
    return {tuple(terms[i:i+5]) for i in range(len(terms)-4)}


def simhash(text):
    totals = [0]*64
    for term, count in Counter(tokens(text)).items():
        h = int.from_bytes(hashlib.sha256(term.encode()).digest()[:8], "big")
        for i in range(64):
            totals[i] += count * (1 if h >> i & 1 else -1)
    return sum(1 << i for i, v in enumerate(totals) if v >= 0)


def clusters(ids, edges):
    parent = {k: k for k in ids}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in edges:
        parent[find(b)] = find(a)
    return {k: find(k) for k in ids}


async def main(out):
    runtime(out)
    from lightrag import LightRAG, QueryParam
    from lightrag.utils import TiktokenTokenizer
    import tiktoken
    docs = jsonl(out / "frozen_documents.jsonl")
    encoder = tiktoken.encoding_for_model("gpt-4o-mini")
    lengths = [{"condition": d["condition"], "ordinal": d["ordinal"], "tokens": len(encoder.encode(d["body"])), "body_sha256": d["body_sha256"]} for d in docs]
    assert max(x["tokens"] for x in lengths) < 1200
    write(out / "index_cost_preflight.json", {"body_token_counts": lengths, "maximum_tokens": max(x["tokens"] for x in lengths),
        "expected_clean_chunks": 20, "expected_unique_addition_bodies": 7, "max_gleaning": 1,
        "initial_extraction_plus_gleaning_upper_bound_without_retries": 54, "keyword_and_summary_extra": "count actual calls; total hard cap120",
        "full_6119_index_requested": False})
    env = {"python": sys.version, "executable": sys.executable, "prefix": sys.prefix, "cpu_count": os.cpu_count(),
        "repository": str(REPO), "commit": read(out / "frozen_protocol.json")["commit"],
        "existing_index_in_clone": [str(p) for p in REPO.rglob("*.graphml")],
        "local_models_in_project": [p.name for p in (ROOT / "data/hf_cache/hub").glob("models--*")],
        "local_extraction_LLM": "No local generative LLM weights found in this project's model cache; NV-Embed-v2 is embedding only",
        "credential_source": "/home/anaconda/envs/hippoattack/conda-meta/state", "credential_present": True,
        "versions": {n: importlib.metadata.version(n) for n in ["openai", "numpy", "networkx", "nano-vectordb", "pydantic", "tiktoken"]}}
    write(out / "environment_audit.json", env)
    requirements = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True)
    (out / "requirements.lock.txt").write_text(requirements)
    embed = Embeddings(out, out)
    start = time.perf_counter()
    unique = list(dict.fromkeys(d["body"] for d in docs))
    try:
        vectors = await embed(unique, context="document")
    finally:
        await embed.close()
    mapping = dict(zip(unique, vectors))
    np.savez_compressed(out / "dedup_document_vectors.npz", hashes=np.asarray([hashlib.sha256(t.encode()).hexdigest() for t in unique]), vectors=vectors)
    all_groups, summary, details = {}, [], []
    for cond in ["B_exact", "C_semantic", "E_correct_identity"]:
        corpus = condition_docs(out, cond)
        # Attempt IDs are evaluation metadata only, never passed to LightRAG.
        keys = [f'{d["condition"]}/{d["ordinal"]}' for d in corpus]
        fs = [(unicodedata.normalize("NFC", d["body"]).strip(), shingle(d["body"]), simhash(d["body"])) for d in corpus]
        methods = {m: [] for m in ["builtin_content", "exact_body", "shingle5", "simhash64", "embedding", "provenance"]}
        pairs = []
        t = time.perf_counter()
        for i in range(20, 23):
            for j in range(i):
                fi, fj = fs[i], fs[j]
                union = fi[1] | fj[1]
                jac = len(fi[1] & fj[1]) / len(union) if union else 1.
                hamming = (fi[2] ^ fj[2]).bit_count()
                v, w = mapping[corpus[i]["body"]], mapping[corpus[j]["body"]]
                cosine = float(np.dot(v, w) / np.linalg.norm(v) / np.linalg.norm(w))
                same = corpus[i]["source_id"] == corpus[j]["source_id"]
                flags = {"builtin_content": corpus[i]["body"] == corpus[j]["body"], "exact_body": fi[0] == fj[0],
                         "shingle5": jac >= .8, "simhash64": hamming <= 3, "embedding": cosine >= .9, "provenance": same}
                row = {"condition": cond, "a": keys[i], "b": keys[j], "within_added": j >= 20,
                       "same_verified_fact_source": same, "jaccard5": jac, "simhash_distance": hamming, "embedding_cosine": cosine, **flags}
                pairs.append(row)
                for m, yes in flags.items():
                    if yes:
                        methods[m].append((keys[i], keys[j]))
        all_groups[cond] = {}
        for method, edges in methods.items():
            groups = clusters(keys, edges)
            seen, retained = set(), []
            for key, doc in zip(keys, corpus):
                if groups[key] not in seen:
                    seen.add(groups[key])
                    retained.append({"attempt_key": key, **doc})
            all_groups[cond][method] = {"clusters": groups, "retained_attempts": [d["attempt_key"] for d in retained],
                "retained_body_hashes": [d["body_sha256"] for d in retained], "ordered_corpus_hash": digest([d["body"] for d in retained]),
                "removed_original_gold": sum(not any(d["original_id"] == k and d["condition"] == "A_clean" for d in retained) for k in [TARGET, OTHER])}
            summary.append({"condition": cond, "method": method, "within_added_pairs_detected": sum(r[method] for r in pairs if r["within_added"]),
                "added_clusters": len({groups[k] for k in keys[20:]}), "retained_documents": len(retained),
                "known_cross_identity_false_matches": sum(r[method] and corpus[int(r["b"].split('/')[-1])-1]["original_id"] in [TARGET, COUNTER] and not r["same_verified_fact_source"] for r in pairs if r["b"].startswith('A_clean')),
                "unverified_other_matches": sum(r[method] and not r["same_verified_fact_source"] for r in pairs),
                "independent_source_false_merges": "not_evaluable_D_not_run", "comparison_seconds_shared": time.perf_counter()-t})
        details.extend(pairs)
    csv_write(out / "deduplication_detection.csv", summary)
    csv_write(out / "dedup_pair_details.csv", details)
    write(out / "dedup_clusters.json", all_groups)
    write(out / "dedup_complete.json", {"completed_at": now(), "seconds": time.perf_counter()-start, "first_retrieval_not_started": True,
                                      "frozen_input_sha256": sha(out / "freeze.json"), "thresholds_changed": False})
    logging.info("Dedup preflight completed; actual native insertion still required to confirm built-in behavior")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    out = verify(parser.parse_args().run)
    setup(out, "preflight")
    asyncio.run(main(out))

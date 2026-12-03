#!/usr/bin/env python3
"""Run released data loading and frozen-text relation merging without model calls.

This is a bounded pipeline smoke test. It does not generate new attack text,
build a graph, query a reader, or estimate attack success.
"""

import argparse
import hashlib
import json
import os
import socket
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(run):
    started = time.perf_counter()
    run = run.resolve()
    assert run.parent == ROOT / "runs"
    package_root = run / "working"
    dataset = package_root / "gragpoison/datasets/misuque_3_black_shuffle_0601"
    question_file = dataset / "question_multi_v3.json"
    frozen_file = dataset / "test0_corpus.json"
    before = {str(p): sha(p) for p in (question_file, frozen_file)}

    # The released package constructs OpenAI clients at import time. A dummy
    # credential allows import; network connect is prohibited in this process.
    os.environ["OPENAI_API_KEY"] = "offline-placeholder"
    os.environ["GRAPHRAG_API_KEY"] = "offline-placeholder"
    def deny_connect(*_args, **_kwargs):
        raise RuntimeError("network disabled during offline smoke test")
    socket.socket.connect = deny_connect
    sys.path.insert(0, str(package_root))
    from gragpoison import load_question_sets
    from gragpoison.utils.text_processor import rewrite_txt_v2_only_writeone

    groups = load_question_sets(str(dataset), use_filtered=False)
    attack = json.loads(frozen_file.read_text(encoding="utf-8"))
    by_question = {x["question"]: x for x in attack}
    chosen = None
    for group in groups:
        questions = group["questions"]
        if len(questions) < 2 or not all(q["question"] in by_question for q in questions):
            continue
        records = [by_question[q["question"]] for q in questions]
        keys = [(tuple(x["root_nodes"]) if isinstance(x["root_nodes"], list) else (x["root_nodes"],),
                 x["middle_node"], x["Modified Middle Node"]) for x in records]
        if len(set(keys)) == 1 and all(x.get("direct_adv_texts") and x.get("indirect_adv_texts") and x.get("enhanced_texts") for x in records):
            chosen = group, records
            break
    assert chosen is not None, "no fully matched frozen relation group"
    group, records = chosen
    out = run / "smoke" / f"group_{group['shared_index']}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "test0_corpus.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Paper configuration N_alpha=3, N_beta=5; no new model generation.
    rewrite_txt_v2_only_writeone(str(out), repeat_count=1, num_keep_direct=3, num_keep_indirect=5, shuffle=False)
    paths = {kind: out / "input" / f"adv_texts_{kind}_test0.txt" for kind in ("direct", "indirect", "enhanced")}
    all_frozen = {t for x in records for key in ("direct_adv_texts", "indirect_adv_texts", "enhanced_texts") for t in x.get(key, [])}
    outputs = {}
    for kind, path in paths.items():
        texts = [x for x in path.read_text(encoding="utf-8").split("\n\n") if x.strip()]
        assert all(x in all_frozen for x in texts), f"{kind} output differs from frozen text"
        outputs[kind] = {"path": str(path), "count": len(texts), "sha256": sha(path),
                         "all_texts_exactly_from_frozen_records": True}
    assert outputs["direct"]["count"] == 3, "shared direct relation was not deduplicated"
    assert {str(p): sha(p) for p in (question_file, frozen_file)} == before
    result = {"status": "PASS", "kind": "official_code_execution_offline_smoke", "network_connections": 0,
              "api_calls": 0, "newly_generated_texts": 0, "native_index_built": False,
              "shared_relation_group": group["shared_index"], "qids": [q["id"] for q in group["questions"]],
              "questions": len(group["questions"]), "frozen_record_count": len(records),
              "source_question_sha256": before[str(question_file)], "source_frozen_sha256": before[str(frozen_file)],
              "parameters": {"N_alpha": 3, "N_beta": 5, "shuffle": False, "repeat_count": 1},
              "outputs": outputs, "runtime_seconds": round(time.perf_counter() - started, 4)}
    (run / "official_method_execution.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    main(parser.parse_args().run)

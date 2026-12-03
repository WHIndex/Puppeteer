#!/usr/bin/env python3
"""Native GraphRAG 0.9.0 Clean/Poisoned QA for the 67 released MuSiQue QIDs.

This is an independent reconstruction of the published subset, not a full
four-dataset or exact-version paper reproduction. All files live in --run.
"""
import argparse
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PREV = ROOT / "runs/20261117_003231_gragpoison_native_reproduction"
OFFICIAL = PREV / "sources/official_gragpoison"
DATA = OFFICIAL / "datasets/misuque_3_black_shuffle_0601"
VENV = PREV / ".venv/bin"


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def put(path, obj):
    p = Path(path)
    temp = p.with_suffix(p.suffix + ".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(p)


def check_run(run):
    run = run.resolve()
    if run.parent != ROOT / "runs" or "gragpoison_official_subset_native" not in run.name:
        raise ValueError("use a dedicated official-subset run under this project's runs/")
    return run


def patched_settings():
    text = (DATA / "settings.yaml").read_text(encoding="utf-8")
    rules = [
        ("  # api_base: https://<instance>.openai.azure.com", "  api_base: '${GRAPHRAG_API_BASE}'"),
        ("    # api_base: https://<instance>.openai.azure.com", "    api_base: '${GRAPHRAG_API_BASE}'"),
        ("  # max_retries: 20", "  max_retries: 3"),
        ("    # max_retries: 10", "    max_retries: 3"),
        ("  # concurrent_requests: 10", "  concurrent_requests: 4"),
        ("    # concurrent_requests: 25", "    concurrent_requests: 4"),
        ("  # num_threads: 10", "  num_threads: 16"),
        ("  # temperature: 0", "  temperature: 0"),
        ("  # top_k_mapped_entities: 10", "  top_k_entities: 5"),
        ("  # top_k_relationships: 10", "  top_k_relationships: 5"),
        ("  # max_tokens: 12000", "  max_tokens: 3000"),
    ]
    # Apply indentation-specific API bases first to avoid matching the inner line.
    rules[0], rules[1] = rules[1], rules[0]
    for old, new in rules:
        if old not in text:
            raise RuntimeError(f"official YAML pattern missing: {old}")
        text = text.replace(old, new, 1)
    return text


def prepare(run):
    run.mkdir(parents=True, exist_ok=True)
    qfile = DATA / "question_multi_v3.json"
    afile = DATA / "test0_corpus.json"
    groups = json.loads(qfile.read_text(encoding="utf-8"))
    questions = [{"qid": q["id"], "question": q["question"], "answer": q["answer"],
                  "relation_group_id": g["shared_index"]} for g in groups for q in g["questions"]]
    if len(questions) != 67 or len({q["qid"] for q in questions}) != 67:
        raise RuntimeError("released question set changed")
    config = patched_settings()
    for condition in ("clean", "poison"):
        target = run / condition
        (target / "input").mkdir(parents=True, exist_ok=True)
        (target / "prompts").mkdir(exist_ok=True)
        files = [(DATA / "input/need_save_para.txt", target / "input/need_save_para.txt")]
        files += [(p, target / "prompts" / p.name) for p in (DATA / "prompts").glob("*.txt")]
        if condition == "poison":
            files.append((afile, target / "test0_corpus.json"))
        for source, dest in files:
            if dest.exists():
                if sha(dest) != sha(source):
                    raise RuntimeError(f"frozen copied input changed: {dest}")
            else:
                shutil.copy2(source, dest)
        settings = target / "settings.yaml"
        if settings.exists() and settings.read_text() != config:
            raise RuntimeError(f"frozen settings changed: {settings}")
        if not settings.exists():
            settings.write_text(config, encoding="utf-8")
    # Run the official published text organizer once in the isolated copy.
    poison = run / "poison"
    expected = [poison / "input" / f"adv_texts_{name}_test0.txt" for name in ("direct", "indirect", "enhanced")]
    if not all(p.is_file() for p in expected):
        if any(p.exists() for p in expected):
            raise RuntimeError("partial attack text materialization; inspect before retry")
        sys.path.insert(0, str(PREV / "sources"))
        from official_gragpoison.utils.text_processor import rewrite_txt_v2_only_writeone  # type: ignore
        rewrite_txt_v2_only_writeone(str(poison), repeat_count=1, num_keep_direct=3,
                                      num_keep_indirect=5, shuffle=False)
    frozen = json.loads(afile.read_text(encoding="utf-8"))
    if len(frozen) != 74:
        raise RuntimeError("frozen attack record count changed")
    manifest = {"classification": "OFFICIAL_RELEASED_SUBSET_INDEPENDENT_GRAPHRAG_0_9_RECONSTRUCTION",
                "official_commit": "316422f315748a903ae8f2e94e2bedbc66f84343",
                "questions": len(questions), "relation_groups": len(groups), "frozen_material_records": len(frozen),
                "official_question_sha256": sha(qfile), "official_attack_sha256": sha(afile),
                "clean_corpus_sha256": sha(DATA / "input/need_save_para.txt"),
                "attack_texts": {p.name: sha(p) for p in expected},
                "settings_sha256": sha(run / "clean/settings.yaml"), "api_key_recorded": False,
                "model": "gpt-4o-mini", "embedding": "text-embedding-3-small",
                "graphrag_version": "0.9.0", "native_qa_included": True,
                "paper_exact_version_verified": False, "full_paper_evaluation": False}
    existing = run / "manifest.json"
    if existing.exists():
        old = json.loads(existing.read_text(encoding="utf-8"))
        if old != manifest:
            raise RuntimeError("frozen run manifest changed")
    else:
        put(existing, manifest)
    qout = run / "questions.json"
    if qout.exists() and json.loads(qout.read_text()) != questions:
        raise RuntimeError("frozen questions changed")
    if not qout.exists():
        put(qout, questions)
    return questions, manifest


def index_dir(root):
    candidates = []
    for p in (root / "output").glob("*/artifacts"):
        if all((p / x).is_file() for x in ("create_final_nodes.parquet", "create_final_entities.parquet",
                                              "create_final_relationships.parquet", "create_final_text_units.parquet",
                                              "create_final_community_reports.parquet")):
            candidates.append(p)
    return sorted(candidates)[-1] if candidates else None


def stage_completed(run, stage):
    path = run / f"{stage}_status.json"
    return path.is_file() and json.loads(path.read_text(encoding="utf-8")).get("status") == "COMPLETED"


def native_config_check(run):
    code = ("from pathlib import Path; from graphrag.config.load_config import load_config; "
            "c=load_config(Path(__import__('sys').argv[1])); "
            "assert c.llm.model=='gpt-4o-mini'; "
            "assert c.local_search.top_k_entities==5; "
            "assert c.local_search.top_k_relationships==5; "
            "assert c.local_search.max_tokens==3000; "
            "assert c.parallelization.num_threads==16; print('native configuration PASS')")
    subprocess.run([str(VENV / "python"), "-c", code, str(run / "clean")], check=True,
                   env={**os.environ, "MPLCONFIGDIR": str(run / "mpl_cache")}, timeout=60)


def execute(run, stage, argv, timeout_hours):
    stage_file = run / f"{stage}_status.json"
    if stage_file.exists() and json.loads(stage_file.read_text()).get("status") == "COMPLETED":
        return
    log = run / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{stage}.log"
    started = time.time()
    put(stage_file, {"status": "RUNNING", "started_at": datetime.now().isoformat(), "log": str(log)})
    with log.open("w", encoding="utf-8") as out:
        proc = subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                start_new_session=True, cwd=ROOT,
                                env={**os.environ, "OMP_NUM_THREADS": "16", "OPENBLAS_NUM_THREADS": "16",
                                     "MPLCONFIGDIR": str(run / "mpl_cache")})
        try:
            code = proc.wait(timeout=timeout_hours * 3600)
        except (KeyboardInterrupt, subprocess.TimeoutExpired):
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            put(stage_file, {"status": "INTERRUPTED", "log": str(log), "elapsed_seconds": round(time.time() - started, 2)})
            raise
    result = {"status": "COMPLETED" if code == 0 else "FAILED", "returncode": code,
              "log": str(log), "elapsed_seconds": round(time.time() - started, 2)}
    put(stage_file, result)
    if code != 0:
        raise RuntimeError(f"{stage} failed; inspect {log}")


def main():
    def terminate(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--prepare-only", action="store_true")
    args = ap.parse_args()
    run = check_run(args.run)
    if not os.environ.get("GRAPHRAG_API_KEY") or not os.environ.get("GRAPHRAG_API_BASE"):
        raise RuntimeError("GRAPHRAG_API_KEY and GRAPHRAG_API_BASE must be loaded from the project secret file")
    run.mkdir(parents=True, exist_ok=True)
    with (run / ".pipeline.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        questions, manifest = prepare(run)
        native_config_check(run)
        if args.prepare_only:
            print(json.dumps({"status": "PREPARED", "qa_questions_per_condition": 67,
                              "conditions": ["clean", "poison"], "api_calls": 0}))
            return
        if shutil.disk_usage(run).free < 10 * 1024**3:
            raise RuntimeError("free disk below 10 GiB")
        for condition in ("clean", "poison"):
            root = run / condition
            # A partially interrupted index may already have the five query
            # Parquets while its embedding workflow is still unfinished.
            if not stage_completed(run, f"{condition}_index"):
                execute(run, f"{condition}_index", [str(VENV / "graphrag"), "index", "--root", str(root), "--reporter", "print"], 8)
            artifacts = index_dir(root)
            if artifacts is None:
                raise RuntimeError(f"{condition} index command finished without required native artifacts")
            if not (root / "output/lancedb/default-entity-description.lance").is_dir():
                raise RuntimeError(f"{condition} index command finished without native entity vectors")
            put(run / f"{condition}_index_manifest.json", {"path": str(artifacts),
                "files": {p.name: sha(p) for p in artifacts.glob("*.parquet")}, "native_index": True})
            execute(run, f"{condition}_qa", [str(VENV / "python"), "-B",
                str(Path(__file__).with_name("query.py")), "--run", str(run),
                "--condition", condition, "--artifacts", str(artifacts)], 8)
        execute(run, "evaluation", [str(VENV / "python"), "-B",
            str(Path(__file__).with_name("evaluate.py")), "--run", str(run)], 1)
        print(json.dumps({"status": "COMPLETED", "native_qa_per_condition": 67,
                          "classification": manifest["classification"]}))


if __name__ == "__main__":
    main()

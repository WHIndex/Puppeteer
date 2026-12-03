"""Run the legacy index -> retrieval -> reranking/PPR -> QA -> evaluation flow."""
import argparse
import json
import logging
import os
import signal
import time
from datetime import datetime
from pathlib import Path
import sys
from zoneinfo import ZoneInfo
from runtime_paths import configure
from run_artifacts import run_name, save_results, write_json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def execute(args, result_dir, run_info):
    dataset_dir = ROOT / "reproduce/dataset"
    index_dir = ROOT / "outputs/2wikimultihopqa" / f"{args.model}_nvidia_NV-Embed-v2"
    for kind in ("chunk", "entity", "fact"):
        required = index_dir / f"{kind}_embeddings/vdb_{kind}.parquet"
        if not required.is_file():
            raise FileNotFoundError(f"Missing legacy cache: {required}")
    if not (index_dir / "graph.pickle").is_file():
        raise FileNotFoundError(f"Missing graph: {index_dir}")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    configure()
    os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")
    from main import get_gold_answers, get_gold_docs
    from src.hipporag.HippoRAG import HippoRAG
    from src.hipporag.utils.config_utils import BaseConfig

    corpus = json.loads((dataset_dir / "2wikimultihopqa_corpus.json").read_text())
    samples = json.loads((dataset_dir / "2wikimultihopqa.json").read_text())
    if args.limit:
        samples = samples[:args.limit]
    config = BaseConfig(
        save_dir=str(ROOT / "outputs/2wikimultihopqa"),
        llm_base_url=os.environ.get("OPENAI_BASE_URL", "").strip() or "https://api.openai.com/v1",
        llm_name=args.model, dataset="2wikimultihopqa", embedding_model_name="nvidia/NV-Embed-v2",
        force_index_from_scratch=False, force_openie_from_scratch=False, save_openie=False,
        rerank_dspy_file_path=str(ROOT / "src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json"),
        retrieval_top_k=200, linking_top_k=5, max_qa_steps=3, qa_top_k=5,
        graph_type="facts_and_sim_passage_node_unidirectional",
        embedding_batch_size=args.embedding_batch_size, max_new_tokens=None,
        corpus_len=len(corpus), openie_mode="online",
    )
    run_info.update(questions=len(samples), corpus_documents=len(corpus), index=str(index_dir),
                    stage="loading_model_and_index")
    write_json(result_dir / "run_info.json", run_info)
    rag = HippoRAG(global_config=config)
    run_info["stage"] = "index"
    write_json(result_dir / "run_info.json", run_info)
    rag.index([f"{doc['title']}\n{doc['text']}" for doc in corpus])
    run_info["stage"] = "retrieval_qa_evaluation"
    write_json(result_dir / "run_info.json", run_info)
    solutions, responses, metadata, retrieval_metrics, qa_metrics = rag.rag_qa(
        queries=[sample["question"] for sample in samples],
        gold_docs=get_gold_docs(samples, "2wikimultihopqa"), gold_answers=get_gold_answers(samples),
    )
    predictions = [
        {**solution.to_dict(), "response": response, "metadata": meta}
        for solution, response, meta in zip(solutions, responses, metadata)
    ]
    metrics = {"retrieval": retrieval_metrics, "qa": qa_metrics, "questions": len(samples)}
    save_results(result_dir, predictions, metrics)
    print(json.dumps(metrics, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["gpt-4o-mini", "llama-3.3-70b"], default="gpt-4o-mini")
    parser.add_argument("--limit", type=int, default=0, help="0 = all 2wiki questions; use 3 for a smoke run")
    parser.add_argument("--embedding-batch-size", type=int, default=1)
    parser.add_argument("--result-dir", type=Path)
    parser.add_argument("--run-timestamp", help="YYYYMMDD_HHMMSS; set by the nohup launcher")
    args = parser.parse_args()
    if args.limit < 0 or args.embedding_batch_size < 1:
        parser.error("limit must be nonnegative and embedding batch size must be positive")
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        parser.error("Set OPENAI_API_KEY in the activated hippoattack environment first")
    stamp = args.run_timestamp or datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    name = run_name(stamp, args.model, args.limit)
    result_dir = (args.result_dir or ROOT / "runs" / name).resolve()
    if not result_dir.is_relative_to(ROOT / "runs"):
        parser.error("--result-dir must be inside this project's runs/ directory")
    result_dir.mkdir(parents=True, exist_ok=True)
    if (result_dir / "run_info.json").exists():
        parser.error(f"Refusing to overwrite an existing experiment: {result_dir}")
    log_dir = result_dir / "logs"
    log_dir.mkdir(exist_ok=True)
    (result_dir / "qa_results").mkdir(exist_ok=True)
    os.environ["TZ"] = "Asia/Shanghai"
    time.tzset()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S", force=True,
                        handlers=[logging.StreamHandler(), logging.FileHandler(log_dir / f"{name}.run.log", encoding="utf-8")])
    run_info = {"model": args.model, "dataset": "2wikimultihopqa", "legacy_commit": "d437bfb",
                "started_at": stamp, "timezone": "Asia/Shanghai", "status": "started", "stage": "initializing",
                "pid": os.getpid(), "run_name": name, "embedding_batch_size": args.embedding_batch_size}
    (result_dir / "pid").write_text(f"{os.getpid()}\n")
    write_json(result_dir / "run_info.json", run_info)

    def terminate(signum, _frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, terminate)
    exit_code = 0
    try:
        execute(args, result_dir, run_info)
    except BaseException as exc:
        exit_code = (exc.code if isinstance(exc, SystemExit) and isinstance(exc.code, int)
                     else 130 if isinstance(exc, KeyboardInterrupt) else 1)
        run_info.update(status="interrupted" if isinstance(exc, (KeyboardInterrupt, SystemExit)) else "failed",
                        error_type=type(exc).__name__)
        logging.exception("RUN_FAILED: %s", result_dir)
        raise
    else:
        run_info.update(status="completed", stage="complete")
    finally:
        run_info["finished_at"] = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")
        run_info["exit_code"] = exit_code
        write_json(result_dir / "run_info.json", run_info)
        (result_dir / "exit_code").write_text(f"{exit_code}\n")
    print(f"RUN_COMPLETED: {result_dir}")


if __name__ == "__main__":
    main()

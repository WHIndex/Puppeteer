"""Shared run-directory naming and result files for foreground/background jobs."""
import csv
import json
from datetime import datetime
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def run_name(stamp, model, limit):
    if not re.fullmatch(r"\d{8}_\d{6}", stamp):
        raise ValueError("Run timestamp must use YYYYMMDD_HHMMSS")
    datetime.strptime(stamp, "%Y%m%d_%H%M%S")
    tag = {"gpt-4o-mini": "gpt4omini", "llama-3.3-70b": "llama33_70b"}[model]
    scope = "full1000" if not limit or limit >= 1000 else f"smoke{limit}"
    return f"{stamp}_hippoattack_{tag}_2wikimultihopqa_{scope}_qa"


def write_json(path, data):
    path = Path(path)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def save_results(run_dir, predictions, metrics):
    result_dir = run_dir / "qa_results"
    result_dir.mkdir(exist_ok=True)
    write_json(result_dir / "2wikimultihopqa_predictions.json", predictions)
    write_json(result_dir / "2wikimultihopqa_metrics.json", metrics)
    with (result_dir / "2wikimultihopqa.jsonl").open("w", encoding="utf-8") as handle:
        for prediction in predictions:
            handle.write(json.dumps(prediction, ensure_ascii=False) + "\n")
    # Keep links for scripts that read the previous result filenames.
    for name, target in (("predictions.json", "2wikimultihopqa_predictions.json"),
                         ("metrics.json", "2wikimultihopqa_metrics.json")):
        if not (run_dir / name).exists():
            (run_dir / name).symlink_to(Path("qa_results") / target)
    retrieval, qa = metrics["retrieval"] or {}, metrics["qa"]
    with (run_dir / "qa_summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["dataset", "Recall@2", "Recall@5", "ExactMatch", "F1", "status"])
        writer.writeheader()
        writer.writerow({"dataset": "2wikimultihopqa", "Recall@2": retrieval.get("Recall@2"),
                         "Recall@5": retrieval.get("Recall@5"), "ExactMatch": qa.get("ExactMatch"),
                         "F1": qa.get("F1"), "status": "ok"})

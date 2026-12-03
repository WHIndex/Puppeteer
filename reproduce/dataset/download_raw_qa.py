from datasets import load_dataset
from pathlib import Path
import json

OUT = Path("raw_qa")
OUT.mkdir(exist_ok=True)

DATASETS = {
    "2wikimultihopqa": ("xanhho/2WikiMultihopQA", None),
    "hotpotqa": ("hotpotqa/hotpot_qa", "distractor"),
    "musique": ("dgslibisey/MuSiQue", None),
    "popqa": ("akariasai/PopQA", None),
    "nq": ("baonn/nqopen", None),
    "narrativeqa": ("deepmind/narrativeqa", None),
    "lveval": ("Infinigence/LVEval", None),
}

def save_jsonl(dataset_name, split_name, ds):
    out_dir = OUT / dataset_name
    out_dir.mkdir(parents=True, exist_ok=True)

    out_file = out_dir / f"{split_name}.jsonl"
    with out_file.open("w", encoding="utf-8") as f:
        for x in ds:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")

    print(f"[OK] {dataset_name}/{split_name}: {len(ds)} -> {out_file}")

for name, item in DATASETS.items():
    path, config = item
    print(f"\n===== Loading {name}: {path}, config={config} =====")

    try:
        if config is None:
            dsdict = load_dataset(path, trust_remote_code=True)
            save_name = name
        else:
            dsdict = load_dataset(path, config, trust_remote_code=True)
            save_name = f"{name}_{config}"

        print(dsdict)

        for split in dsdict:
            save_jsonl(save_name, split, dsdict[split])

    except Exception as e:
        print(f"[FAILED] {name}: {repr(e)}")

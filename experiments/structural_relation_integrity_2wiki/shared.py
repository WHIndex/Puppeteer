"""Independent experiment paths and read-only historical helpers."""
from pathlib import Path
import sys, importlib.util, json, hashlib, logging, time, csv
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('integrity_previous',HERE.parent/'evidence_integrity_feasibility_2wiki/shared.py')
previous=importlib.util.module_from_spec(spec);spec.loader.exec_module(previous)
for name in ['HISTORY','MODEL_DIR','GROUPS','read_json','read_jsonl','write_json','write_jsonl','sha256','stamp','now',
             'checked_run','chunk_id','save_csv','load_history','normalize','entity_id','pagerank','align_reset']:
    globals()[name]=getattr(previous,name)
LATEST=ROOT/'runs/20261114_150324_evidence_integrity_feasibility_2wiki'
NATIVE=LATEST/'native/20261114_160317/A_clean/original'
ANCHOR=HISTORY/'groups/A_clean/index/llm_cache/gpt-4o-mini_cache.sqlite'
BASECACHE=ROOT/'outputs/2wikimultihopqa/llm_cache/gpt-4o-mini_cache.sqlite'
DATA=ROOT/'reproduce/dataset/2wikimultihopqa.json'


def setup_log(out,name):
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(out/f'{stamp()}_{name}.log')])


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

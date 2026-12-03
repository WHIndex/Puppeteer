"""Paths and read-only helpers for the final, bounded validation (unique module name)."""
import sys,importlib,json,logging,shutil,hashlib,time,csv,os
from pathlib import Path
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'structural_relation_integrity_2wiki'))
import shared as old
for name in ['read_json','read_jsonl','write_json','write_jsonl','sha256','stamp','now','save_csv','checked_run','chunk_id','entity_id','normalize','pagerank','MODEL_DIR']:
    globals()[name]=getattr(old,name)
PREVIOUS=ROOT/'runs/20261114_164208_structural_relation_integrity_2wiki'
PREVIOUS_CLEAN=Path(read_json(PREVIOUS/'new_clean_latest.json')['path'])
QID='83bf3b5a0bd911eba7f7acde48001122'

def log_setup(directory,stage):
    directory.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(directory/f'{stamp()}_{stage}.log')])
    write_json(directory/f'{stamp()}_{stage}_command.json',{'argv':sys.argv,'cwd':str(Path.cwd()),'time':now(),'python':sys.executable})

def verify_run(out):
    out=checked_run(out)
    if not (out/'frozen_protocol.json').exists():raise RuntimeError('Run is not prepared')
    return out

def pair_input_path(out):
    archived=out/'frozen_document_pair_original.jsonl'
    return archived if archived.exists() else out/'verified_document_pairs.jsonl'

def frozen_pair(out):
    path=pair_input_path(out)
    assert sha256(path)==read_json(out/'document_freeze.json')['pair_file_sha256']
    return read_jsonl(path)[0]

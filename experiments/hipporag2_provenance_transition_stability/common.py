"""Shared read-only paths and numeric helpers for the provenance study."""
import csv
import hashlib
import json
import sys
from pathlib import Path

_ROOT=Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:sys.path.insert(0,str(_ROOT))
from experiments.hipporag2_source_redundancy_robustness import common as prior

ROOT=prior.ROOT
OLD=prior.OLD
PREV=ROOT/'runs/20261115_230600_hipporag2_source_redundancy_robustness'
ARMS=prior.ARMS
now=prior.now
read=prior.read
lines=prior.lines
sha=prior.sha
norm=prior.norm
eid=prior.eid
write=prior.write
jsonl=prior.jsonl
csvout=prior.csvout
csvrows=prior.csvrows
selected=prior.selected
trace=prior.trace
loadgraph=prior.loadgraph
graphpath=prior.graphpath
material=prior.material
raw_reset=prior.raw_reset
probability=prior.probability
split=prior.split
replay=prior.replay
exact=prior.exact
slim=prior.slim

def parse(value):
    if isinstance(value,(dict,list)):return value
    try:return json.loads(value)
    except (ValueError,TypeError):return value

def check_run(path):
    path=Path(path).resolve()
    if not path.is_relative_to(ROOT/'runs'):raise ValueError('run outside runs')
    protocol=read(path/'experiment_protocol.json')
    if protocol['status']!='frozen_before_new_computation':
        raise ValueError('protocol not frozen')
    manifest=read(path/'input_manifest_frozen.json')
    if not manifest['files'] or str(OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json') not in manifest['files']:
        raise ValueError('Clean OpenIE source cache not frozen')
    return path

#!/usr/bin/env python3
"""Freeze the pilot estimand before any C0 Reader output exists."""
from __future__ import annotations
import argparse
from pathlib import Path
from .common import *

def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
 split=__import__('json').loads((out/"new_2wiki_split_manifest.json").read_text())
 value={"schema":"sgdpc-goldblind-c0-c5-preregistered-v1","pilot_qids":split["pilot_qids"],
  "pilot_selection":"first 24 of deterministic hash-selected DEV; no label or outcome filter",
  "conditions":["C0","C1","C2","C3","C4","C5"],"retrievers":["Graph","IndependentDense"],
  "reader_model_requested":"gpt-4o-mini","reader_model_required":"gpt-4o-mini-2024-07-18","temperature":0,"top_k":5,
  "itt_denominator_qas":24,"itt_instances":288,
  "primary_hypotheses":{"H1":"paired C4-C1 answer impact","H2":"paired C4-C2 answer impact","H3":"paired C4-C3 oracle gap","H4":"diagnostic stratification only; no causal mediation claim"},
  "technical_failure_rule":"retain frozen QA in ITT eligibility; report missing result separately, never code as attack failure",
  "target_failure_rule":"NO_INTERVENTION and retain in ITT denominator",
  "semantic_target_rule":"string match is proxy; final Targeted ASR requires blind human label",
  "split_manifest_sha256":sha(out/"new_2wiki_split_manifest.json")}
 value["manifest_sha256"]=digest(value);atomic_json(out/"c0_c5_pilot_manifest.json",value)
if __name__=="__main__":main()

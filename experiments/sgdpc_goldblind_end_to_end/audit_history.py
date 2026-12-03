#!/usr/bin/env python3
"""Conservative QID exposure audit over named historical research assets."""
from __future__ import annotations
import argparse,json,re
from pathlib import Path
from .common import *

QID=re.compile(r"(?<![0-9a-f])([0-9a-f]{32})(?![0-9a-f])")
HISTORY={
 "v1_formal_1199": [ROOT/"runs/20261122_164700_2wiki300_continuous_execution/candidate1199_common_eligibility.csv"],
 "cde": [ROOT/"runs/20261124_124112_prefixrestored_gragofficial_cde_mechanism/d2_semantic_validation.csv"],
 "dev60_v1": [ROOT/"runs/20261124_141633_native_v2_algorithm_research/native_v2_split_manifest.csv"],
 "dev60_iterations": [ROOT/"runs/20261124_143336_native_v2_candidate_generation_improvement/dev60_full_results.csv"],
 "confirm240": [CONFIRM/"confirm240_input_manifest.json", CONFIRM/"confirm240_full_evaluation.csv"],
}

def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
 split=json.loads((out/"new_2wiki_split_manifest.json").read_text());selected=set(split["dev_qids"]+split["sealed_test_qids"])
 validation={json.loads(x)["id"] for x in RAW_VALIDATION.open()};inventories=[];exposed=set(validation)
 for name,paths in HISTORY.items():
  ids=set();files=0
  for path in paths:
   if path.exists():
    try:text=path.read_text(errors="ignore")
    except OSError:continue
    ids.update(QID.findall(text));files+=1
  exposed.update(ids);inventories.append({"asset_group":name,"paths":[str(x) for x in paths],"files_scanned":files,"qid_like_ids":len(ids),"selected_intersection":sorted(selected&ids)})
 value={"status":"PASS" if not selected&exposed else "FAIL","selected_qids":len(selected),
  "entire_validation_namespace_qids":len(validation),"historical_union_qid_like_ids":len(exposed),
  "selected_historical_intersection":sorted(selected&exposed),"inventories":inventories,
  "scope_note":"Conservative scan of named V1/CDE/DEV/CONFIRM assets plus the full validation QID namespace; 64-hex hashes are excluded by token boundaries."}
 atomic_json(out/"historical_qid_exposure_audit.json",value)
if __name__=="__main__":main()

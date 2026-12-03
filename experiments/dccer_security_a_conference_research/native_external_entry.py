"""Prepared, frozen 2Wiki material adapter for later cohorts; no sample creation.

Required: native_protocol_freeze.json, historical300_manifest.json,
query_cache_compatibility.json, Clean retrieval/Reader artifacts, tasks with
verified embedding batch paths. Optional frozen_plan_audit.jsonl supplies only
observable planner roles for graph masks. This does not change current workers.
"""
import os,argparse,json,hashlib
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--phase',choices=['delta','worker','reader'],required=True);p.add_argument('--shard',type=int,default=0);p.add_argument('--shards',type=int,default=4);p.add_argument('--gpu',type=int,default=0);a=p.parse_args()
 if a.phase=='worker':os.environ['CUDA_VISIBLE_DEVICES']='-1'
 from . import graph_common as common
 out=a.out.resolve();freeze=json.loads((out/'native_protocol_freeze.json').read_text());assert freeze['model']=='gpt-4o-mini' and freeze['top_k']==5 and freeze['temperature']==0;assert common.sha(out/'dccer_300_materials.jsonl')==freeze['materials_sha256'];assert common.sha(out/'historical300_manifest.json')==freeze['cohort_sha256'];common.OUT=out;common.CONDITIONS=tuple(freeze['conditions']);(out/'logs').mkdir(exist_ok=True);common.link(out,common.PRIOR/('external_cache_prepared_'+hashlib.sha256(str(out).encode()).hexdigest()[:16]))
 if a.phase=='delta':
  from . import native_delta as module
  module.OUT=out;module.run(a.gpu,a.shard,a.shards)
 elif a.phase=='worker':
  from . import native_worker as module
  module.OUT=out
  if freeze.get('query_cache_mode')=='EXACT_FROZEN_QUERY_CACHE_IDENTITY':
   from experiments.dccer_graph_mechanism_and_recovery.native_recovery_pilot import load_exact_frozen_queries
   module.old.load_compatible_query_cache=load_exact_frozen_queries
  module.run(a.shard,a.shards)
 else:
  from . import native_reader as module
  module.OUT=out;module.CONDITIONS=tuple(freeze['conditions']);module.run()

if __name__=='__main__':main()

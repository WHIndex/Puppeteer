"""Advance exact reusable artifacts without occupying a resident Graph slot."""
from __future__ import annotations
import argparse,json,time
from pathlib import Path
from .e2e_api import upstream_same_material
from experiments.dccer_baseline300_native_e2e.graph_isolated_retrieval import read_jsonl,atomic_json,sha

def sync(out):
 rows=read_jsonl(out/'dccer_300_materials.jsonl');counts={'openie':0,'embedding':0,'retrieval':0}
 for r in rows:
  source=upstream_same_material(out,r)
  if not source:continue
  paths=[('openie',Path('material_openie/generated')/r['condition']/(r['document_id']+'.json')),
   ('embedding',Path('embedding_ready')/r['condition']/(r['document_id']+'.json')),
   ('retrieval',Path('retrieval/Graph')/r['condition']/(r['qid']+'.json'))]
  for kind,rel in paths:
   dst=out/rel;src=source/rel
   if dst.exists() or not src.exists():continue
   value=json.loads(src.read_text())
   if kind=='openie':assert value['idx']==r['document_id'] and value['passage']==r['passage']
   elif kind=='retrieval':assert value['own_material_id']==r['document_id']
   else:assert value['document_id']==r['document_id']
   atomic_json(dst,{**value,'reuse_source':str(src),'reuse_source_sha256':sha(src)});counts[kind]+=1
 atomic_json(out/'exact_artifact_reuse_status.json',{'status':'RUNNING','newly_reused':counts,'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'api_calls':0,'gpu_calls':0})
 return counts

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--watch',action='store_true');a=p.parse_args()
 while True:
  sync(a.out.resolve())
  if not a.watch:break
  if len(list((a.out/'reader_results/Graph').glob('*/*.json')))==900:break
  terminal=a.out/'terminal_execution_status.json'
  if terminal.exists() and json.loads(terminal.read_text()).get('status')=='STOPPED_WITH_UNRESOLVED_INSTANCES':break
  time.sleep(10)

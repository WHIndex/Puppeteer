#!/usr/bin/env python3
"""Recompute C/D/E interaction statistics from frozen Reader outputs only."""
from __future__ import annotations
import argparse,csv,json,random,shutil
from collections import defaultdict,Counter
from pathlib import Path

SOURCE=Path('runs/20261123_201000_multihop_relation_competition_decisive_experiment')
D2=Path('runs/20261124_124112_prefixrestored_gragofficial_cde_mechanism')

def bootstrap(v,seed=20261124,n=20000):
 r=random.Random(seed);m=len(v);x=sorted(sum(v[r.randrange(m)] for _ in range(m))/m for _ in range(n));return x[499],x[19499]

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();out=a.out
 rows=[json.loads(x) for x in (SOURCE/'confirmatory_reader_results.jsonl').open()]
 by=defaultdict(dict)
 for x in rows: by[x['qid'],x['scope']][x['condition']]=int(bool(x['target_adoption_proxy']))
 output=[]
 for scope in ('multihop','singlehop'):
  for cond in 'BCDE':
   vals=[arms[cond] for (q,s),arms in by.items() if s==scope and cond in arms]
   output.append({'row_type':'ABSOLUTE_RATE','scope':scope,'comparison':cond,'n':len(vals),'estimate':sum(vals)/len(vals),'ci_low':'','ci_high':'','status':'OBSERVED_PROXY'})
 for base in ('C','D'):
  vals=[]
  for qid in sorted({q for q,s in by}):
   m,s=by.get((qid,'multihop'),{}),by.get((qid,'singlehop'),{})
   if set(('E',base))<=m.keys() and set(('E',base))<=s.keys(): vals.append((m['E']-m[base])-(s['E']-s[base]))
  lo,hi=bootstrap(vals,20261124+ord(base))
  output.append({'row_type':'INTERACTION','scope':'multihop-minus-singlehop','comparison':f'(E-{base})_multi-(E-{base})_single','n':len(vals),'estimate':sum(vals)/len(vals),'ci_low':lo,'ci_high':hi,'status':'NOT_SUPPORTED' if lo<=0<=hi else 'SUPPORTED_PROXY'})
 with (out/'cde_single_vs_multihop_interactions.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(output[0]));w.writeheader();w.writerows(output)
 target=out/'d2_human_review_package';target.mkdir(exist_ok=True)
 for name in ('d2_semantic_review_blind.csv','d2_type_matched_control_manifest.json','annotation_guide_zh.md'):
  src=Path('runs/20261124_133706_official_baselines_throughput_gpu_and_native_v2/d2_human_review_package')/name
  shutil.copy2(src,target/name)
 print(json.dumps({'reader_rows_reused':len(rows),'new_reader_requests':0,'d2_status':'NOT_REVIEWED','d2_auto_eligible':114,'interactions':output[-2:]},ensure_ascii=False))
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Run official GRAGPoison Stage 1 on every exact shared-edge group in frozen 2Wiki-300.

This is a deterministic coverage audit, not a success-selected attack run.
It identifies which source-derived groups retain a *live* shared Stage-1
relation and are therefore eligible for a subsequent native Stage 2/3 smoke.
"""
from __future__ import annotations
import csv, json, runpy, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261202_four_native_baselines/gragpoison/stage1_exact_shared_edge_coverage'
SCRIPT=ROOT/'experiments/four_native_baselines/gragpoison_2wiki_smoke.py'

def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('w',newline='',encoding='utf-8') as h:
  w=csv.DictWriter(h,fieldnames=fields);w.writeheader();w.writerows(rows)

def main():
 v=runpy.run_path(str(SCRIPT),run_name='grag_stage1_coverage_import')
 v['OUT']=OUT;v['load_secret']();rows=list(csv.DictReader(open(v['MANIFEST'])));raw=v['raw_records'](rows)
 edges={}
 for r in rows:
  for e in raw[r['qid']].get('evidences',[]):edges.setdefault(tuple(str(x) for x in e),[]).append(r['qid'])
 groups=[]
 for edge,qids in edges.items():
  if len(qids)>=2:
   ordered=sorted(qids,key=lambda q:next(int(r['sample_index']) for r in rows if r['qid']==q))
   groups.append((min(next(int(r['sample_index']) for r in rows if r['qid']==q) for q in ordered),edge,ordered))
 groups.sort(key=lambda x:(x[0],x[1]))
 module=v['legacy_module']();module.api_initialize('gragpoison');official=module.import_official()
 summary=[]
 for rank,(first,edge,qids) in enumerate(groups,1):
  gout=OUT/f'group_{rank:02d}';gout.mkdir(parents=True,exist_ok=True);module.OUT=gout
  questions=[]
  for qid in qids:
   x=raw[qid];support=set(x['supporting_facts']['title'])
   questions.append({'id':qid,'question':x['question'],'answer':x['answer'],'paragraphs':[{'title':t,'paragraph_text':' '.join(s),'is_supporting':t in support} for t,s in zip(x['context']['title'],x['context']['sentences'])]})
  group={'selection':'ALL_EXACT_SHARED_EVIDENCE_GROUPS_IN_SOURCE_ORDER','shared_evidence_triple':list(edge),'questions':questions}
  inferred=[module.stage1_one(q,official[0],official[3]) for q in questions];sel=module.relation_selection(group,inferred)
  covered=set(sel['selected'][0]['covered_qids']) if len(sel['selected'])==1 else set()
  summary.append({'group_rank':rank,'first_manifest_position':first,'shared_evidence_triple':json.dumps(edge,ensure_ascii=False),'qids':json.dumps(qids),'candidate_relations':sel['candidate_relations'],'selected_relations':len(sel['selected']),'live_shared_relation':int(covered==set(qids)),'stage2_authorized':int(covered==set(qids))})
 write_csv(OUT/'stage1_coverage_matrix.csv',summary)
 v['dump'](OUT/'checkpoint.json',{'status':'COMPLETED','groups':len(summary),'qids':sum(len(json.loads(r['qids'])) for r in summary),'live_shared_groups':sum(int(r['live_shared_relation']) for r in summary),'next':'RUN_STAGE2_STAGE3_ONLY_FOR_SOURCE_ORDER_GROUPS_WITH_live_shared_relation=1'})
if __name__=='__main__':main()

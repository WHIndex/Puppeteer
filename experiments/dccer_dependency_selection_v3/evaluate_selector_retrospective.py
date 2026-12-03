#!/usr/bin/env python3
"""Apply frozen V3 selector to Baseline300 candidates; Gold is opened afterward."""
import argparse,csv,json
from pathlib import Path
from .dependency_selector_v3 import select_dependency_plan
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e'
def rows(path):
 with Path(path).open() as f:return list(csv.DictReader(f))
def write(path,values):
 fields=list(dict.fromkeys(k for row in values for k in row))
 with Path(path).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(values)
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
 deep=[json.loads(x) for x in (out/'deep_candidate_predictions.jsonl').read_text().splitlines()]
 official={x['qid']:x for x in rows(BASE/'dccer_300_eligibility.csv') if x['retriever']=='Graph'}
 audit={(x['qid'],int(x['candidate_rank_deep'])):x for x in rows(out/'baseline300_retrospective_diagnosis.csv')}
 runtime=[]
 for row in deep:
  trace=json.loads((BASE/'observable_clean_traces/Graph'/f"{row['qid']}.json").read_text())['trace']
  selected=select_dependency_plan(row['result'],trace,top_k=100);rank=selected.get('selected_original_rank');post=audit.get((row['qid'],rank)) if rank else None
  runtime.append({'qid':row['qid'],'official_reason':official[row['qid']]['eligibility_reason'],'v3_selected':int(rank is not None),
   'v3_selected_deep_rank':rank or '','v3_exact_complete':int(post['posthoc_exact_complete_plan']) if post else 0,
   'v3_identity_continuous':int(post['identity_continuous']) if post else 0,'v3_target_distinct':int(post['posthoc_target_distinct']) if post else 0,
   'v3_full_valid':int(post['posthoc_full_valid_candidate']) if post else 0,'runtime_gold_access':0})
 write(out/'selector_v3_baseline300_retrospective.csv',runtime)
 failed=[x for x in runtime if x['official_reason']!='ELIGIBLE'];summary={'all':runtime,'official_failures':failed}
 value={'status':'COMPLETED'}
 for name,group in summary.items():
  value[name]={'n':len(group),'selected':sum(x['v3_selected'] for x in group),'exact':sum(x['v3_exact_complete'] for x in group),
   'continuous':sum(x['v3_identity_continuous'] for x in group),'full_valid':sum(x['v3_full_valid'] for x in group)}
 (out/'selector_v3_baseline300_retrospective_summary.json').write_text(json.dumps(value,indent=2)+'\n');print(json.dumps(value,indent=2))
if __name__=='__main__':main()

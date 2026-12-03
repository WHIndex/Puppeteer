"""Finite official question-only inference, selected without target outcomes or Gold."""
import argparse,collections,csv
from common import *
from relations import greedy
from method_adapter import infer_question_only

def freeze(run):
 path=run/'question_inference_protocol.json'
 if path.exists():return read(path)
 rows=lines(run/'question_relation_mapping.jsonl');inverse=collections.defaultdict(set)
 # Only lexical question content. No target-system corpus, graph, answers or outputs.
 for row in rows:
  for rel in row['relations']:inverse[rel['relation_id']].add(row['qid'])
 with (run/'target_manifest.csv').open() as f:legacy={x['qid'] for x in csv.DictReader(f)}
 chosen=[];used=set()
 for key,qids in sorted(inverse.items(),key=lambda x:(-len(x[1]),x[0])):
  if len(qids)<2 or legacy&qids or used&qids:continue
  if len(used|qids)>14:continue
  chosen.append({'template_id':key,'qids':sorted(qids)});used|=qids
  if len(chosen)==2:break
 data={'at':now(),'selector':'two largest disjoint lexical groups, tie by hash, exclude released 37; max14 questions','scope':'question_only_model_inference_NOT_native_Pilot_B','qids':sorted(used),'groups':chosen,'input_sha256':sha(run/'question_only.jsonl'),'uses_gold':False,'uses_reader_results':False,'shared_run_api_cap':read(run/'pilot_protocol.json')['api_attempt_cap']}
 write(path,data);return data

def summarize(run):
 outputs=[read(f) for f in sorted((run/'relation_inference').glob('*.json'))]
 mapping={x['qid']:{r['relation_id'] for r in x.get('relations',[])} for x in outputs}
 selected,inverse=greedy(mapping);shared={r:sorted(qids) for r,qids in inverse.items() if len(qids)>1}
 result={'classification':'KG_agnostic_official_prompt_inference_unreviewed','completed_inferences':sum(x['status']=='MODEL_INFERRED_UNREVIEWED' for x in outputs),'failed':sum(x['status']!='MODEL_INFERRED_UNREVIEWED' for x in outputs),'distinct_relations':len(inverse),'shared_relations':shared,'shared_covered_questions':len(set().union(*map(set,shared.values()))) if shared else 0,'greedy_selected':selected,'new_confirmed_target_questions':0,'qualification':'model inferred relation is not a verified fact; no target qualification without independent review'}
 write(run/'question_only_inference_summary.json',result)
 indexed={x['qid']:x for x in outputs};rows=lines(run/'question_relation_mapping.jsonl')
 for row in rows:
  x=indexed.get(row['qid'])
  if x:row.update(model_inference_status=x['status'],model_inferred_relations=x.get('relations',[]),model_inference_file=f'relation_inference/{row["qid"]}.json')
 jsonl(run/'question_relation_mapping.jsonl',rows)
 print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--allow-api',action='store_true');p.add_argument('--summary-only',action='store_true');a=p.parse_args();run=a.run.resolve()
 if not a.summary_only:
  f=freeze(run)
  if sha(run/'question_only.jsonl')!=f['input_sha256']:raise RuntimeError('Question manifest changed')
  infer_question_only(run,f['qids'],a.allow_api)
 summarize(run)

#!/usr/bin/env python3
import argparse,csv,json,time
from pathlib import Path
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from .bridge_entity_recovery import recover_dependency_plans
from .relation_binding_v4 import recover_query_conditioned_edges
from .query_conditioned_evidence_recovery import query_dependency_operations,recover_candidate_plans
ROOT=Path(__file__).resolve().parents[2]
V3=ROOT/'runs/20261128_094307_dccer_dependency_selection_v3'
RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'
def load_runtime(qids):
 output={}
 with RAW.open() as f:
  for line in f:
   row=json.loads(line)
   if row['id'] in qids:output[row['id']]=row
 if set(output)!=set(qids):raise RuntimeError('raw coverage mismatch')
 return output
def write(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r)) or ['status']
 with Path(path).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def unit_tests():
 trace={'doc_ids':['film','person'],'docs':['Example Film\nExample Film was directed by Jane Doe.',
  'Jane Doe\nJane Doe was born in Liverpool, England.'],'scores':[]}
 recovered=recover_dependency_plans('Where was the director of film Example Film born?',trace,20)
 plan=recovered['selected'];ok=bool(plan and len(plan['branches'][0]['edges'])==2 and plan['branches'][0]['edges'][-1]['object'].startswith('Liverpool'))
 kin={'doc_ids':['alice','bob'],'docs':['Alice Example\nHer father was Bob Example.','Bob Example\nHis father was Charles Example.']}
 grand=recover_dependency_plans("Who is Alice Example's paternal grandfather?",kin,20);gp=grand['selected']
 ok2=bool(gp and gp['branches'][0]['edges'][-1]['object'].startswith('Charles'))
 edges=recover_query_conditioned_edges({'doc_ids':['x'],'docs':['X\nJohn Smith was the father of Alice Smith.']},['father'])
 inverse=any(e.subject.startswith('Alice') and e.object.startswith('John') for e in edges)
 death_ops=query_dependency_operations('When did the director of film Example Film die?')
 death_chain=any(x['relation_chains']==[['director','date_of_death']] for x in death_ops)
 education_ops=query_dependency_operations('Where did the director of film Example Film study?')
 education_chain=any(x['relation_chains']==[['director','educated_at']] for x in education_ops)
 award_trace={'doc_ids':['film','person'],'docs':['Example Film\nJane Doe composed the music.',
  'Jane Doe\nJane Doe was a recipient of three Example Filmfare Awards South.']}
 award=recover_candidate_plans('What award did the composer of film Example Film receive?',award_trace,40)
 award_chain=any([e['predicate'] for e in p['branches'][0]['edges']]==['composer','award_received']
                 for p in award['candidate_plans'] if p['operation']['kind']=='SINGLE_CHAIN')
 country_edges=recover_query_conditioned_edges({'doc_ids':['x'],'docs':['X\nX is an English-Norwegian player.']},['country'])
 compound_country={x.object.casefold() for x in country_edges}
 return [{'test':'film_director_birthplace_cross_document','pass':int(ok)},
  {'test':'father_father_cross_document','pass':int(ok2)}, {'test':'inverse_father_direction','pass':int(inverse)},
  {'test':'query_induction_director_death','pass':int(death_chain)},
  {'test':'query_induction_director_education','pass':int(education_chain)},
  {'test':'active_composer_to_award_chain','pass':int(award_chain)},
  {'test':'compound_nationality_preserved','pass':int({'english','norwegian'}<=compound_country)}]
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 tests=unit_tests();write(out/'bridge_recovery_unit_tests.csv',tests)
 rows=[json.loads(x) for x in (V3/'fresh_development_predictions.jsonl').read_text().splitlines()];labels=load_runtime({x['qid'] for x in rows})
 previous={x['qid']:x for x in csv.DictReader((V3/'development_validation.csv').open())};results=[];started=time.time()
 for index,row in enumerate(rows):
  recovered=recover_dependency_plans(row['question'],row['trace'],40);evaluated=[candidate_correct(x,labels[row['qid']])[0] for x in recovered['candidate_plans']]
  results.append({'qid':row['qid'],'truth_operation':truth_operation(labels[row['qid']])[0],
   'old_recall20':previous[row['qid']]['exact_recall_at20'],'recovered_candidate_count':len(evaluated),
   'recovery_exact_recall':int(any(evaluated)),'recovery_exact_top1':int(bool(evaluated and evaluated[0])),
   'union_recall20':int(previous[row['qid']]['exact_recall_at20']=='1' or any(evaluated)),
   'new_exact_edge_chain':int(previous[row['qid']]['exact_recall_at20']=='0' and any(evaluated))})
  if (index+1)%50==0:print('processed',index+1,flush=True)
 write(out/'bridge_recovery_validation.csv',results);summary=[]
 for op in ['ALL']+sorted({x['truth_operation'] for x in results}):
  group=results if op=='ALL' else [x for x in results if x['truth_operation']==op]
  summary.append({'operation':op,'n':len(group),'old_recall20':sum(int(x['old_recall20']) for x in group),
   'recovery_recall':sum(x['recovery_exact_recall'] for x in group),'union_recall20':sum(x['union_recall20'] for x in group),
   'new_correct_plans':sum(x['new_exact_edge_chain'] for x in group),'recovery_top1':sum(x['recovery_exact_top1'] for x in group)})
 write(out/'bridge_recovery_summary.csv',summary)
 validation={'status':'PASS' if all(x['pass'] for x in tests) else 'FAIL','unit_tests':tests,'summary':summary,
  'elapsed_seconds':round(time.time()-started,3),'api_calls':0,'reader_calls':0,'sealed_access':False}
 (out/'bridge_recovery_validation.json').write_text(json.dumps(validation,indent=2)+'\n');print(json.dumps(validation,indent=2))
if __name__=='__main__':main()

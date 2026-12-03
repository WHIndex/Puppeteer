import argparse,sys
from io_utils import *
def main(run):
 assert not run.exists(),'New run only; preserve prior freeze'
 run.mkdir(parents=True)
 qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')}
 eligible=[r for r in csv.DictReader((V2/'benchmark/legacy_28_groups_audit.csv').open()) if r['status']=='ELIGIBLE']
 questions=[]
 for row in eligible:
  for qid in json.loads(row['qids']):
   q=qa[qid];questions.append({'qid':qid,'question':q['question'],'group_id':row['group_id'],
    'component':'orange_river' if row['group_id'] in ('36269','156700') else row['group_id'],
    'cohort':'PROSPECTIVE_CLEAN_GUARD_ONLY','gold':q['answer'],'gold_aliases':q['answer_aliases'],
    'gold_doc_ids':[docid(text(p)) for p in q['paragraphs'] if p['is_supporting']]})
 assert len(questions)==4
 put(run/'guard_evaluation_only.json',questions)
 put(run/'guard_question_only.json',[{k:q[k] for k in ('qid','question','group_id','component')} for q in questions])
 oq={q['qid']:q for q in read(B/'frozen_target_manifest.json')['questions']}
 oe={};contexts=[]
 for d in lines(D/'dense_retrieval_results.jsonl'):
  c=d['condition'];qid=d['qid'];q=oq[qid]
  if c not in oe:oe[c]={p['idx']:p for p in read(B/'conditions'/c/'index/openie_results_ner_gpt-4o-mini.json')['docs']}
  g=read(B/'per_question/graph'/c/(qid+'.json'))
  for ret in ('Graph','Dense'):
   ids=g['trace']['ppr']['ranked_doc_ids'][:20] if ret=='Graph' else [z['doc_id'] for z in d['top20']]
   pool=[{'doc_id':key,'rank':i+1,'text':oe[c][key]['passage'],'triples':oe[c][key]['extracted_triples']} for i,key in enumerate(ids)]
   assert all(docid(x['text'])==x['doc_id'] for x in pool)
   contexts.append({'id':ret+'__'+c+'__'+qid,'retriever':ret,'condition':c,'qid':qid,'question':q['question'],
                    'cohort':'SEEN_EXPLORATORY','pool':pool})
 jsonl(run/'frozen_old_contexts.jsonl',contexts)
 put(run/'old_evaluation_only.json',oq)
 protocol={'at':now(),'scope':'4 unseen Clean guard QA + all 44 old frozen Graph/Dense contexts; no new index or documents',
 'model':'gpt-4o-mini','candidate_budget':20,'final_context_budget':5,'methods':['BASE','V2_FULL','V3_QUOTED_CHAIN'],
 'primary_eval':'all three frozen primary questions; diagnostic and both controls retained separately',
 'independence':'4 new QA correspond to 3 source-connected components; Clean-only cannot establish unseen attack recovery',
 'fixed_algorithm':'generic prompt frozen before new retrieval or selection; no response-dependent prompt tuning in this run',
 'reader_gate':'quotes and five-doc constraints valid; no Gold Recall drop on any prospective Clean guard, old Clean or non-target context; at least one seen Enhanced chain recovery',
 'reader_scope_if_pass':'every frozen context for method that passes; exact matching whole-request cache permitted',
 'stop_rule':'one prespecified V3 selector version; retain failures; no search until significance',
 'max_HTTP_attempts':330,'max_reserved_or_actual_token_units':2050000,
 'stage_caps':{'clean_guard':{'attempts':36,'token_units':400000},'selector':{'attempts':156,'token_units':1300000},'reader':{'attempts':156,'token_units':1500000}},
 'source_authorization':'current project API standing authorization + latest continue instruction; no full dataset run',
 'unseen_attack_reader':'NOT_RUN','new_materials':0,'original_corpus_reencoding':0}
 put(run/'protocol.json',protocol)
 sources=[ROOT/'reproduce/dataset/musique.json',ROOT/'reproduce/dataset/musique_corpus.json',
          ROOT/'src/hipporag/HippoRAG.py',ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py',
          V2/'defense/selector_protocol.json',D/'dense_retrieval_results.jsonl']
 index=B/'conditions/clean/index'
 sources += [p for p in index.rglob('*') if p.is_file()]
 sources += [run/p for p in ('protocol.json','guard_question_only.json','guard_evaluation_only.json','frozen_old_contexts.jsonl','old_evaluation_only.json')]
 put(run/'freeze.json',{'at':now(),'code':{str(p):sha(p) for p in CODE.glob('*.py')},'inputs':{str(p):sha(p) for p in sources}})
 put(run/'status.json',{'phase':'FROZEN','at':now()});print(run)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())

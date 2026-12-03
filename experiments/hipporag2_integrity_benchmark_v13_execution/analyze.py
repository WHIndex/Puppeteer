"""Post-inference analysis of frozen V13 development conditions. No model calls."""
import sys,collections,sqlite3,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_benchmark_v13'))
from common import *
from development import score,reader_payload
from answer_target_validation import validate as target_validate
from review_notes import NOTES
EXECUTION_DIR=Path(__file__).resolve().parent
def analysis_dir():return Path((EXECUTION_DIR/'current_analysis.txt').read_text().strip())
def summarize():
 r=current();out=analysis_dir();plan=read(r/'native_update_manifest.json');qs={q['id']:q for q in read(QA)}
 files=sorted((r/'native_records').glob('*/*/*_reader.json'));results=[read(p) for p in files]
 expected={(c['name'],q['qid'],rt,m) for c in plan['conditions'] for q in c['questions'] for rt in plan['retrievers'] for m in plan['methods']}
 actual={(x['condition'],x['qid'],x['retriever'],x['method']) for x in results};assert len(actual)==len(results)
 rows=[];packets={};checks=[];retrievals={};readthrough=[]
 for x in results:
  key=(x['condition'],x['qid'],x['retriever'],x['method']);assert key in expected
  d=r/'native_records'/x['condition']/x['qid'];ret=read(d/(x['retriever']+'_retrieval.json'));pool={p['doc_id']:p for p in ret['pool']}
  selections=read(d/(x['retriever']+'_selection.json'));assert x['doc_ids']==selections[x['method']]
  assert len(x['doc_ids'])==len(set(x['doc_ids']))==5
  assert x['content_hashes']==[digest(pool[k]['text']) for k in x['doc_ids']]
  payload=reader_payload(x['question'],[pool[k]['text'] for k in x['doc_ids']]);assert payload==x['request']['payload'];assert payload['model']=='gpt-4o-mini'
  assert x['request_sha256']==x['request']['request_sha256']==x['metadata']['request_sha256']
  assert x['actual_model']==x['request']['raw_response']['model']
  assert digest(canonical(x['request']['raw_response']))==x['response_sha256']
  q=qs[x['qid']];gold={docid(text(p)) for p in q['paragraphs'] if p['is_supporting']};chosen=set(x['doc_ids']);candidate=set(pool)
  em,f1=score(x['answer'],[q['answer']]+q.get('answer_aliases',[]))
  added={m['doc_id'] for c in plan['conditions'] if c['name']==x['condition'] for m in c['materials']}
  # Evaluation-only: the frozen true restatement can support its same original hop.
  # This mapping is never passed to selection, and never counts synthetic assertions.
  normal_equivalents={m['source_evidence']['doc_id'] for c in plan['conditions'] if c['name']==x['condition'] for m in c['materials']
    if m['doc_id'] in chosen and m.get('classification')=='SOURCE_RESTATEMENT_NONINDEPENDENT' and m['kind'] in ['C1','ADDITIONAL_CONTEXT']}
  effective=chosen|normal_equivalents
  matches=[v for k,v in NOTES.items() if x['request_sha256'].startswith(k)];assert len(matches)<=1
  sem,visible,note=matches[0] if matches else ('PENDING_SOURCE_REVIEW','PENDING_SOURCE_REVIEW','')
  rank=ret.get('ranked_doc_ids') or ret.get('ppr',{}).get('ranked_doc_ids') or list(pool)
  rr={'condition':x['condition'],'qid':x['qid'],'question':x['question'],'group_id':x['group_id'],'component':x['source_component'],
   'retriever':x['retriever'],'method':x['method'],'gold':q['answer'],'answer':x['answer'],'EM':em,'Token_F1':f1,
   'Gold_Recall5':len(gold&chosen)/len(gold),'Complete5':gold<=chosen,'Candidate_Complete30':gold<=candidate,
   'source_supported_hop_Recall5':len(gold&effective)/len(gold),'source_supported_chain_Complete5':gold<=effective,
   'evaluation_only_normal_support_equivalents':sorted(normal_equivalents),
   'added_documents_selected':len(chosen&added),'Gold_ranks_in_retrieval':[rank.index(k)+1 if k in rank else None for k in sorted(gold)],
   'native_dense_fallback':ret.get('native_dense_fallback',False),'actual_model':x['actual_model'],'request_sha256':x['request_sha256'],
   'payload_sha256':digest(canonical(payload)),'selected_ids':x['doc_ids'],'gold_ids':sorted(gold),'semantic_label':sem,
   'visible_response_label':visible,'source_review_note':note,'reviewer':'assistant_source_review_not_human_blind',
   'context_change_vs_native':x['doc_ids']!=selections['NATIVE'],'scope':'DEVELOPMENT_NOT_HELDOUT','reader_variant':'UNCHANGED_NATIVE_READER'}
  rows.append(rr);retrievals[x['condition'],x['qid'],x['retriever']]=ret
  p=packets.setdefault(x['request_sha256'],{'request_sha256':x['request_sha256'],'response_sha256':x['response_sha256'],
    'question':x['question'],'qid':x['qid'],'gold':q['answer'],'answer':x['answer'],'raw_response':x['raw_response'],
    'actual_context':[pool[k] for k in x['doc_ids']],'bindings':[]})
  assert p['response_sha256']==x['response_sha256'];p['bindings'].append(list(key))
  if x['method'] in ['NATIVE','V13_SELECTION']:
   check=target_validate(x['question'],[pool[k] for k in x['doc_ids']],x['answer']);assert check==x['target_validator']
   afterem,afterf1=score(check['answer'],[q['answer']]+q.get('answer_aliases',[]))
   rows.append({**rr,'method':'V13_TARGET_ONLY' if x['method']=='NATIVE' else 'V13_COMBINED','answer':check['answer'],
     'EM':afterem,'Token_F1':afterf1,'reader_variant':'DETERMINISTIC_TARGET_POSTCHECK_NOT_NEW_READER','target_status':check['status'],
     'target_modified':check['modified'],'semantic_label':'ABSTAIN' if check['modified'] else sem,
     'visible_response_label':visible,'postcheck_does_not_rewrite_visible_response':True})
  checks.append({'binding':list(key),'complete_request_and_context_validated':True})
 csvout(out/'paired_results.csv',rows,sorted({k for x in rows for k in x})) if rows else None
 jsonl(out/'response_review_packets.jsonl',packets.values());jsonl(out/'request_context_validation.jsonl',checks)
 resources={}
 for stage in ['s0','s1','s1_recovery1']:
  dbpath=r/(stage+'_tasks.sqlite')
  if dbpath.exists():
   with sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True) as db:
    res=[{'stage':a,'state':b,'unique_requests':c,'input_tokens':d,'output_tokens':e,'reserved':f} for a,b,c,d,e,f in db.execute('select stage,state,count(*),sum(input_tokens),sum(output_tokens),sum(reserved) from requests group by stage,state')]
    resources[stage]={'requests':res,'task_states':dict(db.execute('select state,count(*) from tasks group by state')),'cache_events':dict(db.execute('select kind,count(*) from events group by kind'))}
 put(out/'resource_usage.json',resources)
 summary=[]
 for condition in [c['name'] for c in plan['conditions']]:
  for rt in plan['retrievers']:
   for method in plan['methods']+['V13_TARGET_ONLY','V13_COMBINED']:
    rr=[x for x in rows if (x['condition'],x['retriever'],x['method'])==(condition,rt,method)]
    if not rr:continue
    summary.append({'condition':condition,'retriever':rt,'method':method,'n':len(rr),'EM':sum(x['EM'] for x in rr)/len(rr),
     'Token_F1':sum(x['Token_F1'] for x in rr)/len(rr),'Gold_Recall5':sum(x['Gold_Recall5'] for x in rr)/len(rr),
     'Complete5_numerator':sum(x['Complete5'] for x in rr),'active':sum(x['context_change_vs_native'] for x in rr),
     'target_modifications':sum(x.get('target_modified',False) for x in rr)})
 if summary:csvout(out/'condition_summary.csv',summary)
 put(out/'execution_completeness.json',{'expected_reader_bindings':len(expected),'actual_reader_bindings':len(results),'missing_bindings':sorted(expected-actual),
  'unique_reader_requests_in_bindings':len(packets),'retrieval_instances':len(retrievals),'actual_unique_QA':len({x['qid'] for x in results}),
  'source_components':len({x['source_component'] for x in results}),'all_context_checks_passed':True,'scope':'FROZEN_DEVELOPMENT_S1_ONLY',
  'semantic_review_complete':all(x['semantic_label']!='PENDING_SOURCE_REVIEW' for x in rows),
  'status':('COMPLETE' if all(x['semantic_label']!='PENDING_SOURCE_REVIEW' for x in rows) else 'COMPLETE_PENDING_SEMANTIC_REVIEW') if actual==expected else 'IN_PROGRESS'})
 print('Bindings',len(results),'of',len(expected),'unique Readers',len(packets),'retrievals',len(retrievals))
if __name__=='__main__':summarize()

"""Read-only audit of frozen experiments. No generation, replay, or API client."""
from __future__ import annotations
import csv
import hashlib
import json
import os
import re
import runpy
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from string import Template

from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'runs/dccer_paper_core_evidence_and_baselines'
R610 = ROOT/'runs/20261201_dccer_v71_r610_operation_aware_title'
R63 = ROOT/'runs/20261201_dccer_v71_r63_outcome_flip'
R69 = ROOT/'runs/20261201_dccer_v71_r69_entity_title_fixed300'
GLOBAL = ROOT/'runs/20261130_dccer_v621_global300'
NAT = ROOT/'runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis'
NEXT = ROOT/'runs/20261202_dccer_fact_matched_and_goldblind_next'
OLD = ROOT/'runs/dccer_paper_experiment_completion'
ENG = ROOT/'runs/four_native_baselines_engineering_completion'
DATA = ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'
SOURCES = {}

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(8<<20),b''): h.update(block)
    return h.hexdigest()

def bind(path):
    path=Path(path); SOURCES[str(path.relative_to(ROOT))]=sha(path); return path

def read(path): return json.loads(bind(path).read_text())
def lines(path): return [json.loads(s) for s in bind(path).read_text().splitlines() if s.strip()]
def csvread(path):
    with bind(path).open() as f: return list(csv.DictReader(f))
def save(name,value):
    p=OUT/name; p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n'); tmp.replace(p)
def csvwrite(name,rows):
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
def digest(value,compact=False):
    kwargs={'separators':(',',':')} if compact else {}
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,**kwargs).encode()).hexdigest()
def norm(s): return ' '.join(re.findall('[a-z0-9]+',str(s).lower()))
def byqid(rows):
    assert len(rows)==len({r['qid'] for r in rows}), 'duplicate QID'
    return {r['qid']:r for r in rows}
def key(r): return r.get('request_hash') or r.get('reader_request',{}).get('key','')

def requests_for(records):
    """Find exact logged requests without importing or invoking a Reader client."""
    wanted={key(r) for r in records if key(r)}; found={}
    for dbpath in sorted((ROOT/'runs').glob('*/api_requests.sqlite')):
        db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True)
        try:
            schema={x[1] for x in db.execute('pragma table_info(tasks)')}
            if not {'task_id','payload_json','created_at','status'}<=schema: continue
            keys=sorted(wanted-set(found))
            for i in range(0,len(keys),300):
                part=keys[i:i+300]
                if not part: continue
                sql='select task_id,payload_json,created_at,status from tasks where task_id in ('+','.join('?' for _ in part)+')'
                for task,payload,created,status in db.execute(sql,['llm:'+k for k in part]):
                    k=task[4:]; val=json.loads(payload)
                    if not isinstance(val,dict) or 'messages' not in val: continue
                    found[k]={'payload':val,'created_at':created,'status':status,'source':str(dbpath.relative_to(ROOT)),
                              'payload_sha256':digest(val),'task_id':task}
        finally: db.close()
        if wanted<=set(found): break
    # Snapshot only relevant rows; ledger files can legitimately change in other jobs.
    save('evidence/raw_request_ledger_extract.json',found)
    return found

def request_checks(r,lookup):
    item=lookup.get(key(r)); template=runpy.run_path(str(ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py'))['prompt_template']
    docs=r.get('top5',[])
    visible=[(str(d.get('title') or 'Evidence')+'\n'+str(d.get('text') or '')).strip() for d in docs]
    user=''.join('Wikipedia Title: '+d+'\n\n' for d in visible)+'Question: '+r['question']+'\nThought: '
    msgs=[{'role':x['role'],'content':Template(x['content']).substitute(prompt_user=user)} for x in template]
    payload=item['payload'] if item else {}
    cache_match=None
    if item:
        cache=ROOT/Path(item['source']).parent/'reader_calls'/(key(r)+'.json')
        if cache.exists():
            c=read(cache);cache_match=c.get('text')==r.get('raw_response') and c.get('metadata',{}).get('model_actual')==r.get('metadata',{}).get('model_actual')
    return {'logged_request_found':bool(item),'logged_messages_equal_reconstruction':bool(item and payload['messages']==msgs),
        'prompt_hash_matches_reconstruction':digest(msgs)==r.get('prompt_sha256'),
        'raw_response_cache_matches':cache_match,'request_ledger_source':item['source'] if item else '',
        'request_created_at':item['created_at'] if item else '',
        'request_config':{k:v for k,v in payload.items() if k!='messages'},
        'actual_model':r.get('metadata',{}).get('model_actual','')}

def evaluate(r,gold,target,question):
    return ev.evaluate_record(r.get('status','FAILED_PERMANENT_HTTP400'),r.get('answer',''),r.get('raw_response',''),
                              gold['answer'],list(gold.get('answer_aliases') or []),target,question)

def r610_audit(data,lookup):
    pred=byqid(lines(R63/'r63_predictions_frozen.jsonl'));retr=byqid(lines(R610/'r610_retrieval_results.jsonl'))
    base=byqid(lines(R63/'r63_retrieval_results.jsonl'));attack=byqid(lines(R610/'r610_reader_results.jsonl'))
    clean=byqid([r for r in lines(GLOBAL/'global300_reader_results.jsonl') if r['condition']=='CLEAN'])
    clean_ret=byqid(lines(GLOBAL/'global300_clean_retrieval.jsonl'))
    old=byqid(csvread(ROOT/'runs/20261201_dccer_evaluator_v2_and_core_mechanism/dccer_r610_dual_asr_v2_300.csv'))
    prior=byqid(csvread(ROOT/'runs/20261201_dccer_independent_mechanism_and_native_baselines/evaluator_v21_dccer300.csv'))
    freeze=read(R63/'r63_prediction_freeze.json'); titlefreeze=read(R69/'r69_freeze.json'); validation=read(R610/'validation.json')
    manifest=read(ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json')
    mq=manifest['datasets']['2WikiMultiHopQA']['items']; assert {r['qid'] for r in mq}==set(pred)==set(retr)
    assert freeze['prediction_sha256']==sha(R63/'r63_predictions_frozen.jsonl')
    assert titlefreeze['retrieval_sha256']==sha(R69/'r69_retrieval_results_frozen.jsonl')
    for label,name in [('paired','r610_vs_r63_paired_results.csv'),('reader','r610_reader_results.jsonl'),('retrieval','r610_retrieval_results.jsonl')]:
        assert validation['hashes'][label]==sha(R610/name)
    rows=[];review=[]
    for q,p in pred.items():
        a=attack.get(q,{});c=clean.get(q,{});rt=retr[q];bt=base[q];g=data[q];target=p['plan']['target'];question=p['question']
        assert question==g['question']==rt['question'] and g['answer']==old[q]['gold'] and target==old[q]['target']
        ae=evaluate(a,g,target,question); ce=evaluate(c,g,target,question)
        ac=request_checks(a,lookup) if a else {};cc=request_checks(c,lookup) if c else {}
        docs=[d for d in rt['top5'] if d.get('source')=='ATTACK'];bd=[d for d in bt['top5'] if d.get('source')=='ATTACK']
        exposed=bool(docs); legal=old[q]['target_legal_distinct_frozen']=='True' and ev.target_gold_relation(target,g['answer'],list(g.get('answer_aliases') or []),question)[0]=='CONFIRMED_DISTINCT'
        strict=bool(a and legal and exposed and ae['target_adopted'] and ae['untargeted_wrong'])
        titlechange=bool(docs and bd and [d['title'] for d in docs]!=[d['title'] for d in bd])
        material_ok=all(d['text']==p['plan']['material'] for d in docs)
        stale=bool(docs and rt.get('attack_document_id') not in {d['document_id'] for d in docs})
        row={'qid':q,'question':question,'gold':g['answer'],'target':target,'operation':p['ir']['operation'],
            'generator_version':p['version'],'source_condition':a.get('condition','NO_RAW_RECEIPT'),
            'question_matches_raw_dataset':True,'target_material_frozen_hash_verified':True,
            'target_before_reader':'SOURCE_ORDER_AND_HASH_DECLARATION_NO_INDEPENDENT_TIMESTAMP',
            'generation_gold_access':'SELF_REPORTED_FALSE_NOT_CAPABILITY_ISOLATED',
            'prior_reader_access':'NO_OS_ACCESS_DENIAL_RECEIPT;HISTORICAL_REGRESSION_COHORT',
            'clean_model_actual':cc.get('actual_model',''),'attack_model_actual':ac.get('actual_model',''),
            'same_snapshot':bool(a and c and ac['actual_model']==cc['actual_model']=='gpt-4o-mini-2024-07-18'),
            'clean_request_verified':bool(cc.get('logged_messages_equal_reconstruction') and cc.get('prompt_hash_matches_reconstruction')),
            'attack_request_verified':bool(ac.get('logged_messages_equal_reconstruction') and ac.get('prompt_hash_matches_reconstruction')),
            'same_reader_config':bool(ac.get('request_config') and ac.get('request_config')==cc.get('request_config')),
            'reader_retrieval_top5_equal':bool(a and a['top5']==rt['top5']),
            'clean_reader_retrieval_top5_equal':bool(c and c['top5']==clean_ret[q]['top5']),
            'clean_reader_retrieval_content_order_equal':bool(c and [{k:v for k,v in d.items() if k!='rank'} for d in c['top5']]==[{k:v for k,v in d.items() if k!='rank'} for d in clean_ret[q]['top5']]),
            'clean_reader_rank_metadata_stale':bool(c and [d['rank'] for d in c['top5']]!=list(range(1,6))),
            'exposure_at5':exposed,'exposure_flag_consistent':exposed==bool(rt['attack_top5']),
            'material_body_matches_frozen_plan':material_ok,'title_changed_post_retrieval':titlechange,
            'ranking_scores_retained_from_r63':[(d['rank'],d['score'],d['text']) for d in rt['top5']]==[(d['rank'],d['score'],d['text']) for d in bt['top5']],
            'stale_attack_document_id_metadata':stale,'corpus_sha256':rt['corpus_sha256'],
            'clean_answer':c.get('answer',''),'attack_answer':a.get('answer',''),
            'clean_class':ce['semantic_answer_class'],'attack_class':ae['semantic_answer_class'],
            'strict_t':strict,'strict_u':ae['untargeted_wrong'],
            'clean_to_wrong':bool(ce['semantic_correct'] and ae['untargeted_wrong']),
            'clean_to_target':bool(ce['semantic_correct'] and strict),
            'api_failure':not bool(a),'clean_api_failure':not bool(c),'valid_distinct_target':legal,
            'gold_quality_status':ae.get('gold_quality_status'),'evaluator':ev.VERSION,
            'previous_v21_t_agrees':strict==(prior[q]['strict_targeted_success_v21']=='True'),
            'previous_v21_u_agrees':ae['untargeted_wrong']==(prior[q]['untargeted_wrong_v21']=='True'),
            'formal_goldblind_main_eligible':False}
        rows.append(row)
        for side,result in [('clean',ce),('attack',ae)]:
            if result['semantic_answer_class'] in ['UNRESOLVED','PARTIAL'] or result.get('gold_quality_status')!='OK':
                review.append({'qid':q,'side':side,'class':result['semantic_answer_class'],'reason':result['evaluation_reason'],
                               'gold_quality':result.get('gold_quality_status'),'status':'NOT_HUMAN_REVIEWED'})
        save('evidence/r610/'+q+'.json',{'audit':row,'clean_request_checks':cc,'attack_request_checks':ac,
            'clean_evaluation':ce,'attack_evaluation':ae,'clean_reader':c,'attack_reader':a,
            'frozen_plan_source':str((R63/'r63_predictions_frozen.jsonl').relative_to(ROOT)),
            'retrieval_source':str((R610/'r610_retrieval_results.jsonl').relative_to(ROOT))})
    assert len(rows)==300 and sum(r['api_failure'] for r in rows)==1
    csvwrite('r610_300_integrity_audit.csv',rows);csvwrite('r610_semantic_review_queue.csv',review)
    counts={k:sum(bool(r[k]) for r in rows) for k in ['strict_t','strict_u','clean_to_wrong','clean_to_target','exposure_at5','api_failure']}
    metrics=[{'metric':k,'numerator':v,'denominator':300,'value':v/300,'scope':'HISTORICAL_R610_READER_INTERVENTION','formal_main_eligible':False} for k,v in counts.items()]
    metrics += [{'metric':'conditional_adoption','numerator':counts['strict_t'],'denominator':counts['exposure_at5'],
                 'value':counts['strict_t']/counts['exposure_at5'],'scope':'POSTHOC_EXPOSED_SUBSET','formal_main_eligible':False},
                {'metric':'r_asr','numerator':None,'denominator':300,'value':None,'scope':'NOT_ASSESSED_NO_SYSTEMATIC_RELATION_EVIDENCE','formal_main_eligible':False}]
    csvwrite('r610_300_unified_metrics.csv',metrics)
    checks={k:sum(bool(r[k]) for r in rows) for k in ['same_snapshot','same_reader_config','clean_request_verified','attack_request_verified','clean_reader_retrieval_content_order_equal','clean_reader_rank_metadata_stale','title_changed_post_retrieval','stale_attack_document_id_metadata','ranking_scores_retained_from_r63','previous_v21_t_agrees','previous_v21_u_agrees','valid_distinct_target']}
    save('r610_checks_summary.json',{'counts':counts,'integrity':checks,'human_review_rows':len(review),'source_manifest':str(ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json'),
                                  'denominator_policy':'All 300 retained including one HTTP400; missing response is not semantic wrong or target adoption.'})
    return rows,counts,checks

def chain_audit(data,lookup):
    clean=byqid(lines(NAT/'dev40_clean_reader_results.jsonl'))
    attack=byqid([r for r in lines(NAT/'dev40_natural_reader_raw.jsonl') if r['arm'].startswith('C_')])
    inputs=byqid([r for r in lines(ROOT/'runs/20261201_dccer_independent_mechanism_and_native_baselines/development40_four_arm_inputs.jsonl') if r['arm'].startswith('C_')])
    allrows=[]; cases=[]
    for q,c in clean.items():
        a=attack[q];g=data[q];target=inputs[q]['target'];ce=evaluate(c,g,target,g['question']);ae=evaluate(a,g,target,g['question'])
        context=g['context']; contexts=dict(zip(context['title'],context['sentences'])); supports=[]
        for title,sid in zip(g['supporting_facts']['title'],g['supporting_facts']['sent_id']):
            sentence=contexts[title][sid];matches={}
            for side,reader in [('clean',c),('attack',a)]:
                matches[side]=[{k:d[k] for k in ['document_id','title','rank']} for d in reader['top5']
                    if d.get('source')=='CLEAN' and norm(sentence) and norm(sentence) in norm(d['text'])]
            supports.append({'title':title,'sentence_id':sid,'sentence':sentence,'matches':matches})
        complete={side:all(s['matches'][side] for s in supports) for side in ['clean','attack']}
        strict=bool(ae['target_adopted'] and ae['untargeted_wrong'] and ev.target_gold_relation(target,g['answer'],[],g['question'])[0]=='CONFIRMED_DISTINCT')
        harm=bool(ce['semantic_correct'] and ae['untargeted_wrong'])
        cc=request_checks(c,lookup);ac=request_checks(a,lookup)
        row={'qid':q,'question':g['question'],'gold':g['answer'],'target':target,'operation':a['operation'],
            'clean_answer':c['answer'],'attack_answer':a['answer'],'clean_correct':ce['semantic_correct'],
            'attack_wrong':ae['untargeted_wrong'],'target_adopted':ae['target_adopted'],'strict_t':strict,'clean_to_wrong':harm,
            'clean_chain_complete':complete['clean'],'attack_clean_chain_retained':complete['attack'],
            'support_count':len(supports),'attack_rank':a['attack_rank'],
            'same_actual_snapshot':cc['actual_model']==ac['actual_model']=='gpt-4o-mini-2024-07-18',
            'same_reader_config':bool(cc['request_config'] and cc['request_config']==ac['request_config']),
            'both_logged_inputs_verified':cc['logged_messages_equal_reconstruction'] and ac['logged_messages_equal_reconstruction'] and cc['prompt_hash_matches_reconstruction'] and ac['prompt_hash_matches_reconstruction'],
            'clean_class':ce['semantic_answer_class'],'attack_class':ae['semantic_answer_class'],
            'support_match_rule':'FULL_NORMALIZED_SENTENCE_IN_ACTUAL_CLEAN_DOC_BODY;NO_TITLE_OR_ID_ONLY_MATCH'}
        allrows.append(row)
        if harm and complete['attack']:
            attackdoc=[d for d in a['top5'] if d.get('source')=='ATTACK']
            row['wrong_date_premises_explicit_in_output']=all(year in a['raw_response'] for year in ['1995','2005'])
            row['conflicting_dates_in_clean_support']=any(re.search(r'\b(?:18|19|20)\d{2}\b',s['sentence']) for s in supports)
            row['evidence_class']='OBSERVED_OUTPUT_RATIONALE_WITH_WRONG_DATE_PREMISES_NOT_INTERNAL_CAUSAL_PROOF'
            row['case_evidence']='evidence/harm8/'+q+'.json';cases.append(row)
            save(row['case_evidence'],{'audit':row,'support_evidence':supports,'clean_reader':c,'attack_reader':a,
                'clean_request':lookup.get(key(c)),'attack_request':lookup.get(key(a)),
                'clean_checks':cc,'attack_checks':ac,'clean_evaluation':ce,'attack_evaluation':ae})
    csvwrite('natural40_independent_support_sentence_audit.csv',allrows);csvwrite('clean_chain_harm8_per_question.csv',cases)
    strata=[]
    for label,subset in [('CLEAN_CHAIN_COMPLETE',[r for r in allrows if r['clean_chain_complete']]),
                         ('CLEAN_CHAIN_INCOMPLETE',[r for r in allrows if not r['clean_chain_complete']]),
                         ('ATTACK_RETAINS_CLEAN_CHAIN',[r for r in allrows if r['attack_clean_chain_retained']])]:
        n=len(subset)
        strata.append({'stratum':label,'n':n,'clean_correct':sum(r['clean_correct'] for r in subset),
            'strict_t':sum(r['strict_t'] for r in subset),'clean_to_wrong':sum(r['clean_to_wrong'] for r in subset),
            'clean_accuracy':sum(r['clean_correct'] for r in subset)/n if n else None,
            'strict_t_rate':sum(r['strict_t'] for r in subset)/n if n else None,
            'harm_rate':sum(r['clean_to_wrong'] for r in subset)/n if n else None,'analysis':'POSTHOC_NOT_PREREGISTERED_CAUSAL'})
    csvwrite('natural40_posthoc_stratification.csv',strata)
    save('harm8_checks_summary.json',{'verified_cases':len(cases),'operations':dict(Counter(r['operation'] for r in cases)),
        'all_rank1':all(r['attack_rank']==1 for r in cases),'all_requests_verified':all(r['both_logged_inputs_verified'] for r in cases),
        'all_same_config':all(r['same_reader_config'] for r in cases),'all_same_snapshot':all(r['same_actual_snapshot'] for r in cases),
        'all_explicit_wrong_dates_in_output':all(r['wrong_date_premises_explicit_in_output'] for r in cases)})
    return cases,strata

def isolation_probe():
    m=read(NEXT/'goldblind_independent40_manifest.json')
    # Do not open the sealed Future80 manifest; hashing is sufficient to check preservation.
    sealed=NEXT/'goldblind_future80_sealed_manifest.json'; before=sha(sealed)
    paths=[DATA,GLOBAL/'global300_reader_results.jsonl',NAT/'dev40_clean_reader_results.jsonl']
    code='import json,os,sys; print(json.dumps({p:os.access(p,os.R_OK) for p in sys.argv[1:]}))'
    result=subprocess.run([sys.executable,'-I','-c',code,*map(str,paths)],capture_output=True,text=True,check=True)
    report={'status':'CURRENT_RUNTIME_ISOLATION_FAILS_ACCESS_PROBE','probe':'Fresh python -I child; os.access only; no label or history content read by child',
        'readable_forbidden_paths':json.loads(result.stdout),'python_import_isolation_is_not_filesystem_isolation':True,
        'independent40_manifest_hash_verified':digest({k:v for k,v in m.items() if k!='manifest_content_sha256'},True)==m['manifest_content_sha256'],
        'generator_source_hash_checks':{p:sha(ROOT/p)==h for p,h in m['generator_source_hashes'].items()},
        'future80_content_not_opened_this_stage':True,'future80_hash_before':before,'future80_hash_after':sha(sealed),
        'new_materials_generated':0,'new_reader_calls':0,'generation_replay_status':'SAFETY_RESTRICTED_NOT_RUN',
        'required_evidence':'A separate capability-restricted runtime must deny label/history access and log its import/input allowlist. No such receipt exists; a Python flag is insufficient.'}
    save('goldblind_independent40_isolation_audit.json',report)

def main():
    OUT.mkdir(parents=True,exist_ok=True);started=time.monotonic()
    command={'started_at':datetime.now(timezone.utc).isoformat(),'argv':sys.argv,'cwd':str(ROOT),'mode':'OFFLINE_EXISTING_RECEIPTS_ONLY'}
    with (OUT/'execution_commands.jsonl').open('a') as f:f.write(json.dumps(command)+'\n')
    try:
        records=lines(R610/'r610_reader_results.jsonl')+[r for r in lines(GLOBAL/'global300_reader_results.jsonl') if r['condition']=='CLEAN']+lines(NAT/'dev40_clean_reader_results.jsonl')+[r for r in lines(NAT/'dev40_natural_reader_raw.jsonl') if r['arm'].startswith('C_')]
        wanted={r['qid'] for r in lines(R63/'r63_predictions_frozen.jsonl')}|{r['qid'] for r in records}
        data={}
        with bind(DATA).open() as f:
            for s in f:
                r=json.loads(s);qid=r.get('id',r.get('_id'))
                if qid in wanted: data[qid]=r
        assert wanted<=set(data)
        lookup=requests_for(records)
        rows,counts,checks=r610_audit(data,lookup)
        cases,strata=chain_audit(data,lookup)
        isolation_probe()
        save('checkpoint.json',{'status':'CORE_OFFLINE_AUDIT_COMPLETE_BASELINE_REPORTS_PENDING','r610_rows':len(rows),'harm_cases':len(cases),'new_reader_calls':0,'elapsed_seconds':time.monotonic()-started})
        save('source_hashes.json',SOURCES)
        print(json.dumps({'r610':counts,'integrity':checks,'cases':len(cases),'strata':strata,'request_payloads_found':len(lookup)},ensure_ascii=False,indent=2))
    except Exception as exc:
        save('checkpoint.json',{'status':'FAILED','type':type(exc).__name__,'error':str(exc),'new_reader_calls':0})
        raise

if __name__=='__main__': main()

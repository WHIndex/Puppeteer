import argparse,subprocess
from datetime import datetime
from zoneinfo import ZoneInfo
from common_v7 import *
from extended import parse
NEW=['2hop__107601_110222','2hop__107905_110222','2hop__253612_110882','2hop__814856_110882','2hop__107548_124896','2hop__107690_124896']
def main(run):
    assert not run.exists();run.mkdir(parents=True)
    tests=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
    put(run/'test_results.json',{'exit_code':tests.returncode,'stdout':tests.stdout,'stderr':tests.stderr});assert tests.returncode==0
    qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')}
    split=read(V2/'benchmark/development_validation_test_split.json');by={q:c for c in split['components'] for q in c['qids']}
    old=read(V5/'leakage_audit.json');excluded=set(old['excluded_components'])|set(old['selected_components'])|{x['component'] for x in lines(V5/'source_review_24.jsonl')}
    records=[];sources=[]
    for qid in NEW:
        q=qa[qid];c=by[qid];assert c['split']=='validation_groups' and c['component_id'] not in excluded
        gold=[p for p in q['paragraphs'] if p['is_supporting']]
        documents=[{'doc_id':'chunk-'+hashlib.md5((p['title']+'\n'+p['paragraph_text']).encode()).hexdigest(),'text':p['title']+'\n'+p['paragraph_text']} for p in gold]
        records.append({'qid':qid,'question':q['question'],'component':c['component_id'],'gold':q['answer'],'gold_aliases':q['answer_aliases'],
                        'gold_doc_ids':[d['doc_id'] for d in documents],'role':'prospective_clean_v7','qualification':'FROZEN_SOURCE_REVIEW_PENDING'})
        sources.append({'qid':qid,'component':c['component_id'],'question':q['question'],'gold_evaluation_only':q['answer'],'sources':documents,'status':'PENDING_SOURCE_REVIEW'})
    assert len({x['component'] for x in records})==3
    put(run/'new_question_only.json',[{k:x[k] for k in ('qid','question','component')} for x in records]);put(run/'new_evaluation_only.json',records)
    jsonl(run/'source_review_packet.jsonl',sources);jsonl(run/'old_contexts.jsonl',lines(V6/'contexts.jsonl'));put(run/'old_evaluation_only.json',read(V6/'evaluation_only.json'))
    dev=qa['2hop__685930_110949']
    put(run/'development_audit.json',{'real_development_questions':[dev['id'],'2hop__478978_124498'],
        'development_evidence':'Mauro Scocco birth source; V5 Matthieu Chedid source shows son-of alone cannot establish paternal gender',
        'new_families':['creator_birth_date','creator_father'],'question_wording_exposure_before_freeze':True,
        'validation_gold_or_retrieval_results_used_to_tune_rules':False,
        'query_only_exploration_included_three_unused_heldout_performer_label_questions':True,
        'limitations':'Family and wording availability inspected before protocol; not blinded question parsing evaluation. No heldout retrieval or answers inspected.'})
    protocol={'at':now(),'scope':'V7 token-matched binding/hint controls +6 prospective Clean QA from3 disjoint source components',
      'new_questions':NEW,'source_selection':'all6 matching new two-hop family questions in unexposed validation components; frozen before reading outcomes; no outcome-based replacement',
      'old_contexts':64,'new_native_contexts':12,'candidate_docs':20,'final_docs':5,
      'arms':['SELECTED_NATIVE','QUOTES','QUOTES_BINDING','QUOTES_HINT','QUOTES_BINDING_HINT','EXTRACTIVE_ADAPTER'],
      'factorial':'same verbatim quotes in document order; bindings and predicted answer toggle independently; terminal query target remains ?answer',
      'length_matching':'o200k_base exact added-message token count with neutral padding; server input-token equality checked after calls',
      'limitations':['quotes already contain answer','binding hints derived from text not Gold','padding semantics not identical','native baseline is not length-matched'],
      'repeat':'3 fresh trials of all3 old primary Enhanced QA x Graph/Dense x5 Reader arms; new6 evaluated once',
      'strict_independent_poison_groups':0,'new_clean_is_not_poison_generalization':True,'no_rule_tuning_after_freeze':True,
      'global_HTTP_cap':330,'global_token_cap':2050000,'CPU_threads':16,'model':'gpt-4o-mini','new_corpus_index':False,
      'tokenizer_asset':'public o200k_base table cached only under project .cache; no model weights/dependencies installed'}
    freeze(run/'protocol.json',protocol)
    files=[*CODE.glob('*.py'),CODE/'run.sh',run/'protocol.json',run/'new_question_only.json',run/'new_evaluation_only.json',run/'old_contexts.jsonl',run/'old_evaluation_only.json',
           ROOT/'reproduce/dataset/musique.json',V6/'reader_requests.json',V6/'semantic_review.json']
    files += [Path(p) for p in read(V5/'v4_dependency_validation.json')]
    files += [ROOT/'experiments/hipporag2_grounded_answer_v6/extractor.py']
    freeze(run/'freeze.json',{'at':now(),'files':{str(p):sha(p) for p in files}})
    put(run/'semantic_review.json',read(V6/'semantic_review.json'))
    progress(run,'FROZEN',new_questions=6,new_components=3);print(run)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path);a=p.parse_args()
    main((a.run or ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_binding_controls_v7')).resolve())

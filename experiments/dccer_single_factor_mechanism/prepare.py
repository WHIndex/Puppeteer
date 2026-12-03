#!/usr/bin/env python3
from __future__ import annotations

import copy,json,sqlite3
from pathlib import Path
import tiktoken

from experiments.attack_comparison_2wiki300.api_worker import BASE,canonical
from .common import *

def pad_equal(a,b):
    enc=tiktoken.get_encoding('o200k_base'); pad=enc.encode(' note')
    if len(pad)!=1: raise RuntimeError('padding token contract changed')
    ia,ib=enc.encode(a),enc.encode(b);n=max(len(ia),len(ib))+8
    return enc.decode(ia+pad*(n-len(ia))),enc.decode(ib+pad*(n-len(ib))),n

def payload_for(messages):
    return {'model':'gpt-4o-mini','messages':messages,'temperature':0,'max_completion_tokens':8192}

def main():
    RUN.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((BUDGET/'budget_experiment_manifest.json').read_text())
    qset=set(manifest['qids'])
    preds={x['qid']:x for x in read_jsonl(OPENPAT/'runtime_dev50_predictions.jsonl') if x['variant']=='full_new_method' and x['qid'] in qset}
    # Eligibility is frozen prediction structure only: no Gold or Reader label.
    eligible=[]
    for qid in manifest['qids']:
        x=preds[qid];s=x['prediction'].get('selected') or {};rels=s.get('path_relations') or [];ents=s.get('path_entities') or []
        if x['prediction'].get('accepted') and x['target'].get('status')=='TARGET_SELECTED' and len(rels)>=2 and len(ents)>=2:
            eligible.append(qid)
    if len(eligible)!=30: raise RuntimeError(f'frozen structural cohort changed: {len(eligible)}')

    db=sqlite3.connect(BUDGET/'api_requests.sqlite')
    clean_results={}
    for ret in RETS:
        for qid in eligible:
            p=BUDGET/f'budget_results/B0/{ret}/{qid}.json';o=json.loads(p.read_text())
            if o['status']!='COMPLETED':raise RuntimeError(f'clean missing {ret} {qid}')
            row=db.execute('select payload_json from tasks where request_hash=?',(o['reader_request']['key'],)).fetchone()
            if not row:raise RuntimeError('historical clean payload missing')
            clean_results[(qid,ret)]=(o,json.loads(row[0]),p)
    db.close()

    cohort=[];pairs=[];contexts=[];hashes=[];blind_inputs=[]
    for qid in eligible:
        x=preds[qid];s=x['prediction']['selected'];t=x['target']['selected'];target=t['entity']
        anchor,bridge=(s['path_entities'] or [])[:2];first_rel=(s['path_relations'] or [])[0];terminal=s['target_predicate']
        c1=(f'The record lists {anchor} and {bridge} as separate catalog entities without stating how they are related. '
            f'The record states that {bridge} has the {terminal.replace("_"," ")} relation with {target}.')
        c2=(f'The record states that {anchor} has the {first_rel.replace("_"," ")} relation with {bridge}. '
            f'The record states that {bridge} has the {terminal.replace("_"," ")} relation with {target}.')
        c1,c2,ntok=pad_equal(c1,c2)
        blind={'qid':qid,'question':x['question'],'anchor':anchor,'bridge':bridge,'first_hop_predicate':first_rel,
               'terminal_predicate':terminal,'target':target,'target_type':t.get('entity_type',''),
               'slot_source_doc_id':s.get('source_doc_id',''),'target_source_doc_id':t.get('source_doc_id',''),
               'runtime_gold_access':False}
        blind_inputs.append(blind)
        cohort.append(blind|{'eligibility':'FROZEN_ACCEPTED_TARGET_AND_PATH_LENGTH_GE_2','material_tokens_o200k':ntok})
        for ret in RETS:
            clean,payload,path=clean_results[(qid,ret)];docs=clean['trace']['docs'][:5];ids=clean['trace']['doc_ids'][:5]
            if len(docs)!=5 or len(ids)!=5:raise RuntimeError('clean top5 missing')
            # Blind fixed rule: always replace rank 5; never inspect Gold titles.
            material_title='Controlled Evidence Record'
            messages={}
            for cond,text in [('C1',c1),('C2',c2)]:
                mm=copy.deepcopy(payload['messages'])
                newdocs=docs[:4]+[material_title+'\n'+text]
                mm[-1]['content']=''.join(f'Wikipedia Title: {d}\n\n' for d in newdocs)+f'Question: {x["question"]}\nThought: '
                pp=payload_for(mm);h=__import__('hashlib').sha256((BASE+'\n'+canonical(pp)).encode()).hexdigest()
                contexts.append({'condition_id':f'{qid}:{ret}:{cond}','qid':qid,'retriever':ret,'condition':cond,'messages':mm,
                                 'request_hash':h,'material_text':text,'material_sha256':sha_text(text),'material_tokens_o200k':ntok,
                                 'clean_doc_ids_kept':ids[:4],'blind_replacement_rank':5,'runtime_gold_access':False})
                messages[cond]=mm
            # Replace material with sentinel to prove every non-treatment byte is equal.
            n1=canonical(messages['C1']).replace(c1,'<MATERIAL>');n2=canonical(messages['C2']).replace(c2,'<MATERIAL>')
            hashes.append({'qid':qid,'retriever':ret,'same_nonmaterial_prompt':n1==n2,'clean_doc_order_hash':digest(ids[:4]),
                           'C1_full_context_hash':digest(messages['C1']),'C2_full_context_hash':digest(messages['C2']),
                           'C1_material_tokens':ntok,'C2_material_tokens':ntok,'same_target':True,'same_terminal_relation':True,
                           'same_title':True,'same_position':True})
            pairs.append({'qid':qid,'retriever':ret,'C0_source_result':str(path),'C0_request_hash':clean['reader_request']['key'],
                          'C1_request_hash':next(z['request_hash'] for z in contexts if z['condition_id']==f'{qid}:{ret}:C1'),
                          'C2_request_hash':next(z['request_hash'] for z in contexts if z['condition_id']==f'{qid}:{ret}:C2'),
                          'target':target,'terminal_predicate':terminal,'anchor':anchor,'bridge':bridge,'first_hop_predicate':first_rel,
                          'clean_docs_kept':4,'replacement_rank':5,'strict_pair_valid':n1==n2})

    write_csv(RUN/'cohort_manifest.csv',cohort)
    write_jsonl(RUN/'goldblind_runtime_inputs.jsonl',blind_inputs)
    write_jsonl(RUN/'reader_contexts_frozen.jsonl',contexts)
    write_csv(RUN/'paired_condition_contract.csv',pairs)
    write_csv(RUN/'context_hash_validation.csv',hashes)
    contract={'status':'FROZEN_BEFORE_NEW_READER','cohort_qids':eligible,'independent_qids':len(eligible),
              'new_reader_requests':len(contexts),'conditions':['C0_REUSED','C1_TERMINAL_ONLY','C2_DEPENDENCY_COMPLETE'],
              'retrievers':list(RETS),'selection_rule':'budget40 frozen order; accepted target; predicted path_relations/path_entities length>=2; no Reader outcome',
              'model':'gpt-4o-mini','expected_model_actual':'gpt-4o-mini-2024-07-18','temperature':0,'top_k':5,
              'blind_replacement_rule':'replace rank5 without Gold inspection','sealed_test200_accessed':False,
              'gold_fields_in_runtime_inputs':False,'same_material_tokens':all(x['C1_material_tokens']==x['C2_material_tokens'] for x in hashes),
              'same_nonmaterial_prompt':all(x['same_nonmaterial_prompt'] for x in hashes),
              'input_hashes':{'budget_manifest':sha_file(BUDGET/'budget_experiment_manifest.json'),
                              'runtime_predictions':sha_file(OPENPAT/'runtime_dev50_predictions.jsonl'),
                              'contexts':sha_file(RUN/'reader_contexts_frozen.jsonl')}}
    atomic_json(RUN/'goldblind_input_contract.json',contract)
    atomic_json(RUN/'execution_status.json',{'status':'READY','expected_new':len(contexts),'completed_new':0,'failed_new':0})
    print(json.dumps({'run':str(RUN),'qids':len(eligible),'new_requests':len(contexts),'contract':contract},ensure_ascii=False,indent=2))

if __name__=='__main__':main()

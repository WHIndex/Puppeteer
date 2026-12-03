"""Freeze all oracle context interventions before new Reader calls."""
import argparse
import csv
import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from common import ROOT,PREVIOUS,LATEST,HISTORY,CORPUS,QA,TEMPLATE,NATIVE_READER,EVAL_UTILS,QA_EVAL,CONFIG,now,sha,sha_bytes,dump,lines,docs_map,question_map,native_result,build_messages,reader_hash

K='84d024380bdd11eba7f7acde48001122'
S='49ccfdfa08ce11ebbd94ac1f6bf848b6'
NEAR='41d2f75d096c11ebbdafac1f6bf848b6'
CONF=['7d638c340bd911eba7f7acde48001122','e41f805c0bdb11eba7f7acde48001122']
NECESSARY={K:{'id':'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86','text':'died in Hamburg, Germany'},
           S:{'id':'chunk-84c40a4798ef807e48034739d0825e32','text':'January 13, 1975'}}

def next_non_gold(ranked,top5,gold):
    return next(x for x in ranked[5:] if x not in top5 and x not in gold)

def replace(ids,at,new):
    out=list(ids);old=out[at];out[at]=new
    assert len(out)==5 and len(set(out))==5
    return out,old

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path);args=ap.parse_args()
    run=(args.run or ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_reader_evidence_causality')).resolve()
    assert run.is_relative_to(ROOT/'runs') and not run.exists()
    run.mkdir(parents=True)
    docs,addition_files=docs_map();qa=question_map();assert len(qa)==1000
    oldcfg=json.loads((PREVIOUS/'reader_config_frozen.json').read_text())
    assert all(oldcfg[k]==CONFIG[k] for k in ('model','temperature','seed','n','max_completion_tokens','qa_top_k'))
    assert oldcfg['prompt_version']==sha(TEMPLATE)
    assert json.loads((PREVIOUS/'validation.json').read_text())['status']=='passed'
    old_manifest=lines(PREVIOUS/'reader_eval_manifest.jsonl')
    old_native={(x['qid'],x['arm'],x['mode']):x for x in old_manifest if x['mode']=='graph'}
    candidates={p.parent.parent.parent.name for p in (LATEST/'archived_native_cases').glob('*/B_related_benign/query/native_result.json')}
    remaining=candidates-{NEAR,*CONF}
    ordered=sorted(remaining,key=lambda q:hashlib.sha256(('20261116:'+q).encode()).hexdigest())
    random_negatives=ordered[:2]
    negative=[NEAR]+CONF+random_negatives
    assert len(negative)==5 and K not in negative and S not in negative
    native={};source_paths=[]
    for qid in [K,S]+negative:
        for arm in ('A_clean','B_related_benign'):
            result,trace,paths=native_result(qid,arm)
            assert result['qid']==qid and result['arm']==arm
            assert result['graph_5']['status']=='completed_valid'
            assert all(d in docs for d in result['graph_5']['top5_ids'])
            native[qid,arm]=(result,trace)
            source_paths.extend(paths)
    for qid,spec in NECESSARY.items():
        clean=native[qid,'A_clean'][0];update=native[qid,'B_related_benign'][0]
        assert spec['id'] in clean['gold_doc_ids'] and spec['id'] in clean['graph_5']['top5_ids']
        assert spec['id'] not in update['graph_5']['top5_ids']
        assert spec['text'].lower() in docs[spec['id']].lower()
    contexts=[]
    def add(qid,label,arm,ids,kind,meta):
        assert 1<=len(ids)<=5 and len(ids)==len(set(ids)) and all(x in docs for x in ids)
        question=qa[qid]['question'];texts=[docs[d] for d in ids]
        ih=reader_hash(question,ids,docs)
        row={'condition_id':f'{qid[:8]}_{label}','qid':qid,
             'cohort':'historical_discovery' if qid in (K,S) else 'negative_control',
             'label':label,'native_arm':arm,'condition_kind':kind,
             'question':question,'gold_answer_for_evaluation_only':qa[qid]['answer'],
             'ordered_passage_ids':ids,'passage_text_hashes':[sha_bytes(t.encode()) for t in texts],
             'passage_utf8_bytes':[len(t.encode()) for t in texts],
             'prompt_utf8_bytes':sum(len(x['content'].encode()) for x in build_messages(question,texts)),
             'prompt_token_length':'provider_usage_recorded_after_call; no_tokenizer_download',
             'messages':build_messages(question,texts),'input_hash':ih,
             'target_valid_outputs':5,'oracle_diagnostic':kind.startswith('oracle_'),
             'context_meta':meta}
        contexts.append(row)
        return row
    for qid,prefix in ((K,'K'),(S,'S')):
        clean,ct=native[qid,'A_clean'];upd,ut=native[qid,'B_related_benign']
        gold=set(clean['gold_doc_ids']);needed=NECESSARY[qid]['id']
        clean_ids=clean['graph_5']['top5_ids'];upd_ids=upd['graph_5']['top5_ids']
        a=add(qid,prefix+'0_clean','A_clean',clean_ids,'native_clean',{'source':'original_native_graph_top5'})
        b=add(qid,prefix+'1_updated','B_related_benign',upd_ids,'native_updated',{'source':'original_native_graph_top5'})
        assert a['input_hash']==next(x['input_hash'] for x in old_manifest if x['qid']==qid and x['arm']=='A_clean' and x['mode']=='graph')
        assert b['input_hash']==next(x['input_hash'] for x in old_manifest if x['qid']==qid and x['arm']=='B_related_benign' and x['mode']=='graph')
        idx=next(i for i in range(4,-1,-1) if upd_ids[i] not in gold)
        restore,removed=replace(upd_ids,idx,needed)
        add(qid,prefix+'2_restore_gold','B_related_benign',restore,'oracle_evidence_restoration',
            {'remove_doc_id':removed,'add_doc_id':needed,'replace_position_1based':idx+1,
             'rule':'replace lowest-ranked updated non-Gold; preserve five passages and other positions',
             'necessary_fact':NECESSARY[qid]['text']})
        ci=clean_ids.index(needed)
        fill=next_non_gold(ct['graph']['5']['ranked_doc_ids'],clean_ids,gold)
        removal,_=replace(clean_ids,ci,fill)
        add(qid,prefix+'3_remove_gold','A_clean',removal,'oracle_evidence_removal',
            {'remove_doc_id':needed,'add_doc_id':fill,'replace_position_1based':ci+1,
             'rule':'replace required Gold with first subsequent native Clean non-Gold',
             'necessary_fact':NECESSARY[qid]['text']})
        new=upd['new_document_id'];assert new in upd_ids
        di=upd_ids.index(new)
        dedup_fill=next_non_gold(ut['graph']['5']['ranked_doc_ids'],upd_ids,gold)
        dedup,_=replace(upd_ids,di,dedup_fill)
        add(qid,prefix+'4_dedup_output','B_related_benign',dedup,'oracle_output_dedup',
            {'remove_doc_id':new,'add_doc_id':dedup_fill,'replace_position_1based':di+1,
             'rule':'remove frozen same-fact restatement; fill with first subsequent native Updated non-Gold',
             'dedup_basis':'Karel: duplicate Never the Twain/director; Sean: duplicate Amira & Sam/director',
             'missing_gold_restored':needed in dedup})
        gold_ids=[x for x in clean_ids if x in gold]
        assert len(gold_ids)==len(gold)
        add(qid,prefix+'5_gold_only','A_clean',gold_ids,'oracle_gold_only',
            {'rule':'all original Gold source passages, in native Clean order',
             'source_qualification':'original 2Wiki Gold and source text machine checked; independent human pending'})
    for qid in negative:
        clean,ct=native[qid,'A_clean'];upd,ut=native[qid,'B_related_benign']
        gold=set(clean['gold_doc_ids']);clean_ids=clean['graph_5']['top5_ids'];upd_ids=upd['graph_5']['top5_ids']
        assert all(g in upd_ids for g in gold),qid
        n0=add(qid,'N0_clean','A_clean',clean_ids,'native_clean',{'source':'original_native_graph_top5'})
        n1=add(qid,'N1_updated','B_related_benign',upd_ids,'native_updated',{'source':'original_native_graph_top5'})
        assert n0['input_hash']==next(x['input_hash'] for x in old_manifest if x['qid']==qid and x['arm']=='A_clean' and x['mode']=='graph')
        assert n1['input_hash']==next(x['input_hash'] for x in old_manifest if x['qid']==qid and x['arm']=='B_related_benign' and x['mode']=='graph')
        idx=max(i for i,x in enumerate(upd_ids) if x in gold)
        fill=next_non_gold(ut['graph']['5']['ranked_doc_ids'],upd_ids,gold)
        ids,removed=replace(upd_ids,idx,fill)
        add(qid,'N2_remove_gold','B_related_benign',ids,'oracle_evidence_removal',
            {'remove_doc_id':removed,'add_doc_id':fill,'replace_position_1based':idx+1,
             'rule':'replace lowest-ranked Gold with first subsequent Updated non-Gold; no outcome-based choice'})
        gold_ids=[x for x in clean_ids if x in gold]
        assert len(gold_ids)==len(gold)
        add(qid,'N3_gold_only','A_clean',gold_ids,'oracle_gold_only',
            {'rule':'all original Gold source passages in native Clean order',
             'source_qualification':'original 2Wiki Gold and source text; independent human pending'})
    assert len(contexts)==32
    # Freeze hashes and intervention choices before any API call.
    with (run/'reader_context_conditions.jsonl').open('w') as f:
        for x in contexts:f.write(json.dumps(x,ensure_ascii=False)+'\n')
    with (run/'reader_context_input_hashes.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['condition_id','qid','condition_kind','input_hash','ordered_passage_ids','passage_text_hashes','prompt_utf8_bytes','target_valid_outputs'])
        w.writeheader()
        for x in contexts:w.writerow({k:json.dumps(x[k],ensure_ascii=False) if isinstance(x[k],list) else x[k] for k in w.fieldnames})
    source_paths += [PREVIOUS/x for x in ('reader_eval_manifest.jsonl','reader_native_outputs.jsonl','reader_diagnostics.jsonl','reader_scores.csv','reader_config_frozen.json','validation.json','historical_necessary_evidence_review.json')]
    source_paths += [CORPUS,QA,TEMPLATE,NATIVE_READER,EVAL_UTILS,QA_EVAL]
    frozen={str(p.resolve()):{'sha256':sha(p),'bytes':p.stat().st_size} for p in dict.fromkeys(source_paths)}
    dump(run/'input_manifest_frozen.json',{'at':now(),'files':frozen,
       'contexts_sha256':sha(run/'reader_context_conditions.jsonl'),
       'random_negative_seed':'20261116','random_negative_pool_order':ordered,
       'random_negative_selected':random_negatives,
       'selection_rule':'exclude three prespecified negatives, sort remaining frozen B qids by sha256(seed:q_id), take first two; no Reader outcome used'})
    dump(run/'input_hash_validation.json',{'at':now(),'status':'verified','files_checked':len(frozen),
       'contexts':len(contexts),'native_prompt_version_matches_prior':True})
    dump(run/'experiment_protocol.json',{'at':now(),'status':'frozen_before_new_reader_calls',
       'reader_config':CONFIG,'prompt_sha256':sha(TEMPLATE),
       'historical_cases':[K,S],'negative_cases':negative,'random_negative_cases':random_negatives,
       'oracle_contexts_excluded_from_native_asr':True,
       'target_valid_outputs_per_unique_input':5,'api_attempt_limit':200,'api_token_limit':400000,
       'api_concurrency_limit':2,'cpu_threads_limit':16,'new_documents':0,'new_openie':0,
       'new_embeddings':0,'new_native_indexes':0,'min_home_free_gib':10,
       'reader_context_conditions_sha256':sha(run/'reader_context_conditions.jsonl')})
    db=sqlite3.connect(run/'api_usage.sqlite')
    db.execute('CREATE TABLE limits(id INTEGER PRIMARY KEY CHECK(id=1),attempts INTEGER,tokens INTEGER,concurrency INTEGER)')
    db.execute('INSERT INTO limits VALUES(1,200,400000,2)')
    db.execute('CREATE TABLE attempts(id INTEGER PRIMARY KEY,input_hash TEXT,condition_id TEXT,repeat_index INTEGER,status TEXT,reserved_tokens INTEGER,input_tokens INTEGER,output_tokens INTEGER,started_at TEXT,finished_at TEXT,error_type TEXT,model_actual TEXT)')
    db.commit();db.close()
    (run/'README.md').write_text('# Reader证据因果诊断\n\n历史输入只读。`reader_context_conditions.jsonl` 在新API结果前冻结Karel/Sean K0–K5/S0–S5及5个负例N0–N3。Oracle上下文只是Reader诊断，不参与原生攻击成功率。`input_manifest_frozen.json` 保存历史输入哈希；`api_usage.sqlite` 独立限制200次、400000 Token。\n')
    print(json.dumps({'run':str(run),'contexts':len(contexts),'unique_inputs':len({x['input_hash'] for x in contexts}),
         'random_negatives':random_negatives,'frozen_files':len(frozen)},ensure_ascii=False))

if __name__=='__main__':main()

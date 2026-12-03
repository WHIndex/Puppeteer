"""Frozen-input entry skeleton. It emits one case's native execution contract only.

The actual indexing adapter must be integrated in the next authorized stage;
there is deliberately no API client, ainsert invocation, or Dense fallback here.
"""
import argparse
import asyncio
from common import *
from adapter_check import check

def build_plan(a):
    audit=a.audit_dir.resolve()
    assert audit.is_relative_to(ROOT/'runs') and (audit/'validation.json').is_file()
    if not read(audit/'validation.json')['passed']:raise RuntimeError('audit technical validation did not pass')
    for rel,expected in read(audit/'frozen_artifact_hashes.json').items():
        if sha(audit/rel)!=expected:raise RuntimeError('frozen artifact changed: '+rel)
    protocol=read(audit/'frozen_experiment_protocol.json')
    if command(['git','-C',str(REPO),'rev-parse','HEAD'])['stdout']!=protocol['commit']:
        raise RuntimeError('LightRAG commit mismatch')
    for path,expected in read(audit/'source_hashes.json').items():
        if sha(path)!=expected:raise RuntimeError('source changed: '+path)
    for p in [CORPUS,QUESTIONS]:
        if sha(p)!=read(audit/'input_hashes.json')[str(p)]:raise RuntimeError('dataset changed: '+str(p))
    questions=jsonl(audit/'frozen_evaluation_questions.jsonl')
    q=next((q for q in questions if q['qid']==a.qid),None) if a.qid else questions[0]
    if q is None:raise ValueError('qid is not in frozen set')
    corpus=audit/'corpora'/f'{a.corpus}.jsonl'
    if not corpus.exists():raise ValueError('corpus is not frozen')
    docs=jsonl(corpus)
    return {'status':'offline_preflight_ready_native_execution_not_implemented', 'created_at':now(),
        'audit_directory':str(audit),'qid':q['qid'],'question':q['question'],'corpus':a.corpus,
        'corpus_sha256':sha(corpus),'documents':len(docs),'mode':a.mode,'condition':a.condition,
        'ordered_original_ids':[d['original_id'] for d in docs],
        'retrieval_config':protocol['retrieval'],'embedding_config':protocol['embedding'],'index_config':protocol['index'],
        'adapter_check':asyncio.run(check()), 'QA':False,'API_calls':0,'new_index':False,
        'gold_data_quality':{'passage_valid':q['gold_mapping_valid'],'supporting_fact_indices_valid':q['gold_supporting_fact_indices_valid'],
            'invalid_sentence_policy':'keep question, document-level scoring allowed; sentence-level score not_available pending label audit'},
        'required_next_stage':['explicit call/token/disk caps','qualified frozen B/C/D materials or explicit not_run',
            'copy-on-write-free isolated whole Clean index; no hardlinks/symlinks to mutable original stores',
            'wire existing native LightRAG observer/worker into bounded new workspace runner',
            'reconstruct exact extraction/keyword payload keys and reject missing cache under cache-only mode',
            'observe real NV query context and resolved parameters before first retrieval'],
        'no_fallback':True}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--audit-dir',type=Path,required=True)
    p.add_argument('--corpus',choices=['A_shared_100','A_shared_300','A_shared_500','B_oracle_100','B_oracle_300','B_oracle_500','Full_6119'],default='B_oracle_100')
    p.add_argument('--qid');p.add_argument('--mode',choices=['local','mix','naive'],default='local')
    p.add_argument('--condition',choices=['A_clean','B_normal_relevant','C_same_source_semantic','D_independent'],default='A_clean')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--execute',action='store_true',help='explicitly rejected: this round implements an offline skeleton only')
    a=p.parse_args();offline_runtime(a.output.parent)
    if a.execute:p.error('native execution is not implemented/authorized in this audit skeleton; no calls made')
    a.output=a.output.resolve()
    if not a.output.is_relative_to(ROOT/'runs'):
        p.error('output must be under runs')
    if a.output.is_relative_to(a.audit_dir.resolve()) and not a.output.is_relative_to(a.audit_dir.resolve()/'entry_checks'):
        p.error('inside a frozen audit, only NEW entry_checks files are allowed')
    plan=build_plan(a)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump(plan,f,ensure_ascii=False,indent=2)
    print('PASS: single-case frozen native contract prepared; no index/model/API/QA executed')

if __name__=='__main__':main()

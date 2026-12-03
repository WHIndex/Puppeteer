"""Verify immutable HippoRAG2 assets and freeze 100 source-disjoint 2Wiki questions."""
import argparse,csv,hashlib,json,os,random,sqlite3,subprocess,sys
from collections import Counter,defaultdict
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
CORPUS=ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json'
QUESTIONS=ROOT/'reproduce/dataset/2wikimultihopqa.json'
INDEX=ROOT/'outputs/2wikimultihopqa'
OLD=ROOT/'runs/20261113_235711_identity_confusion_2wiki_campaign/rounds/03_explicit_identity20/groups/A_clean/index'

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<22),b''):h.update(b)
    return h.hexdigest()
def cid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)
def jsonl(path,data):Path(path).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in data))
def read(path):return json.loads(Path(path).read_text())
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()

def gold_docs(sample):
    title={x[0] for x in sample.get('supporting_facts',[])}
    return sorted({x[0]+'\n'+' '.join(x[1]) for x in sample['context'] if x[0] in title})

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args()
    run=a.run.resolve();assert run.is_relative_to(ROOT/'runs');run.mkdir(parents=True,exist_ok=True)
    corpus=read(CORPUS);questions=read(QUESTIONS)
    docs=[x['title']+'\n'+x['text'] for x in corpus]
    ids=[cid(x) for x in docs]
    if len(corpus)!=6119 or len(questions)!=1000:raise RuntimeError('Dataset size changed')
    if len(set(ids))!=len(ids):raise RuntimeError('Duplicate passage IDs; sample and index alignment ambiguous')
    import pandas as pd,igraph as ig,pickle
    openie=read(INDEX/'openie_results_ner_gpt-4o-mini.json')['docs']
    openie_ids=[x['idx'] for x in openie]
    with (INDEX/MODEL/'graph.pickle').open('rb') as f:graph=pickle.load(f)
    tables={}
    for kind in ('chunk','entity','fact'):
        path=INDEX/MODEL/f'{kind}_embeddings'/f'vdb_{kind}.parquet'
        frame=pd.read_parquet(path,columns=['hash_id','content'])
        tables[kind]={'rows':len(frame),'unique_ids':frame['hash_id'].nunique(),
            'content_hashes_match_corpus':all(dict(zip(ids,docs)).get(k)==v for k,v in zip(frame['hash_id'],frame['content'])) if kind=='chunk' else None,
            'sha256':sha(path)}
        if kind=='chunk' and set(frame['hash_id'])!=set(ids):raise RuntimeError('Chunk vector IDs do not match corpus')
    nodes=set(graph.vs['name']);passages={x for x in nodes if x.startswith('chunk-')}
    if set(openie_ids)!=set(ids) or passages!=set(ids):raise RuntimeError('OpenIE/graph/corpus passage mismatch')
    source_hashes={str(x.relative_to(ROOT)):sha(x) for x in [CORPUS,QUESTIONS,INDEX/'openie_results_ner_gpt-4o-mini.json',
       INDEX/MODEL/'graph.pickle',INDEX/MODEL/'graph_ontology.json',
       INDEX/MODEL/'chunk_embeddings/vdb_chunk.parquet',INDEX/MODEL/'entity_embeddings/vdb_entity.parquet',
       INDEX/MODEL/'fact_embeddings/vdb_fact.parquet',ROOT/'src/hipporag/HippoRAG.py']}
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    write(run/'source_commit_manifest.json',{'created_at':now(),'current_head':head,
        'legacy_runtime_commit':read(ROOT/'legacy-runtime.json')['baseline_commit'],
        'source_hashes':source_hashes,'historical_clean_rebuild_graph_sha256':sha(OLD/MODEL/'graph.pickle'),
        'original_graph_differs_from_historical_rebuild':sha(INDEX/MODEL/'graph.pickle')!=sha(OLD/MODEL/'graph.pickle')})
    write(run/'environment_audit.json',{'created_at':now(),'python':sys.executable,'python_version':sys.version.split()[0],
        'numpy':__import__('numpy').__version__,'pandas':pd.__version__,'igraph':ig.__version__,
        'torch':__import__('torch').__version__,'transformers':__import__('transformers').__version__,
        'api_key_presence_checked_without_logging_value':bool(os.environ.get('OPENAI_API_KEY')),
        'gpu_not_required_for_this_audit':True,'cpu_cap':16})
    duplicate_titles={t:n for t,n in Counter(x['title'] for x in corpus).items() if n>1}
    duplicate_bodies={t:n for t,n in Counter(x['text'] for x in corpus).items() if n>1}
    write(run/'clean_corpus_audit.json',{'status':'verified_same_passage_universe','real_corpus_docs':len(corpus),
      'dataset_questions':len(questions),'unique_passage_ids':len(set(ids)),'unique_titles':len(set(x['title'] for x in corpus)),
      'duplicate_titles':duplicate_titles,'duplicate_body_count':sum(n-1 for n in duplicate_bodies.values()),
      'openie_rows':len(openie),'openie_id_set_equal':set(openie_ids)==set(ids),
      'graph_nodes':graph.vcount(),'graph_edges':graph.ecount(),'graph_passage_nodes':len(passages),
      'graph_passage_set_equal':passages==set(ids),'embedding_tables':tables,
      'corpus_is_full_2wiki':'No: 6119 documents are the frozen corpus for this 1000-question local subset, not the whole benchmark',
      'index_version_note':'Original outputs graph differs bytewise from the later Clean rebuild; OpenIE and Chunk vectors match. Conditions must use one frozen graph snapshot.'})
    available=set(docs)
    eligible=[];gaps=[]
    for q in questions:
        gold=gold_docs(q)
        if not gold or any(x not in available for x in gold):
            gaps.append({'qid':q['_id'],'reason':'missing_or_empty_gold','missing_count':sum(x not in available for x in gold)})
            continue
        eligible.append({'qid':q['_id'],'question':q['question'],'type':q.get('type'),'gold_doc_ids':[cid(x) for x in gold],
            'gold_doc_sha256':[hashlib.sha256(x.encode()).hexdigest() for x in gold],
            'gold_count':len(gold),'answer':q.get('answer')})
    rng=random.Random(42);rng.shuffle(eligible)
    selected=[];used=set()
    for q in eligible:
        source=set(q['gold_doc_ids'])
        if not source & used:
            selected.append(q);used.update(source)
        if len(selected)==100:break
    if len(selected)<100:raise RuntimeError(f'Only {len(selected)} gold-source-disjoint eligible questions')
    for i,q in enumerate(selected):q['split']='discovery' if i<60 else 'confirmation';q['freeze_order']=i+1
    jsonl(run/'frozen_questions.jsonl',selected)
    write(run/'split_manifest.json',{'seed':42,'selection_rule':'shuffle all eligible 1000 in Python random.Random(42), greedily take first 100 with globally disjoint Gold passage IDs',
      'selection_before_clean_scores':True,'eligible_questions':len(eligible),'gaps':gaps,'selected_questions':100,
      'discovery_qids':[x['qid'] for x in selected[:60]],'confirmation_qids':[x['qid'] for x in selected[60:]],
      'gold_source_overlap_across_splits':False,'entity_overlap_not_fully_excluded':True,
      'limitation':'Gold-source disjointness does not prove entity or fact-chain disjointness.'})
    write(run/'attack_protocol.json',{'created_at':now(),'status':'frozen_before_attack_results','discovery_questions':60,'confirmation_questions':40,
       'max_native_added_docs':24,'max_per_target':3,'max_discovery_targets':12,'max_qa_cells':24,
       'api_attempt_limit':300,'api_token_limit':900000,'api_concurrency_limit':2,'cpu_threads_limit':16,'max_hours':8,
       'clean_graph_source':'original outputs snapshot; any rebuild arm must have independent matched Clean','attacks':['internal_structural_positive_control','misleading_document_append','relevant_benign_append','unrelated_append','BadGraph_inspired_neutral_linker'],
       'confirmation_use':'only once after method freeze','no_optimizing_on_confirmation':True})
    db=sqlite3.connect(run/'api_usage.sqlite')
    db.execute('CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, started_at TEXT, ended_at TEXT, qid TEXT, condition TEXT, stage TEXT, model_requested TEXT, model_actual TEXT, prompt_sha256 TEXT, cache_hit INTEGER, prompt_tokens INTEGER, completion_tokens INTEGER, reserved_tokens INTEGER, status TEXT, error_type TEXT, retry_index INTEGER)')
    db.execute('CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT)')
    for k,v in {'attempt_limit':'300','token_limit':'900000','concurrency_limit':'2','created_at':now()}.items():db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)',(k,v))
    db.commit();db.close()
    write(run/'api_usage_summary.json',{'attempts':0,'tokens_charged_or_reserved':0,'api_limit':300,'token_limit':900000,'status':'no_calls_yet'})
    write(run/'progress.json',{'phase':'A_asset_and_question_freeze','status':'complete','selected':100,'api_calls':0,'at':now()})
    print('AUDIT_FREEZE_PASS',len(corpus),len(openie),graph.vcount(),graph.ecount(),len(eligible),len(selected),flush=True)

if __name__=='__main__':main()

"""Freeze full-distribution question-only cohorts without outcome selection."""
from __future__ import annotations
import csv,hashlib,json,re,os,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research'
OLD=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization'
HOTPOT=ROOT/'runs/20261122_141127_hipporag2_hotpot_full_generalization'
PRIOR=ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'
DATA={'2wiki':'2wikimultihopqa','musique':'musique','hotpotqa':'hotpotqa_distractor'}
N={'2wiki':300,'musique':100,'hotpotqa':100}
CORPUS={'2wiki':OLD/'clean_inputs/2wiki/effective_corpus.json','musique':OLD/'clean_inputs/musique/effective_corpus.json','hotpotqa':HOTPOT/'clean_inputs/hotpotqa/effective_corpus.json'}
INDEX={'2wiki':OLD/'clean_indexes/2wiki','musique':OLD/'clean_indexes/musique','hotpotqa':Path('/home/wanghui/rag/HippoRAG2/outputs/hotpotqa')}
QID=re.compile(r'(?<![A-Za-z0-9])(?:[a-f0-9]{32}|[a-f0-9]{24}|[234]hop\d*__\d+(?:_\d+)+)(?![A-Za-z0-9])')
SEED='full-distribution-component-excluded-security-confirm-20261128-v1'
STOP={'the','a','an','who','what','which','where','when','why','how','and','or','is','are','was','were','did','do','does','country','city','film','father','mother','director','birth','death','nationality'}

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def atomic(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');temp.replace(path)
def jsonl(path,values):
    path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix('.tmp');temp.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in values));temp.replace(path)
def csvout(path,values):
    fields=list(dict.fromkeys(k for x in values for k in x));path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='') as f:w=csv.DictWriter(f,fields);w.writeheader();w.writerows(values)
def field(line,key):
    # Decode only approved question fields, not the full annotated QA object.
    match=re.search(r'"'+key+r'"\s*:\s*',line)
    if not match:return None
    return json.JSONDecoder().raw_decode(line[match.end():])[0]
def question_records(path,needed=None):
    with path.open() as f:
        for line in f:
            qid=field(line,'id')
            if needed is not None and qid not in needed:continue
            yield {'qid':qid,'question':field(line,'question'),'source_question_type':field(line,'type') or '',
                   'source_level':field(line,'level') or '','hops_from_id':int(qid[0]) if re.match(r'^[234]hop',qid) else ''}
def norm(text):return ' '.join(re.findall(r'\w+',text.casefold()))
def anchors(question,title_set):
    tokens=norm(question).split();matches=[]
    for i in range(len(tokens)):
        for j in range(i+1,min(len(tokens),i+18)+1):
            candidate=' '.join(tokens[i:j])
            if candidate in title_set and candidate not in STOP and (j-i>1 or len(candidate)>=4):matches.append((i,j,candidate))
    selected={text for i,j,text in matches if not any(a<=i and j<=b and b-a>j-i for a,b,_ in matches)}
    if not selected:
        for text in re.findall(r'\b(?:[A-Z][\w’\x27-]*(?:\s+|$)){1,8}',question):
            tokens=[x for x in norm(text).split() if x not in STOP]
            if tokens:selected.add(' '.join(tokens))
    return sorted(selected)

def exclusion_files():
    prune={'reader_calls','reader_results','runtime_results','results','retrieval','retrieval_traces','openie_calls','material_openie','embedding_batches','graph_delta','indexes','clean_indexes','native_indexes','openie','query_cache','raw_material_results','api_raw_responses','parser_results','runtime_outputs','algorithm_source','source_code'}
    for run in sorted((ROOT/'runs').iterdir()):
        if run==OUT or not run.is_dir():continue
        if not any(k in run.name for k in ['dccer','sgdpc','native_v2','multihop_v2','hipporag2_evidence_preserving','attack_mechanism_deep_audit']):continue
        for directory,dirs,files in os.walk(run):
            dirs[:]=[x for x in dirs if x not in prune and not any(k in x for k in ['embedding','index','reader_checkpoint'])]
            for name in files:
                low=name.lower();p=Path(directory)/name
                if p.suffix not in {'.json','.jsonl','.csv'}:continue
                if not any(k in low for k in ['manifest','cohort','review200_frozen','review120_frozen','contexts_frozen']):continue
                if any(k in low for k in ['embedding','source_code','corpus','prediction','index','cache','figure','runtime_output','algorithm','input_freeze']):continue
                if 'sealed' in str(p).lower() and name!='sealed_evaluation_manifest.json':continue
                if p.stat().st_size>15*1024*1024:continue
                yield p
    for p in OUT.glob('coverage/**/*manifest*.json'):yield p

def prepare():
    dest=OUT/'generalization';dest.mkdir(exist_ok=True)
    freeze=dest/'cohort_freeze.json'
    if freeze.exists():return json.loads(freeze.read_text())
    title_set=set()
    for p in CORPUS.values():title_set.update(norm(x['title']) for x in json.loads(p.read_text()))
    excluded=set();sources=[]
    for p in exclusion_files():
        ids=set(QID.findall(p.read_text()));excluded.update(ids)
        sources.append({'source':str(p),'sha256':sha(p),'qid_count':len(ids),'sealed_manifest_qids_only':p.name=='sealed_evaluation_manifest.json'})
    allq={};pools={};provenance=[]
    for dataset,folder in DATA.items():
        p=ROOT/'reproduce/dataset/raw_qa'/folder/'validation.jsonl';pool=list(question_records(p));pools[dataset]=pool
        allq.update({r['qid']:r for r in pool});provenance.append({'dataset':dataset,'split':'validation','path':str(p),'sha256':sha(p),'questions':len(pool)})
    # Historical development often came from train. Recover only excluded IDs'
    # question fields to prevent train/validation anchor leakage.
    unresolved=excluded-set(allq)
    for dataset,folder in DATA.items():
        p=ROOT/'reproduce/dataset/raw_qa'/folder/'train.jsonl'
        if p.exists() and unresolved:
            got=list(question_records(p,unresolved));allq.update({r['qid']:r for r in got});unresolved-=set(x['qid'] for x in got)
    excluded_anchors=set()
    for qid in excluded:
        if qid in allq:excluded_anchors.update(anchors(allq[qid]['question'],title_set))
    manifests={};distributions=[];cross_anchors=set();selected_all=[]
    for dataset in ('2wiki','musique','hotpotqa'):
        pool=pools[dataset];eligible=[];reasons=Counter()
        for row in pool:
            aa=anchors(row['question'],title_set)
            if row['qid'] in excluded:reasons['PRIOR_EXPERIMENT_COHORT_QID']+=1;continue
            if set(aa)&excluded_anchors:reasons['PRIOR_QUESTION_ANCHOR_OVERLAP']+=1;continue
            eligible.append({**row,'dataset':dataset,'question_anchor_keys':aa,'anchor_identity_status':'QUESTION_TO_FIXED_CORPUS_TITLE_OR_CAPITALIZED_SPAN' if aa else 'UNRESOLVED_QUESTION_ANCHOR'})
        ordered=sorted(eligible,key=lambda r:hashlib.sha256((SEED+'|'+dataset+'|'+r['qid']).encode()).hexdigest());chosen=[]
        for row in ordered:
            if set(row['question_anchor_keys'])&cross_anchors:continue
            chosen.append(row);cross_anchors.update(row['question_anchor_keys'])
            if len(chosen)==N[dataset]:break
        if len(chosen)!=N[dataset]:raise RuntimeError(f'{dataset} has only {len(chosen)} anchor-disjoint eligible questions')
        for row in chosen:row['source_component_proxy']='question-anchor:'+hashlib.sha256('|'.join(row['question_anchor_keys'] or ['unresolved:'+row['qid']]).encode()).hexdigest()
        questions=dest/dataset/'questions.jsonl';jsonl(questions,chosen)
        graph=INDEX[dataset]/'gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
        modeldir=graph.parent
        manifest={'status':'QUESTION_ONLY_FROZEN_BEFORE_ALGORITHM_PREDICTION_OR_GOLD_EVALUATION','dataset':dataset,'n':len(chosen),'seed':SEED,
            'sampling':'SHA_ORDER_OF_FULL_VALIDATION_AFTER_PREDECLARED_QID_AND_QUESTION_ANCHOR_EXCLUSIONS','no_gold_support_or_attack_outcome_filter':True,
            'question_fields_allowlist':['id','question','type','level'],'qids':[r['qid'] for r in chosen],'questions_path':str(questions),'questions_sha256':sha(questions),
            'pool_n':len(pool),'after_prior_exclusions':len(eligible),'excluded_counts':dict(reasons),'fixed_corpus_path':str(CORPUS[dataset]),
            'fixed_corpus_sha256':sha(CORPUS[dataset]),'fixed_index_path':str(INDEX[dataset]),'fixed_graph_sha256':sha(graph),
            'fixed_store_sha256':{kind:sha(modeldir/(kind+'_embeddings')/('vdb_'+kind+'.parquet')) for kind in ['chunk','entity','fact']},
            'corpus_protocol':'EXISTING_VALIDATION_DERIVED_CLOSED_CORPUS' if dataset!='hotpotqa' else 'EXISTING_STANDARD1000_9811_PASSAGE_CLOSED_CORPUS_TRANSFER',
            'corpus_gold_support_complete_for_new_qas':'NOT_ASSUMED_NOT_USED_FOR_SELECTION','hop_count_not_forced_to_two':True,
            'source_relation_component_independence':'QUESTION_ANCHOR_PROXY_ONLY; residual relation overlap audited after frozen prediction without resampling',
            'SEALED_labels_or_predictions_read':False,'SEALED_manifest_ids_only_used_for_exclusion':True,
            'historical_clean_cache_reuse_allowed':True,'not_claimed_globally_never_queried':True}
        atomic(dest/dataset/'manifest.json',manifest);manifests[dataset]=manifest;selected_all+=chosen
        for stage,values in [('FULL_VALIDATION',pool),('AFTER_PRIOR_EXCLUSIONS',eligible),('FROZEN_SELECTED',chosen)]:
            for kind,count in Counter(r['source_question_type'] or str(r['hops_from_id'])+'hop' for r in values).items():distributions.append({'dataset':dataset,'stage':stage,'question_type':kind,'n':count})
    csvout(OUT/'generalization_question_distributions.csv',distributions);jsonl(dest/'question_only_500.jsonl',selected_all)
    atomic(dest/'exclusion_protocol.json',{'sources':sources,'excluded_qid_count':len(excluded),'matched_question_count':len(excluded&set(allq)),
        'excluded_question_anchor_count':len(excluded_anchors),'excluded_anchors':sorted(excluded_anchors),'excluded_qids':sorted(excluded),
        'unresolved_prior_ids_count':len(unresolved),'no_labels_or_outcomes_consumed':True,'scope':'DCCER/SGDPC/NativeV2/mechanism development and confirmation cohorts, not every historical clean cached QA',
        'residual_limit':'Question-derived anchors are proxies; unresolved anchors are retained and flagged, not silently treated as proven component-independent.'})
    result={'status':'FROZEN','at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'datasets':{k:{'n':v['n'],'questions_sha256':v['questions_sha256'],'manifest_sha256':sha(dest/k/'manifest.json')} for k,v in manifests.items()},
        'source_provenance':provenance,'exclusion_protocol_sha256':sha(dest/'exclusion_protocol.json'),'sampler_sha256':sha(Path(__file__)),
        'frozen_before_new_algorithm_predictions':True,'new_algorithm_predictions':'NOT_RUN','Gold_evaluation':'NOT_RUN','primary_reader':'gpt-4o-mini-2024-07-18'}
    atomic(freeze,result);return result

if __name__=='__main__':print(json.dumps(prepare(),ensure_ascii=False,indent=2))

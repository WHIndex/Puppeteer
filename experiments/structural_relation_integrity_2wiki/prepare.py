"""P0: freeze cache response policy, cohort, criteria, and protected inputs."""
import argparse,re,sqlite3
from collections import defaultdict
from shared import *


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);a=p.parse_args()
    out=checked_run(a.output or ROOT/'runs'/f'{stamp()}_structural_relation_integrity_2wiki');out.mkdir(parents=True,exist_ok=False)
    setup_log(out,'prepare')
    protected=read_json(LATEST/'protected_input_hashes.json')
    for path in LATEST.rglob('*'):
        if path.is_file():protected[str(path.relative_to(ROOT))]=sha256(path)
    for path in (ROOT/'src/hipporag').rglob('*.py'):protected[str(path.relative_to(ROOT))]=sha256(path)
    for path in (DATA,BASECACHE,ANCHOR):protected[str(path.relative_to(ROOT))]=sha256(path)
    allpaths=[ANCHOR,BASECACHE]+sorted(HISTORY.parent.glob('*/groups/*/index/llm_cache/gpt-4o-mini_cache.sqlite'))
    allpaths=list(dict.fromkeys(allpaths));registry=defaultdict(list)
    for path in allpaths:
        protected[str(path.relative_to(ROOT))]=sha256(path)
        with sqlite3.connect('file:'+str(path.resolve())+'?mode=ro',uri=True) as conn:
            for key,message,metadata in conn.execute('select key,message,metadata from cache'):
                registry[key].append({'source_file':str(path),'source_sha256':protected[str(path.relative_to(ROOT))],
                    'response_sha256':hashlib.sha256(message.encode()).hexdigest(),'message':message,'metadata':json.loads(metadata),
                    'associated_run':str(path.relative_to(ROOT)).split('/index/')[0] if '/runs/' in str(path) else 'local original 2Wiki cache; full1000 run used this path',
                    'origin_limit':'SQLite stores request hash/response/metadata, not original request body/call timestamp; file association is not proof of first-generation run'})
    frozen={};conflicts=[];unanchored=[]
    for key,rows in registry.items():
        variants={r['response_sha256'] for r in rows}
        chosen=next((r for r in rows if r['source_file']==str(ANCHOR)),None)
        if chosen is None:chosen=next((r for r in rows if r['source_file']==str(BASECACHE)),None)
        if chosen is None and len(variants)==1:chosen=min(rows,key=lambda r:r['source_file'])
        if chosen:frozen[key]=chosen
        else:unanchored.append(key)
        if len(variants)>1:conflicts.append({'request_key':key,'response_variants':len(variants),
            'chosen_source':chosen['source_file'] if chosen else None,'chosen_response_sha256':chosen['response_sha256'] if chosen else None,
            'provenance':[{k:v for k,v in r.items() if k not in {'message','metadata'}} for r in rows]})
    write_json(out/'frozen_response_registry.json',frozen);write_jsonl(out/'cache_conflicts.jsonl',conflicts)
    write_json(out/'cache_consistency_audit.json',{'stage':'response_registry_frozen','files':len(allpaths),'request_keys':len(registry),
        'conflicting_request_keys':len(conflicts),'resolved_keys':len(frozen),'blocked_unanchored_conflicts':unanchored,
        'policy':['Use exact request key: messages/model/seed/temperature','Pin round02 A_clean response if present, regardless of test/control condition',
            'Otherwise pin local original 2Wiki cache response','Otherwise accept only unanimous response hash across all matching frozen cache files',
            'Conflicting unanchored or missing requests stop; never pick unrelated response; no HTTP; never Dense fallback'],
        'metadata_limit':'Historical SQLite does not persist full request. Reconstruct actual messages from core filter and verify hash at execution; cannot recover first-generation run from cloned rows alone.',
        'request_key_scope':'Legacy key excludes max_completion_tokens and other optional fields. Replay enforces exact effective parameters {model,seed,temperature,max_completion_tokens=512}; other kwargs refused.',
        'api_calls':0})
    previous20=read_json(HISTORY/'inputs/evaluation_queries.json');oldids={q['_id'] for q in previous20}
    queries=read_json(DATA);eligible=[q for q in queries if q['_id'] not in oldids];selected=[];used=set()
    rules=[('parent_direction',lambda q:bool(re.search(r"'s (?:mother|father) (?:die|born)",q['question'],re.I))),
        ('relation_type_birth_place',lambda q:'place of birth' in q['question'].lower()),
        ('role_binding_chain',lambda q:'paternal grandfather' in q['question'].lower() or 'maternal grandmother' in q['question'].lower()),
        ('comparison_bridge',lambda q:q.get('type')=='bridge_comparison'),
        ('qualified_name_comparison',lambda q:bool(re.search(r'\(\d{4} Film\)',q['question'],re.I)))]
    for category,rule in rules:
        q=next(q for q in eligible if q['_id'] not in used and rule(q));used.add(q['_id'])
        selected.append({'qid':q['_id'],'question':q['question'],'dataset_type':q['type'],'category':category,
            'selection':'first original dataset-order eligible question, question/type only; no outcome screening',
            'outside_previous20':True,'independence_limit':'outside previous20 method-development cohort; may have participated in old full1000 QA, not claimed unseen'})
    write_jsonl(out/'candidate_queries.jsonl',selected)
    write_json(out/'baseline_queries.json',[{'qid':q['_id'],'question':q['question']} for q in previous20])
    write_json(out/'evaluation_labels.json',{q['_id']:{'supporting_facts':q['supporting_facts'],'context':q['context'],'evidences':q['evidences']} for q in queries if q['_id'] in used})
    write_json(out/'experiment_config.json',{'frozen_at':now(),'api_calls_allowed':0,'qa':False,'core_mutations':False,
        'long_queue':False,'baseline_queries':20,'baseline_repeats':2,'new_diagnostic_queries':selected,
        'local_embedding_work':'P0 uses exact saved query vectors from previous actual NV run; P3 at most 5 new query pairs (10 encodings), recorded before execution. No new document encoding without explicit preflight.',
        'synthetic_tests':'direct original core graph/seed/PPR methods, manually supplied synthetic triples and scores; NOT native end-to-end OpenIE or model scoring',
        'go_requires_all':['source-level semantic loss','controlled retrieval effect','not duplicate/cache artifact','fixed graph/reset causal explanation','credible independent-question validation'],
        'no_go_conditions':['source/synthetic gap absent','compensated downstream','seed/dense-only effect','repair no explanatory effect','only QCS fails','real controlled additions cannot be validated under available exact caches'],
        'frozen_addition_budget':'at most one nonduplicate source document per predeclared test/control arm; no search using retrieval outcomes or gold answers'})
    write_json(out/'protected_input_hashes.json',protected)
    write_json(out/'prepare_status.json',{'status':'completed','finished_at':now()});print(out)


if __name__=='__main__':main()

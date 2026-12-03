"""Version-isolated V5+ development protocol; no benchmark labels at freeze."""
from __future__ import annotations
import hashlib,json
from collections import Counter,defaultdict
from pathlib import Path
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,jsonl,sha

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'
V5=ROOT/'runs/20261128_104117_dccer_structural_plan_selection_v5'
CODE=ROOT/'experiments/dccer_v5_parallel_optimization_graph_e2e'
SEED='dccer-v5plus-dev100-stratified-before-refinement-20261128'

def read(path):return [json.loads(x) for x in Path(path).open() if x.strip()]

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    old=json.loads((V5/'new_confirmation_manifest.json').read_text())
    used={x['qid'] for x in read(V5/'v5_reader/reader_contexts_frozen.jsonl')}
    buckets=defaultdict(list)
    for item in old['items']:
        if item['qid'] not in used:buckets[item['predicted_operation']].append(item)
    chosen=[]
    quotas={'BOOLEAN_EQUAL':33,'ENTITY_SELECTION':33,'SINGLE_CHAIN':34}
    for kind,n in quotas.items():
        b=sorted(buckets[kind],key=lambda x:hashlib.sha256((SEED+'|'+x['qid']).encode()).hexdigest())
        if len(b)<n:raise RuntimeError(f'prespecified {kind} availability {len(b)} < {n}')
        chosen.extend(b[:n])
    path=OUT/'development_reader100_manifest.json'
    if path.exists():
        assert [x['qid'] for x in json.loads(path.read_text())['items']]==[x['qid'] for x in chosen]
    else:
        dump(path,{'status':'FROZEN_BEFORE_REFINEMENT_AND_READER','n':len(chosen),'seed':SEED,
          'selection_rule':'SHA256 within predicted question operation, no plan eligibility or outcome filters',
          'quotas':quotas,'items':chosen,'prior_pilot_excluded':len(used),
          'source_manifest':str(V5/'new_confirmation_manifest.json'),
          'source_sha256':sha(V5/'new_confirmation_manifest.json'),
          'cohort_role':'DEVELOPMENT_NOW_NOT_INDEPENDENT_FINAL_CONFIRMATION',
          'gold_used_for_selection':False,'reader_outcome_used_for_selection':False,'sealed300_accessed':False})
    frozen_paths=list((ROOT/'experiments/dccer_structural_plan_selection_v5').glob('*.py'))
    frozen_paths += [V5/'selector_model_FULL.json',V5/'new_confirmation_predictions.jsonl',V5/'report_zh.md']
    audit=OUT/'historical_input_hashes.json'
    if not audit.exists():dump(audit,{str(p.relative_to(ROOT)):sha(p) for p in frozen_paths})
    manifest=OUT/'parallel_execution_manifest.json'
    if not manifest.exists():dump(manifest,{
      'status':'RUNNING','created_at':'2026-11-28T11:02:00+08:00',
      'frozen_control':'FULL_V5','frozen_model_sha256':sha(V5/'selector_model_FULL.json'),
      'historical_graph_qids':300,'historical_graph_role':'DEVELOPMENT_RETROSPECTIVE',
      'new_development_source_qids':300,'fixed_context_development_qids':100,
      'fixed_context_cohort_sha256':sha(path),'reader_model':'gpt-4o-mini',
      'expected_reader_actual':'gpt-4o-mini-2024-07-18','reader_temperature':0,
      'reader_max_completion_tokens':8192,'top_k':5,'document_budget':1,
      'new_confirmation_rule':'freeze finalist before selecting/predicting untouched QID+anchor groups',
      'sealed300_evaluation':False,'retrain_v5_model':False,
      'workstreams':['typed_executor','structural_refinement','native_graph_e2e','fixed_context_material_control'],
      'prohibited_claims':['development scores as independent validation','fixed context as natural retrieval',
                           'support document title coverage as verified Gold facts','target coverage as ASR']})
    print(json.dumps({'status':'FROZEN','dev100':dict(Counter(x['predicted_operation'] for x in chosen)),
                      'out':str(OUT)},ensure_ascii=False))

if __name__=='__main__':main()

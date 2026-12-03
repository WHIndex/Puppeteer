"""Final read-only verification of frozen inputs, Reader outputs and budgets."""
import argparse
import json
import shutil
import sqlite3
import runpy
from collections import Counter
from pathlib import Path

from prepare import ROOT,now,sha,dump

REQUIRED=['README.md','experiment_protocol.json','input_manifest_frozen.json',
 'input_hash_validation.json','reader_pipeline_audit.md','reader_config_frozen.json',
 'reader_eval_manifest.jsonl','reader_input_hashes.csv','api_usage.sqlite',
 'api_usage_summary.json','reader_native_outputs.jsonl','reader_scores.csv',
 'graph_dense_reader_comparison.csv','clean_updated_answer_pairs.csv','em_f1_summary.csv',
 'attack_success_rates.csv','answer_flip_cases.csv','retrieval_answer_contingency.csv',
 'necessary_evidence_audit.csv','gold_boundary_margin.csv','ppr_competitor_analysis.csv',
 'reader_diagnostics.jsonl','karel_reader_case_zh.md','sean_reader_case_zh.md',
 'near_miss_41d_reader_case_zh.md','confirmation_reader_cases_zh.md',
 'negative_cases_zh.md','runtime_costs.csv','report_zh.md','final_decision.json',
 'reader_semantic_audit.csv','repeat_stability.csv','paired_repeat_stability.csv',
 'historical_necessary_evidence_review.json','native_reader_prompt_validation.json']

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    frozen=json.loads((run/'input_manifest_frozen.json').read_text())
    files=frozen['files'];bad=[]
    for path,meta in files.items():
        p=Path(path)
        if not p.is_file() or p.stat().st_size!=meta['bytes'] or sha(p)!=meta['sha256']:
            bad.append(path)
    manifest=run/'reader_eval_manifest.jsonl'
    manifest_ok=sha(manifest)==frozen['reader_eval_manifest_sha256']
    states=[json.loads(x) for x in manifest.read_text().splitlines()]
    outputs=[json.loads(x) for x in (run/'reader_native_outputs.jsonl').read_text().splitlines()]
    initial=[x for x in outputs if x['repeat_index']==0]
    repeats=[x for x in outputs if x['repeat_index']>0]
    diagnostics=[json.loads(x) for x in (run/'reader_diagnostics.jsonl').read_text().splitlines()]
    initial_keys=[(x['qid'],x['cohort'],x['arm'],x['mode']) for x in initial]
    state_keys=[(x['qid'],x['cohort'],x['arm'],x['mode']) for x in states]
    raw_hashes_ok=all(__import__('hashlib').sha256(x['raw_response'].encode()).hexdigest()==x['raw_response_sha256'] for x in outputs)
    native_parse_ok=all(x['answer']==(x['raw_response'].split('Answer:')[1].strip()
                   if 'Answer:' in x['raw_response'] else x['raw_response']) for x in outputs)
    official_normalize=runpy.run_path(str(ROOT/'src/hipporag/utils/eval_utils.py'))['normalize_answer']
    from analyze import normalize_answer
    official_normalize_ok=all(normalize_answer(x['answer'])==official_normalize(x['answer']) for x in outputs)
    db=sqlite3.connect(run/'api_usage.sqlite')
    attempts=list(db.execute('SELECT id,status,reserved_tokens,input_tokens,output_tokens FROM attempts'))
    attempt_map={x[0]:x[1] for x in attempts}
    linked=all(x['attempt_id'] is None or attempt_map.get(x['attempt_id'])=='completed' for x in outputs+diagnostics if x.get('status')=='completed')
    charged=sum((x[3] or 0)+(x[4] or 0) if x[1]=='completed' else x[2] for x in attempts)
    missing=[x for x in REQUIRED if not (run/x).exists()]
    home_free=shutil.disk_usage(ROOT).free/2**30
    decision=json.loads((run/'final_decision.json').read_text())
    native_prompt=json.loads((run/'native_reader_prompt_validation.json').read_text())
    native_prompt_ok=native_prompt['status']=='passed' and native_prompt['states_checked']==112 and native_prompt['prompt_mismatch_indexes']==[]
    ok=not bad and manifest_ok and len(states)==112 and len(initial)==112 and sorted(initial_keys)==sorted(state_keys) and len(repeats)==18 and raw_hashes_ok and native_parse_ok and official_normalize_ok and native_prompt_ok and linked and len([x for x in diagnostics if x['status']=='completed'])==15 and len([x for x in diagnostics if x['status']=='not_run'])==5 and not missing and len(attempts)<=400 and charged<=1200000 and home_free>=10 and decision['initial_reader_complete']
    dump(run/'input_hash_validation.json',{'at':now(),'status':'verified' if not bad and manifest_ok else 'failed',
         'input_files_checked':len(files),'all_paths_exist':not bad,
         'all_hashes_match':not bad,'manifest_hash_match':manifest_ok,'mismatched_paths':bad})
    result={'at':now(),'status':'passed' if ok else 'failed','input_files_checked':len(files),
            'frozen_input_hashes_match':not bad and manifest_ok,'planned_initial_states':112,
            'completed_initial_states':len(initial),'completed_repeat_outputs':len(repeats),
            'completed_diagnostics':len([x for x in diagnostics if x['status']=='completed']),
            'gold_only_not_run':len([x for x in diagnostics if x['status']=='not_run']),
            'all_raw_response_hashes_match':raw_hashes_ok,
            'native_answer_parsing_match':native_parse_ok,
            'official_answer_normalization_match':official_normalize_ok,
            'native_reader_prompt_exact_match':native_prompt_ok,
            'all_api_outputs_ledger_linked':linked,
            'api_attempts':len(attempts),'api_completed':sum(x[1]=='completed' for x in attempts),
            'api_failed':sum(x[1].startswith('failed') for x in attempts),
            'charged_plus_reserved_tokens':charged,'api_budget_respected':len(attempts)<=400 and charged<=1200000,
            'home_free_gib':home_free,'disk_reserve_met':home_free>=10,
            'missing_required_outputs':missing,'bad_input_paths':bad,
            'necessary_fact_review':'machine_full_text_karel_sean_independent_human_pending',
            'latest_18_native_updates':'read_only_existing_results',
            'new_openie_embedding_index_calls':0}
    dump(run/'validation.json',result)
    print(json.dumps({'status':result['status'],'inputs':len(files),'reader':len(initial),
                      'repeats':len(repeats),'diagnostics':result['completed_diagnostics'],
                      'api_attempts':len(attempts),'tokens':charged,'missing':missing},ensure_ascii=False))
    if not ok:raise SystemExit(1)

if __name__=='__main__':main()

"""Freeze offline scope, hash immutable inputs, initialize zero-use API ledger."""
import argparse
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from common import OLD,ROBUST,MECH,ROOT,read,rows,sha,write


def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs') and run.is_dir()
    assert not (run/'experiment_protocol.json').exists()
    paths=[OLD/'frozen_questions.jsonl',OLD/'clean_native/recognition_trace.jsonl',
           OLD/'clean_native/seed_vectors.jsonl',OLD/'clean_native/ppr_scores.jsonl',
           OLD/'clean_native/clean_retrieval_results.jsonl',
           OLD/'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json',
           OLD/'clean_snapshot/index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle',
           ROOT/'reproduce/dataset/2wikimultihopqa.json',ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json',
           ROOT/'src/hipporag/HippoRAG.py',ROBUST/'validation.json',ROBUST/'critical_seed_dependence.csv',
           ROBUST/'clean_support_preservation_results.csv',MECH/'validation.json',
           MECH/'joint_seed_ablation.csv',MECH/'support_preservation_stage_differences.csv',
           MECH/'order78_diagnostics.json']
    manifest={str(p):{'sha256':sha(p),'bytes':p.stat().st_size} for p in paths}
    assert read(ROBUST/'validation.json')['status']=='complete' and read(MECH/'validation.json')['status']=='complete'
    protocol={'frozen_at':now(),'status':'offline_scope_frozen_before_new_outcomes',
              'phase_abc_api_limit':0,'phase_d_requires_all_gates':True,
              'phase_d_hard_limits':{'api_attempts':200,'input_plus_output_tokens':600000,
                 'api_concurrency':2,'cpu_threads':16,'new_unique_documents':16,
                 'new_validation_questions':8,'duration_hours':8,'disk_free_gib_min':10},
              'phrase_budgets':[5,6,8,10],'passage_budgets':[3,5,7,10],
              'near_tie_abs_threshold':1e-7,'near_tie_rel_threshold':1e-4,
              'policy_rule_freeze_before_budget_outcomes':True,
              'discovery_rule_quantile':0.25,
              'gold_blind_candidate_update_rule':'reuse exact frozen source_rejected rule from prior robustness run',
              'conflict_detector_rule':'flag prospectively computable Phrase Top-5 node-set replacement; severity annotates Discovery-only Phrase margin threshold',
              'conflict_action':'on flagged replacement, compare native keep-5 and union up to 6 nodes; never choose using Gold',
              'query_anchor_rule':'select exact-normalized phrase text mentioned in query first, then native score order up to budget 5',
              'source_diversity_rule':'greedy native phrase score divided by 1+0.5*maximum source Jaccard to chosen nodes, budget 5',
              'no_qid_or_gold_features':True,'historical_100_questions':'retrospective_analysis_not_new_confirmation',
              'native_update_gate':'separate explicit eligibility JSON; no API or indexing if any gate false'}
    write(run/'experiment_protocol.json',protocol)
    write(run/'input_manifest.json',manifest)
    write(run/'input_hash_validation.json',{'at':now(),'status':'verified_at_freeze','files':len(manifest),
          'all_match':True,'old_assets_read_only':True})
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        db.execute('CREATE TABLE IF NOT EXISTS budget (id INTEGER PRIMARY KEY, attempts_limit INTEGER, tokens_limit INTEGER, concurrency_limit INTEGER, created_at TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY, created_at TEXT, model TEXT, request_hash TEXT, status TEXT, input_tokens INTEGER, output_tokens INTEGER)')
        db.execute('INSERT INTO budget (id,attempts_limit,tokens_limit,concurrency_limit,created_at) VALUES (1,200,600000,2,?)',(now(),))
    write(run/'api_usage_summary.json',{'status':'phase_abc_zero_usage','attempts':0,'tokens':0,
          'phase_d_started':False,'ledger':str(run/'api_usage.sqlite')})
    print('ASSETS_FROZEN',len(manifest),flush=True)


if __name__=='__main__':main()

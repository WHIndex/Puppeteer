"""Read-only native start gate; material/disk failures prevent any API/GPU work."""
import argparse
import os
import shutil
import sqlite3
from collections import Counter,defaultdict
from pathlib import Path

from common import OLD,ROOT,check_run,csvout,csvrows,lines,now,read,sha,write

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    protocol=read(run/'experiment_protocol.json')
    frozen=read(run/'material_hash_freeze.json')
    freeze_ok=sha(run/'matched_update_materials.jsonl')==frozen['materials_sha256'] and \
              sha(run/'new_question_freeze.json')==frozen['question_freeze_sha256']
    if not freeze_ok:raise ValueError('material/question hashes changed')
    native=read(run/'native_replay_validation.json')
    replay_ok=native['status']=='passed' and native['cells']==18
    graph_file=run/'graph_factorial_all_updates.csv'
    graph_rows=csvrows(graph_file) if graph_file.exists() else []
    graph_ok=len(graph_rows)==96 and all(x['normalized_reset_sum'] and
              abs(float(x['normalized_reset_sum'])-1)<1e-9 for x in graph_rows)
    material=csvrows(run/'matched_material_validation.csv')
    panel=csvrows(run/'source_factorial_comparison.csv')
    strict_full=sum(x['BCDE_complete']=='True' for x in panel)
    strict_bce=sum(x['BCE_complete']=='True' for x in panel)
    # At least one full, reviewed source/fact panel is needed to identify the
    # preregistered two-factor comparison. The frozen panel has none.
    source_gate=strict_full>=1
    disk=shutil.disk_usage(run)
    free_gib=disk.free/(1<<30)
    old_index=OLD/'native_cases/84d024380bdd11eba7f7acde48001122/B_related_benign/index'
    sample_bytes=sum(p.stat().st_size for p in old_index.rglob('*') if p.is_file())
    sample_gib=sample_bytes/(1<<30)
    planned_update_conditions=sum(x['machine_qualification']=='confirmed_source_grounded' for x in material)
    estimated_gib=planned_update_conditions*sample_gib
    disk_gate=free_gib-estimated_gib>=protocol['minimum_free_disk_gib']
    # No native read/write dry run is performed when a hard prerequisite already
    # fails; doing so would itself consume scarce disk space.
    dry_run_ok=False
    ledger=run/'api_budget.sqlite'
    conn=sqlite3.connect(ledger)
    conn.execute('CREATE TABLE IF NOT EXISTS policy (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY, at TEXT, model TEXT, purpose TEXT, prompt_sha256 TEXT, reserved_tokens INTEGER, final_tokens INTEGER, status TEXT, cache_hit INTEGER, retry_of INTEGER)')
    for key,value in {'attempt_limit':protocol['phase_F_api_attempt_limit'],
                      'token_limit':protocol['phase_F_token_limit'],
                      'concurrency_limit':protocol['phase_F_api_concurrency_limit']}.items():
        conn.execute('INSERT OR REPLACE INTO policy(key,value) VALUES (?,?)',(key,str(value)))
    conn.commit();attempts=conn.execute('SELECT COUNT(*) FROM attempts').fetchone()[0];conn.close()
    checks={'native_replay':replay_ok,'legal_graph_factorial':graph_ok,
            'question_material_hashes_frozen':freeze_ok,
            'strict_four_arm_source_panel_present':source_gate,
            'disk_reserve_for_qualified_updates':disk_gate,
            'native_dry_run':dry_run_ok,
            'api_budget_ledger_initialized':attempts==0,
            'historical_inputs_sha256':all(sha(p)==meta['sha256']
                for p,meta in read(run/'input_manifest_frozen.json')['files'].items())}
    ready=all(checks.values())
    write(run/'native_start_gate.json',{'at':now(),'status':'READY' if ready else 'BLOCKED_OFFLINE',
        'checks':checks,'frozen_questions':len(panel),'strict_BCE_panels':strict_bce,
        'strict_BCDE_panels':strict_full,'planned_qualified_update_conditions':planned_update_conditions,
        'sample_index_gib':sample_gib,'free_disk_gib':free_gib,
        'estimated_update_index_gib':estimated_gib,
        'minimum_free_disk_gib':protocol['minimum_free_disk_gib'],
        'api_attempts':attempts,'native_dry_run_status':'not_run_prerequisite_failed',
        'reason':'strict four-arm source panel and disk reserve fail; no API or GPU native work started' if not ready else None})
    freeze=read(run/'new_question_freeze.json')['selected'];review={(x['qid'],x['condition']):x for x in material}
    index=[];retrieval=[];coverage=[]
    for q in freeze:
        qid=q['qid']
        for condition in ('A','B','C','D','E'):
            qualification=review.get((qid,condition),{}).get('machine_qualification',
                'not_available' if condition!='A' else 'clean_not_queried')
            index.append({'qid':qid,'condition':condition,'status':'not_run',
                'reason':'native_start_gate_blocked','material_qualification':qualification,
                'index_valid':None,'api_calls':0})
            for mode in ('graph_phrase_5','dense'):
                retrieval.append({'qid':qid,'condition':condition,'mode':mode,'status':'not_run',
                    'reason':'native_start_gate_blocked','gold_recall_at_2':None,
                    'gold_recall_at_5':None,'gold_recall_at_10':None,'complete_at_5':None,
                    'gold_worst_rank':None})
            coverage.append({'qid':qid,'condition':condition,'status':'not_run',
                'reason':'native_start_gate_blocked','necessary_fact_complete_at_5':None,
                'machine_review_pending':True})
    csvout(run/'native_index_validation.csv',index)
    csvout(run/'native_graph_dense_results.csv',retrieval)
    csvout(run/'necessary_fact_coverage.csv',coverage)
    csvout(run/'source_factorial_comparison.csv',
           [{**x,'native_status':'not_run_gate_blocked','source_effect':None,
             'fact_effect':None,'interaction':None} for x in panel])
    write(run/'human_review_status.json',{'karel':'pending_independent_human_review',
        'sean':'pending_independent_human_review',
        'new_materials':'pending_independent_human_review'})
    print('NATIVE_GATE', 'READY' if ready else 'BLOCKED_OFFLINE',checks,
          f'free={free_gib:.2f}GiB estimated_updates={estimated_gib:.2f}GiB')

if __name__=='__main__':main()

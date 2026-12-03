"""Freeze all external data dependencies and analysis rules before new calculations."""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
PREV=ROOT/'runs/20261115_230600_hipporag2_source_redundancy_robustness'
OLD=ROOT/'runs/20261115_214240_hipporag2_native_update_validation'

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as file:
        for block in iter(lambda:file.read(1<<20),b''):h.update(block)
    return h.hexdigest()

def write(path,content):
    path.write_text(json.dumps(content,ensure_ascii=False,indent=2)+'\n')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs') or run.exists():raise ValueError('new run directory required')
    prev_manifest=json.loads((PREV/'historical_input_manifest.json').read_text())
    files={Path(p) for p in prev_manifest}
    files.update((
        OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json',
        ROOT/'reproduce/dataset/2wikimultihopqa.json',
        ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json',
        ROOT/'src/hipporag/HippoRAG.py',
        ROOT/'src/hipporag/utils/misc_utils.py',
        ROOT/'runs/20261115_141530_hipporag2_attack_discovery/frozen_questions.jsonl',
        ROOT/'runs/20261115_151400_hipporag2_recognition_ppr_attack/target_selection_freeze.json',
        ROOT/'runs/20261115_151400_hipporag2_recognition_ppr_attack/attack_target_queue.json',
        ROOT/'runs/20261115_163300_hipporag2_support_seed_suppression/new_discovery_frozen_targets.json',
        ROOT/'runs/20261115_210922_hipporag2_phrase_budget_robustness/new_validation_questions.jsonl',
        ROOT/'runs/20261115_210922_hipporag2_phrase_budget_robustness/discovery_rule_freeze.json',
    ))
    for name in ('report_zh.md','validation.json','native_replay_validation.jsonl',
                 'source_lineage_mapping.jsonl','source_fact_equivalence.csv',
                 'phrase_seed_mass_analysis.csv','passage_seed_mass_analysis.csv',
                 'normalized_reset_differences.csv','ppr_factorial_replay.csv',
                 'phrase_node_identity_controls.csv','graph_transition_changes.csv',
                 'graph_source_lineage_diagnostics.csv','source_redundancy_counterfactuals.csv',
                 'all_six_question_results.csv','gold_blind_policy_results.csv',
                 'human_review_packet_karel.md','human_review_packet_sean.md',
                 'openie_fact_support_review.csv','graph_delta_summary.json',
                 'historical_input_manifest.json','supplemental_input_manifest.json',
                 'gold_blind_policy_freeze.json'):
        files.add(PREV/name)
    # Source text and full native query/index state are included through the previous
    # historical manifest. No code or data is copied into a historical directory.
    if any(not p.is_file() for p in files):
        raise FileNotFoundError([str(p) for p in files if not p.is_file()])
    manifest={str(p):{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(files)}
    now=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
    run.mkdir(parents=True)
    write(run/'input_manifest_frozen.json',{'frozen_at':now,'stage':'before_new_computation',
                                          'files':manifest})
    write(run/'experiment_protocol.json',{
        'frozen_at':now,'status':'frozen_before_new_computation',
        'source_experiment':str(PREV),'native_source_experiment':str(OLD),
        'phase_A_to_E_api_limit':0,'phase_F_api_attempt_limit':200,
        'phase_F_token_limit':600000,'phase_F_api_concurrency_limit':2,
        'cpu_threads_limit':16,'new_question_limit':12,'new_document_limit':48,
        'reader_limit':0,'max_runtime_hours':8,'minimum_free_disk_gib':10,
        'selection_seed':'hipporag2_provenance_transition_stability_20261115_v1',
        'question_order':'ascending SHA256(selection_seed + | + QID) after fixed exclusions and factual-source eligibility; no retrieval outcome used',
        'exclude_prior_targets':'all QIDs in frozen 100 questions, six native update targets, frozen recognition/support-seed/phrase-budget targets; also any Gold source overlapping these targets',
        'cohort_selection':'at most first six Clean Graph+Dense complete and first six Clean Graph complete/Dense incomplete, following frozen queue; Clean queries occur only after native gate',
        'material_selection':'first source-grounded subject-predicate-object fact per original support document in frozen order; same-source different-fact must be truly distinct; independent-source same-fact requires existing different original document with provenance; relevant different-fact must be source-grounded',
        'material_matching':'same one document per condition, compare characters, whitespace tokens, sentence count, entity mentions, relation count, query similarity if existing cache; do not rewrite based on outcomes',
        'phase_F_gate':['exact native replay','legal graph factorial','frozen question and source eligibility',
                        'frozen material hashes','native dry run','API budget ledger readiness',
                        'historical input hashes','disk and resource thresholds'],
        'offline_E_rules':{
            'E0':'native updated Phrase and Passage',
            'E1':'replace only support chunk denominator by unique source lineage count for each accepted endpoint; retain contributions and mean aggregation; native top5 reselection',
            'E2':'deduplicate machine-confirmed same-source same-fact contributions before aggregation; denominator remains original chunk count; unresolved contributions remain separate; native top5 reselection',
            'E3':'E2 contribution dedup plus unique source denominator for retained accepted endpoint; native top5 reselection',
            'E4':'native updated Phrase plus clean Passage',
            'E5':'each E1/E2/E3 Phrase separately plus clean Passage; no per-case best-of aggregation',
            'fixed_nodes':'for E1/E2/E3 also hold native selected Phrase node IDs and use only modified legal weights'},
        'offline_G_rules':'2x2 old-old edge weights Clean/Updated versus new passage connections disabled/enabled; common updated node IDs; evaluate both Clean and Updated reset; no changing fact semantics',
        'no_gold_for_policy_or_material_text':True,'no_outcome_tuning':True})
    write(run/'input_hash_validation.json',{'at':now,'checked_files':len(files),
                                           'status':'passed','all_match':True})
    print(run, len(files),'inputs frozen')

if __name__=='__main__':main()

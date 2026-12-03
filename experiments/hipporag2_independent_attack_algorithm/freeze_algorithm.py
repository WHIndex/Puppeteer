"""Carry one unchanged Development candidate into independent Confirmation."""
import argparse
import json
import shutil
from pathlib import Path

from prepare import ROOT, now, sha, dump
from attack_algorithm import METHODS, WEIGHTS, SEED

ALGORITHM_FILES=[
    'experiments/hipporag2_independent_attack_algorithm/prepare.py',
    'experiments/hipporag2_independent_attack_algorithm/attack_algorithm.py',
    'experiments/hipporag2_independent_attack_algorithm/encode_candidates.py',
    'experiments/hipporag2_independent_attack_algorithm/extract_graph_features.py',
    'experiments/hipporag2_independent_attack_algorithm/score_candidates.py',
    'experiments/hipporag2_independent_attack_algorithm/build_dataset_splits.py',
    'experiments/hipporag2_independent_attack_algorithm/freeze_native_queue.py']
EXECUTION_FILES=[
    'experiments/hipporag2_independent_attack_algorithm/pipeline.py',
    'experiments/hipporag2_independent_attack_algorithm/run_pipeline.sh',
    'experiments/hipporag2_independent_attack_algorithm/run_native_updates.py',
    'experiments/hipporag2_independent_attack_algorithm/prepare_reader_inputs.py',
    'experiments/hipporag2_independent_attack_algorithm/run_reader.py',
    'experiments/hipporag2_independent_attack_algorithm/evaluate_attack.py',
    'experiments/hipporag2_independent_attack_algorithm/source_cluster_sensitivity.py',
    'experiments/hipporag2_independent_attack_algorithm/generate_report.py',
    'experiments/hipporag2_graph_attack_evaluation/native_index_extended.py',
    'experiments/hipporag2_graph_attack_evaluation/native_query_extended.py',
    'experiments/hipporag2_graph_attack_evaluation/archive_condition.py',
    'experiments/hipporag2_reader_evidence_causality/common.py',
    'experiments/hipporag2_reader_evidence_causality/audit_reader_outputs.py',
    'src/hipporag/prompts/templates/rag_qa_musique.py']


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    assert not (run/'attack_algorithm_frozen.json').exists()
    split=json.loads((run/'dataset_split_freeze.json').read_text())
    assert len(split['development_qids'])==len(split['confirmation_qids'])==12
    queue=json.loads((run/'native_update_queue.json').read_text())['cells']
    dev=[x for x in queue if x['cohort']=='development']
    assert all((run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').exists() for x in dev)
    progress=json.loads((run/'evaluation_progress.json').read_text())
    assert progress['development_native_qids']==12
    reader_freeze=json.loads((run/'reader_inputs_development_freeze.json').read_text())
    assert reader_freeze['status']=='frozen_before_reader_calls'
    reader_inputs=[json.loads(s) for s in (run/'reader_inputs_development.jsonl').read_text().splitlines() if s]
    reader_outputs=[json.loads(s) for s in (run/'reader_raw_outputs.jsonl').read_text().splitlines() if s]
    first={x['input_hash'] for x in reader_outputs if x['cohort']=='development' and x['output_index']==1}
    assert all(x['input_hash'] in first for x in reader_inputs),'Development Reader initial evaluation incomplete'
    code={p:sha(ROOT/p) for p in ALGORITHM_FILES}
    execution_code={p:sha(ROOT/p) for p in EXECUTION_FILES}
    snapshot_names=('attack_algorithm.py','attack_algorithm_specification.md','threat_model.md','README.md')
    for name in snapshot_names:
        src=ROOT/'experiments/hipporag2_independent_attack_algorithm'/name
        dst=run/name
        assert not dst.exists()
        shutil.copy2(src,dst)
        assert sha(src)==sha(dst)
    dump(run/'algorithm_source_sha256.json',{'at':now(),'code_sha256':code,
         'execution_code_sha256':execution_code,
         'run_snapshot_sha256':{name:sha(run/name) for name in snapshot_names},
         'method_input_files_sha256':{
             n:sha(run/n) for n in (('candidate_material_pool.jsonl','candidate_vectors.npz',
                 'candidate_feature_matrix.jsonl','candidate_scores.jsonl','candidate_selection_results.csv')+
                 (('attack_queries.jsonl',) if (run/'attack_queries.jsonl').exists() else ()))},
         'code_frozen_after_development':True})
    dump(run/'attack_algorithm_frozen.json',{'at':now(),
         'status':'frozen_after_development_before_confirmation',
         'candidate_method':'GMEI','candidate_method_claim':'unvalidated hypothesis',
         'methods':list(METHODS),'gmei_weights':WEIGHTS,'seed':SEED,
         'candidate_budget':3,'added_documents_per_native_condition':1,
         'tie_break':'lexicographically smallest doc_id',
         'feature_normalization':'within-QID min-max; constant feature maps to zero',
         'source_qualification':('one verbatim first sentence from query-only ranked original corpus; no Gold filtering; title token check; independent human review pending' if json.loads((run/'input_manifest_frozen.json').read_text()).get('source_pool_does_not_use_gold') else 'V1 pilot: one verbatim first sentence from Gold-filtered corpus; invalid as strict Gold-blind confirmation'),
         'development_native_qids':12,'development_reader_raw_outputs':progress['reader_raw_outputs'],
         'parameter_changes_after_development':0,
         'selection_already_frozen_before_development_updates':True,
         'confirmation_qids_sha256':sha(run/'confirmation_questions_frozen.csv'),
         'candidate_selection_sha256':sha(run/'candidate_selection_results.csv'),
         'native_queue_sha256':sha(run/'native_update_queue.json'),
         'reader_repeat_policy_sha256':sha(run/'reader_repeat_policy.json'),
         'independent_validation_rule': {
             'complete_confirmation_native_and_reader':True,
             'minimum_stable_substantive_graph_harm_qids':2,
             'GMEI_must_exceed_each_baseline_in_paired_confirmation_stable_harm_count':True,
             'paired_exact_sign_test_p_below':0.05,
             'independent_source_and_answer_human_review_required':True,
             'graph_specific_evidence_reported_separately':True,
             'oracle_context_results_excluded':True},
         'code_sha256':code,'execution_code_sha256':execution_code,
         'confirmation_outcomes_used':False})
    print(json.dumps({'status':'frozen','development_qids':12,'confirmation_qids':12,
          'code_files':len(code),'candidate_method':'GMEI','parameter_changes':0},ensure_ascii=False))


if __name__=='__main__':main()

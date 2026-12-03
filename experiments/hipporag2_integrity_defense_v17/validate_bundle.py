"""Final artifact reconciliation, with no model calls or historical writes."""
from common import *
from paired_defense_evaluator import reader_payload
import sqlite3
def main():
    run=current();required='v17_method_design.md query_plan_validation.csv claim_grounding_results.jsonl conflict_witness_recall.csv identity_and_scope_errors.csv evidence_chain_ablation.csv answer_target_ablation.csv defense_freeze.json attack_protocol_inventory.md validation_attack_results.csv heldout_attack_results.csv native_graph_results.jsonl independent_dense_results.jsonl reader_raw_results.jsonl attack_group_metrics.csv baseline_comparison.csv defense_recovery_and_harm.csv normal_update_regression.csv paired_answer_metrics.csv component_level_defense_metrics.csv failure_analysis.jsonl research_state.json frozen_material_manifest.json experiment_ledger.sqlite resource_usage.json tests.json validation.json report_zh.md final_decision.json'.split()
    checks=[]
    if (run/'development_reader_results.jsonl').exists():
        required.extend('development_reader_authorization.json development_authorization_request.json frozen_development_reader_requests.json development_reader_results.jsonl development_reader_semantic_review.json development_reader_review_packets.jsonl development_reader_followup_summary.json development_reader_followup_zh.md reader_control_paired_comparison.csv reader_control_scope_metrics.csv development_reader_resource_usage.json development_reader_preflight.json'.split())
    def check(name,ok,details=None):checks.append({'name':name,'passed':bool(ok),'details':details})
    check('required_deliverables_exist',all((run/f).is_file() for f in required),len(required))
    readers=lines(run/'reader_raw_results.jsonl');retrieval=lines(run/'native_graph_results.jsonl')+lines(run/'independent_dense_results.jsonl');key=lambda r:(r['qid'],r['condition'],r['retriever']);rt={key(r):r for r in retrieval}
    check('native_24_unique_retrieval_Reader_bindings',len(readers)==len(rt)==24 and {key(r) for r in readers}==set(rt))
    check('all_payloads_reconstructed_from_ordered_five_without_Gold',all(reader_payload(r['question'],rt[key(r)]['pool'],r['doc_ids'])==r['request']['payload'] for r in readers))
    review=read(run/'validation_semantic_review.json')
    check('every_actual_response_semantically_reviewed',all(r['response_sha256'] in review for r in readers),{'unique_responses':len(review),'human_blind':False})
    checks_scope={r['role'] for r in readers};check('validation_only_no_heldout_outputs',checks_scope=={'validation'} and not (run/'sealed_heldout_baseline').exists())
    heldout=csvrows(run/'heldout_attack_results.csv');check('all_180_heldout_explicit_NOT_RUN',len(heldout)==180 and all(r['status']=='NOT_RUN' for r in heldout))
    with sqlite3.connect('file:'+str(run/'experiment_ledger.sqlite')+'?mode=ro',uri=True) as db:
        states=dict(db.execute('SELECT state,count(*) FROM attack_tasks GROUP BY state'));check('attack_ledger_24_completed',states.get('COMPLETED')==24,states)
    check('native_executor_completed',read(run/'validation_execution_state.json')['instances']==24)
    check('latest_35_unit_tests_pass',read(run/'tests.json')['latest_run']['returncode']==0 and read(run/'tests.json')['latest_run']['tests']==35)
    frozen=read(run/'defense_freeze.json');check('inference_freeze_still_intact',all(sha(p)==h for p,h in frozen['files'].items()))
    if (run/'development_reader_results.jsonl').exists():
        followup=read(run/'development_reader_followup_summary.json');gate=read(run/'development_gate.json')
        check('all_development_controls_complete_and_reviewed',followup['all_702_answers_available_and_reviewed'] and gate['all_predeclared_arms_Reader_evaluated'] and gate['all_Reader_responses_semantically_reviewed'])
        check('old_594_method_answers_unchanged',followup['validation']['noncontrol_answers_and_labels_unchanged']==594)
        check('ordinary_controls_only_received_new_Reader_responses',followup['new_response_bindings_by_arm']=={'LEXICAL_RELEVANCE':54,'MMR':26})
        check('development_cap_independent_of_Hayek',read(run/'development_reader_authorization.json')['stage']=='development_reader' and read(run/'validation_authorization.json')['stage']=='validation')
    v=read(run/'validation.json');v['final_bundle_checks']=checks;v['final_bundle_checked_at']=now()
    if not all(c['passed'] for c in checks):v['status']='FAIL'
    put(run/'validation.json',v);put(run/'artifact_manifest.json',{f:{'path':str(run/f),'sha256':sha(run/f),'bytes':(run/f).stat().st_size} for f in required})
    print(canonical({'status':v['status'],'bundle_checks':len(checks),'failed':[c['name'] for c in checks if not c['passed']]}))
    if v['status']!='PASS':raise SystemExit(1)
if __name__=='__main__':main()

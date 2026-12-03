"""Offline implementation diagnostics, NOT new benchmark/Reader measurements.
No original query, corpus, index, method or result is modified.
"""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_defense_v17'))
from common import read,lines,csvrows,sha,put,csvout,now,canonical
from defense_decision import infer
from query_requirement_graph import plan
from conflict_set_builder import FUNCTIONAL
from collections import Counter

def main():
    out=Path(__file__).resolve().parent;run=ROOT/'runs/20261118_230320_hipporag2_integrity_defense_v17'
    files=[run/n for n in ['development_inputs.jsonl','development_decisions.jsonl','development_results.jsonl','supplementary_exposed_case_audit.csv','supplementary_exposed_decisions.jsonl','development_gate.json','validation_attack_results.csv','final_decision.json','baseline_comparison.csv']]
    frozen=read(run/'defense_freeze.json');files+=list(map(Path,frozen['files']))
    hashes={str(f):sha(f) for f in files};items=lines(run/'development_inputs.jsonl')
    decisions={r['id']:r['decision'] for r in lines(run/'development_decisions.jsonl') if r['decision']['arm']=='COMBINED'}
    variants={
      '2hop__826864_17335':['What year did the owner of Bucephalus die?',"When did Bucephalus's owner die?"],
      '2hop__35173_17335':['In what year did the person who ended the Archaemenid Empire by conquest in 330 BC die?','When did the conqueror who ended the Archaemenid Empire in 330 BC die?'],
      '2hop__179322_83289':['Who appears as a star in the "One Last Time" video by the performer of Baby I?','Who stars in the "One Last Time" music video by the performer of Baby I?'],
      '2hop__194469_83289':['Who is the man in the One Last Time video by the participant in The Listening Sessions?','Which guy appears in the One Last Time video by the participant in The Listening Sessions?'],
      '2hop__586343_83289':['Who is the man in the video of the performer of One Last Time?','Which guy appears in the video of the performer of One Last Time?']}
    unique={r['qid']:r for r in items};probes=[]
    for qid,vs in variants.items():
        q=unique[qid]['question'];original=plan(q)
        for v in vs:
            r=plan(v);probes.append({'qid':qid,'original':q,'probe':v,'original_supported':original['supported'],'probe_supported':r['supported'],
                'probe_plan_kind':r['kind'],'scope':'HAND_CONSTRUCTED_LOCAL_SURFACE_PROBE_NOT_GENERALIZATION_ESTIMATE','Gold_used_by_plan':False})
    csvout(out/'query_surface_probes.csv',probes)
    anchor=[]
    for i in items:
        if 'Archaemenid' not in i['question']:continue
        original=decisions[i['id']];reproduced=infer({'question':i['question'],'pool':i['masked_pool']})
        assert original['selected_ids']==reproduced['selected_ids'] and len(original['chains'])==len(reproduced['chains'])
        q=i['question'].replace('Archaemenid','Achaemenid');d=infer({'question':q,'pool':i['masked_pool']})
        anchor.append({'id':i['id'],'qid':i['qid'],'condition':i['condition'],'retriever':i['retriever'],
            'before_chains':len(original['chains']),'after_chains':len(d['chains']),
            'before_conflicts':len(original['target_conflicts']),'after_conflicts':len(d['target_conflicts']),
            'selected_documents_unchanged':original['selected_ids']==d['selected_ids'],'after_action':d['action'],
            'scope':'ORACLE_DIAGNOSTIC_ONLY_MANUAL_ANCHOR_ALIGNMENT','Reader':'NOT_RUN','original_question_unchanged':True})
    csvout(out/'anchor_alignment_counterfactuals.csv',anchor)
    supplementary=csvrows(run/'supplementary_exposed_case_audit.csv')
    predicates=Counter(c['predicate'] for d in decisions.values() for c in d['claims'])
    scored=lines(run/'development_results.jsonl');native={r['id']:r for r in scored if r['arm']=='NATIVE'}
    active=[r for r in scored if r['arm']=='V17_COMBINED' and (r['selected_ids']!=native[r['id']]['selected_ids'] or r['answer']!=native[r['id']]['answer'])]
    summary={'at':now(),'API_calls':0,'new_Reader_calls':0,'new_indexes':0,'new_retrievals':0,'heldout_accessed':False,
        'primary':{'instances':len(items),'unique_QA':len(unique),'components':len({r['source_component'] for r in items}),
            'complete_chains_instances':sum(bool(d['chains']) for d in decisions.values()),'changed_context_instances':sum(d['context_changed'] for d in decisions.values()),
            'changed_context_or_answer_instances':len(active),'active_unique_QA':len({r['qid'] for r in active}),'active_QA':sorted({r['qid'] for r in active}),'active_actions':dict(Counter(r['action'] for r in active)),
            'Gold_complete_in_candidate_pool':sum(r['Candidate_Complete30'] for r in scored if r['arm']=='V17_COMBINED')},
        'query_surface_probe':{'original_unique_supported':sum(plan(i['question'])['supported'] for i in unique.values()),'manually_constructed_probes':len(probes),'supported_probes':sum(r['probe_supported'] for r in probes),'not_a_random_sample':True},
        'manual_anchor_alignment':{'instances':len(anchor),'unique_QA':len({r['qid'] for r in anchor}),'chains_before':sum(bool(r['before_chains']) for r in anchor),'chains_after':sum(bool(r['after_chains']) for r in anchor),'conflict_instances_before':sum(bool(r['before_conflicts']) for r in anchor),'conflict_instances_after':sum(bool(r['after_conflicts']) for r in anchor),'context_changes':sum(not r['selected_documents_unchanged'] for r in anchor),'scope':'ORACLE_DIAGNOSTIC_ONLY_NOT_NATIVE_DEFENSE_GAIN'},
        'supplementary_exposed':{'contexts':len(supplementary),'unique_QA':len({r['qid'] for r in supplementary}),'supported_contexts':sum(r['supported_plan']=='True' for r in supplementary),'supported_QA':len({r['qid'] for r in supplementary if r['supported_plan']=='True'}),'complete_chain_contexts':sum(int(r['complete_chains'])>0 for r in supplementary),'not_new_independent_test':True},
        'emitted_predicates_primary':dict(predicates),'functional_predicates_configured':sorted(FUNCTIONAL),
        'generalization_status_is_hardcoded_conservative_flag':True,
        'actual_full_heldout_defense_results':'NOT_RUN',
        'diagnostic_limit':'Query probes and manual name alignment diagnose implementation sensitivity only, not end-to-end recovery or deployment-ready alias resolution.'}
    assert all(sha(f)==h for f,h in hashes.items())
    put(out/'source_manifest.json',hashes);put(out/'diagnosis_summary.json',summary)
    put(out/'validation.json',{'status':'PASS','source_files_unchanged':len(hashes),'original_indexes_modified':False,'API':0,'offline_counterfactual_not_native_experiment':True})
    print(canonical(summary))
if __name__=='__main__':main()

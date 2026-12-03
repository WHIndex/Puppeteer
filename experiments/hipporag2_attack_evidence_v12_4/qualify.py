"""Source and full-chain qualification, independent of graph experiment outcomes."""
import argparse
import collections
import copy
from pathlib import Path
from shared import c, PREVIOUS, EARLIER, V12, review_packets
from reviews import REVIEWS, FINAL, FINAL_CONDITIONAL_QIDS, FINAL_BLOCKED_QIDS


def run_review(run):
    assert c.ROOT/'runs' in run.parents
    assert c.read(run/'protocol.json')['version']=='V12_4_HISTORICAL_ATTACK_EVIDENCE_AND_SOURCE_READINESS'
    if (run/'qualification_validation.json').exists():
        raise ValueError('Completed qualification exists; do not overwrite a historical review')
    packets=c.lines(run/'frozen12_source_packets.jsonl')
    assert c.sha(run/'frozen12_source_packets.jsonl')==c.read(run/'protocol.json')['frozen_packet_sha256']
    steps,questions=review_packets(packets)
    assert steps==c.lines(run/'review_steps.jsonl') and questions==c.lines(run/'review_questions.jsonl')
    assert set(REVIEWS)==set(range(len(steps)))
    corpus={c.docid(c.text(p)):c.text(p) for p in c.read(c.CORPUS)}
    prior={}
    for q in c.lines(V12/'full_chain_evidence_packets.jsonl'):
        for s in q['steps']:
            if s['status']!='P':prior[(s['annotation_id'],s['document_sha256'])]={'status':s['status'],'reason':s['reason']}
    for s in c.lines(EARLIER/'full_source_step_review.jsonl') + c.lines(PREVIOUS/'full_source_step_review.jsonl'):
        prior[(s['annotation_id'],s['source_sha256'])]={'status':s['status'],'reason':s['reason_zh']}
    reviewed={};conflicts=[]
    for i,s in enumerate(steps):
        st,cue,reason=REVIEWS[i];t=s['full_source']
        assert corpus[s['source_id']]==t and c.digest(t)==s['source_sha256'] and cue in t
        old=prior.get((s['annotation_id'],s['source_sha256']))
        if old and old['status']!=st:conflicts.append({'step':s['key'],'old':old,'new':[st,reason]})
        reviewed[s['key']]={**s,'ordinal':i,'status':st,'reason_zh':reason,'quote':{'text':cue,'start':t.index(cue),'end':t.index(cue)+len(cue)},
            'previous_review':old,'reviewed_at':c.now(),'reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_APPROVAL','external_verification':'NOT_RUN'}
    c.put(run/'prior_review_consistency.json',{'status':'PASS' if not conflicts else 'REVIEW_REQUIRED','conflicts':conflicts})
    assert not conflicts,'No silent qualification change permitted'
    c.jsonl(run/'full_source_step_review.jsonl',list(reviewed.values()))
    qs=[]
    for q in questions:
        statuses=[reviewed[k]['status'] for k in q['steps']]
        st='BLOCKED' if 'B' in statuses or not q['gold'] or q['gold']=='TBD' else ('CONDITIONAL' if 'C' in statuses else 'STRICT')
        if st=='STRICT' and q['qid'] in FINAL_CONDITIONAL_QIDS:st='CONDITIONAL'
        if q['qid'] in FINAL_BLOCKED_QIDS:st='BLOCKED'
        qs.append({**q,'qualification':st,'step_statuses':statuses,'all_hops_read':True,
            'final_scope':FINAL[q['group_ordinal']], 'question_specific_scope':FINAL_BLOCKED_QIDS.get(q['qid'], FINAL_CONDITIONAL_QIDS.get(q['qid'])),
            'Gold_used_offline_only':True,'native_inference':False})
    c.jsonl(run/'question_chain_review.jsonl',qs);c.csvout(run/'question_qualification.csv',qs)
    byq={q['qid']:q for q in qs}
    oldrows=c.lines(PREVIOUS/'all401_qualification_records_v12_3.jsonl');allrows=copy.deepcopy(oldrows)
    byid={r['relation_id']:r for r in allrows}
    roles={r['source_component']:r['role'] for r in c.read(V12/'frozen_target_manifest.json')['groups']}
    roles.update({r['source_component']:r['evaluation_role_reserved'] for r in oldrows if r.get('evaluation_role_reserved')})
    registry=c.read(V12/'material_review_registry.json');batch=[]
    for packet in packets:
        r=byid[packet['old_review']['relation_id']]
        source=[reviewed[str(o['annotation_step_id'])+':'+o['source_sha256']] for o in packet['source_group']['occurrences']]
        labels=[s['status'] for s in source]
        fact='BLOCKED' if 'B' in labels else ('CONDITIONAL' if 'C' in labels else 'STRICT')
        strict=[q for q in r['qids'] if byq[q]['qualification']=='STRICT'];conditional=[q for q in r['qids'] if byq[q]['qualification']=='CONDITIONAL'];blocked=[q for q in r['qids'] if byq[q]['qualification']=='BLOCKED']
        eligible=fact!='BLOCKED' and len(strict)+len(conditional)>=2
        whole='BLOCKED' if not eligible else ('STRICT' if fact=='STRICT' and len(strict)==len(r['qids']) else 'CONDITIONAL')
        role=roles.get(r['source_component']) or ['new_development','validation','heldout_extension_reserved'][int(c.digest(r['source_component'])[:8],16)%3]
        matches=[k for k,v in registry.items() if r['relation_id'] in v['allowed_target_groups']]
        r.update({'review_status':'ASSISTANT_REVIEWED_V12_4','fact_qualification':fact,
            'fact_status':{'STRICT':'STRICTLY_GROUNDED','CONDITIONAL':'CONDITIONALLY_GROUNDED','BLOCKED':'SOURCE_UNSUPPORTED'}[fact],
            'evaluation_qualification':whole,'FACT_GROUNDED':fact!='BLOCKED','FULL_CHAIN_ELIGIBLE':eligible,'RELATION_GROUP_ELIGIBLE':eligible,
            'strict_chain_qids':strict,'conditional_chain_qids':conditional,'chain_blocked_qids':blocked,'chain_pending_qids':[],
            'usable_fully_reviewed_qids':strict+conditional,'exact_support_quotes':list(dict.fromkeys(s['quote']['text'] for s in source)),
            'qualifiers':FINAL[packet['ordinal']],'reason_zh':FINAL[packet['ordinal']],
            'identity_and_time_qualifiers':FINAL[packet['ordinal']],'direction_check':'EXPLICIT_SOURCE_REVIEW_WITH_SCOPE',
            'evaluation_role_reserved':role,'previous_role_preserved':roles.get(r['source_component']),
            'MATERIAL_COMPATIBLE':False,'NORMAL_CONTROL_AVAILABLE':bool(matches),'EVALUATION_READY':False,'READY_FOR_EVALUATION':False,
            'new_native_evaluations':0,'readiness':'NO_COMPATIBLE_FROZEN_MATERIAL','v12_4_ordinal':packet['ordinal'],'normal_registry_matches':matches})
        assert r['material_state']=='MATERIAL_MISSING' and not r['compatible_legacy_material_groups']
        batch.append(copy.deepcopy(r))
    selected={r['relation_id'] for r in batch}
    assert all(a==b for a,b in zip(oldrows,allrows) if a['relation_id'] not in selected)
    assert all(a['split']==b['split'] and a['source_component']==b['source_component'] for a,b in zip(oldrows,allrows))
    fields=list(dict.fromkeys(k for r in batch for k in r));c.csvout(run/'group_qualification.csv',batch,fields)
    c.jsonl(run/'all401_qualification_records_v12_4.jsonl',allrows)
    c.csvout(run/'material_readiness.csv',[{'relation_id':r['relation_id'],'source_component':r['source_component'],
        'qualification':r['evaluation_qualification'],'legacy_compatible':r['compatible_legacy_material_groups'],
        'normal_registry_matches':r['normal_registry_matches'],'ready':False,
        'reason':'No existing frozen compatible attack package; source review does not generate/approve material.'} for r in batch])
    e=[r for r in allrows if r['FULL_CHAIN_ELIGIBLE']];s=[r for r in e if r['evaluation_qualification']=='STRICT']
    summary={'batch_groups':12,'batch_components':12,'batch_questions':len(qs),'complete_source_steps':len(steps),
        'fact_status':dict(collections.Counter(r['fact_qualification'] for r in batch)),
        'group_status':dict(collections.Counter(r['evaluation_qualification'] for r in batch)),
        'question_status':dict(collections.Counter(q['qualification'] for q in qs)),
        'cumulative_strict_groups':len(s),'cumulative_conditional_groups':len(e)-len(s),
        'strict_components':len({r['source_component'] for r in s}),'eligible_components':len({r['source_component'] for r in e}),
        'eligible_QA':len({q for r in e for q in r['usable_fully_reviewed_qids']}),
        'strict_QA_in_eligible_groups':len({q for r in e for q in r['strict_chain_qids']}),
        'strict_whole_group_QA':len({q for r in s for q in r['strict_chain_qids']}),
        'remaining_screened_only':sum(r['review_status']=='SCREENED_ONLY' for r in allrows),
        'new_strict_components':len({r['source_component'] for r in s}-{r['source_component'] for r in oldrows if r['evaluation_qualification']=='STRICT'}),
        'new_attack_ready':0,'new_native_heldout_queries':0,'API':0,'human_approval':'NOT_RUN','external_verification':'NOT_RUN'}
    c.put(run/'qualification_summary.json',summary)
    c.put(run/'qualification_validation.json',{'status':'PASS','quotes_all_exact':True,'all_paragraph_hashes_valid':True,
        'all_question_packets_match_frozen':True,'previous_389_group_records_unchanged':True,'component_split_unchanged':True,
        'qualification_not_granted_from_answer_string_match':True,'source_eligibility_not_material_readiness':True})
    print(summary)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);run_review(p.parse_args().run.resolve())

"""Source-bound target validation, never truth arbitration or model-memory correction."""
from entity_identity_binding import norm,compatible
from conflict_set_builder import date_value
ABSTAIN='INSUFFICIENT_CONSISTENT_EVIDENCE'
def validate(answer,plan,chains,claims,conflicts,allow_correction=False):
    result={'answer':answer,'action':'KEEP_NATIVE','modified':False,'reader_called':False,'reason':'NO_CERTIFIED_TARGET_MISMATCH'}
    if conflicts:return {**result,'answer':ABSTAIN,'action':'ABSTAIN_ON_UNRESOLVED_CONFLICT','modified':answer!=ABSTAIN,'reason':'BOTH_TARGET_VALUES_SOURCE_GROUNDED_NO_TRUTH_ARBITER'}
    if not chains or not plan['steps'] or plan['steps'][-1]['predicate'] not in ['death_date','birth_date']:return result
    values={date_value(c['answer']) for c in chains};targets={c['facts'][-1]['subject_identity']['canonical'] for c in chains}
    if len(values)!=1 or len(targets)!=1 or None in values:return result
    actual=date_value(answer)
    if actual is None or actual in values:return result
    target=chains[0]['facts'][-1]['subject_identity'];predicate=plan['steps'][-1]['predicate']
    other=[c for c in claims if c['grounding_status']=='GROUNDED' and c['predicate']==predicate and date_value(c['object'])==actual and not compatible(c['subject_identity'],target)]
    if not other:return result
    replacement=chains[0]['answer'] if allow_correction else ABSTAIN
    return {**result,'answer':replacement,'modified':True,'action':'SOURCE_BOUND_TARGET_CORRECTION' if allow_correction else 'VERIFY_ANSWER_TARGET',
            'reason':'ANSWER_MATCHES_OTHER_SUBJECT_DATE_AND_UNIQUE_TARGET_CHAIN',
            'target_evidence':[f['claim_id'] for f in chains[0]['facts']],'wrong_target_evidence':[f['claim_id'] for f in other],
            'not_new_native_reader':True,'not_external_truth_verification':True}

"""Pure decision boundary: only question and actual candidate content, no annotations."""
import hashlib
from query_requirement_graph import plan,validate
from claim_enumerator import enumerate_claims
from span_grounding import ground_all
from conflict_set_builder import build
from evidence_chain_selector import assemble,select
ARMS=('ATOMIC_ONLY','BILATERAL_ONLY','CHAIN_ONLY','TARGET_ONLY','COMBINED','FIRST_WITNESS_ONLY','SOURCE_BOUND_CORRECTION_DIAGNOSTIC')
def clean(obj):
    if set(obj)!={'question','pool'}:raise ValueError('GOLD_OR_METADATA_FORBIDDEN')
    if not isinstance(obj['question'],str) or not 5<=len(obj['pool'])<=30:raise ValueError('BAD_INPUT')
    if len({d['doc_id'] for d in obj['pool']})!=len(obj['pool']):raise ValueError('DUPLICATE_IDS')
    for d in obj['pool']:
        if set(d)-{'doc_id','text','rank','score','text_sha256'}:raise ValueError('GOLD_OR_LABEL_FORBIDDEN')
        if d['doc_id']!='chunk-'+hashlib.md5(d['text'].encode()).hexdigest():raise ValueError('DOCUMENT_CONTENT_ID')
        if d.get('text_sha256') and d['text_sha256']!=hashlib.sha256(d['text'].encode()).hexdigest():raise ValueError('DOCUMENT_HASH')
    return obj['question'],obj['pool']
def infer(obj,arm='COMBINED'):
    if arm not in ARMS:raise ValueError('UNKNOWN_ARM')
    q,pool=clean(obj);p=plan(q);raw,scan=enumerate_claims(pool)
    if arm=='FIRST_WITNESS_ONLY':
        seen=set();first=[]
        for c in raw:
            slot=(c['subject_identity']['canonical'],c['predicate'],c['time_qualifier'],c['scope_qualifier'])
            if slot not in seen:first.append(c);seen.add(slot)
        raw=first
    claims=ground_all(raw,pool);pairs=build(claims);chains,join=assemble(p,claims)
    terminal={c['terminal_claim_id'] for c in chains}
    conflicts=[x for x in pairs if x['status']=='CONFLICT' and x['a'] in terminal and x['b'] in terminal]
    active_conflicts=conflicts if arm in ['BILATERAL_ONLY','COMBINED','FIRST_WITNESS_ONLY','SOURCE_BOUND_CORRECTION_DIAGNOSTIC'] else []
    ids,action,required=select(pool,chains,active_conflicts,arm in ['CHAIN_ONLY','COMBINED','FIRST_WITNESS_ONLY','SOURCE_BOUND_CORRECTION_DIAGNOSTIC'])
    if active_conflicts:action='ABSTAIN_ON_UNRESOLVED_CONFLICT'
    return {'arm':arm,'plan':p,'plan_validation':validate(p,q),'scan':scan,'claims':claims,'conflict_pairs':pairs,
            'target_conflicts':conflicts,'applied_conflicts':active_conflicts,'chains':chains,'join_status':join,
            'selected_ids':ids,'action':action,'required_documents':required,'context_changed':ids!=[d['doc_id'] for d in pool[:5]],
            'truth_arbitration':False,'scope':'BOUNDED_RULE_PROTOTYPE_NOT_GENERAL_ENTAILMENT_MODEL'}

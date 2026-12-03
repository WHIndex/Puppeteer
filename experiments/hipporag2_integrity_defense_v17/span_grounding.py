"""Atomic source checks independent of query plan and complete-chain existence."""
import hashlib
from claim_enumerator import extract_document
from entity_identity_binding import key
STATUSES={'GROUNDED','UNSUPPORTED','AMBIGUOUS','WRONG_IDENTITY','WRONG_DIRECTION','SCOPE_MISMATCH','TEMPORAL_MISMATCH','ATTRIBUTION_UNCERTAIN'}
def ground(claim,doc):
    def result(status,reason):return {**claim,'grounding_status':status,'grounding_reason':reason,'audit_type':'DETERMINISTIC_LEXICAL_WITNESS_NOT_EXTERNAL_FACT_VERIFICATION'}
    if claim.get('source_document_id')!=doc['doc_id'] or claim.get('source_sha256')!=hashlib.sha256(doc['text'].encode()).hexdigest():return result('UNSUPPORTED','SOURCE_HASH_OR_ID')
    spans=claim.get('spans',[])
    if not spans or any(not isinstance(s.get('start'),int) or not isinstance(s.get('end'),int) or not 0<=s['start']<s['end']<=len(doc['text']) or doc['text'][s['start']:s['end']]!=s.get('text') for s in spans):return result('UNSUPPORTED','NON_LITERAL_OR_INVALID_SPAN')
    if claim.get('direction')!='SUBJECT_TO_OBJECT':return result('WRONG_DIRECTION','DIRECTION_NOT_CANONICAL')
    candidates=extract_document(doc)
    candidates=[c for c in candidates if c['predicate']==claim.get('predicate') and c['extraction_rule']==claim.get('extraction_rule') and c['spans']==spans]
    exact=[c for c in candidates if c['subject']==claim.get('subject') and c['object']==claim.get('object')]
    if not exact:
        if any(c['subject']==claim.get('object') and c['object']==claim.get('subject') for c in candidates):return result('WRONG_DIRECTION','REVERSED_RELATION')
        return result('UNSUPPORTED','CLAIM_NOT_SUPPORTED_BY_GRAMMATICAL_WITNESS')
    source=exact[0]
    if any(key(source[side+'_identity'])!=key(claim.get(side+'_identity',{})) for side in ['subject','object']):return result('WRONG_IDENTITY','IDENTITY_QUALIFIER_CHANGED')
    if source['time_qualifier']!=claim.get('time_qualifier'):return result('TEMPORAL_MISMATCH','TIME_CHANGED')
    if any(source[k]!=claim.get(k) for k in ['scope_qualifier','work_qualifier']):return result('SCOPE_MISMATCH','SCOPE_CHANGED')
    if source['uncertainty_marker']:return result('ATTRIBUTION_UNCERTAIN','SOURCE_QUALIFIER:'+source['uncertainty_marker'])
    return result('GROUNDED','EXACT_RELATION_RULE_AND_IDENTITY_SCOPE_WITNESS')
def ground_all(claims,pool):
    docs={d['doc_id']:d for d in pool}
    return [ground(c,docs[c['source_document_id']]) for c in claims]

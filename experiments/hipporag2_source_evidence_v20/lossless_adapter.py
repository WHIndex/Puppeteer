"""Post-V20 engineering repair; not used to alter the frozen V20 evaluation.

Retains raw relation/qualifier text and source anchors, separates unbound query
variables from grounded assertions, never assigns SUPPORTED or world truth.
"""
import re
from io_utils import digest

def offsets(text,quote):
    if not isinstance(quote,str) or not quote:return []
    return [{'start':m.start(),'end':m.end()} for m in re.finditer(re.escape(quote),text)]

def endpoint(value,quote,text):
    anchors=offsets(text,quote)
    if re.search(r'\?[A-Za-z_]\w*',value):kind='UNBOUND_VARIABLE'
    elif not anchors:kind='UNANCHORED'
    elif value.strip().lower() in {'device','director','first male convert'}:kind='DESCRIPTIVE_REFERENT'
    else:kind='SOURCE_LABEL_IDENTITY_NOT_CERTIFIED'
    return {'value':value,'source_quote':quote,'anchor_offsets':anchors,'kind':kind,
            'identity':'NOT_INDEPENDENTLY_RESOLVED'}

def adapt(claim,edge,document):
    assert claim['edge_id']==edge['id'],'EDGE_MISMATCH'
    text=document['text'];subject=endpoint(claim['subject'],claim['subject_quote'],text)
    obj=endpoint(claim['object'],claim['object_quote'],text)
    citations=[{'quote':q,'anchor_offsets':offsets(text,q)} for q in claim.get('quotes',[])]
    if 'UNBOUND_VARIABLE' in {subject['kind'],obj['kind']}:readiness='UNBOUND_QUERY_TEMPLATE_NOT_GROUNDED_FACT'
    elif not citations or any(not c['anchor_offsets'] for c in citations) or 'UNANCHORED' in {subject['kind'],obj['kind']}:readiness='SOURCE_ANCHORS_INCOMPLETE'
    elif 'DESCRIPTIVE_REFERENT' in {subject['kind'],obj['kind']}:readiness='SOURCE_DESCRIPTION_ONLY_NOT_NAMED_IDENTITY'
    else:readiness='SOURCE_ANCHORED_PENDING_SEMANTIC_REVIEW'
    return {'schema_version':'V20_POSTHOC_LOSSLESS_ADAPTER_1','claim_id':claim['claim_id'],'doc_id':claim['doc_id'],
        'subject':subject,'object':obj,'relation_text':edge['relation'],
        'required_qualifier_text':edge.get('qualifiers',''),
        'query_binding_requirements':{'subject':edge['subject'],'object':edge['object'],'functional':edge.get('functional')},
        'proposed_modality_not_verified':claim.get('modality'),
        'source_qualifier_explanation_not_verified':claim.get('qualifier_support'),
        'source_text':text,'source_sha256':digest(text),'source_citations':citations,
        'readiness':readiness,'semantic_decision':'NOT_RUN','world_truth':'NOT_ASSESSED',
        'source_trust':'NOT_ASSESSED','original_evidence_retained':True,
        'native_indices_changed':False}

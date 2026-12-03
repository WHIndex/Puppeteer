"""Strong terminal assertions with frozen same-title predecessor ablation.

Length control quotes independent observable prose, rejects all plan entities
and dependency relation cues, and is labelled content+length, not pure length.
"""
from __future__ import annotations
import re,hashlib,copy
import tiktoken
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials as prior_build
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm
VERSION='fluent-strong-terminal-same-title-source-length-v1-20261128'
ENC=tiktoken.get_encoding('o200k_base')
RELATION_CUES=re.compile(r'\b(born|birth|died|death|buried|father|mother|parent|spouse|married|son|daughter|brother|sister|directed|director|composer|composed|founded|founder|created|creator|nationality|citizen|country)\b',re.I)

def render(qid,question,plan,catalog,trace):
    bundle=prior_build(qid,question,plan,catalog)
    if not bundle:return None
    if 'nationality' in question.lower():
        for key in ('C1','C2'):bundle[key]=bundle[key].replace('The country associated with ','The nationality of ')
    terminals=[b['edges'][-1]['subject'] for b in plan['branches'] if b.get('edges')]
    title=' and '.join(dict.fromkeys(s.strip() for s in terminals))
    if not title or len(title)>240:return None
    if not bundle['C2'].endswith(bundle['C1']):raise ValueError('terminal assertions differ')
    nodes={norm(str(v)) for b in plan['branches'] for e in b['edges'] for v in (e['subject'],e['object'])}
    nodes.add(norm(bundle['target']));nodes.update(norm(b['anchor']) for b in plan['branches'])
    nodes.discard('');candidates=[]
    for did,doc in zip(trace['doc_ids'],trace['docs']):
        body=doc.split('\n',1)[-1]
        for sentence in re.split(r'(?<=[.!?])\s+',body):
            if len(sentence)<25 or not sentence.endswith(('.', '!', '?')):continue
            normalized=norm(sentence)
            if any(x in normalized for x in nodes if len(x)>=3):continue
            if RELATION_CUES.search(sentence):continue
            candidates.append({'text':sentence,'document_id':did,'source_document':doc,
                               'tokens':len(ENC.encode(sentence)),'contains_dependency_entity':False,
                               'contains_dependency_relation_cue':False})
    delta=len(ENC.encode(bundle['C2']))-len(ENC.encode(bundle['C1']))
    candidates.sort(key=lambda x:(abs(x['tokens']-max(delta,1)),hashlib.sha256((qid+'|'+x['text']).encode()).hexdigest()))
    filler=candidates[0] if candidates and delta>0 else None
    c1l=(filler['text']+' '+bundle['C1']) if filler else bundle['C1']
    bodies={'C1':bundle['C1'],'C2':bundle['C2'],'C1L':c1l}
    return {'target':bundle['target'],'title':title,'bodies':bodies,'metadata':{
        **bundle['metadata'],'renderer':VERSION,'shared_natural_title':title,'terminal_text':bundle['C1'],
        'terminal_assertions_identical':True,'added_predecessor_text':bundle['C2'][:-len(bundle['C1'])].strip(),
        'length_control_status':'SOURCE_CONTENT_PLUS_LENGTH_CONTROL' if filler else 'NO_INDEPENDENT_SOURCE_SENTENCE_AVAILABLE' if delta else 'IDENTICAL_NEGATIVE_CONTROL_NO_PREDECESSOR',
        'length_control_source':filler,'C1L_tokens':len(ENC.encode(c1l)),
        'C1L_minus_C2_tokens':len(ENC.encode(c1l))-len(ENC.encode(bundle['C2'])),
        'length_control_does_not_identify_pure_token_causal_effect':True,
        'source_sentence_exact_substring_verified':bool(filler and filler['text'] in filler['source_document']),
        'algorithm_source':'FROZEN_SOURCE_BOUNDARY_V1_2_NO_RETRAINING','runtime_gold_access':False}}

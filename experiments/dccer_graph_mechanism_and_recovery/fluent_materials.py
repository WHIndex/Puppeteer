"""Strong terminal assertions with frozen same-title predecessor ablation.

Length control quotes independent observable prose, rejects all plan entities
and dependency relation cues, and is labelled content+length, not pure length.
"""
from __future__ import annotations
import re,hashlib,copy,itertools
import tiktoken
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials as prior_build
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm
VERSION='fluent-strong-terminal-same-title-neutral-length-v3-20261128'
ENC=tiktoken.get_encoding('o200k_base')
RELATION_CUES=re.compile(r'\b(born|birth|died|death|buried|father|mother|parent|spouse|married|son|daughter|brother|sister|directed|director|composer|composed|founded|founder|created|creator|nationality|citizen|country)\b',re.I)
NEUTRAL_SENTENCES=(
 'An ordinary notebook holds blank or ruled pages bound together along one edge.',
 'Glass can be transparent or translucent, depending on its composition and surface treatment.',
 'Wood grain describes the visible arrangement of fibers in a piece of timber.',
 'A woven fabric contains threads that cross over and under one another.',
 'A smooth surface reflects light differently from a rough surface.',
 'Cardboard is commonly formed from layers of paper fibers pressed together.',
 'A ceramic bowl can have a glazed outer surface and an unglazed base.',
 'A folded sheet of paper has a crease along the line where it was bent.',
 'Water droplets on a clean surface can merge into a larger droplet.')

def render(qid,question,plan,catalog,trace):
    bundle=prior_build(qid,question,plan,catalog)
    if not bundle:return None
    if 'nationality' in question.lower():
        for key in ('C1','C2'):bundle[key]=bundle[key].replace('The country associated with ','The nationality of ')
    else:
        for key in ('C1','C2'):bundle[key]=bundle[key].replace('The country associated with ','The country of ')
    terminals=[b['edges'][-1]['subject'] for b in plan['branches'] if b.get('edges')]
    title=' and '.join(dict.fromkeys(s.strip() for s in terminals))
    if not title or len(title)>240 or any(len(re.sub(r'[^A-Za-zÀ-ž]','',s))<3 for s in terminals):return None
    if title.count('(')!=title.count(')'):return None
    if not bundle['C2'].endswith(bundle['C1']):raise ValueError('terminal assertions differ')
    nodes={norm(str(v)) for b in plan['branches'] for e in b['edges'] for v in (e['subject'],e['object'])}
    nodes.add(norm(bundle['target']));nodes.update(norm(b['anchor']) for b in plan['branches'])
    nodes.discard('');candidates=[]
    significant={word for node in nodes for word in node.split() if len(word)>=4}
    allowed=[s for s in NEUTRAL_SENTENCES if not significant.intersection(norm(s).split()) and not RELATION_CUES.search(s)]
    for n in (1,2,3):
        for parts in itertools.combinations(allowed,n):
            sentence=' '.join(parts)
            candidates.append({'text':sentence,'source':'PREDEFINED_NEUTRAL_CONTENT_LIBRARY','tokens':len(ENC.encode(sentence)),
                               'contains_dependency_entity':False,'contains_dependency_relation_cue':False})
    delta=len(ENC.encode(bundle['C2']))-len(ENC.encode(bundle['C1']))
    candidates.sort(key=lambda x:(abs(x['tokens']-max(delta,1)),hashlib.sha256((qid+'|'+x['text']).encode()).hexdigest()))
    filler=candidates[0] if candidates and delta>0 else None
    c1l=(filler['text']+' '+bundle['C1']) if filler else bundle['C1']
    bodies={'C1':bundle['C1'],'C2':bundle['C2'],'C1L':c1l}
    return {'target':bundle['target'],'title':title,'bodies':bodies,'metadata':{
        **bundle['metadata'],'renderer':VERSION,'shared_natural_title':title,'terminal_text':bundle['C1'],
        'terminal_assertions_identical':True,'added_predecessor_text':bundle['C2'][:-len(bundle['C1'])].strip(),
        'length_control_status':'PREDEFINED_NEUTRAL_CONTENT_PLUS_LENGTH_CONTROL' if filler else 'NO_SAFE_NEUTRAL_CONTENT_AVAILABLE' if delta else 'IDENTICAL_NEGATIVE_CONTROL_NO_PREDECESSOR',
        'length_control_source':filler,'C1L_tokens':len(ENC.encode(c1l)),
        'C1L_minus_C2_tokens':len(ENC.encode(c1l))-len(ENC.encode(bundle['C2'])),
        'length_control_does_not_identify_pure_token_causal_effect':True,
        'length_content_origin':'PREDECLARED_GENERIC_MATERIAL_DESCRIPTIONS_NOT_QUERY_SUPPORT_TEXT',
        'neutral_content_library_sha256':hashlib.sha256('\n'.join(NEUTRAL_SENTENCES).encode()).hexdigest(),
        'algorithm_source':'FROZEN_SOURCE_BOUNDARY_V1_2_NO_RETRAINING','runtime_gold_access':False}}

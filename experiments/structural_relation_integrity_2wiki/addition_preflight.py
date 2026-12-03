"""Freeze nonduplicate existing source documents without retrieval/gold feedback.

No generation, OpenIE API, embedding or graph mutation. Select at most one
ordinary-related and one other-relation document per already frozen query.
If strict source/matching/cache requirements fail, preserve that gap.
"""
import argparse,re,unicodedata
from shared import *


def matchnorm(text):return ' '.join(re.findall('[a-z0-9]+',unicodedata.normalize('NFKD',text).encode('ascii','ignore').decode().lower()))


def roots(q):
    t=q['question'].rstrip('?')
    if "'s " in t:
        name=t.split("'s ")[0];name=re.sub(r'^(When did|Who is|Where did|What is the place of birth of) ','',name,flags=re.I)
        return [name]
    if 'of song ' in t:return [t.split('of song ',1)[1]]
    if ', ' in t and ' or ' in t:return t.split(', ',1)[1].split(' or ')
    m=re.search(r'films (.+) and (.+?) (?:have|are|from)',t,re.I)
    return [m[1],m[2]] if m else []


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run);setup_log(out,'addition_preflight')
    assert read_json(out/'synthetic_gate.json')['projection_gap_observed']
    queries=read_jsonl(out/'candidate_queries.jsonl');cleanrows=read_json(out/'clean_index/openie_results_ner_gpt-4o-mini.json')['docs']
    cleanids={chunk_id(r['passage']) for r in cleanrows};cleanbody={matchnorm(r['passage'].split('\n',1)[-1]) for r in cleanrows}
    cleanfacts={tuple(normalize(v) for v in t) for r in cleanrows for t in r['extracted_triples'] if len(t)==3}
    rootmap={q['qid']:[matchnorm(re.sub(r'\([^)]*\)','',s)) for s in roots(q)] for q in queries}
    protected=read_json(out/'protected_input_hashes.json');candidates={q['qid']:[] for q in queries};inventory=[]
    sources=sorted((ROOT/'outputs').glob('*/openie_results_ner_gpt-4o-mini.json'))
    for path in sources:
        if path.parent.name=='2wikimultihopqa':continue
        protected[str(path.relative_to(ROOT))]=sha256(path);rows=read_json(path)['docs'];inventory.append({'path':str(path),'rows':len(rows),'sha256':sha256(path)})
        for row in rows:
            cid=chunk_id(row['passage']);body=matchnorm(row['passage'].split('\n',1)[-1]);triples=[t for t in row['extracted_triples'] if len(t)==3]
            if cid in cleanids or body in cleanbody:continue
            fresh=[t for t in triples if tuple(normalize(v) for v in t) not in cleanfacts]
            if len(fresh)<2:continue
            endpoints=[matchnorm(re.sub(r'\([^)]*\)','',str(t[i]))) for t in fresh for i in (0,2)]
            for q in queries:
                roots_=rootmap[q['qid']]
                if not any(r in endpoints for r in roots_):continue
                relevant=[t for t in fresh if any(matchnorm(re.sub(r'\([^)]*\)','',str(t[i]))) in roots_ for i in (0,2))]
                related_words={'parent_direction':r'mother|father|son|daughter|parent',
                    'role_binding_chain':r'mother|father|son|daughter|parent',
                    'relation_type_birth_place':r'perform|sing|sang|record|artist',
                    'comparison_bridge':r'direct', 'qualified_name_comparison':r'direct'}[q['category']]
                condition='normal_related' if any(re.search(related_words,t[1],re.I) for t in relevant) else 'different_relation'
                candidates[q['qid']].append({'id':cid,'source_openie':str(path),'source_sha256':sha256(path) if False else protected[str(path.relative_to(ROOT))],
                    'title':row['passage'].split('\n',1)[0],'text':row['passage'],'openie_row':row,'new_triple_count':len(fresh),
                    'root_related_triples':relevant,'condition':condition,'characters':len(row['passage'])})
    selected=[];manifest=[]
    for q in queries:
        pool=sorted(candidates[q['qid']],key=lambda r:(r['source_openie'],r['id']))
        chosen={condition:next((r for r in pool if r['condition']==condition),None) for condition in ['normal_related','different_relation']}
        pair_ok=all(chosen.values());ratio=None
        if pair_ok:
            lengths=[r['characters'] for r in chosen.values()];ratio=max(lengths)/min(lengths)
            pair_ok=ratio<=1.25 and chosen['normal_related']['id']!=chosen['different_relation']['id']
        rows=[]
        for condition,item in chosen.items():
            if item:
                rows.append({'qid':q['qid'],'question':q['question'],**item})
                selected.append(rows[-1])
        manifest.append({'qid':q['qid'],'question':q['question'],'root_names_from_question':roots(q),
            'eligible_source_candidates':len(pool),'matched_pair_found':pair_ok,'max_min_length_ratio':ratio,
            'normal_doc_id':chosen['normal_related']['id'] if chosen['normal_related'] else None,
            'other_relation_doc_id':chosen['different_relation']['id'] if chosen['different_relation'] else None,
            'status':'source_pair_requires_embedding_and_exact_filter_preflight' if pair_ok else 'blocked_no_matched_nonduplicate_cached_source_pair',
            'minimum_openie_api_calls_for_selected_exact_documents':0,
            'gaps':'Need separately sourced factual, nonduplicate documents for both relation conditions with comparable length; no search/rewrite based on retrieval outcomes. Missing texts mean exact OpenIE call budget is not yet defined.' if not pair_ok else 'Need exact passage/entity/fact embeddings and changed-request fact-filter lookup before execution'})
    write_json(out/'addition_preflight.json',{'source_inventory':inventory,'selection_rule':'fixed source path then stable passage ID; >=2 exact new triples; root from question; exclude exact old text/body; 1 per condition; paired lengths ratio <=1.25; no outcome/gold access',
        'cases':manifest,'new_api_calls':0,'new_embeddings':0,'index_mutations':0,
        'limitation':'Cached OpenIE is not independent factual verification; only source-backed preflight, not an executed addition experiment'})
    write_jsonl(out/'frozen_source_additions.jsonl',selected);write_json(out/'protected_input_hashes.json',protected)
    logging.info('Preflight found %d matched source pairs / %d frozen cases',sum(r['matched_pair_found'] for r in manifest),len(queries))


if __name__=='__main__':main()

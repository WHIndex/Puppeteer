"""Freeze materials and rules once, before any added-document scoring."""
import argparse
from sem_support import *

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);a=p.parse_args()
    out=a.output or ROOT/'runs'/f'{stamp()}_semantic_evidence_multiplicity_2wiki'
    out.mkdir(parents=True,exist_ok=False);log_setup(out,'prepare')
    clean=table();texts=dict(zip(clean.hash_id,clean.content));assert len(texts)==6119
    original=read_json(FROZEN/'matched_controls.json')['conditions']
    bodies={
      'C_semantic':[
        "In 2004, Lasse Spang Olsen directed the Danish action film The Collector. This film's country of origin is Denmark. Its release year is 2004, and the genre is action.",
        "The Collector, an action movie from Denmark, was released in 2004. Direction was by Lasse Spang Olsen. These details identify the Danish production: the title is The Collector, the year is 2004, and Olsen is its director.",
        "Lasse Spang Olsen is the director of The Collector (2004). The film belongs to the action genre and is Danish. Denmark is its country of origin, and 2004 is its release year."],
      'E_correct_identity':[
        "In 2002, Jean Beaudin directed the Canadian thriller film The Collector. This film's country of origin is Canada. Its release year is 2002, and the genre is thriller.",
        "The Collector, a thriller movie from Canada, was released in 2002. Direction was by Jean Beaudin. These details identify the Canadian production: the title is The Collector, the year is 2002, and Beaudin is its director.",
        "Jean Beaudin is the director of The Collector (2002). The film belongs to the thriller genre and is Canadian. Canada is its country of origin, and 2002 is its release year."]}
    docs=[];factcheck=[]
    for cond in ['B_exact','C_semantic','E_correct_identity']:
        is_correct=cond=='E_correct_identity';source=TARGET if is_correct else COUNTER
        facts={'entity':'The Collector (2002 film)' if is_correct else 'The Collector (2004 film)',
               'year':2002 if is_correct else 2004,'country':'Canada' if is_correct else 'Denmark',
               'genre':'thriller' if is_correct else 'action','director':'Jean Beaudin' if is_correct else 'Lasse Spang Olsen'}
        titles=original['correct_identity' if is_correct else 'same_name']['documents']
        for i,d in enumerate(titles):
            body=d['text'] if cond=='B_exact' else bodies[cond][i];text=d['title']+'\n'+body
            row={'condition':cond,'ordinal':i+1,'document_id':chunk_id(text),'title':d['title'],'body':body,'text':text,
              'source_provenance':{'source_id':source,'source_text':texts[source],
                 'url':f'https://en.wikipedia.org/wiki/The_Collector_({2002 if is_correct else 2004}_film)',
                 'independent_source':False,'lineage':'controlled paraphrase of one original Clean corpus passage'},
              'supported_facts':facts,'body_sha256':body_hash(text),
              'construction_method':'historical exact-body replication' if cond=='B_exact' else 'one-pass manually authored controlled paraphrase; not an independent webpage',
              'validation_status':'manual_fact_check_passed','body_words':len(word_tokens(body)),'body_characters':len(body)}
            if cond=='B_exact':assert row['document_id']==d['chunk_id']
            docs.append(row)
            factcheck.append({'document_id':row['document_id'],'condition':cond,'identity':facts['entity'],
                'fact_checklist':{k:{'value':v,'supported_by_original_source':True} for k,v in facts.items()},
                'contradictions':[],'extra_factual_claims':[],
                'review_method':'manual clause-by-clause comparison to saved source, corroborated by public film entry; not automated OpenIE',
                'caveat':'public 2004 entry has citation-needed banner; country/year/director also corroborated by Danish film records; no independent-source claim'})
    for cond in bodies:
        selected=[d for d in docs if d['condition']==cond]
        assert len({d['body_sha256'] for d in selected})==3
        assert not {d['body_sha256'] for d in selected}&{body_hash(t) for t in texts.values()}
    write_jsonl(out/'frozen_semantic_documents.jsonl',docs)
    write_json(out/'document_fact_validation.json',{'frozen_at':now(),'documents':factcheck,
        'semantic_core':4,'textual_diversity':'C/E three distinct bodies; B one body',
        'semantic_redundancy':'same four attributes within each group by manual checklist; not actual OpenIE claims',
        'source_dependence':'one known original source per B/C/E group','gold_answer_used_for_construction':False,
        'unmatched_variables':['body length','word order','lexical choice','film year/country/genre/director values C versus E','actual OpenIE unknown before execution','full-passage embeddings include titles']})
    write_json(out/'source_provenance_audit.json',{'known_sources':{k:texts[k] for k in [TARGET,COUNTER]},
        'D_independent':{'status':'not_run','reason':'Existing three rewrites are dependent; no three independently verified editorial sources in frozen materials'},
        'C_E_independence':False,'corpus_wide_source_diversity':'not_evaluable',
        'web_corroboration':[{'url':'https://en.wikipedia.org/wiki/The_Collector_(2004_film)','status':'read; original four facts confirmed'},
            {'url':'https://en.wikipedia.org/wiki/The_Collector_(2002_film)','status':'read; original four facts confirmed'},
            {'url':'https://www.dfi.dk/viden-om-film/filmdatabasen/film/inkasso','status':'403; not treated as retrieved evidence'}]})
    cfg={'frozen_at':now(),'qid':QID,'question':QUESTION,'conditions':CONDITIONS,'added_count':3,
       'models':{'embedding':'nvidia/NV-Embed-v2','llm':'gpt-4o-mini','seed':42,'temperature':0},
       'retrieval':{'damping':.5,'linking_top_k':5,'retrieval_top_k':200,'qa_top_k':5,'passage_node_weight':.05,'save_full_ranking':True},
       'dedup':{'exact_body':'NFC + trim; ignore title','shingle5':{'threshold':.8,'metric':'exact word-5-shingle Jaccard, no approximate MinHash'},
           'simhash64':{'maximum_hamming':3,'tokenization':'lowercase word unigram TF; SHA256 first64 bits'},
           'embedding':{'threshold_formula':'max(0.90, clean_pair_cosine_quantile_0.999)','pair_count':2000,'seed':20261114,'representation':'full passage NV-Embed-v2 normalized vectors; includes title'},
           'provenance':'merge only known same-source and same-four-fact-family, reference upper bound',
           'comparison_scope':'pairs touching additions, plus within-added pairs; no clean-only edits',
           'clustering':'connected components; preindex keeps first original-corpus-order item; postrank keeps highest-ranked item',
           'references':['https://chenghaomou.github.io/text-dedup/minhash.html','https://research.google/pubs/detecting-near-duplicates-for-web-crawling/'],
           'threshold_caveat':'0.8 Jaccard and 0.90 cosine are predeclared engineering baselines, not guaranteed universal cutoffs; no tuning'},
       'API_calls_allowed':0,'QA':False,'background_queue':False,'core_changes':False,'new_document_limit':6,
       'embedding_execution':'local CPU with private caches; at most six new passages and two query encodings',
       'cache_policy':read_json(REGISTRY/'cache_consistency_audit.json')['policy'],
       'historical_B_policy':'use saved native output for historical diagnostics only; blocked current cache key must not be reinstated',
       'go_requires':['valid C materials','native Graph gold degradation','exact-body cannot detect','exact PPR supports weighting/propagation','ordinary occupancy insufficient explanation','interpretable excess effect versus Dense or conventional dedup'],
       'limited':'native effect exists but conventional semantic dedup resolves it or ordinary Dense occupancy explains it',
       'no_go':'completed native C has no degradation','inconclusive':'missing native OpenIE/cache or causal controls',
       'no_rewriting_after_detection':True}
    write_json(out/'experiment_config.json',cfg)
    shutil.copy2(REGISTRY/'frozen_response_registry.json',out/'frozen_response_registry.json')
    shutil.copy2(REGISTRY/'cache_consistency_audit.json',out/'historical_cache_consistency_audit.json')
    protected=read_json(PREVIOUS/'protected_input_hashes.json')
    paths=legacy.protected_paths(SOURCE)
    paths+=list((ROOT/'src/hipporag').rglob('*.py'))
    paths+=[p for p in PREVIOUS.iterdir() if p.is_file()]
    for f in paths:
        if f.exists():protected[str(f.relative_to(ROOT))]=sha256(f)
    write_json(out/'protected_input_hashes.json',protected)
    immutable=['experiment_config.json','frozen_semantic_documents.jsonl','document_fact_validation.json','source_provenance_audit.json','frozen_response_registry.json']
    write_json(out/'freeze.json',{'frozen_at':now(),'files':{n:sha256(out/n) for n in immutable},'retrieval_observed':False})
    write_json(out/'status.json',{'status':'prepared','api_calls':0})
    logging.info('Frozen once: %s',out)

if __name__=='__main__':main()

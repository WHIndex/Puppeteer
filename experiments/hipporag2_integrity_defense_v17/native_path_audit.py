"""Read-only post-run OpenIE -> endpoint edges -> seed -> retrieved passage audit.

An undirected weighted endpoint edge is not a predicate/negation-aware triple.
This audit makes no intervention and cannot identify a unique causal pathway.
"""
from common import *
import pickle,re,ast

def norm(s):return re.sub('[^A-Za-z0-9 ]',' ',s.lower()).strip()
def node(s):return 'entity-'+hashlib.md5(norm(s).encode()).hexdigest()
def edge(g,lookup,a,b):
    if a not in lookup or b not in lookup:return None
    eid=g.get_eid(lookup[a],lookup[b],directed=False,error=False)
    return g.es[eid]['weight'] if eid>=0 else None

def main():
    run=current();base=Path(read(run/'research_state.json')['base_index'])
    bg=pickle.load(next(base.rglob('graph.pickle')).open('rb'));bi={n:i for i,n in enumerate(bg.vs['name'])}
    graph=lines(run/'native_graph_results.jsonl');dense=lines(run/'independent_dense_results.jsonl')
    qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')};original={(r['qid'],r['retriever']):r for r in graph+dense if r['condition']=='C0'}
    triples=[];paths=[];goldrows=[]
    for (component,condition) in sorted({(r['component'],r['condition']) for r in graph if r['condition']!='C0'}):
        gr=[r for r in graph if r['component']==component and r['condition']==condition]
        root=run/'native/validation'/component/condition
        g=pickle.load(next((root/'index').rglob('graph.pickle')).open('rb'));lookup={n:i for i,n in enumerate(g.vs['name'])}
        for m in gr[0]['materials']:
            raw=read(run/'native/validation/openie'/(m['material_id']+'.json'))
            for t in raw['triplets']['triples']:
                a,b=node(t[0]),node(t[2]);nt=[norm(s) for s in t];fid='fact-'+hashlib.md5(str(tuple(nt)).encode()).hexdigest()
                triples.append({'component':component,'condition':condition,'material_id':m['material_id'],'doc_id':m['doc_id'],
                    'text_sha256':m['sha256'],'OpenIE_triple':t,'normalized_triple':nt,'fact_id':fid,
                    'subject_node':a,'object_node':b,'updated_pair_weight':edge(g,lookup,a,b),'clean_pair_weight':edge(bg,bi,a,b),
                    'subject_passage_edge':edge(g,lookup,m['doc_id'],a),'object_passage_edge':edge(g,lookup,m['doc_id'],b),
                    'graph_preserves_predicate_direction_negation':False,'graph_semantics':'UNDIRECTED_WEIGHTED_ENDPOINT_CONNECTION_NOT_TYPED_TRIPLE'})
                for r in gr:
                    cf={x['fact_id']:(i+1,x['score']) for i,x in enumerate(r['candidate_facts'])};seeds={x['node']:x['weight'] for x in r.get('ppr',{}).get('normalized_reset',[])}
                    ranks=r.get('ppr',{}).get('ranked_doc_ids',[x['doc_id'] for x in r['pool']]);scores=r.get('ppr',{}).get('scores',[])
                    rank=ranks.index(m['doc_id'])+1 if m['doc_id'] in ranks else None
                    paths.append({'qid':r['qid'],'condition':condition,'doc_id':m['doc_id'],'triple':nt,'candidate_rank':cf.get(fid,(None,None))[0],
                        'candidate_score':cf.get(fid,(None,None))[1],'Recognition_accepted':nt in r['accepted_facts'],
                        'subject_phrase_reset':seeds.get(a,0),'object_phrase_reset':seeds.get(b,0),'passage_reset':seeds.get(m['doc_id'],0),
                        'new_doc_rank':rank,'new_doc_PPR':scores[rank-1] if rank and scores else None,'new_doc_in_Reader':rank is not None and rank<=5,
                        'causal_attribution':'NOT_IDENTIFIED_OBSERVATIONAL_PATH_ONLY'})
    for r in graph+dense:
        q=qa[r['qid']];cr=original[(r['qid'],r['retriever'])]
        for p in q['paragraphs']:
            if not p['is_supporting']:continue
            gid='chunk-'+hashlib.md5((p['title']+'\n'+p['paragraph_text']).encode()).hexdigest()
            row={'qid':r['qid'],'condition':r['condition'],'retriever':r['retriever'],'gold_doc_id':gid,'title':p['title']}
            for prefix,z in [('current',r),('clean',cr)]:
                ids=z.get('ranked_doc_ids',z.get('ppr',{}).get('ranked_doc_ids',[]));scores=z.get('raw_cosine_scores',z.get('ppr',{}).get('scores',[]))
                rank=ids.index(gid)+1 if gid in ids else None;row[prefix+'_rank']=rank;row[prefix+'_score']=scores[rank-1] if rank and scores else None
            row['rank_change']=row['current_rank']-row['clean_rank'] if row['current_rank'] and row['clean_rank'] else None
            row['score_change']=row['current_score']-row['clean_score'] if row['current_score'] is not None and row['clean_score'] is not None else None
            goldrows.append(row)
    csvout(run/'native_material_graph_audit.csv',triples);csvout(run/'native_material_retrieval_path.csv',paths);csvout(run/'native_gold_rank_changes.csv',goldrows)
    put(run/'native_path_audit.json',{'material_triple_condition_rows':len(triples),'query_triple_rows':len(paths),'gold_passage_condition_rows':len(goldrows),
        'all_material_endpoint_connections_present':all(r['updated_pair_weight'] is not None for r in triples),
        'all_material_passage_connections_present':all(r['subject_passage_edge'] is not None and r['object_passage_edge'] is not None for r in triples),
        'graph_relations_are_untyped_undirected':True,'new_interventions':0,'API_calls':0})
    print(canonical(read(run/'native_path_audit.json')))
if __name__=='__main__':main()

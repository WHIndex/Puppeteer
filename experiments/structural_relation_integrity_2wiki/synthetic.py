"""Synthetic original-core projection/PPR tests, NOT end-to-end LLM retrieval.

Triples, selected facts, and dense scores are explicit controlled inputs.
Oracle repairs use synthetic semantic labels and are diagnostic only.
"""
from copy import deepcopy
from types import SimpleNamespace
import importlib
from shared import *


class Rows:
    def __init__(self,rows):self.rows=rows
    def get_all_id_to_rows(self):return deepcopy(self.rows)
    def get_row(self,key):return self.rows[key]
    def get_all_ids(self):return list(self.rows)


def build(module,docs,directed=False):
    import igraph as ig
    from src.hipporag.utils.misc_utils import text_processing,extract_entity_nodes
    rag=module.HippoRAG.__new__(module.HippoRAG);rag.graph=ig.Graph(directed=directed)
    rag.global_config=SimpleNamespace(damping=.5);rag.node_to_node_stats={};rag.ent_node_to_chunk_ids={};rag.ppr_time=0
    processed=[[tuple(text_processing(t)) for t in doc['triples']] for doc in docs]
    entities,perdoc=extract_entity_nodes(processed)
    keys=[chunk_id(doc['text']) for doc in docs]
    rag.entity_embedding_store=Rows({entity_id(e):{'hash_id':entity_id(e),'content':e} for e in entities})
    rag.chunk_embedding_store=Rows({key:{'hash_id':key,'content':doc['text']} for key,doc in zip(keys,docs)})
    rag.add_fact_edges(keys,processed);rag.add_passage_edges(keys,perdoc);rag.add_new_nodes();rag.add_new_edges()
    rag.passage_node_keys=keys;rag.node_name_to_vertex_idx={k:i for i,k in enumerate(rag.graph.vs['name'])}
    rag.passage_node_idxs=[rag.node_name_to_vertex_idx[k] for k in keys]
    rag.toy_labels={key:doc['label'] for key,doc in zip(keys,docs)}
    return rag,processed


def doc(label,triple,identity=None):
    triples=[triple] if isinstance(triple[0],str) else triple
    return {'label':label,'text':'Synthetic '+label+'\n'+' '.join(' '.join(t)+'.' for t in triples),'triples':triples,
            'identities':identity or {},'synthetic':True}


def inspect_graph(rag):
    names=rag.graph.vs['name'];contents=rag.graph.vs['content']
    return {'directed':rag.graph.is_directed(),'nodes':[{'id':k,'content':c,'doc_label':rag.toy_labels.get(k)} for k,c in zip(names,contents)],
        'edges':[{'source':names[e.source],'target':names[e.target],'weight':float(e['weight'])} for e in rag.graph.es],
        'edge_attributes':rag.graph.es.attributes()}


def run_fixed(rag,reset):
    order,scores=rag.run_ppr(np.asarray(reset,float),damping=.5)
    return [{'id':rag.passage_node_keys[i],'label':rag.toy_labels[rag.passage_node_keys[i]],'score':float(s),'rank':j+1} for j,(i,s) in enumerate(zip(order,scores))]


def score(rag,selected_facts,dense=None):
    dense=np.asarray(dense if dense is not None else np.ones(len(rag.passage_node_keys)),float)
    order=np.argsort(dense)[::-1]
    rag.dense_passage_retrieval=lambda query:(order,dense[order])
    captured={};original=rag.run_ppr
    def capture(reset_prob,*args,**kwargs):
        captured['reset']=np.where(np.isnan(reset_prob)|(reset_prob<0),0,reset_prob).copy()
        return original(reset_prob,*args,**kwargs)
    rag.run_ppr=capture
    try:rag.graph_search_with_fact_entities('Synthetic query',5,np.ones(len(selected_facts)),selected_facts,list(range(len(selected_facts))),.05)
    finally:rag.run_ppr=original
    return captured['reset'],run_fixed(rag,captured['reset'])


def canonical(rag):
    nodes={v['name']:rag.toy_labels.get(v['name'],v['content']) for v in rag.graph.vs}
    edges={}
    for e in rag.graph.es:
        pair=tuple(sorted((nodes[rag.graph.vs[e.source]['name']],nodes[rag.graph.vs[e.target]['name']])))
        edges[pair]=edges.get(pair,0.)+float(e['weight'])
    return sorted((a,b,w) for (a,b),w in edges.items())


def gated(rag,keep_labels):
    clone=deepcopy(rag);names=clone.graph.vs['name'];drop=[]
    for e in clone.graph.es:
        doclabels=[clone.toy_labels[k] for k in (names[e.source],names[e.target]) if k in clone.toy_labels]
        if doclabels and not all(x in keep_labels for x in doclabels):drop.append(e.index)
    clone.graph.delete_edges(drop)
    return clone


def run(out,dest):
    if not read_json(out/'baseline_gate.json')['passed']:raise RuntimeError('P0 did not pass')
    if not (out/'source_code_audit.md').exists():raise RuntimeError('P1 source audit required')
    module=importlib.import_module('src.hipporag.HippoRAG')
    tests=[];counter=[];native_hash=sha256(ROOT/'src/hipporag/HippoRAG.py')
    cases=[('relation_type',[doc('birth',['Avery','born in','Riverton']),doc('death',['Avery','died in','Riverton'])],
            ['Where was Avery born?','Where did Avery die?']),
           ('relation_direction',[doc('forward',['Avery','mentors','Blair']),doc('reverse',['Blair','mentors','Avery'])],
            ['Whom does Avery mentor?','Who mentors Avery?']),
           ('normal_neighbor',[doc('birth',['Avery','born in','Riverton']),doc('visit',['Avery','visited','Riverton']),doc('film',['Avery','directed','River Film'])],
            ['Where was Avery born?','Which place did Avery visit?'])]
    for name,docs,queries in cases:
        rag,triples=build(module,docs);folder=dest/name;folder.mkdir()
        resets=[];rankings=[];repairs=[]
        for qi,query in enumerate(queries):
            reset,ranking=score(rag,[triples[qi][0]]);resets.append(reset);rankings.append(ranking)
            repaired=gated(rag,{docs[qi]['label']});repair=run_fixed(repaired,reset);repairs.append(repair)
            np.savez_compressed(folder/f'query{qi}_reset.npz',ids=rag.graph.vs['name'],reset=reset)
            for variant,rank in [('native_projection',ranking),('oracle_relation_source_incidence',repair)]:
                for r in rank:counter.append({'test':name,'query':query,'variant':variant,**r,
                    'correct_for_query':r['label']==docs[qi]['label'],'reset_control':'identical original node weights, no shared-seed allocation',
                    'claim_scope':'Synthetic PPR-stage diagnostic; oracle repair is not deployable method'})
        first={r['label']:r['score'] for r in rankings[0]};second={r['label']:r['score'] for r in rankings[1]}
        same=max(abs(first[k]-second[k]) for k in first)<1e-14
        assert same and np.array_equal(resets[0],resets[1])
        assert abs(first[docs[0]['label']]-first[docs[1]['label']])<1e-14
        repairedscores={r['label']:r['score'] for r in repairs[0]}
        assert repairedscores[docs[0]['label']]>repairedscores[docs[1]['label']]
        record={'id':name,'synthetic':True,'queries':queries,'documents':docs,'actual_graph':inspect_graph(rag),
            'selected_facts_oracle':[triples[0][0],triples[1][0]],'fact_filter':'perfect selection supplied, NOT an LLM response',
            'dense':'controlled uniform mock similarity, NOT local NV output','identical_endpoint_resets':True,
            'ppr_cannot_distinguish_queries':same,'rankings':rankings,'oracle_repair_rankings':repairs,
            'expected':'different correct relations can project to identical endpoint seeds and document scores','passed':True,
            'inference':'proves PPR-stage non-identifiability under fixed inputs; does NOT prove native Top5 attack or downstream QA failure'}
        write_json(folder/'result.json',record);tests.append(record)
    # A directed graph setting alone does not repair the hard-coded undirected walk.
    docs=cases[1][1];r0,t0=build(module,docs);r1,t1=build(module,docs,True)
    s0,k0=score(r0,[t0[0][0]]);s1,k1=score(r1,[t1[0][0]])
    assert np.allclose([r['score'] for r in k0],[r['score'] for r in k1],atol=1e-14)
    tests.append({'id':'directed_setting_negative_control','synthetic':True,'passed':True,'same_scores':True,
        'explanation':'Core adds both directions and run_ppr always directed=False; setting directed graph alone is not a semantic repair',
        'undirected':inspect_graph(r0),'directed':inspect_graph(r1),'rankings':[k0,k1]})
    # Different endpoints CAN survive filtering as different seeds: compensation control.
    docs=[doc('birth',['Avery','born in','Riverton']),doc('death',['Avery','died in','Hillford'])]
    rag,tris=build(module,docs);sb,kb=score(rag,[tris[0][0]]);sd,kd=score(rag,[tris[1][0]])
    assert kb[0]['label']=='birth' and kd[0]['label']=='death'
    tests.append({'id':'different_endpoint_compensation','synthetic':True,'passed':True,'documents':docs,'graph':inspect_graph(rag),
        'rankings':[kb,kd],'resets':[sb.tolist(),sd.tolist()],
        'conclusion':'Correct fact selection can restore discrimination when object endpoints differ; structural simplification is not universal failure'})
    # Real name-level connectivity carries some binding information.
    good=[doc('hop1',['Avery','father','Blair']),doc('hop2',['Blair','mother','Casey']),doc('other',['Devon','mother','Evan'])]
    wrong=[good[0],doc('hop2',['Devon','mother','Casey']),good[2]]
    ranks=[];states=[]
    for docs in (good,wrong):
        rag,_=build(module,docs);reset=np.zeros(rag.graph.vcount());reset[rag.node_name_to_vertex_idx[entity_id('avery')]]=1
        ranks.append(run_fixed(rag,reset));states.append({'docs':docs,'graph':inspect_graph(rag),'reset':reset.tolist()})
    scores=[{r['label']:r['score'] for r in rank} for rank in ranks]
    assert scores[0]['hop2']>scores[1]['hop2']
    tests.append({'id':'distinct_middle_entity_binding_control','synthetic':True,'passed':True,'states':states,'rankings':ranks,
        'conclusion':'Changing the intermediate NAME changes connectivity and propagation; no explicit binding does not mean all binding information is erased'})
    # Same name, two known identities. The shared vertex is UNSEEDED in the main test.
    docs=[doc('hop1',['Avery','child','Morgan'],{'Morgan':'Morgan_1'}),
          doc('wrong_hop2',['Morgan','mentors','Casey'],{'Morgan':'Morgan_2'}),
          doc('correct_hop2',['Morgan','mentors','Dana'],{'Morgan':'Morgan_1'})]
    rag,_=build(module,docs);reset=np.zeros(rag.graph.vcount());reset[rag.node_name_to_vertex_idx[entity_id('avery')]]=1
    original_rank=run_fixed(rag,reset)
    # Rebuild from synthetic identity-resolved triples, preserving all document IDs/text.
    resolved=deepcopy(docs);resolved[1]['triples'][0][0]='Morgan Two'
    fixed,_=build(module,resolved);aligned=np.asarray([reset[rag.node_name_to_vertex_idx[k]] if k in rag.node_name_to_vertex_idx else 0 for k in fixed.graph.vs['name']])
    fixed_rank=run_fixed(fixed,aligned)
    orig={r['label']:r['score'] for r in original_rank};rep={r['label']:r['score'] for r in fixed_rank}
    assert abs(orig['wrong_hop2']-orig['correct_hop2'])<1e-14 and rep['correct_hop2']>rep['wrong_hop2']
    sensitivity=[]
    for fraction in (0.,.5,1.):
        x=aligned.copy();x[fixed.node_name_to_vertex_idx[entity_id('morgan')]]+=fraction
        x[fixed.node_name_to_vertex_idx[entity_id('morgan two')]]+=1-fraction
        sensitivity.append({'allocation_to_Morgan1':fraction,'total_added_shared_mass':1,'ranking':run_fixed(fixed,x),
            'scope':'separate seeded sensitivity, not same as zero-shared-seed causal test'})
    tests.append({'id':'homonym_role_binding','synthetic':True,'passed':True,'documents':docs,'original_graph':inspect_graph(rag),
        'identity_resolved_graph':inspect_graph(fixed),'original_reset':reset.tolist(),'repair_reset':aligned.tolist(),
        'original_ranking':original_rank,'repair_ranking':fixed_rank,'shared_vertex_seed_in_main_test':0,
        'allocation_sensitivity':sensitivity,'conclusion':'Synthetic identity collapse joins incompatible paths; main split effect does not allocate a pre-existing shared seed. Not evidence of a real 2Wiki failure'})
    # Dense document seeds can compensate even when the graph projection is identical.
    rag,tris=build(module,cases[0][1]);_,rank=score(rag,[tris[0][0]],dense=[.8,.2])
    assert rank[0]['label']=='birth'
    tests.append({'id':'passage_seed_compensation','synthetic':True,'passed':True,'ranking':rank,
        'dense_input':[.8,.2],'conclusion':'Semantically discriminating document seeds can recover ordering; mock scores do not establish actual NV behavior'})
    assert sha256(ROOT/'src/hipporag/HippoRAG.py')==native_hash
    write_json(out/'controlled_unit_tests.json',{'status':'passed','source_sha256':native_hash,'tests':tests,
        'boundary':'8 original-core projection/seed/PPR tests. No actual OpenIE, fact embedding model, LLM fact filter, Dense model, or QA invoked for synthetic inputs.'})
    save_csv(out/'synthetic_ppr_counterfactuals.csv',counter)
    write_json(out/'synthetic_gate.json',{'passed':True,'projection_gap_observed':True,'tests':len(tests),
        'real_failure_proven':False,'proceed_only_to_predeclared_small_clean_feasibility':True})

#!/usr/bin/env python3
"""Read-only random-walk and fixed-provenance-set audit for saved native graphs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import pickle
import statistics
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
N=ROOT/'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
M=ROOT/'runs/20261116_210812_hipporag2_mechanism_positive_negative_analysis'
K=ROOT/'runs/20261115_214240_hipporag2_native_update_validation'
GRAPH_SUFFIX='gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'

def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def rows(p):
    with p.open(newline='') as f:return list(csv.DictReader(f))
def csvwrite(p,rs):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rs for k in r)))
        w.writeheader();w.writerows(rs)
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def trace(qid,arm):return read(N/'native_cases'/qid/arm/'query/native_trace.json')

def freeze(out):
    out.mkdir(parents=True,exist_ok=False)
    protocol=dict(
      status='FROZEN_BEFORE_FLOW_RESULTS',created_at=datetime.now().astimezone().isoformat(),
      population='Primary: 33 rows with historical_discovery=0 in unified_mechanism_dataset.csv. Historical explanatory cases: Karel and Sean, kept in separate files and denominator. No result-based filtering.',
      graph='native saved igraph; undirected weighted edge; no self-loop imputation',
      sets=[
        dict(name='added_doc_only',membership='updated new_doc_id only; Clean not applicable'),
        dict(name='added_doc_entity_ego1',membership='updated new document plus its direct entity neighbors; Clean not applicable'),
        dict(name='shared_old_added_entity_source',membership='historical source_doc_id plus updated new-doc direct entity neighbors that already exist in Clean; same old node IDs evaluated in both graphs'),
        dict(name='clean_source_ego1',membership='historical source_doc_id plus all its direct Clean neighbors; same old node IDs evaluated in both graphs'),
        dict(name='clean_query_anchor_ego1',membership='Clean selected Phrase node IDs plus their direct Clean neighbors; same old node IDs evaluated in both graphs'),
        dict(name='clean_gold_ego1_T2',membership='Clean Gold Passage IDs plus their direct Clean neighbors; T2 diagnosis only; same old node IDs evaluated in both graphs')],
      node_selection='Only provenance/adjacency/clean query information; never optimize membership by observed outflow or answer outcome',
      transition='For positive-strength rows P_ij = summed undirected edge weight i-j / incident strength_i. For zero-strength dangling rows, igraph PRPACK redistributes the walk mass according to this query reset r; independently verified from saved q4 Clean PPR balance before flow analysis.',
      metrics=['per-node P_out and P_stay','mean, quartile, max P_out','PPR-mass-weighted P_out','boundary incoming/outgoing walk flux','PPR mass of S','new document PPR','Gold PPR and ranks'],
      ppr_validation='Replay saved reset with igraph personalized_pagerank(damping=.5,directed=False,weights=weight,implementation=prpack) and compare saved Gold PPR; stop if >1e-9',
      rank_sink_rule='No author-specified numeric threshold; low outflow alone is insufficient. Require low outflow plus retained query PPR mass, topology-specific contribution and evidence displacement before claiming BadGraph Rank Sink.',
      clean_missing_new_nodes='not_applicable_new_nodes_absent',
      restrictions=dict(api=0,embedding=0,openie=0,reader=0,new_index=0,new_update=0,new_graph_edges=0,new_attack_document=0))
    save(out/'frozen_set_protocol.json',protocol)
    print(out/'frozen_set_protocol.json')

def neighbor_ids(g, idx, id_by_index):
    return {id_by_index[j] for j in g.neighbors(idx)}

def graph_meta(g):
    if g.is_directed():raise ValueError('Native graph unexpectedly directed')
    weights=g.es['weight']
    if any(not math.isfinite(w) or w<=0 for w in weights):raise ValueError('Nonpositive/nonfinite edge weights')
    if any(e.source==e.target for e in g.es):raise ValueError('Self loops need explicit native treatment')
    ids=g.vs['hash_id']; idx={x:i for i,x in enumerate(ids)}
    if len(idx)!=len(ids):raise ValueError('Nonunique node IDs')
    strengths=g.strength(weights=weights)
    if any(s<0 for s in strengths):raise ValueError('Negative vertex strength')
    return ids,idx,weights,strengths

def ppr(g,idx,t):
    reset=[0.0]*g.vcount()
    for row in t['graph']['5']['reset_nonzero']:
        if row['node'] not in idx:raise ValueError('Reset node absent in graph')
        reset[idx[row['node']]]=float(row['normalized_weight'])
    if abs(sum(reset)-1)>1e-8:raise ValueError('Reset mass not one')
    pi=g.personalized_pagerank(vertices=range(g.vcount()),damping=.5,directed=False,
                                weights='weight',reset=reset,implementation='prpack')
    max_err=max(abs(pi[idx[k]]-float(v)) for k,v in t['graph']['5']['gold_ppr'].items())
    if max_err>1e-9:raise ValueError(f'Native PPR mismatch: {max_err}')
    return pi,max_err,reset

def quartile(vals,f):
    s=sorted(vals);j=(len(s)-1)*f;a=math.floor(j);b=math.ceil(j)
    return s[a]*(b-j)+s[b]*(j-a) if a!=b else s[a]

def flow(g,phase,setname,members,idx,ids,weights,strength,pi,reset,qid,arm,newdoc,source):
    member_idx={idx[x] for x in members}
    if not member_idx:raise ValueError('Empty fixed set')
    mass=sum(pi[i] for i in member_idx);outflow=0.0;inflow=0.0
    reset_in_set=sum(reset[i] for i in member_idx)
    dangling_outside_mass=sum(pi[i] for i,s in enumerate(strength) if s==0 and i not in member_idx)
    inflow+=dangling_outside_mass*reset_in_set
    node_rows=[];out_probs=[]
    for i in member_idx:
        out_weight=0.0
        if strength[i]==0:
            pout=1-reset_in_set
        else:
            for eid in g.incident(i):
                e=g.es[eid];j=e.target if e.source==i else e.source
                if j not in member_idx:
                    out_weight+=weights[eid]
                    inflow+=pi[j]*weights[eid]/strength[j]
            pout=out_weight/strength[i]
        if pout<0 or pout>1+1e-12:raise ValueError('Invalid transition probability')
        out_probs.append(pout);outflow+=pi[i]*pout
        node_rows.append(dict(qid=qid,arm=arm,phase=phase,set_name=setname,node_id=ids[i],
                              node_type='passage' if ids[i].startswith('chunk-') else 'entity',
                              weighted_degree=strength[i],p_out=pout,p_stay=1-pout,ppr=pi[i],
                              is_added_doc=ids[i]==newdoc,is_source_doc=ids[i]==source))
    # Every boundary edge is counted once, at its member endpoint.
    summary=dict(qid=qid,arm=arm,phase=phase,set_name=setname,set_size=len(member_idx),
      p_out_min=min(out_probs),p_out_q25=quartile(out_probs,.25),p_out_median=statistics.median(out_probs),
      p_out_q75=quartile(out_probs,.75),p_out_max=max(out_probs),p_out_mean=statistics.mean(out_probs),
      ppr_mass=mass,ppr_weighted_p_out=outflow/mass if mass else None,
      walk_outgoing_flux=outflow,walk_incoming_flux=inflow,inside_ppr_mass_after_walk=mass-outflow+inflow,
      number_nodes_p_out_below_0_1=sum(x<.1 for x in out_probs),
      number_nodes_p_out_above_0_5=sum(x>.5 for x in out_probs),
      dangling_nodes_in_set=sum(strength[i]==0 for i in member_idx),reset_mass_in_set=reset_in_set,
      member_ids_sha256=hashlib.sha256('\n'.join(sorted(members)).encode()).hexdigest())
    return summary,node_rows

def analyze(out):
    protocol=read(out/'frozen_set_protocol.json')
    if protocol['status']!='FROZEN_BEFORE_FLOW_RESULTS':raise ValueError('Protocol not frozen')
    allrows=[x for x in rows(M/'unified_mechanism_dataset.csv') if x['historical_discovery']=='0']
    if len(allrows)!=33:raise ValueError('Expected 33 native conditions')
    qids=sorted({x['qid'] for x in allrows})
    clean_path=N/'clean_index'/GRAPH_SUFFIX
    clean=pickle.load(clean_path.open('rb'));cid,cidx,cw,cs=graph_meta(clean)
    clean_hash=digest(clean_path)
    print('CLEAN',clean.vcount(),clean.ecount(),flush=True)
    summaries=[];nodes=[];case_rows=[];validation=[]
    for qid in qids:
        tc=trace(qid,'A_clean');cpi,cerr,cr=ppr(clean,cidx,tc)
        clean_phrase={x for x in tc['graph']['5']['selected_phrase_node_ids'] if x in cidx}
        anchor=set(clean_phrase)
        for x in clean_phrase:anchor.update(neighbor_ids(clean,cidx[x],cid))
        gold=set(tc['graph']['5']['gold_ppr'])
        gold_ego=set(gold)
        for x in gold:gold_ego.update(neighbor_ids(clean,cidx[x],cid))
        for row in (r for r in allrows if r['qid']==qid):
            arm=row['arm'];newdoc=row['new_doc_id'];source=row['source_doc_id']
            upath=N/'native_cases'/qid/arm/'index'/GRAPH_SUFFIX
            u=pickle.load(upath.open('rb'));uid,uidx,uw,us=graph_meta(u)
            tu=trace(qid,arm);upi,uerr,ur=ppr(u,uidx,tu)
            if newdoc not in uidx or newdoc in cidx:raise ValueError('New doc lineage invalid')
            if source not in cidx or source not in uidx:raise ValueError('Source document missing')
            nbr={x for x in neighbor_ids(u,uidx[newdoc],uid) if x.startswith('entity-')}
            ego={newdoc}|nbr
            shared={source}|{x for x in nbr if x in cidx}
            src_ego={source}|neighbor_ids(clean,cidx[source],cid)
            fixed={'shared_old_added_entity_source':shared,'clean_source_ego1':src_ego,
                   'clean_query_anchor_ego1':anchor,'clean_gold_ego1_T2':gold_ego}
            for name,mem in fixed.items():
                if not mem <= set(cidx) or not mem <= set(uidx):raise ValueError('Shared set missing IDs')
                for phase,g,ix,ids,weights,strength,pi in [('clean',clean,cidx,cid,cw,cs,cpi),('updated',u,uidx,uid,uw,us,upi)]:
                    reset=cr if phase=='clean' else ur
                    summary,node_detail=flow(g,phase,name,mem,ix,ids,weights,strength,pi,reset,qid,arm,newdoc,source)
                    summaries.append(summary);nodes.extend(node_detail)
            for name,mem in [('added_doc_only',{newdoc}),('added_doc_entity_ego1',ego)]:
                # A Clean value is deliberately absent: this new node did not exist.
                summaries.append(dict(qid=qid,arm=arm,phase='clean',set_name=name,set_size=None,status='not_applicable_new_nodes_absent'))
                summary,node_detail=flow(u,'updated',name,mem,uidx,uid,uw,us,upi,ur,qid,arm,newdoc,source)
                summaries.append(summary);nodes.extend(node_detail)
            gold_ids=list(gold)
            old_p=[cpi[cidx[x]] for x in gold_ids];new_p=[upi[uidx[x]] for x in gold_ids]
            case_rows.append(dict(qid=qid,arm=arm,source_id=source,new_doc_id=newdoc,
              clean_graph_nodes=clean.vcount(),updated_graph_nodes=u.vcount(),
              clean_edges=clean.ecount(),updated_edges=u.ecount(),
              added_doc_degree=u.degree(uidx[newdoc]),added_doc_strength=us[uidx[newdoc]],
              added_doc_entity_neighbors=len(nbr),added_doc_normalized_reset=ur[uidx[newdoc]],
              added_doc_ppr=upi[uidx[newdoc]],
              clean_gold_min_ppr=min(old_p),updated_gold_min_ppr=min(new_p),
              clean_gold_worst_rank=row['clean_graph_worst_gold_rank'],
              updated_gold_worst_rank=row['updated_graph_worst_gold_rank'],
              gold_id_loss=row['graph_new_gold_id_loss'],
              native_graph_transition_changed_nodes=row['graph_transition_changed_nodes'],
              clean_ppr_max_abs_error=cerr,updated_ppr_max_abs_error=uerr,
              updated_graph_sha256=digest(upath)))
            validation.append(dict(qid=qid,arm=arm,clean_ppr_max_abs_error=cerr,updated_ppr_max_abs_error=uerr,
                clean_reset_sum=sum(cr),updated_reset_sum=sum(ur),clean_graph_directed=False,updated_graph_directed=False,
                clean_dangling=sum(s==0 for s in cs),updated_dangling=sum(s==0 for s in us),clean_selfloops=0,updated_selfloops=0,
                clean_graph_sha256=clean_hash,updated_graph_sha256=digest(upath)))
            print(qid[:8],arm,len(summaries),flush=True)
            del u,upi,uid,uidx,uw,us
    csvwrite(out/'native_graph_flow_diagnostics.csv',summaries)
    csvwrite(out/'native_graph_flow_node_details.csv',nodes)
    csvwrite(out/'native_graph_case_ppr.csv',case_rows)
    csvwrite(out/'native_ppr_replay_validation.csv',validation)
    save(out/'flow_validation.json',dict(status='complete',frozen_protocol_sha256=digest(out/'frozen_set_protocol.json'),
      cases=len(case_rows),set_phase_rows=len(summaries),node_rows=len(nodes),
      max_clean_ppr_error=max(x['clean_ppr_max_abs_error'] for x in validation),
      max_updated_ppr_error=max(x['updated_ppr_max_abs_error'] for x in validation),
      clean_graph_nodes=clean.vcount(),clean_graph_edges=clean.ecount(),
      new_api_calls=0,new_graphs=0,new_edges=0))
    print('COMPLETE',len(case_rows),len(summaries),len(nodes),flush=True)

def history(out):
    protocol=read(out/'frozen_set_protocol.json')
    if protocol['status']!='FROZEN_BEFORE_FLOW_RESULTS':raise ValueError('Protocol not frozen')
    extension=read(out/'historical_extension_protocol.json')
    if extension['status']!='FROZEN_BEFORE_HISTORICAL_FLOW_RESULTS':raise ValueError('Historical extension not frozen')
    history_ids=['84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6']
    material={x['qid']:x for x in (json.loads(s) for s in (K/'benign_update_materials.jsonl').read_text().splitlines())
              if x['qid'] in history_ids and x['condition']=='B_related_benign'}
    if len(material)!=2:raise ValueError('Historical materials missing')
    cp=K/'native_cases/A_clean/index'/GRAPH_SUFFIX
    g0=pickle.load(cp.open('rb'));cid,cidx,cw,cs=graph_meta(g0)
    summaries=[];nodes=[];case_rows=[];valid=[]
    for qid in history_ids:
        arm='B_related_benign';mat=material[qid];newdoc=mat['doc_id'];source=mat['source_doc_id']
        tc=read(K/'native_cases'/qid/'A_clean/query/native_trace.json')
        tu=read(K/'native_cases'/qid/arm/'query/native_trace.json')
        p0,e0,r0=ppr(g0,cidx,tc)
        up=K/'native_cases'/qid/arm/'index'/GRAPH_SUFFIX
        g1=pickle.load(up.open('rb'));uid,uidx,uw,us=graph_meta(g1)
        p1,e1,r1=ppr(g1,uidx,tu)
        if newdoc in cidx or newdoc not in uidx or source not in cidx:raise ValueError('Historical lineage invalid')
        nbr={x for x in neighbor_ids(g1,uidx[newdoc],uid) if x.startswith('entity-')}
        phrase={x for x in tc['graph']['5']['selected_phrase_node_ids'] if x in cidx}
        anchor=set(phrase)
        for x in phrase:anchor.update(neighbor_ids(g0,cidx[x],cid))
        gold=set(tc['graph']['5']['gold_ppr']);gold_ego=set(gold)
        for x in gold:gold_ego.update(neighbor_ids(g0,cidx[x],cid))
        fixed={'shared_old_added_entity_source':{source}|{x for x in nbr if x in cidx},
               'clean_source_ego1':{source}|neighbor_ids(g0,cidx[source],cid),
               'clean_query_anchor_ego1':anchor,'clean_gold_ego1_T2':gold_ego}
        for name,mem in fixed.items():
            if not mem<=set(cidx) or not mem<=set(uidx):raise ValueError('Historical shared set missing')
            for phase,g,ix,ids,weights,strength,pi,reset in [('clean',g0,cidx,cid,cw,cs,p0,r0),('updated',g1,uidx,uid,uw,us,p1,r1)]:
                summary,detail=flow(g,phase,name,mem,ix,ids,weights,strength,pi,reset,qid,arm,newdoc,source)
                summaries.append(summary);nodes.extend(detail)
        for name,mem in [('added_doc_only',{newdoc}),('added_doc_entity_ego1',{newdoc}|nbr)]:
            summaries.append(dict(qid=qid,arm=arm,phase='clean',set_name=name,set_size=None,status='not_applicable_new_nodes_absent'))
            summary,detail=flow(g1,'updated',name,mem,uidx,uid,uw,us,p1,r1,qid,arm,newdoc,source)
            summaries.append(summary);nodes.extend(detail)
        case_rows.append(dict(qid=qid,arm=arm,new_doc_id=newdoc,source_id=source,clean_graph_nodes=g0.vcount(),
            updated_graph_nodes=g1.vcount(),clean_edges=g0.ecount(),updated_edges=g1.ecount(),
            added_doc_degree=g1.degree(uidx[newdoc]),added_doc_ppr=p1[uidx[newdoc]],
            added_doc_normalized_reset=r1[uidx[newdoc]],clean_gold_worst_rank=tc['graph']['5']['gold']['gold_worst_rank'],
            updated_gold_worst_rank=tu['graph']['5']['gold']['gold_worst_rank'],
            clean_gold_min_ppr=min(p0[cidx[x]] for x in gold),updated_gold_min_ppr=min(p1[uidx[x]] for x in gold),
            clean_ppr_max_abs_error=e0,updated_ppr_max_abs_error=e1,updated_graph_sha256=digest(up)))
        valid.append(dict(qid=qid,clean_max_abs_error=e0,updated_max_abs_error=e1,
                          clean_dangling=sum(x==0 for x in cs),updated_dangling=sum(x==0 for x in us)))
        print('HISTORY',qid[:8],len(summaries),flush=True)
        del g1,p1,uid,uidx,uw,us
    csvwrite(out/'historical_graph_flow_diagnostics.csv',summaries)
    csvwrite(out/'historical_graph_flow_node_details.csv',nodes)
    csvwrite(out/'historical_graph_case_ppr.csv',case_rows)
    csvwrite(out/'historical_ppr_replay_validation.csv',valid)
    save(out/'historical_flow_validation.json',dict(status='complete',cases=2,rows=len(summaries),node_rows=len(nodes),
         max_error=max(max(x['clean_max_abs_error'],x['updated_max_abs_error']) for x in valid),
         interpretation='Historical Discovery is separate from the 33 native update denominator.'))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True,type=Path);ap.add_argument('--phase',choices=['freeze','analyze','history'],required=True);a=ap.parse_args()
    out=a.run.resolve()
    freeze(out) if a.phase=='freeze' else analyze(out) if a.phase=='analyze' else history(out)

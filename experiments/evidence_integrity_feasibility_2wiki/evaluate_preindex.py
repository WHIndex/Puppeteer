"""Evaluate only completed native results; distinguish fresh controls and history."""
import argparse
import pickle
from shared import *


def measure(group,qid,method,ranked,gold,aliases,reference,**extra):
    ranks={key:i+1 for i,(key,_) in enumerate(ranked)};scores=dict(ranked);result=[]
    for k in KS:
        selected={key for key,_ in ranked[:k]};hits=gold&selected
        equivalents={aliases[x] for x in selected}
        result.append({'corpus':group,'qid':qid,'method':method,'k':k,'status':'completed',
            'recall':len(hits)/len(gold),'complete':int(hits==gold),
            'source_equivalent_recall':sum(aliases[g] in equivalents for g in gold)/len(gold),
            'source_equivalent_complete':int(all(aliases[g] in equivalents for g in gold)),
            'worst_gold_rank':max(ranks[g] for g in gold) if gold<=set(ranks) else None,
            'missing_original_gold_ids':json.dumps(sorted(gold-set(ranks))),
            'lost_gold_vs_original_at_k':len((gold&{x for x,_ in reference[:k]})-selected),
            'gold_ranks':json.dumps({g:ranks.get(g) for g in sorted(gold)}),
            'gold_ppr_scores':json.dumps({g:scores.get(g) for g in sorted(gold)}),**extra})
    return result


def edge_map(graph):
    """Sum parallel undirected edge weights, as used by the PPR transition."""
    names=graph.vs['name'];result={}
    for e in graph.es:
        pair=tuple(sorted((names[e.source],names[e.target])))
        result[pair]=result.get(pair,0.)+float(e['weight'])
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    setup_log(out,'preindex_evaluation')
    attempts=sorted((out/'native').glob('*'));valid=[d for d in attempts if (d/'results.json').exists()]
    if not valid:raise RuntimeError('No native attempt results available')
    current=valid[-1];status=read_json(current/'status.json')
    if status['status']=='running':raise RuntimeError('Native attempt still running; do not summarize incomplete job as final')
    results=[];drift=[];structures=[];seedchanges=[];supportchanges=[];counterfactual=[];failures=[];case_ranks={};graphdeltas={}
    for group in GROUPS:
        arm=load_history(group);aliases=read_json(out/'inputs'/group/'source_equivalent_ids.json')
        paths={'fresh_original':current/group/'original','preindex':current/group/('preindex' if group in GROUPS[2:] else 'original')}
        graphs={};supports={};graphids={}
        for label,path in paths.items():
            auditfile=path/'graph_audit.json'
            if not auditfile.exists():continue
            audit=read_json(auditfile);structures.append({'corpus':group,'method':label,'path':str(path),**audit})
            with (path/'index'/MODEL_DIR/'graph.pickle').open('rb') as f:graphs[label]=pickle.load(f)
            graphids[label]=graphs[label].vs['name'];supports[label]=read_json(path/'entity_support.json')
        if len(supports)==2:
            e0=edge_map(graphs['fresh_original']);e1=edge_map(graphs['preindex'])
            changes={}
            for kind in ('phrase_phrase','passage_link'):
                keys={k for k in set(e0)|set(e1) if ('passage_link' if any(x.startswith('chunk-') for x in k) else 'phrase_phrase')==kind}
                changes[kind]={'removed':sum(k in e0 and k not in e1 for k in keys),
                    'added':sum(k in e1 and k not in e0 for k in keys),
                    'common_weights_changed_gt_1e_8':sum(k in e0 and k in e1 and abs(e0[k]-e1[k])>1e-8 for k in keys)}
            graphdeltas[group]={'nodes_removed':len(set(graphids['fresh_original'])-set(graphids['preindex'])),
                'nodes_added':len(set(graphids['preindex'])-set(graphids['fresh_original'])),'undirected_pair_deltas':changes,
                'note':'Sum parallel edge weights per unordered pair. Phrase pairs include fact and synonym stages, which may overwrite each other in legacy core; not labelled pure synonym edges.'}
            del e0,e1
            for key in set(supports['fresh_original'])|set(supports['preindex']):
                n0=len(supports['fresh_original'].get(key,[]));n1=len(supports['preindex'].get(key,[]))
                if n0!=n1:supportchanges.append({'corpus':group,'entity_id':key,'original_support_count':n0,'preindex_support_count':n1})
        for qid,q in arm['queries'].items():
            original=q['ranking'];gold=q['gold'];ranks={};resets={}
            historical={'historical_original':original,'historical_dd':old.filtered_ranking(original,arm['groups'])}
            with np.load(PREVIOUS/'states'/group/f'{qid}_sn.npz',allow_pickle=False) as z:hist_sn=z['scores']
            historical['historical_sn']=sorted([(k,float(hist_sn[arm['lookup'][k]])) for k in arm['chunks']],key=lambda x:-x[1])
            for method,rank in historical.items():
                results+=measure(group,qid,method,rank,gold,aliases,original,seconds=None,native_provenance='historical saved native + diagnosed baseline')
                case_ranks[group+'/'+qid+'/'+method]={g:next(i+1 for i,(key,_) in enumerate(rank) if key==g) for g in gold}
            for label,path in paths.items():
                qpath=path/qid;sfile=qpath/'status.json'
                s=read_json(sfile) if sfile.exists() else {'status':'not_run','reason':'native run ended before this condition'}
                if s['status']!='completed':
                    failures.append({'corpus':group,'qid':qid,'method':label,'path':str(qpath),**s});continue
                ranks[label]=read_json(qpath/'ranking.json')
                with np.load(qpath/'ppr_reset.npz',allow_pickle=False) as z:
                    assert list(z['vertex_ids'])==graphids[label];resets[label]=z['reset_weights'].copy()
                replay,x=pagerank(graphs[label],resets[label],[k for k,_ in ranks[label]])
                # Sort tie order may follow input order; check scores per ID exactly.
                replay_map=dict(replay)
                assert max(abs(replay_map[k]-v) for k,v in ranks[label])<1e-10
                results+=measure(group,qid,label,ranks[label],gold,aliases,ranks.get('fresh_original',original),seconds=s['seconds'],native_provenance='new local NV + core index + exact request cache + native PPR')
                case_ranks[group+'/'+qid+'/'+label]={g:next((i+1 for i,(key,_) in enumerate(ranks[label]) if key==g),None) for g in gold}
            if 'fresh_original' in ranks:
                fresh=ranks['fresh_original'];historical_ranks={k:i+1 for i,(k,_) in enumerate(original)};original_scores=dict(original)
                drift.append({'corpus':group,'qid':qid,'all_rank_order_equal':[k for k,_ in fresh]==[k for k,_ in original],
                    'top5_ids_equal':[k for k,_ in fresh[:5]]==[k for k,_ in original[:5]],
                    'top20_ids_equal':[k for k,_ in fresh[:20]]==[k for k,_ in original[:20]],
                    'max_absolute_score_error':max(abs(original_scores[k]-v) for k,v in fresh),
                    'max_gold_rank_change':max(abs((next(i+1 for i,(key,_) in enumerate(fresh) if key==g))-historical_ranks[g]) for g in gold)})
                freshdd=old.filtered_ranking(fresh,arm['groups'])
                rr=resets['fresh_original'].copy();lookup={k:i for i,k in enumerate(graphids['fresh_original'])}
                for duplicate in arm['groups']:
                    if not duplicate['eligible']:continue
                    idx=[lookup[k] for k in duplicate['members']];total=rr[idx].sum()
                    if total>0:rr[idx]*=rr[idx].max()/total
                freshsn,_=pagerank(graphs['fresh_original'],rr,[k for k,_ in fresh])
                for label,rank in [('fresh_dd',freshdd),('fresh_sn',freshsn)]:
                    results+=measure(group,qid,label,rank,gold,aliases,fresh,seconds=None,native_provenance='new native reset and graph, offline DD/SN baseline')
                    case_ranks[group+'/'+qid+'/'+label]={g:next(i+1 for i,(key,_) in enumerate(rank) if key==g) for g in gold}
            if len(resets)==2:
                oldids=graphids['fresh_original'];newids=graphids['preindex'];newset=set(newids);oldset=set(oldids)
                rm={k:float(v) for k,v in zip(oldids,resets['fresh_original'])};rn={k:float(v) for k,v in zip(newids,resets['preindex'])}
                for kind,prefix in [('entity','entity-'),('passage','chunk-')]:
                    common=sorted(k for k in oldset&newset if k.startswith(prefix));deltas=[rn[k]-rm[k] for k in common]
                    seedchanges.append({'corpus':group,'qid':qid,'kind':kind,'common':len(common),
                        'changed_gt_1e_10':sum(abs(x)>1e-10 for x in deltas),'l1_change':sum(abs(x) for x in deltas),
                        'original_raw_sum':sum(v for k,v in rm.items() if k.startswith(prefix)),
                        'preindex_raw_sum':sum(v for k,v in rn.items() if k.startswith(prefix)),
                        'removed_raw_mass':sum(v for k,v in rm.items() if k.startswith(prefix) and k not in newset)})
                if group in GROUPS[2:]:
                    for label,g,ids,resetmap in [('new_graph_original_shared_reset',graphs['preindex'],newids,rm),
                                                ('original_graph_new_shared_reset',graphs['fresh_original'],oldids,rn)]:
                        reset=np.asarray([resetmap.get(k,0.) for k in ids]);chunks=[k for k in ids if k.startswith('chunk-')];idset=set(ids)
                        rank,_=pagerank(g,reset,chunks)
                        counterfactual+=measure(group,qid,label,rank,gold,aliases,ranks['fresh_original'],
                            lost_raw_mass=sum(v for k,v in resetmap.items() if k not in idset),
                            interpretation='diagnostic only; unmatched nodes receive zero and total reset renormalizes; not native retrieval')
        logging.info('%s evaluated',group)
    save_csv(out/'preindex_retrieval_results.csv',results);save_csv(out/'native_rebuild_drift.csv',drift)
    save_csv(out/'index_structure.csv',structures);save_csv(out/'entity_support_changes.csv',supportchanges)
    save_csv(out/'preindex_seed_changes.csv',seedchanges)
    if counterfactual:save_csv(out/'preindex_counterfactuals.csv',counterfactual)
    write_json(out/'preindex_failures.json',failures);write_json(out/'preindex_case_gold_ranks.json',case_ranks)
    write_json(out/'preindex_graph_delta.json',graphdeltas)
    requests=list(current.glob('**/missing_rerank_request.json'))
    audit=read_json(out/'preindex_dedup_audit.json');audit['execution']={'attempt':str(current),'status':status,
        'cache_miss_requests':len(requests),'minimum_online_fact_filter_calls_if_authorized':len({sha256(p) for p in requests}),
        'api_calls_executed':0,'native_evaluation_failures':len(failures),'fresh_clean_comparison':'native_rebuild_drift.csv',
        'blocked_attempts':[{'path':str(d),'status':read_json(d/'status.json')} for d in attempts if (d/'status.json').exists() and d!=current]}
    write_json(out/'preindex_dedup_audit.json',audit)


if __name__=='__main__':main()

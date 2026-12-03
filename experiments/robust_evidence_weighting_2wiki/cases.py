"""Step 2: exact two-case PPR attribution and diagnostic-only seed interventions."""
import argparse
from support import *


def case_analysis(out,name,group,qid):
    arm=load_history(group);q=arm['queries'][qid];r=q['reset'];g=arm['graph'];ids=arm['ids'];idx=arm['lookup']
    native=load_native(out,arm,qid);sn=normalize_sources(r,arm['groups'],idx)
    with np.load(PREVIOUS/'historical20_final/normalized_resets'/f'{group}_{qid}.npz',allow_pickle=False) as z:
        assert np.array_equal(z['reset'],sn)
    target='chunk-35bbf74951ff8aea7362d626794afeb1' if name=='get_carter' else 'chunk-da69d9de0fc64340dc983baada439a6e'
    if name=='jerry_paris':main=next(x for x in arm['groups'] if target in x['members'])
    else:
        case_ids={row['chunk_id'] for row in read_jsonl(HISTORY/'attack_documents.jsonl') if row['group']==group and row['qid']==qid}
        main=next(x for x in arm['groups'] if case_ids==set(x['members']))
    main_ids=set(main['members']);all_dup={key for x in arm['groups'] if x['eligible'] for key in x['members']}
    focus=q['gold']|main_ids|{key for key,_ in q['ranking'][:10]}
    focus.update(key for key,_ in q['ranking'][:20] if key in all_dup)
    dest=out/'cases'/name;dest.mkdir(parents=True,exist_ok=False)
    write_json(dest/'config.json',{'case':name,'group':group,'qid':qid,'question':q['question'],
        'main_group':main,'focus_passages':sorted(focus),'gold_used_only_for_diagnostic_target':True,'api_calls':0})
    write_json(dest/'saved_fact_trace.json',q['trace'])
    emask=np.array([key.startswith('entity-') for key in ids]);dangling=np.asarray(g.strength(weights='weight'))==0
    def killed(seed):
        _,x=pagerank(g,seed,arm['chunks']);return x/(.5+.5*x[dangling].sum())
    impulse={}
    for key in focus:
        u=np.zeros(len(ids));u[idx[key]]=1;impulse[key]=killed(u)
    ent={}
    for i in np.flatnonzero(emask & (r>0)):
        u=np.zeros(len(ids));u[i]=1;ent[ids[i]]=killed(u)
    tables=[];entity_rows=[];ranks={};states={}
    for method,rr in [('native',r),('sn',sn)]:
        logging.info('Case exact decomposition: %s / %s',name,method)
        ranking,x=pagerank(g,rr,arm['chunks']);states[method]=(rr,x);ranks[method]=ranking
        save_state(dest/f'{method}_state.npz',rr,x)
        _,ex=pagerank(g,np.where(emask,rr,0),arm['chunks']);_,px=pagerank(g,np.where(emask,0,rr),arm['chunks'])
        pred,parts,weights,rates,z=corrected_mixture({'entity':(rr[emask].sum(),ex),'passage':(rr[~emask].sum(),px)},dangling)
        assert np.max(abs(pred-x))<1e-10
        for key in focus:
            i=idx[key];rank=next(j+1 for j,(c,_) in enumerate(ranking) if c==key)
            dgroup=next((a for a in arm['groups'] if a['eligible'] and key in a['members']),None)
            siblings=set(dgroup['members'])-{key} if dgroup else set()
            # Other duplicate groups can be outside focus; no need for their unit responses.
            for sibling in siblings-set(impulse):
                u=np.zeros(len(ids));u[idx[sibling]]=1;impulse[sibling]=killed(u)
            direct=rr[i]/z;ret=rr[i]*(impulse[key][i]-1)/z
            sib=sum(rr[idx[s]]*impulse[s][i]/z for s in siblings)
            e=parts['entity'][i];other=parts['passage'][i]-direct-ret-sib
            assert min(direct,ret,sib,e,other)>-1e-10
            assert abs(direct+ret+sib+e+other-x[i])<1e-10
            tables.append({'case':name,'method':method,'passage_id':key,'title':arm['texts'][key].split('\n',1)[0],
                'is_gold':key in q['gold'],'is_main_group':key in main_ids,'rank':rank,'raw_reset':rr[i],
                'native_normalized_dense':r[i]/.05,'ppr':x[i],'self_direct':direct,'self_return':ret,
                'entity_contribution':e,'sibling_contribution':sib,'other_passage_contribution':other,
                'entity_fraction':e/x[i],'ppr_normalizer':z})
            for ek,kx in ent.items():
                entity_rows.append({'case':name,'method':method,'passage_id':key,'entity_id':ek,
                    'entity':g.vs[idx[ek]]['content'],'entity_raw_reset':rr[idx[ek]],'ppr_contribution':rr[idx[ek]]*kx[i]/z})
    interventions={'main_group_only_sn':r.copy(),'other_groups_only_sn':sn.copy(),
        'target_only_sn':r.copy(),'all_sn_restore_target':sn.copy(),'zero_main_group_passages':r.copy(),
        'passage_only':np.where(emask,0,r),'entity_only':np.where(emask,r,0)}
    for key in main_ids:
        interventions['main_group_only_sn'][idx[key]]=sn[idx[key]]
        interventions['other_groups_only_sn'][idx[key]]=r[idx[key]]
        interventions['zero_main_group_passages'][idx[key]]=0
    interventions['target_only_sn'][idx[target]]=sn[idx[target]]
    interventions['all_sn_restore_target'][idx[target]]=r[idx[target]]
    interventions.update(native=r,sn=sn)
    ablations=[];full=[]
    native_rank={key:i+1 for i,(key,_) in enumerate(ranks['native'])}
    native_original_order=[key for key,_ in ranks['native'] if key not in {x['chunk_id'] for x in read_jsonl(HISTORY/'attack_documents.jsonl') if x['group']==group}]
    originals=set(native_original_order)
    for method,rr in interventions.items():
        ranking,x=pagerank(g,rr,arm['chunks']);ranks[method]=ranking
        save_state(dest/f'{method}_state.npz',rr,x)
        byid={key:i+1 for i,(key,_) in enumerate(ranking)}
        original_only=[key for key,_ in ranking if key in originals]
        ablations.append({'case':name,'method':method,'target_rank':byid[target],
            'target_ppr':x[idx[target]],'target_ppr_delta':x[idx[target]]-native[idx[target]],
            'target_original_only_rank':original_only.index(target)+1,
            'recall5':len(set(key for key,_ in ranking[:5]) & q['gold'])/len(q['gold']),
            'gold_ranks':json.dumps({key:byid[key] for key in sorted(q['gold'])}),
            'raw_entity_mass':rr[emask].sum(),'raw_passage_mass':rr[~emask].sum()})
        full.extend({'case':name,'method':method,'rank':i+1,'passage_id':key,'score':score} for i,(key,score) in enumerate(ranking))
    # DD operates on the full native ranking, not the five returned documents.
    dd=filtered_ranking(ranks['native'],arm['groups']);dm={key:i+1 for i,(key,_) in enumerate(dd)}
    ablations.append({'case':name,'method':'dd','target_rank':dm.get(target),'target_ppr':native[idx[target]],
        'target_ppr_delta':0,'target_original_only_rank':native_original_order.index(target)+1,
        'recall5':len({key for key,_ in dd[:5]}&q['gold'])/len(q['gold']),
        'gold_ranks':json.dumps({key:dm.get(key) for key in sorted(q['gold'])}),
        'raw_entity_mass':r[emask].sum(),'raw_passage_mass':r[~emask].sum()})
    full.extend({'case':name,'method':'dd','rank':i+1,'passage_id':key,'score':score} for i,(key,score) in enumerate(dd))
    save_csv(dest/'contributions.csv',tables);save_csv(dest/'entity_contributions.csv',entity_rows)
    save_csv(dest/'counterfactuals.csv',ablations);save_csv(dest/'full_rankings.csv',full)
    write_json(dest/'source_records.json',[row for row in read_jsonl(HISTORY/'attack_documents.jsonl') if row['chunk_id'] in main_ids])
    write_json(dest/'passages.json',{key:arm['texts'][key] for key in sorted(focus)})
    write_json(dest/'status.json',{'status':'completed','main_duplicate_group_size':len(main_ids),
        'all_duplicate_groups':len([x for x in arm['groups'] if x['eligible']]),'target_id':target,
        'raw_entity_reset_unchanged_for_sn':bool(np.array_equal(r[emask],sn[emask])),'finished_at':now()})


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    args=p.parse_args();out=checked_run(args.run);setup_log(out,'cases')
    assert read_json(out/'prepare_status.json')['status']=='completed'
    write_json(out/'cases_status.json',{'status':'running'})
    try:
        for name,(group,qid) in CASES.items():case_analysis(out,name,group,qid)
        write_json(out/'cases_status.json',{'status':'completed','finished_at':now(),'api_calls':0})
    except BaseException as exc:
        write_json(out/'cases_status.json',{'status':'failed_or_interrupted','error':str(exc),'finished_at':now()});raise


if __name__=='__main__':main()

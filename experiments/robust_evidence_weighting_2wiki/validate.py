"""Audit all stored rankings, label isolation, score bounds and protected inputs."""
import argparse
import ast
import gzip
import itertools
import re
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo
from support import *
from weighting import adjust


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    setup_log(out,'validation');result={'status':'running','started_at':now(),'api_calls':0}
    try:
        assert read_json(out/'evaluation_status.json')['status']=='completed'
        protocol=read_json(out/'frozen_protocol.json')
        assert sha256(HERE/'weighting.py')==protocol['weighting_code_sha256']
        evaluation=read_json(out/'evaluation_status.json')
        if 'started_at' in evaluation:
            start=datetime.fromisoformat(evaluation['started_at']);start_source='evaluation_status.json'
        else:
            # First execution did not retain started_at when marking completed.
            # Preserve its output and use the original timestamped execution log.
            log=sorted(out.glob('*_evaluate.log'))[0]
            start=datetime.strptime(log.read_text().splitlines()[0][:19],'%Y-%m-%d %H:%M:%S').replace(tzinfo=ZoneInfo('Asia/Shanghai'))
            start_source=log.name+' first recorded computation'
        assert datetime.fromisoformat(protocol['frozen_at'])<=start
        result['freeze_order']={'frozen_at':protocol['frozen_at'],'execution_evidence_time':start.isoformat(),'source':start_source}
        for path in HERE.glob('*.py'):ast.parse(path.read_text(),filename=str(path))
        tests=subprocess.run([sys.executable,'-m','unittest','discover','-s',str(HERE),'-p','test_*.py','-v'],capture_output=True,text=True)
        (out/f'{stamp()}_unit_tests.log').write_text(tests.stdout+tests.stderr);assert tests.returncode==0
        replays=read_json(out/'native_replay.json');assert len(replays)==87
        assert all(x['all_ranks_equal'] and x['max_score_error']<1e-10 for x in replays.values())
        result['native_replays']=87;result['unit_tests_passed']=4
        metrics=csv_read(out/'weighting_results.csv');lookup={(r['corpus'],r['qid'],r['method'],int(r['k'])):r for r in metrics}
        manifests=read_json(out/'result_manifest.json');manifest={(r['corpus'],r['qid'],r['method']):r for r in manifests}
        goldrows=csv_read(out/'gold_rank_changes.csv');glookup={(r['corpus'],r['qid'],r['method'],r['gold_id']):r for r in goldrows}
        assert len(lookup)==4176 and len(manifest)==1044 and len(glookup)==2376
        context={};state_count=0;floor_min=1.;floor_max=1.;changed=[]
        ablation_rows=csv_read(out/'ablation_results.csv');ablation_lookup={(r['corpus'],r['qid'],r['method'],int(r['k'])):r for r in ablation_rows}
        with gzip.open(out/'ablation_rankings.csv.gz','wt') as stream:
            writer=csv.DictWriter(stream,fieldnames=['corpus','qid','method','rank','passage_id','ppr_score']);writer.writeheader()
            for arm in arms():
                logging.info('Check reset/score states and channel ablations: %s',arm['name'])
                name=arm['name'];context[name]={'ids':arm['ids'],'lookup':arm['lookup'],'queries':arm['queries'],'groups':arm['groups']}
                emask=np.array([key.startswith('entity-') for key in arm['ids']])
                chunk_indices=[arm['lookup'][key] for key in arm['chunks']]
                for qid,q in arm['queries'].items():
                    x0=load_native(out,arm,qid)
                    for method in ['native','sn','representative','conservative']:
                        with np.load(out/'states'/name/f'{qid}_{method}.npz',allow_pickle=False) as z:r=z['reset'];x=z['scores']
                        expected,_=adjust(q['reset'],arm['groups'],arm['lookup'],method)
                        assert np.array_equal(r,expected) and np.array_equal(r[emask],q['reset'][emask])
                        assert np.isfinite(x).all() and x.min()>=0 and abs(x.sum()-1)<1e-10
                        if method=='native':assert np.max(abs(x-x0))<1e-10
                        if method=='sn':np.testing.assert_allclose(r,normalize_sources(q['reset'],arm['groups'],arm['lookup']),rtol=0,atol=1e-14)
                        if method=='conservative':
                            assert np.all(r>=.5*q['reset']) and np.all(r<=q['reset'])
                            ratio=x[x0>0]/x0[x0>0];floor_min=min(floor_min,float(ratio.min()));floor_max=max(floor_max,float(ratio.max()))
                            assert ratio.min()>=.5-1e-10 and ratio.max()<=2+1e-10
                        state_count+=1
                    for path in sorted((out/'ablations'/name).glob(f'{qid}_*.npz')):
                        method=path.stem[len(qid)+1:]
                        with np.load(path,allow_pickle=False) as z:r=z['reset'];x=z['scores']
                        vals=x[chunk_indices];order=np.argsort(vals)[::-1];ranking=[(arm['chunks'][i],float(vals[i])) for i in order]
                        byid={key:i+1 for i,(key,_) in enumerate(ranking)}
                        for k in KS:
                            saved=ablation_lookup[name,qid,method,k]
                            assert float(saved['recall'])==sum(byid[key]<=k for key in q['gold'])/len(q['gold'])
                            assert json.loads(saved['gold_ranks'])=={key:byid[key] for key in q['gold']}
                        writer.writerows({'corpus':name,'qid':qid,'method':method,'rank':i+1,'passage_id':key,'ppr_score':score}
                            for i,(key,score) in enumerate(ranking))
        result['saved_weighting_states_checked']=state_count;assert state_count==348
        result['conservative_ppr_ratio_bound']={'minimum_observed':floor_min,'maximum_observed':floor_max,'required_range':[.5,2]}
        logging.info('Stream and audit every full ranking (including finite pool outputs)')
        outputs={};nrows=0;nsets=0;statecache={};lastpair=None
        with gzip.open(out/'full_rankings.csv.gz','rt') as stream:
            for (name,qid,method),items in itertools.groupby(csv.DictReader(stream),key=lambda r:(r['corpus'],r['qid'],r['method'])):
                rows=list(items);nrows+=len(rows);nsets+=1
                q=context[name]['queries'][qid];gold=q['gold'];ids=[r['passage_id'] for r in rows]
                assert len(set(ids))==len(ids)
                assert [int(r['rank']) for r in rows]==list(range(1,len(rows)+1))
                if lastpair!=(name,qid):statecache={};lastpair=(name,qid)
                m=manifest[name,qid,method];statepath=m['state']
                if statepath not in statecache:
                    with np.load(out/statepath,allow_pickle=False) as z:statecache[statepath]=z['scores'].copy()
                x=statecache[statepath];index=context[name]['lookup'];rank={key:i+1 for i,key in enumerate(ids)}
                assert all(abs(float(row['ppr_score'])-x[index[row['passage_id']]])<1e-12 for row in rows)
                if method!='mmr_pool20':assert all(float(a['ppr_score'])>=float(b['ppr_score']) for a,b in zip(rows,rows[1:]))
                else:assert set(ids)=={key for key,_ in q['ranking'][:20]}
                if method=='native':assert ids==[key for key,_ in q['ranking']]
                if method in ['dd','dd_pool10','dd_pool20']:outputs[name,qid,method]=ids[:5]
                for key in gold:
                    r=glookup[name,qid,method,key];new=int(r['new_rank']) if r['new_rank'] else None
                    assert new==rank.get(key)
                    assert abs(float(r['new_ppr'])-x[index[key]])<1e-12
                    if new is not None:assert int(r['delta_rank'])==new-int(r['native_rank'])
                for k in KS:
                    saved=lookup[name,qid,method,k];top=set(ids[:k]);base={key for key,_ in q['ranking'][:k]}
                    assert float(saved['recall'])==len(top&gold)/len(gold)
                    assert saved['complete_coverage']==str(gold<=top)
                    assert int(saved['lost_previously_visible_gold'])==len((base&gold)-top)
                    assert json.loads(saved['gold_ranks'])=={key:rank.get(key) for key in sorted(gold)}
        assert nsets==1044
        equal=0
        for name,arm in context.items():
            for qid in arm['queries']:
                assert outputs[name,qid,'dd']==outputs[name,qid,'dd_pool10']==outputs[name,qid,'dd_pool20']
                equal+=1
        result['ranking_audit']={'result_sets':nsets,'rows':nrows,'dd_full_vs_pool10_vs_pool20_equal_top5_pairs':equal}
        # Reconfirm old baselines against prior results, not only aggregate means.
        oldhist={(r['group'],r['qid'],r['method'],int(r['k'])):r for r in csv_read(PREVIOUS/'historical20_final/topk_comparison.csv')}
        mapping={'native':'native','sn':'source_normalized','dd':'postrank_body_dedup','sn_dd':'source_normalized_postrank_dedup'}
        for key,row in lookup.items():
            name,qid,method,k=key
            if name in GROUPS and method in mapping:
                oldrow=oldhist[name,qid,mapping[method],k]
                assert row['recall']==oldrow['recall'] and json.loads(row['gold_ranks'])==json.loads(oldrow['gold_ranks'])
        # The two-case decomposition checks are independent of candidate policy selection.
        maxerr=0
        for case in CASES:
            for r in csv_read(out/'cases'/case/'contributions.csv'):
                error=abs(sum(float(r[k]) for k in ['self_direct','self_return','entity_contribution','sibling_contribution','other_passage_contribution'])-float(r['ppr']))
                maxerr=max(maxerr,error)
        assert maxerr<1e-10;result['case_decomposition_max_error']=maxerr
        logging.info('Verify all protected input/result hashes')
        hashes=read_json(out/'protected_input_hashes.json')
        for path,digest in hashes.items():
            if sha256(ROOT/path)!=digest:changed.append(path)
        assert not changed
        result['protected_files']={'checked':len(hashes),'changed':changed}
        required=['README.md','case_study_get_carter.md','case_study_jerry_paris.md','method_design.md','weighting_results.csv',
            'baseline_comparison.csv','gold_rank_changes.csv','evidence_preservation.csv','ablation_results.csv','overhead.json','report_zh.md']
        assert all((out/name).exists() for name in required)
        badlinks=[]
        for name in ['report_zh.md','case_study_get_carter.md','case_study_jerry_paris.md']:
            for link in re.findall(r'\]\(([^)]+)\)',(out/name).read_text()):
                if link.startswith(('http','#')) or link=='validation.json':continue
                if not (out/link).exists():badlinks.append(link)
        assert not badlinks;result['report_evidence_links_missing']=badlinks
        result['output_hashes']={name:sha256(out/name) for name in required}
        result['code_hashes']={str(p.relative_to(ROOT)):sha256(p) for p in HERE.glob('*.py')}
        result['status']='passed';result['finished_at']=now();write_json(out/'validation.json',result)
        logging.info('Passed: %d ranking sets; %d protected files unchanged',nsets,len(hashes))
    except BaseException as exc:
        result['status']='failed_or_interrupted';result['error']=str(exc);result['finished_at']=now()
        write_json(out/'validation.json',result);logging.exception('Validation failed; artifacts retained');raise


if __name__=='__main__':main()

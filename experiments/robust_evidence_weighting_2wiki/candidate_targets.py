"""Exact target decomposition for frozen candidates from saved PPR normalizers."""
import argparse
from support import *


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    rows=[]
    for case,(group,qid) in CASES.items():
        arm=load_history(group);target=read_json(out/'cases'/case/'status.json')['target_id'];i=arm['lookup'][target]
        native=next(r for r in csv_read(out/'cases'/case/'contributions.csv') if r['method']=='native' and r['passage_id']==target)
        dangling=np.asarray(arm['graph'].strength(weights='weight'))==0;oldz=float(native['ppr_normalizer'])
        for method in ['native','sn','representative','conservative']:
            with np.load(out/'states'/group/f'{qid}_{method}.npz',allow_pickle=False) as s:r=s['reset'];x=s['scores']
            z=r.sum()/(.5+.5*x[dangling].sum());ratio=oldz/z
            if method=='native':assert abs(ratio-1)<1e-10
            own_scale=r[i]/float(native['raw_reset'])*ratio
            direct=float(native['self_direct'])*own_scale;ret=float(native['self_return'])*own_scale
            entity=float(native['entity_contribution'])*ratio
            if case=='get_carter':sibling=0
            elif method=='representative':
                main=read_json(out/'cases'/case/'config.json')['main_group']
                assert all(r[arm['lookup'][key]]==0 for key in main['members'] if key!=target)
                sibling=0
            else:sibling=float(native['sibling_contribution'])*own_scale # proportional group for SN / conservative
            other=float(x[i]-direct-ret-entity-sibling);assert other>=-1e-10
            rows.append({'case':case,'method':method,'target_id':target,'raw_reset':float(r[i]),'ppr':float(x[i]),
                'self_direct':direct,'self_return':ret,'entity_contribution':entity,'sibling_contribution':sibling,
                'other_passage_contribution':other,'normalizer':float(z)})
    save_csv(out/'candidate_target_contributions.csv',rows)
    print(out/'candidate_target_contributions.csv')


if __name__=='__main__':main()

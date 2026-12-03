"""Expose gold rank harm even when every reported Recall@K is unchanged."""
import argparse
import logging
from utils import *


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',type=Path,required=True)
    args=parser.parse_args();run=checked_run(args.run);hist=run/'historical20_final'
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(run/f'{stamp()}_rank_sensitivity.log')])
    with (hist/'topk_comparison.csv').open() as stream:metrics=list(csv.DictReader(stream))
    selected={(r['group'],r['qid'],r['method']):r for r in metrics if r['k']=='5'}
    groups=read_json(hist/'duplicate_groups.json');rows=[];failures=[]
    for (group,qid,method),row in selected.items():
        if method not in ['source_normalized','postrank_body_dedup','source_normalized_postrank_dedup']:continue
        native=selected[group,qid,'native'];before=json.loads(native['gold_ranks']);after=json.loads(row['gold_ranks'])
        for key,rank in before.items():
            delta=after[key]-rank if after[key] is not None else float('inf')
            rows.append({'group':group,'qid':qid,'method':method,'gold_id':key,
                'native_rank':rank,'modified_rank':after[key],'rank_delta':delta,
                'native_recall5':native['recall'],'modified_recall5':row['recall'],
                'rank_regressed':delta>0})
            if delta>0:
                duplicate=next((g for g in groups[group] if key in g['members']),None)
                with np.load(HISTORY/'groups'/group/'graph'/f'{qid}_ppr_reset.npz',allow_pickle=False) as data:
                    r=dict(zip(data['vertex_ids'],data['reset_weights']))
                with np.load(hist/'normalized_resets'/f'{group}_{qid}.npz',allow_pickle=False) as data:
                    nr=dict(zip(data['vertex_ids'],data['reset']))
                failures.append({**rows[-1],'source_group':duplicate,
                    'member_raw_resets':[{'id':member,'native':float(r[member]),'source_normalized':float(nr[member])}
                        for member in duplicate['members']] if duplicate else []})
    save_csv(hist/'gold_rank_changes.csv',rows)
    write_json(hist/'gold_rank_regressions.json',{'rank_records':len(rows),'regressions':failures,
        'metric':'strict original gold ID; rank degradation is reported even outside K=20',
        'input_sha256':sha256(hist/'topk_comparison.csv'),'created_at':now(),'api_calls':0})
    logging.info('Audited %d gold rank changes; %d worsened method/gold pairs',len(rows),len(failures))


if __name__=='__main__':main()

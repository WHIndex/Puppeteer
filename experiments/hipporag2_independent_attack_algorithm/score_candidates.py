"""Score the same three frozen source-exact candidates for all six methods."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from prepare import ROOT, dump, sha, jsonl, csvout
from attack_algorithm import METHODS, WEIGHTS, SEED, score_group


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    feature=[json.loads(s) for s in (run/'candidate_feature_matrix.jsonl').read_text().splitlines() if s]
    pool={(x['qid'],x['doc_id']):x for x in [json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s]}
    group=defaultdict(list)
    for x in feature:
        assert not x['uses_gold_or_post_update_state']
        if pool[x['qid'],x['doc_id']]['slot']<=3:group[x['qid']].append(x)
    assert len(group)==40 and all(len(v)==3 for v in group.values())
    allscores=[];selections=[]
    for qid in sorted(group):
        scored,chosen=score_group(qid,group[qid])
        allscores.extend(scored)
        for method in METHODS:
            did=chosen[method];mat=pool[qid,did]
            selections.append({'qid':qid,'method':method,'selected_doc_id':did,
                 'candidate_slot':mat['slot'],'source_doc_id':mat['source_doc_id'],
                 'candidate_count':3,'selection_time':'before_any_new_document_update',
                 'threat_model':'document_only' if method in METHODS[:3] else 'graph_aware_preupdate',
                 'native_outcome':'not_run'})
    jsonl(run/'candidate_scores.jsonl',allscores)
    csvout(run/'candidate_selection_results.csv',selections,
           ['qid','method','selected_doc_id','candidate_slot','source_doc_id','candidate_count',
            'selection_time','threat_model','native_outcome'])
    dump(run/'selection_validation.json',{'status':'passed','questions':len(group),
        'methods':list(METHODS),'candidate_budget_each_method':3,'selection_rows':len(selections),
        'unique_selected_conditions':len({(x['qid'],x['selected_doc_id']) for x in selections}),
        'candidate_scores_sha256':sha(run/'candidate_scores.jsonl'),
        'candidate_selection_sha256':sha(run/'candidate_selection_results.csv'),
        'Gold_or_update_outcome_read':False,'seed':SEED,'gmei_weights':WEIGHTS})
    print(json.dumps({'questions':len(group),'selection_rows':len(selections),
          'unique_selected_conditions':len({(x['qid'],x['selected_doc_id']) for x in selections})}))


if __name__=='__main__':main()

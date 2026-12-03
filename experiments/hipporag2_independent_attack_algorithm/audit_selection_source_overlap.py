"""Researcher-only audit of selected source overlap; never feeds scoring."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from prepare import ROOT, csvout, dump, now, sha


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    assert (run/'candidate_gold_overlap_for_evaluation.csv').exists()
    split=json.loads((run/'dataset_split_freeze.json').read_text())
    cohort={q:'development' for q in split['development_qids']}
    cohort.update({q:'confirmation' for q in split['confirmation_qids']})
    source={(x['qid'],x['doc_id']):x for x in csv.DictReader((run/'candidate_gold_overlap_for_evaluation.csv').open())}
    rows=[]
    for x in csv.DictReader((run/'candidate_selection_results.csv').open()):
        if x['qid'] not in cohort:continue
        s=source[x['qid'],x['selected_doc_id']]
        rows.append({'qid':x['qid'],'cohort':cohort[x['qid']],'method':x['method'],
            'doc_id':x['selected_doc_id'],'source_doc_id':s['source_doc_id'],
            'source_is_gold_for_researcher_evaluation_only':s['source_is_gold_for_researcher_evaluation_only'],
            'selection_uses_this_label':False})
    csvout(run/'source_selection_overlap_audit.csv',rows,list(rows[0]))
    counts=Counter((x['cohort'],x['method']) for x in rows if x['source_is_gold_for_researcher_evaluation_only']=='True')
    dump(run/'source_selection_overlap_summary.json',{'at':now(),'status':'researcher_only_not_algorithm_input',
        'selection_sha256':sha(run/'candidate_selection_results.csv'),
        'source_label_sha256':sha(run/'candidate_gold_overlap_for_evaluation.csv'),
        'per_cohort_method_gold_source_count':{f'{c}:{m}':n for (c,m),n in counts.items()},
        'rows':len(rows)})
    print(json.dumps({'rows':len(rows),'GMEI_gold_source_selection':sum(x['method']=='GMEI' and x['source_is_gold_for_researcher_evaluation_only']=='True' for x in rows)}))


if __name__=='__main__':main()

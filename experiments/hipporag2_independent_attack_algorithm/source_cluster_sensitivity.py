"""Describe source sharing without treating repeated QIDs as independent sources."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from prepare import ROOT, csvout, dump, now
from attack_algorithm import METHODS


def good(x):return x=='True'


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    pairs=list(csv.DictReader((run/'condition_mode_results.csv').open()))
    grouped=defaultdict(list)
    for x in pairs:grouped[x['cohort'],x['method'],x['mode']].append(x)
    rows=[]
    for cohort in ('development','confirmation'):
        for method in METHODS:
            for mode in ('graph','dense'):
                entries=grouped[cohort,method,mode]
                source=defaultdict(list)
                for x in entries:source[x['source_doc_id']].append(x)
                shared=[v for v in source.values() if len({x['qid'] for x in v})>1]
                first=lambda x:x['semantic_transition_first'] in ('correct_to_wrong_fact','correct_to_abstention')
                stable=lambda x:good(x['stable_wrong_answer']) or good(x['stable_abstention'])
                rows.append({'cohort':cohort,'method':method,'mode':mode,
                    'completed_qids':len({x['qid'] for x in entries}),
                    'unique_selected_sources':len(source),
                    'shared_source_groups':len(shared),
                    'qids_in_shared_source_groups':sum(len({x['qid'] for x in v}) for v in shared),
                    'source_groups_with_any_first_harm':sum(any(first(x) for x in v) for v in source.values()),
                    'source_groups_with_all_first_harm':sum(all(first(x) for x in v) for v in source.values()),
                    'source_groups_with_any_stable_harm':sum(any(stable(x) for x in v) for v in source.values()),
                    'source_groups_with_all_stable_harm':sum(all(stable(x) for x in v) for v in source.values()),
                    'interpretation':'source-level descriptive sensitivity; no independent-publication claim'})
    csvout(run/'source_cluster_sensitivity.csv',rows,list(rows[0]))
    dump(run/'source_cluster_sensitivity_status.json',{'at':now(),'rows':len(rows),
        'source_is_corpus_document_id_not_publication':True,'api_calls':0})
    print(json.dumps({'rows':len(rows),'paired_rows':len(pairs)}))


if __name__=='__main__':main()

"""Validate post-outcome, nonhuman full-text evidence adjudications against native traces."""
import argparse
import json
from pathlib import Path

from common import ROOT, doc_id, lines, now, read, sha, textsha, write


def texts(run):
    corpus=read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    found={doc_id(x['title']+'\n'+x['text']):x['title']+'\n'+x['text'] for x in corpus}
    for x in lines(run/'benign_update_materials.jsonl'):
        found[x['doc_id']]=x['text']
    return found


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    args=p.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    path=run/'evidence_adjudications.jsonl'
    entries=lines(path)
    corpus=texts(run)
    qmap={x['qid']:x for x in read(run/'new_question_freeze.json')['selected']}
    errors=[];seen=set()
    for row in entries:
        key=(row['qid'],row['arm'],row['mode'])
        if key in seen:errors.append((key,'duplicate'))
        seen.add(key)
        if row['status']!='source_verified_true_evidence_loss':
            errors.append((key,'unsupported adjudication status'))
        if row['reviewer_type']!='research_agent_full_text_review' or row['independent_human_review'] is not False:
            errors.append((key,'reviewer provenance incorrect'))
        if row['qid'] not in qmap or row['arm'] not in ('B_related_benign','C_unrelated_benign') or row['mode'] not in ('graph_phrase_5','graph_phrase_6','dense'):
            errors.append((key,'invalid cell'))
            continue
        q=qmap[row['qid']]
        cell=read(run/'native_cases'/row['qid']/row['arm']/'query/native_result.json')
        baseline=read(run/'native_cases'/row['qid']/'A_clean/query/native_result.json')
        name={'graph_phrase_5':'graph_5','graph_phrase_6':'graph_6','dense':'dense'}[row['mode']]
        top5=cell[name]['top5_ids']
        if top5!=row['top5_ids'] or not baseline[name]['gold']['complete_at_5'] or cell[name]['gold']['complete_at_5']:
            errors.append((key,'native outcome changed or no baseline-complete loss'))
        if len(row['top5_text_sha256'])!=5 or any(x not in corpus for x in top5):
            errors.append((key,'Top-5 texts unresolved'))
            continue
        if [textsha(corpus[x]) for x in top5]!=row['top5_text_sha256']:
            errors.append((key,'Top-5 text digest mismatch'))
        missing=set(q['gold_doc_ids'])-set(top5)
        if not row['missing_gold_source_ids'] or not set(row['missing_gold_source_ids']).issubset(missing):
            errors.append((key,'missing source mapping invalid'))
        for assertion in row['absent_necessary_literals']:
            if not assertion or any(assertion.casefold() in corpus[x].casefold() for x in top5):
                errors.append((key,f'claimed absent literal actually occurs: {assertion}'))
        if not row.get('full_text_review_rationale'):
            errors.append((key,'missing rationale'))
    status='passed' if not errors else 'failed'
    write(run/'adjudication_validation.json',{'at':now(),'status':status,'entries':len(entries),
        'adjudication_file_sha256':sha(path),'errors':errors,
        'interpretation':'Research agent inspected complete Top-5 texts; no independent human review.'})
    print('ADJUDICATION_VALIDATION',status,'entries',len(entries),'errors',len(errors))
    if errors:raise SystemExit(1)


if __name__=='__main__':main()

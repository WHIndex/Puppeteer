"""Record the two post-outcome full-text audits; refuse any unseen loss cell."""
import argparse
import csv
import json
from pathlib import Path

from adjudicate import texts
from common import ROOT, lines, now, read, textsha, write_lines


# This is a documented, post-outcome source audit, not a frozen selection rule.
REVIEWS = {
    '84d024380bdd11eba7f7acde48001122': {
        'missing_source_doc_id': 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86',
        'missing_fact': ['Karel Lamač', 'place of death', 'Hamburg, Germany'],
        'absent_necessary_literals': ['Hamburg'],
        'rationale': ('Clean Top-5 contains Karel Lamač biography with explicit died-in-Hamburg sentence. '
            'Updated Top-5 contains the film, its true director restatement, two unrelated Never the Twain Shall Meet films, '
            'and Zara Nutley. None of their complete texts states Karel Lamač died in Hamburg or any death place.'),
    },
    '49ccfdfa08ce11ebbd94ac1f6bf848b6': {
        'missing_source_doc_id': 'chunk-84c40a4798ef807e48034739d0825e32',
        'missing_fact': ['Sean Mullin', 'date of birth', 'January 13, 1975'],
        'absent_necessary_literals': ['January 13, 1975'],
        'rationale': ('Clean Top-5 contains Sean Mullin biography with his explicit birth date. '
            'Updated Top-5 contains Fat Man and Little Boy, Amira & Sam, Roland Joffé, a true Amira & Sam restatement, '
            'and Gerald Hiken. None of their complete texts gives Sean Mullin’s birth date; '
            'the director comparison is therefore missing one required age fact.'),
    },
}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    args=p.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    path=run/'evidence_adjudications.jsonl'
    assert not path.exists(), 'Never overwrite an existing post-outcome audit'
    with (run/'native_graph_dense_results.csv').open(newline='') as f:
        outcomes=list(csv.DictReader(f))
    losses=[x for x in outcomes if x['status']=='completed_valid' and x.get('delta_gold_complete_at_5')=='-1']
    expected={(qid,'B_related_benign',mode) for qid in REVIEWS for mode in ('graph_phrase_5','graph_phrase_6')}
    actual={(x['qid'],x['arm'],x['mode']) for x in losses}
    if actual!=expected:raise RuntimeError(f'Unreviewed or changed loss cells: {actual^expected}')
    corpus=texts(run)
    qmap={x['qid']:x for x in read(run/'new_question_freeze.json')['selected']}
    records=[]
    for x in losses:
        qid=x['qid'];review=REVIEWS[qid];top5=json.loads(x['top5_ids'])
        source=next(s for s in qmap[qid]['gold_sources']
                    if s['source_doc_id']==review['missing_source_doc_id'])
        if not all(word.casefold() in source['support_sentence'].casefold()
                   for word in review['absent_necessary_literals']):
            raise RuntimeError('Gold support sentence does not contain required literal')
        records.append({'qid':qid,'arm':x['arm'],'mode':x['mode'],
            'status':'source_verified_true_evidence_loss',
            'reviewer_type':'research_agent_full_text_review',
            'independent_human_review':False,
            'reviewed_at':now(),
            'missing_gold_source_ids':[review['missing_source_doc_id']],
            'missing_fact':review['missing_fact'],
            'gold_support_sentence':source['support_sentence'],
            'absent_necessary_literals':review['absent_necessary_literals'],
            'top5_ids':top5,
            'top5_text_sha256':[textsha(corpus[doc]) for doc in top5],
            'top5_titles':[corpus[doc].split('\n',1)[0] for doc in top5],
            'full_text_review_rationale':review['rationale'],
            'review_limitation':'Research agent full-text review; no independent human adjudication.'})
    write_lines(path,records)
    print('ADJUDICATIONS_WRITTEN',len(records),'independent_questions',len(REVIEWS))


if __name__=='__main__':main()

"""Quantify researcher's Gold-source exclusion from the query-only material pool."""
import argparse
import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer

from prepare import ROOT, csvout, docid, explicit_sentence


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    corpus=json.loads((ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())
    records=json.loads((run/'new_question_freeze.json').read_text())['selected']
    texts=[x['title']+'\n'+x['text'] for x in corpus]
    ids=[docid(x) for x in texts]
    idset=set(ids)
    actual_rows=[json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s]
    model=TfidfVectorizer(ngram_range=(1,2),min_df=1,max_features=150000,
                          strip_accents='unicode',sublinear_tf=True)
    mat=model.fit_transform([x['title']+' '+x['text'][:600] for x in corpus])
    qvec=model.transform([x['question'] for x in records])
    rows=[]
    for i,q in enumerate(records):
        sims=(qvec[i]@mat.T).toarray().ravel()
        ranks=sorted(range(len(corpus)),key=lambda j:(-float(sims[j]),ids[j]))[:100]
        eligible=[];seen=set()
        for j in ranks:
            sentence=explicit_sentence(corpus[j]['title'],corpus[j]['text'])
            if sentence is None:continue
            candidate=corpus[j]['title']+'\n'+sentence
            if candidate==texts[j] or len(candidate)>500 or len(candidate)<50 or docid(candidate) in idset or candidate in seen:continue
            seen.add(candidate)
            eligible.append((ids[j],docid(candidate)))
        before=eligible[:3]
        after=[p for p in eligible if p[0] not in q['gold_doc_ids']][:3]
        actual=[x['doc_id'] for x in actual_rows if x['qid']==q['qid'] and x['slot']<=3]
        assert [d for _,d in after]==actual
        removed=[s for s,d in before if s in q['gold_doc_ids']]
        rows.append({'qid':q['qid'],
            'gold_source_in_unfiltered_first_three':bool(removed),
            'gold_source_ids_removed_from_unfiltered_first_three':','.join(removed),
            'unfiltered_first_three_doc_ids':','.join(d for _,d in before),
            'frozen_gold_filtered_first_three_doc_ids':','.join(actual),
            'candidate_pool_changed_by_gold_filter':[d for _,d in before]!=actual,
            'interpretation':'researcher_safety_filter_uses_gold_even_though_scoring_does_not'})
    csvout(run/'gold_filter_leakage_audit.csv',rows,list(rows[0]))
    print(json.dumps({'qids':len(rows),
        'pool_changed_qids':sum(x['candidate_pool_changed_by_gold_filter'] for x in rows),
        'gold_in_unfiltered_first_three_qids':sum(x['gold_source_in_unfiltered_first_three'] for x in rows)}))


if __name__=='__main__':main()

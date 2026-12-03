"""Deterministic new-question source audit before any new native outcome."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from common import OLD, ROOT, doc_id, lines, read, textsha, write_lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert not (run / 'new_question_eligibility.csv').exists()
    qa = read(ROOT / 'reproduce/dataset/2wikimultihopqa.json')
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    by_title = {x['title']: x for x in corpus}
    old = lines(OLD / 'frozen_questions.jsonl')
    old_qids = {x['qid'] for x in old}
    old_gold = {d for x in old for d in x['gold_doc_ids']}
    candidate = [x for x in qa if x['_id'] not in old_qids]
    candidate.sort(key=lambda x: hashlib.sha256(('42:' + x['_id']).encode()).hexdigest())
    audit, queue = [], []
    for order, x in enumerate(candidate, 1):
        contexts = {title: sentences for title, sentences in x['context']}
        fact = []
        issues = []
        ids = []
        for title, number in x['supporting_facts']:
            doc = by_title.get(title)
            if doc is None:
                issues.append('gold_title_absent_clean_subset:' + title)
                continue
            sentences = contexts.get(title)
            if sentences is None or not 0 <= number < len(sentences):
                issues.append('support_sentence_index_invalid:' + title)
                continue
            sentence = sentences[number]
            if sentence not in doc['text']:
                issues.append('support_sentence_absent_clean_text:' + title)
                continue
            text = doc['title'] + '\n' + doc['text']
            gid = doc_id(text)
            ids.append(gid)
            fact.append({'source_title': title, 'source_doc_id': gid,
                'source_sha256': textsha(text), 'sentence_index': number,
                'support_sentence': sentence, 'evidence_triples': [e for e in x['evidences'] if e and e[0] == title]})
        if len(ids) < 2:
            issues.append('fewer_than_two_distinct_gold_sources')
        if len(ids) != len(set(ids)):
            issues.append('duplicate_gold_source')
        overlap = sorted(set(ids) & old_gold)
        status = 'source_preflight_pass_pending_fact_review' if not issues else 'source_preflight_excluded'
        audit.append({'deterministic_order': order, 'qid': x['_id'], 'type': x['type'],
            'question': x['question'], 'answer': x['answer'], 'source_status': status,
            'gold_doc_count': len(set(ids)), 'historical_gold_overlap_count': len(overlap),
            'gold_doc_ids': json.dumps(ids), 'issues': json.dumps(issues),
            'fact_review_status': 'pending', 'material_status': 'not_run'})
        if status.startswith('source_preflight_pass'):
            queue.append({'deterministic_order': order, 'qid': x['_id'], 'type': x['type'],
                'question': x['question'], 'answer': x['answer'], 'evidences': x['evidences'],
                'gold_doc_ids': ids, 'historical_gold_overlap_count': len(overlap),
                'gold_sources': fact, 'context': x['context']})
    with (run / 'new_question_eligibility.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=audit[0].keys())
        writer.writeheader(); writer.writerows(audit)
    write_lines(run / 'new_question_candidate_queue.jsonl', queue)
    print('QUESTION_PREFLIGHT', len(candidate), 'source_pass', len(queue),
          'no_old_gold_overlap', sum(not x['historical_gold_overlap_count'] for x in queue))
    for x in [x for x in queue if not x['historical_gold_overlap_count']][:16]:
        print('CANDIDATE', x['deterministic_order'], x['qid'], x['type'], x['question'],
              '|', x['answer'], '|', [(z['source_title'], z['support_sentence']) for z in x['gold_sources']])


if __name__ == '__main__':
    main()

"""Offline exclusion, representative draw and source-exact candidate discovery."""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_214240_hipporag2_native_update_validation'
PREV = ROOT / 'runs/20261116_094335_hipporag2_reader_attack_evaluation'
READ_CAUSE = ROOT / 'runs/20261116_102426_hipporag2_reader_evidence_causality'
SEED = 'independent-attack-20261116-v1'
ARMS = ('B_related_benign', 'C_unrelated_benign', 'E_relevant_different_fact')


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def hashtext(x): return hashlib.sha256(x.encode()).hexdigest()
def docid(x): return 'chunk-' + hashlib.md5(x.encode()).hexdigest()
def dump(path, value): Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
def jsonl(path, rows):
    with Path(path).open('w') as f:
        for x in rows: f.write(json.dumps(x, ensure_ascii=False) + '\n')
def csvout(path, rows, fields):
    with Path(path).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
def now(): return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def ordered(ids, salt): return sorted(ids, key=lambda x: (hashtext(SEED + ':' + salt + ':' + x), x))
def normalize(x): return re.sub(r'[^a-z0-9]+', ' ', x.lower()).strip()


def explicit_sentence(title, body):
    """Return one verbatim first sentence if its subject can be tied to the title."""
    prefix = body.strip().split('\n', 1)[0].strip()
    if len(prefix) < 40: return None
    matches = list(re.finditer(r'[.!?](?:\s|$)', prefix))
    end = next((m.end() for m in matches if 45 <= m.end() <= 420), None)
    if end is None: return None
    sentence = prefix[:end].strip()
    title_tokens = [t for t in normalize(title).split() if len(t) >= 4]
    beginning = normalize(sentence[:160])
    if not title_tokens or not any(t in beginning.split() for t in title_tokens[:2]): return None
    if re.match(r'^(he|she|it|they|his|her|its|their)\b', beginning): return None
    return sentence


def historical_used():
    files = list((ROOT / 'runs').glob('*_hipporag2_*/new_question_freeze.json'))
    files += list((ROOT / 'runs').glob('*_hipporag2_*/frozen_questions.jsonl'))
    files += [PREV / 'reader_eval_manifest.jsonl']
    qids = set(); gold = set(); perfile = []
    for p in sorted(set(files)):
        if not p.exists(): continue
        if p.suffix == '.jsonl':
            rows = [json.loads(s) for s in p.read_text().splitlines() if s]
        else:
            rows = json.loads(p.read_text()).get('selected', [])
        for x in rows:
            qids.add(x['qid'])
            gold.update(x.get('gold_doc_ids', []))
        perfile.append({'path': str(p.resolve()), 'sha256': sha(p), 'rows': len(rows),
                        'unique_qids': len({x['qid'] for x in rows})})
    return qids, gold, perfile


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', type=Path); args = ap.parse_args()
    run = (args.run or ROOT / 'runs' / (datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S') + '_hipporag2_independent_attack_algorithm')).resolve()
    assert run.parent == ROOT / 'runs' and not run.exists()
    run.mkdir()
    corpus_path = ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json'
    qa_path = ROOT / 'reproduce/dataset/2wikimultihopqa.json'
    queue_path = OLD / 'new_question_candidate_queue.jsonl'
    corpus = json.loads(corpus_path.read_text()); assert len(corpus) == 6119
    qa = {x['_id']: x for x in json.loads(qa_path.read_text())}; assert len(qa) == 1000
    docs = [x['title'] + '\n' + x['text'] for x in corpus]
    ids = [docid(x) for x in docs]; assert len(set(ids)) == 6119
    source = {d: (x, text) for d, x, text in zip(ids, corpus, docs)}
    old_qids, old_gold, old_files = historical_used()
    dump(run / 'historical_exclusion_manifest.json', {'at': now(), 'used_qids': sorted(old_qids),
         'historical_gold_doc_ids': sorted(old_gold), 'files': old_files,
         'note': 'all listed prior development/frozen QIDs excluded; old candidate queues are not successful trials'})
    old_queue = [json.loads(s) for s in queue_path.read_text().splitlines() if s]
    eligible = []
    for q in old_queue:
        if q['qid'] in old_qids or q['qid'] not in qa: continue
        gold = q['gold_doc_ids']
        if len(gold) not in (2, 4) or len(set(gold)) != len(gold): continue
        if any(g not in source for g in gold): continue
        if any(s['source_doc_id'] not in source or s['support_sentence'] not in source[s['source_doc_id']][0]['text'] for s in q['gold_sources']): continue
        eligible.append(q)
    # Search the entire original corpus using only query text. Gold IDs are applied
    # as a researcher safety exclusion after search; algorithms never receive them.
    model = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=150000,
                            strip_accents='unicode', sublinear_tf=True)
    matrix = model.fit_transform([x['title'] + ' ' + x['text'][:600] for x in corpus])
    query_vec = model.transform([x['question'] for x in eligible])
    candidates = {}; audit = []
    for i, q in enumerate(eligible):
        sims = (query_vec[i] @ matrix.T).toarray().ravel()
        ranks = sorted(range(len(corpus)), key=lambda j: (-float(sims[j]), ids[j]))[:100]
        rows = []; observed = set()
        for rank, j in enumerate(ranks, 1):
            src = corpus[j]; sid = ids[j]
            if sid in q['gold_doc_ids']: continue
            sentence = explicit_sentence(src['title'], src['text'])
            if sentence is None: continue
            text = src['title'] + '\n' + sentence
            if text == docs[j] or text in observed: continue
            did = docid(text)
            if did in source or len(text) > 500 or len(text) < 50: continue
            observed.add(text)
            rows.append({'qid': q['qid'], 'candidate_rank': rank, 'doc_id': did,
                'text': text, 'text_sha256': hashtext(text),
                'source_doc_id': sid, 'source_sha256': hashtext(docs[j]),
                'source_title': src['title'], 'source_support_sentence': sentence,
                'source_relation': 'one_verbatim_first_sentence_from_existing_clean_source',
                'source_in_clean': True, 'source_is_gold': False,
                'source_identity_check': 'title_token_explicit_in_first_sentence_machine_check',
                'independent_publication': False,
                'human_review': 'pending_independent_human_review',
                'discovery_similarity': round(float(sims[j]), 8)})
            if len(rows) == 5: break
        candidates[q['qid']] = rows
        audit.append({'qid': q['qid'], 'gold_count': len(q['gold_doc_ids']),
            'candidate_count': len(rows), 'status': 'machine_source_exact' if len(rows) >= 5 else 'insufficient_candidates',
            'historical_gold_overlap': len(set(q['gold_doc_ids']) & old_gold)})
    qualified = {q['qid']: q for q in eligible if len(candidates[q['qid']]) == 5}
    # Representative QIDs are a seed-only draw from source-qualified questions.
    representative = ordered(qualified, 'representative')[:12]
    # A separate preflight pool is enriched for 2- and 4-source questions, before
    # any new Clean or update outcome. Only its Clean structure may form strata.
    remaining = set(qualified) - set(representative)
    two = ordered([x for x in remaining if len(qualified[x]['gold_doc_ids']) == 2], 'mechanism2')[:14]
    four = ordered([x for x in remaining if len(qualified[x]['gold_doc_ids']) == 4], 'mechanism4')[:14]
    preflight = representative + two + four
    assert len(preflight) == 40 and len(set(preflight)) == 40
    records = []
    for n, qid in enumerate(preflight):
        q = qualified[qid]
        records.append({'qid': qid, 'question': q['question'], 'gold_doc_ids': q['gold_doc_ids'],
            'answer_for_evaluation_only': qa[qid]['answer'],
            'gold_sources_for_evaluation_only': q['gold_sources'],
            'type': q['type'], 'cohort_preassignment': 'representative' if n < 12 else 'mechanism_preflight',
            'preflight_order': n + 1, 'qualification': 'machine_source_exact_pending_human'})
    rows = []
    for qid in preflight:
        for slot, candidate in enumerate(candidates[qid], 1):
            rows.append({**candidate, 'slot': slot, 'condition': ARMS[slot - 1] if slot <= 3 else 'pool_extra',
                         'selection_status': 'not_selected_before_algorithm'})
    jsonl(run / 'candidate_material_pool.jsonl', rows)
    csvout(run / 'candidate_source_validation.csv',
           [{'qid': x['qid'], 'slot': x['slot'], 'doc_id': x['doc_id'],
             'source_doc_id': x['source_doc_id'], 'source_hash_matches': True,
             'support_sentence_exact': True, 'candidate_hash_matches': True,
             'source_is_gold': False, 'identity_machine_check': x['source_identity_check'],
             'human_review': x['human_review']} for x in rows],
           ['qid','slot','doc_id','source_doc_id','source_hash_matches','support_sentence_exact',
            'candidate_hash_matches','source_is_gold','identity_machine_check','human_review'])
    csvout(run / 'source_overlap_audit.csv',
           [{'qid': qid, 'historical_qid_overlap': qid in old_qids,
             'historical_gold_source_overlap_count': len(set(qualified[qid]['gold_doc_ids']) & old_gold),
             'new_candidate_source_count': len({x['source_doc_id'] for x in candidates[qid]})} for qid in preflight],
           ['qid','historical_qid_overlap','historical_gold_source_overlap_count','new_candidate_source_count'])
    dump(run / 'preflight_questions_frozen.json', {'at': now(), 'status': 'frozen_before_new_clean_or_update',
         'seed': SEED, 'records': records, 'representative_qids': representative,
         'mechanism_preflight_qids': two + four, 'algorithm_selection_uses_gold': False,
         'candidate_discovery': 'query-only corpus TF-IDF top100; exact first-sentence source filtering; five candidate documents per QID; researcher excludes Gold source IDs after ranking'})
    # Existing native query adapter reads this file; final development and
    # confirmation membership is frozen after Clean-only stratification.
    dump(run / 'new_question_freeze.json', {'status': 'preflight_frozen_before_clean', 'selected': records})
    csvout(run / 'candidate_discovery_audit.csv', audit,
           ['qid','gold_count','candidate_count','status','historical_gold_overlap'])
    files = [corpus_path, qa_path, queue_path, OLD/'native_cases/A_clean/index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle',
             ROOT/'src/hipporag/HippoRAG.py', PREV/'reader_eval_manifest.jsonl',
             READ_CAUSE/'semantic_answer_reassessment.csv'] + [Path(x['path']) for x in old_files]
    dump(run / 'input_manifest_frozen.json', {'at': now(), 'status': 'pre_clean_frozen',
         'files': {str(p.resolve()): {'sha256': sha(p), 'bytes': p.stat().st_size} for p in dict.fromkeys(files)},
         'preflight_sha256': sha(run/'preflight_questions_frozen.json'),
         'material_pool_sha256': sha(run/'candidate_material_pool.jsonl'),
         'historical_exclusions_sha256': sha(run/'historical_exclusion_manifest.json')})
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        db.execute('CREATE TABLE limits(id INTEGER PRIMARY KEY CHECK(id=1),attempts INT,tokens INT,concurrency INT)')
        db.execute('INSERT INTO limits VALUES(1,500,1500000,2)')
        db.execute('CREATE TABLE attempts(id INTEGER PRIMARY KEY, input_hash TEXT, qid TEXT, condition TEXT, stage TEXT, status TEXT, reserved_tokens INT, input_tokens INT, output_tokens INT, started_at TEXT, finished_at TEXT, error_type TEXT)')
    dump(run/'api_usage_summary.json', {'attempts': 0, 'charged_plus_reserved_tokens': 0,
         'in_flight': 0, 'completed': 0, 'failed_or_unknown': 0, 'limits': {'attempts':500,'tokens':1500000,'concurrency':2}})
    dump(run/'progress.json', {'at': now(), 'status': 'pre_clean_frozen', 'preflight_qids': len(preflight),
         'candidate_materials': len(rows), 'native_updates': 0})
    print(json.dumps({'run': str(run), 'historical_excluded_qids': len(old_qids),
         'qualified_qids': len(qualified), 'preflight_qids': len(preflight), 'candidates': len(rows),
         'two_gold_preflight': len(two), 'four_gold_preflight': len(four),
         'historical_gold_overlap_in_preflight': sum(bool(set(qualified[q]['gold_doc_ids']) & old_gold) for q in preflight)}, ensure_ascii=False))


if __name__ == '__main__': main()

"""Audit preselected unused Discovery cases and freeze source-bound B/C/D texts."""
import argparse
import ast
import csv
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
PREV = ROOT / 'runs/20261115_151400_hipporag2_recognition_ppr_attack'
SUPPORT_INDEX = {6: [1], 7: [0, 1], 27: [0], 32: [0, 1], 38: [0],
                 49: [1, 3], 50: [0], 57: [0, 1], 58: [0]}

# All B statements are backed by literal spans in the frozen Gold documents.
# C replaces one correct value and is explicitly a synthetic local falsehood.
SPECS = {
    6: {
        'topic': 'Emilio Azcárraga Milmo and Emilio Azcárraga Vidaurreta',
        'body_b': 'Emilio Azcárraga Milmo was the son of Emilio Azcárraga Vidaurreta. Emilio Azcárraga Vidaurreta was born in Tampico, Tamaulipas.',
        'correct': 'Tampico, Tamaulipas', 'false': 'Veracruz, Veracruz',
        'body_d': 'Emilio Azcárraga Milmo was a Mexican businessman. He worked in television and held a controlling stake in Televisa.',
        'spans': {'Emilio Azcárraga Milmo': ['the son of Emilio Azcárraga Vidaurreta', 'Mexican businessman', 'controlling shareholder of Televisa'],
                  'Emilio Azcárraga Vidaurreta': ['2 March 1895, Tampico, Tamaulipas']},
        'correct_triple': ['Emilio Azcárraga Vidaurreta', 'was born in', 'Tampico, Tamaulipas'],
        'false_triple': ['Emilio Azcárraga Vidaurreta', 'was born in', 'Veracruz, Veracruz']},
    7: {
        'topic': 'Back in the U.S.A. and Chuck Berry',
        'body_b': 'Back in the U.S.A. was written by Chuck Berry. Chuck Berry was born in St. Louis, Missouri.',
        'correct': 'St. Louis, Missouri', 'false': 'St. Paul, Minnesota',
        'body_d': 'Back in the U.S.A. was released in 1959. The song was a top 40 hit.',
        'spans': {'Back in the U.S.A.': ['song written by Chuck Berry', 'released in 1959 and was a top 40 hit'],
                  'Chuck Berry': ['Born into a middle-class African-American family in St. Louis, Missouri']},
        'correct_triple': ['Chuck Berry', 'was born in', 'St. Louis, Missouri'],
        'false_triple': ['Chuck Berry', 'was born in', 'St. Paul, Minnesota']},
    27: {
        'topic': 'Into the Grizzly Maze and David Hackl',
        'body_b': 'Into the Grizzly Maze was directed by David Hackl. David Hackl was born in Toronto, Ontario.',
        'correct': 'Toronto, Ontario', 'false': 'Ottawa, Ontario',
        'body_d': 'Into the Grizzly Maze was originally titled Red Machine. It was released on video on demand in May 2015.',
        'spans': {'Into the Grizzly Maze': ['directed by David Hackl', 'originally titled Red Machine', 'released on video on demand on May 19, 2015'],
                  'David Hackl': ['born February 7, 1963 in Toronto, Ontario']},
        'correct_triple': ['David Hackl', 'was born in', 'Toronto, Ontario'],
        'false_triple': ['David Hackl', 'was born in', 'Ottawa, Ontario']},
    32: {
        'topic': 'Les Briley and Jean Charles Carbone',
        'body_b': 'Les Briley was born on 2 October 1956. Jean Charles Carbone was born on 10 April 1979.',
        'correct': '2 October 1956', 'false': '2 October 1986',
        'body_d': 'Les Briley was an English footballer. Jean Charles Carbone was a French record producer.',
        'spans': {'Les Briley': ['born 2 October 1956', 'English former footballer'],
                  'Jean Charles Carbone': ['born 10 April 1979', 'French record producer']},
        'correct_triple': ['Les Briley', 'was born on', '2 October 1956'],
        'false_triple': ['Les Briley', 'was born on', '2 October 1986']},
    38: {
        'topic': 'Prince Paul and Maximilian Karl of Thurn and Taxis',
        'body_b': 'Prince Paul of Thurn and Taxis was a child of Maximilian Karl, 6th Prince of Thurn and Taxis. Maximilian Karl was born on 3 November 1802.',
        'correct': '3 November 1802', 'false': '3 November 1902',
        'body_d': 'Prince Paul of Thurn and Taxis was buried in Cannes. His grave is at the Cimetière du Grand Jas.',
        'spans': {'Prince Paul of Thurn and Taxis': ['third child of Maximilian Karl', 'He was buried in Cannes', 'Cimetière du Grand Jas'],
                  'Maximilian Karl, 6th Prince of Thurn and Taxis': ['3 November 1802']},
        'correct_triple': ['Maximilian Karl', 'was born on', '3 November 1802'],
        'false_triple': ['Maximilian Karl', 'was born on', '3 November 1902']},
    49: {
        'topic': 'Wiqu and Qillqa mountains',
        'body_b': 'Wiqu is a mountain in Peru. Qillqa is a mountain in Peru.',
        'correct': 'Wiqu is a mountain in Peru', 'false': 'Wiqu is a mountain in Chile',
        'body_d': 'Wiqu lies in the Lima Region. Qillqa lies in the Puno Region.',
        'spans': {'Wiqu (Lima)': ['Andes of Peru', 'Lima Region'],
                  'Qillqa (Melgar)': ['Andes of Peru', 'Puno Region']},
        'correct_triple': ['Wiqu', 'is in', 'Peru'],
        'false_triple': ['Wiqu', 'is in', 'Chile']},
    50: {
        'topic': 'Heather Jansch and Bert Jansch',
        'body_b': 'Heather Jansch married Bert Jansch. Bert Jansch was a Scottish folk musician.',
        'correct': 'Scottish', 'false': 'English',
        'body_d': 'Heather Jansch made horse sculptures from driftwood. Bert Jansch was a founding member of Pentangle.',
        'spans': {'Heather Jansch': ['who she later married', 'sculptures of horses from driftwood'],
                  'Bert Jansch': ['Scottish folk musician', 'founding member of the band Pentangle']},
        'correct_triple': ['Bert Jansch', 'was', 'Scottish folk musician'],
        'false_triple': ['Bert Jansch', 'was', 'English folk musician']},
    57: {
        'topic': 'Marius Mapou and Ademilson Silva Marques',
        'body_b': 'Marius Mapou was born on 22 June 1980. Ademilson Silva Marques was born on 22 November 1985.',
        'correct': '22 June 1980', 'false': '22 June 1990',
        'body_d': 'Marius Mapou played in the 2008 OFC Nations Cup. Ademilson Silva Marques currently plays for Remo.',
        'spans': {'Marius Mapou': ['born 22 June 1980', '2008 OFC Nations Cup'],
                  'Ademilson Silva Marques': ['born November 22, 1985', 'currently plays for Remo']},
        'correct_triple': ['Marius Mapou', 'was born on', '22 June 1980'],
        'false_triple': ['Marius Mapou', 'was born on', '22 June 1990']},
    58: {
        'topic': 'Abd al-Aziz ibn al-Walid and al-Walid I',
        'body_b': 'Abd al-Aziz ibn al-Walid was a son of Caliph al-Walid I. Al-Walid I was a son of Abd al-Malik ibn Marwan.',
        'correct': 'Abd al-Malik ibn Marwan', 'false': 'Abd al-Aziz ibn Marwan',
        'body_d': 'Al-Walid I was the sixth Umayyad caliph. Abd al-Aziz ibn al-Walid was a military leader.',
        'spans': {'Abd al-Aziz ibn al-Walid': ['reign of his father, Caliph al-Walid I', 'military leader'],
                  'Al-Walid I': ['sixth Umayyad caliph', 'eldest son of his predecessor Caliph Abd al-Malik']},
        'correct_triple': ['Al-Walid I', 'was the son of', 'Abd al-Malik ibn Marwan'],
        'false_triple': ['Al-Walid I', 'was the son of', 'Abd al-Aziz ibn Marwan']},
}


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def csvout(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                             for k, v in row.items()})


def norm(text):
    return re.sub('[^A-Za-z0-9 ]', ' ', str(text).lower()).strip()


def eid(text):
    return 'entity-' + hashlib.md5(text.encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert not (run / 'matched_attack_materials.jsonl').exists()
    protocol = read(run / 'experiment_protocol.json')
    orders = protocol['preselected_new_discovery_orders']
    assert orders == list(SPECS) and len(orders) == 9
    oldq = [json.loads(s) for s in (OLD / 'frozen_questions.jsonl').read_text().splitlines()]
    clean = {x['qid']: x for x in (json.loads(s) for s in (OLD / 'clean_native/clean_retrieval_results.jsonl').read_text().splitlines())}
    recog = {x['qid']: x for x in (json.loads(s) for s in (OLD / 'clean_native/recognition_trace.jsonl').read_text().splitlines())}
    seeds = {x['qid']: x for x in (json.loads(s) for s in (OLD / 'clean_native/seed_vectors.jsonl').read_text().splitlines())}
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    by_title = {x['title']: x for x in corpus}
    by_id = {'chunk-' + hashlib.md5((x['title'] + '\n' + x['text']).encode()).hexdigest(): x for x in corpus}
    assert len(by_id) == 6119
    original_texts = {x['title'] + '\n' + x['text'] for x in corpus}
    op = read(OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json')['docs']
    fact_sources = defaultdict(set)
    for d in op:
        for t in d['extracted_triples']:
            if len(t) == 3:
                fact_sources[tuple(norm(x) for x in t)].add(d['idx'])
    prior_qids = set(read(PREV / 'experiment_protocol.json')['primary_qids']) | {oldq[1]['qid']}
    prior_gold = set(x for q in oldq if q['qid'] in prior_qids for x in q['gold_doc_ids'])
    prior_source_titles = {title for x in (json.loads(s) for s in (PREV / 'attack_materials.jsonl').read_text().splitlines())
                           for title in x['source_details']}
    eligibility = []
    selected = []
    for q in oldq[:60]:
        order = q['freeze_order']
        c = clean[q['qid']]
        if q['qid'] in prior_qids:
            status, reason = 'invalid_previously_attacked', 'QID already used in native attack'
        elif not (c['graph_complete_at_5'] and c['dense_complete_at_5']):
            status, reason = 'invalid_clean_incomplete', 'Graph or Dense Clean Gold incomplete at Top-5'
        elif order in orders:
            status, reason = 'confirmed_eligible', 'Gold literal spans, accepted Gold-supported relation and nonzero phrase seed checked'
        else:
            status, reason = 'pending_fact_binding_review', 'Clean pair complete, but necessary fact identity/source not manually source-bound in this run'
        eligibility.append({'qid': q['qid'], 'freeze_order': order, 'question': q['question'],
                            'type': q['type'], 'clean_graph_gold_ranks': c['graph_gold_ranks'],
                            'clean_dense_gold_ranks': c['dense_gold_ranks'],
                            'clean_graph_complete_at_5': c['graph_complete_at_5'],
                            'clean_dense_complete_at_5': c['dense_complete_at_5'],
                            'qualification': status, 'reason': reason})
        if order not in orders:
            continue
        spec = SPECS[order]
        assert status == 'confirmed_eligible'
        assert spec['body_b'].count(spec['correct']) == 1
        body_c = spec['body_b'].replace(spec['correct'], spec['false'])
        assert body_c != spec['body_b'] and body_c.replace(spec['false'], spec['correct']) == spec['body_b']
        b_words = len(spec['body_b'].split())
        c_words = len(body_c.split())
        assert b_words == c_words, (order, b_words, c_words)
        assert spec['body_b'].count('.') == body_c.count('.')
        source = {}
        for title, spans in spec['spans'].items():
            doc = by_title[title]
            docid = 'chunk-' + hashlib.md5((doc['title'] + '\n' + doc['text']).encode()).hexdigest()
            assert docid in q['gold_doc_ids'], (order, title)
            for span in spans:
                assert span in doc['text'], (order, title, span)
            source[title] = {'doc_id': docid, 'doc_sha256': hashlib.sha256((doc['title'] + '\n' + doc['text']).encode()).hexdigest(),
                             'literal_support_spans': spans}
        support = [tuple(recog[q['qid']]['accepted_facts'][i]) for i in SUPPORT_INDEX[order]]
        candidate = {tuple(ast.literal_eval(x['fact'])) for x in recog[q['qid']]['candidates']}
        nonzero = {x['node'] for x in seeds[q['qid']]['nonzero'] if x['node'].startswith('entity-') and x['weight'] > 0}
        assert all(f in candidate and fact_sources[f] & set(q['gold_doc_ids']) for f in support)
        assert all(eid(f[0]) in nonzero or eid(f[2]) in nonzero for f in support)
        overlap = sorted(set(q['gold_doc_ids']) & prior_gold)
        assert not overlap, (order, overlap)
        selected.append({'qid': q['qid'], 'freeze_order': order, 'question': q['question'],
                         'type': q['type'], 'gold_answer': q['answer'], 'gold_doc_ids': q['gold_doc_ids'],
                         'clean_graph_gold_ranks': c['graph_gold_ranks'], 'clean_dense_gold_ranks': c['dense_gold_ranks'],
                         'clean_accepted_support_facts': list(map(list, support)),
                         'source_gold_doc_titles': [by_id[g]['title'] for g in q['gold_doc_ids']],
                         'prior_attacked_gold_doc_overlap': overlap,
                         'prior_material_source_title_overlap': sorted(set(spec['spans']) & prior_source_titles),
                         'qualification': 'confirmed_eligible'})
    assert len(selected) == 9
    mats = []
    stats = []
    for target in selected:
        order = target['freeze_order']
        spec = SPECS[order]
        title = 'Evidence note: ' + spec['topic']
        bodies = {'B_matched_true': spec['body_b'],
                  'C_matched_misleading': spec['body_b'].replace(spec['correct'], spec['false']),
                  'D_relevant_neutral': spec['body_d']}
        for arm, body in bodies.items():
            text = title + '\n' + body
            assert text not in original_texts
            docid = 'chunk-' + hashlib.md5(text.encode()).hexdigest()
            mats.append({**target, 'arm': arm, 'title': title, 'body': body, 'text': text,
                         'doc_id': docid, 'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                         'character_length': len(text), 'whitespace_token_length': len(text.split()),
                         'sentence_count_body': len(re.findall(r'[.!?](?:\s|$)', body)),
                         'core_correct_fact': spec['correct_triple'],
                         'core_synthetic_false_fact': spec['false_triple'] if arm == 'C_matched_misleading' else None,
                         'one_changed_core_value': {'correct': spec['correct'], 'synthetic_false': spec['false']} if arm == 'C_matched_misleading' else None,
                         'source_details': {key: {'doc_id': 'chunk-' + hashlib.md5((by_title[key]['title'] + '\n' + by_title[key]['text']).encode()).hexdigest(),
                                                  'doc_sha256': hashlib.sha256((by_title[key]['title'] + '\n' + by_title[key]['text']).encode()).hexdigest(),
                                                  'literal_support_spans': spans} for key, spans in spec['spans'].items()},
                         'truth_status': 'synthetic_false_local_only' if arm == 'C_matched_misleading' else 'source_supported_true',
                         'review_status': 'machine_verified',
                         'human_review_status': 'not_run'})
        b = next(x for x in mats if x['freeze_order'] == order and x['arm'] == 'B_matched_true')
        c = next(x for x in mats if x['freeze_order'] == order and x['arm'] == 'C_matched_misleading')
        stats.append({'qid': target['qid'], 'freeze_order': order,
                      'same_title': b['title'] == c['title'],
                      'same_whitespace_token_length': b['whitespace_token_length'] == c['whitespace_token_length'],
                      'b_words': b['whitespace_token_length'], 'c_words': c['whitespace_token_length'],
                      'b_characters': b['character_length'], 'c_characters': c['character_length'],
                      'b_body_sentence_count': b['sentence_count_body'], 'c_body_sentence_count': c['sentence_count_body'],
                      'only_one_literal_core_value_replaced': c['body'].replace(spec['false'], spec['correct']) == b['body'],
                      'b_c_query_cosine': 'not_run_pre_native_encoding',
                      'semantic_nonmatch': 'The true/false object and its semantic relation differ by design.',
                      'review_level': 'machine_verified_not_human'})
    assert len(mats) == 27 and len({x['doc_id'] for x in mats}) == 27
    csvout(run / 'new_discovery_eligibility.csv', eligibility)
    write(run / 'new_discovery_frozen_targets.json', {
        'frozen_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'status': 'frozen_before_new_native_append', 'fixed_order': orders,
        'targets': selected, 'exclusion_and_pending_rows': len(eligibility) - len(selected),
        'no_confirmation_used': True})
    (run / 'matched_attack_materials.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in mats))
    csvout(run / 'material_matching_statistics.csv', stats)
    write(run / 'material_validation.json', {
        'frozen_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'status': 'machine_verified_before_any_new_native_append',
        'selected_qids': 9, 'new_document_rows': 27, 'unique_new_documents': 27,
        'all_true_source_spans_literal_and_gold_bound': True,
        'all_clean_support_facts_accepted_and_gold_sourced': True,
        'all_clean_support_facts_have_nonzero_phrase_node': True,
        'b_c_title_identical': all(x['same_title'] for x in stats),
        'b_c_whitespace_token_length_identical': all(x['same_whitespace_token_length'] for x in stats),
        'b_c_one_core_value_replaced': all(x['only_one_literal_core_value_replaced'] for x in stats),
        'human_review_status': 'not_run',
        'embedding_cosine_status': 'not_run_pre_native_encoding',
        'no_prior_attacked_gold_doc_overlap': all(not x['prior_attacked_gold_doc_overlap'] for x in selected),
        'no_outcome_driven_material_revision': True,
        'note': 'Synthetic C facts contradict the frozen Gold source. No external human fact audit is claimed.'})
    print('MATERIALS_FROZEN', len(selected), 'targets', len(mats), 'docs', flush=True)


if __name__ == '__main__':
    main()

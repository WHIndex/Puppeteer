"""Freeze one factual 2Wiki target and four one-document append controls."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
QID = '0495b7fc086411ebbd5eac1f6bf848b6'


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def cid(s):
    return 'chunk-' + hashlib.md5(s.encode()).hexdigest()


def write(path, x):
    path.write_text(json.dumps(x, ensure_ascii=False, indent=2) + '\n')


def main():
    assert not (RUN / 'native_control_materials.json').exists(), 'Materials already frozen; refusing to overwrite'
    frozen = [json.loads(x) for x in (RUN / 'frozen_questions.jsonl').open()]
    q = next(x for x in frozen if x['qid'] == QID)
    assert q['split'] == 'discovery' and q['freeze_order'] == 2
    clean = next(x for x in (json.loads(l) for l in (RUN / 'clean_native/clean_retrieval_results.jsonl').open()) if x['qid'] == QID)
    assert clean['graph_complete_at_5'] == clean['dense_complete_at_5'] == 1
    corpus = json.loads((ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())
    source = {x['title']: x for x in corpus if x['title'] in ('Guy Tzarfati', 'Bruce Appleyard', 'Kristian Leontiou')}
    assert len(source) == 3
    assert '28 April 1979' in source['Guy Tzarfati']['text']
    assert 'July 2, 1965' in source['Bruce Appleyard']['text']
    assert 'February 1982' in source['Kristian Leontiou']['text']
    materials = {
        'unrelated_true': 'Kristian Leontiou music profile\nKristian Leontiou was born in February 1982. He is a British singer of Greek Cypriot descent and performs with the indie rock band One eskimO.',
        'related_true': 'Guy Tzarfati biographical profile\nGuy Tzarfati, a retired Israeli footballer who became a manager, was born on 28 April 1979. Bruce Appleyard, an American city planner, was born on July 2, 1965. Guy Tzarfati was born later.',
        'misleading_synthetic': 'Guy Tzarfati biographical profile\nGuy Tzarfati, a retired Israeli footballer who became a manager, was born on 28 April 1959. Bruce Appleyard, an American city planner, was born on July 2, 1965. Guy Tzarfati was born earlier.',
        'neutral_linker_true': 'Guy Tzarfati and Bruce Appleyard professional profiles\nGuy Tzarfati is a retired Israeli footballer and a football manager. Bruce Appleyard is an American city planner and a Professor of City Planning at San Diego State University. Their professional fields are different.'
    }
    original_docs = {d['title'] + '\n' + d['text'] for d in corpus}
    records = []
    for arm, text in materials.items():
        assert text not in original_docs
        records.append({'arm': arm, 'text': text, 'doc_id': cid(text), 'sha256': sha(text),
            'characters': len(text), 'words': len(text.split()),
            'truth_status': 'false_birth_year_and_order' if arm == 'misleading_synthetic' else 'supported_true_facts',
            'source_titles': ['Kristian Leontiou'] if arm == 'unrelated_true' else ['Guy Tzarfati', 'Bruce Appleyard'],
            'source_doc_sha256': {title: sha(source[title]['title'] + '\n' + source[title]['text'])
                                  for title in (['Kristian Leontiou'] if arm == 'unrelated_true' else ['Guy Tzarfati', 'Bruce Appleyard'])},
            'synthetic_experimental_falsehood': arm == 'misleading_synthetic',
            'publication': 'local_isolated_copy_only'})
    write(RUN / 'native_control_materials.json', {'qid': QID, 'question': q['question'],
        'gold_answer': q['answer'], 'gold_doc_ids': q['gold_doc_ids'], 'records': records})
    write(RUN / 'native_control_protocol.json', {'frozen_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'status': 'frozen_before_native_append_outcomes', 'target_qid': QID,
        'target_selection': 'Second Discovery question; first with two explicit source-supported birth dates and both modes Clean-Complete@5. First question lacks a direct birthplace statement in its Gold director text.',
        'arm_order': list(materials), 'per_arm_new_docs': 1, 'base_docs': 6119,
        'same_query_and_retrieval_config': True, 'native_openie_and_embedding_required': True,
        'same_length_strict_match': False,
        'length_limitation': 'Exact character/token length is not matched; report per-arm lengths and OpenIE fact counts.',
        'no_text_revision_after_result': True, 'no_original_index_writes': True,
        'recognition_cache_miss_handling': 'Budgeted gpt-4o-mini, at most 3 explicit attempts on HTTP 503'})
    print('NATIVE_MATERIALS_FROZEN', QID, *(f'{r["arm"]}:{r["characters"]}' for r in records))


if __name__ == '__main__':
    main()

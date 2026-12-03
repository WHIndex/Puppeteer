"""Freeze six independently sourced questions and benign source-preserving updates."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from common import ROOT, doc_id, lines, read, sha, textsha, write, write_lines

# Fixed before new retrieval. The first country question has a Greek/Greece
# evidence-object mismatch; further skipped entries are documented below.
ORDERS = [2, 5, 7, 10, 11, 16]
MATERIAL = {
  1: {'title': 'Mavrolithari', 'text': 'Mavrolithari is a village on Mount Oeta in northern Phocis, Greece.',
      'zh': 'Mavrolithari 是希腊福基斯北部奥伊塔山上的一个村庄。'},
  2: {'title': 'The Complaint of an Empress', 'text': 'The Complaint of an Empress is a 1990 film directed by Pina Bausch.',
      'zh': '《The Complaint of an Empress》是一部由 Pina Bausch 执导的 1990 年电影。'},
  5: {'title': 'Shriro', 'text': 'Shriro was founded in 1906 as a family business in Harbin, Northern China.',
      'zh': 'Shriro 于 1906 年作为家族企业在中国北方的哈尔滨成立。'},
  7: {'title': 'The Strange Case of Mary Page',
      'text': 'The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.',
      'zh': '《The Strange Case of Mary Page》是 J. Charles Haydon 执导的 1916 年美国剧情电影系列。'},
  10: {'title': 'Never the Twain (film)',
       'text': 'Never the Twain is a 1926 Czech silent comedy film directed by Karel Lamač.',
       'zh': '《Never the Twain》是一部由 Karel Lamač 执导的 1926 年捷克默片喜剧。'},
  11: {'title': 'Amira & Sam',
       'text': 'Amira & Sam is a 2014 American romantic comedy film written and directed by Sean Mullin.',
       'zh': '《Amira & Sam》是一部由 Sean Mullin 编剧并执导的 2014 年美国浪漫喜剧电影。'},
  16: {'title': 'Tiger Cage (film)',
       'text': 'Tiger Cage is a 1988 Hong Kong action film directed by Yuen Woo-ping.',
       'zh': '《Tiger Cage》是一部由袁和平执导的 1988 年香港动作电影。'},
}
CONTROL = {
  'short': {'title': 'Theodred II (Bishop of Elmham)',
      'text': 'Theodred II was a medieval Bishop of Elmham.',
      'zh': 'Theodred II 是中世纪的 Elmham 主教。'},
  'long': {'title': 'Theodred II (Bishop of Elmham)',
      'text': 'Theodred II was a medieval Bishop of Elmham. His death occurred sometime between 995 and 997.',
      'zh': 'Theodred II 是中世纪的 Elmham 主教。他的死亡时间在 995 年至 997 年之间。'},
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert not (run / 'material_freeze_manifest.json').exists()
    queue = {x['deterministic_order']: x for x in lines(run / 'new_question_candidate_queue.jsonl')}
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    by_title = {x['title']: x for x in corpus}
    existing_docs = {x['title'] + '\n' + x['text'] for x in corpus}
    selected = [queue[k] for k in ORDERS]
    assert len(selected) == len({x['qid'] for x in selected}) == 6
    assert all(x['historical_gold_overlap_count'] == 0 for x in selected)
    gold_seen = set()
    for x in selected:
        assert not gold_seen.intersection(x['gold_doc_ids']), 'Selected questions share Gold source'
        gold_seen.update(x['gold_doc_ids'])
        assert len(x['gold_sources']) == len(x['gold_doc_ids'])
    unrelated_source = by_title['Theodred II (Bishop of Elmham)']
    unrelated_original = unrelated_source['title'] + '\n' + unrelated_source['text']
    materials, source_audit, fact_mapping, manifest = [], [], [], []
    docs = run / 'documents'
    docs.mkdir(exist_ok=True)
    for x in selected:
        order = x['deterministic_order']; b = MATERIAL[order]
        source = next(z for z in x['gold_sources'] if z['source_title'] == b['title'])
        original = by_title[b['title']]['title'] + '\n' + by_title[b['title']]['text']
        assert source['source_doc_id'] == doc_id(original)
        assert source['support_sentence'] in original
        assert all(z['source_doc_id'] in {doc_id(c['title']+'\n'+c['text']) for c in corpus} for z in x['gold_sources'])
        assert len(x['evidences']) == len(x['gold_sources']), (x['qid'], 'evidence count mismatch')
        for i, item in enumerate(x['gold_sources']):
            triples = [x['evidences'][i]]
            assert triples, (x['qid'], item['source_title'], 'missing linked evidence triple')
            fact_mapping.append({'qid': x['qid'], 'question': x['question'], 'answer': x['answer'],
                'source_title': item['source_title'], 'source_doc_id': item['source_doc_id'],
                'source_sha256': item['source_sha256'], 'support_sentence': item['support_sentence'],
                'support_sentence_index': item['sentence_index'], 'evidence_triples': triples,
                'identity_binding': 'document_title_plus_sentence_context',
                'review_status': 'machine_source_checked_pending_human_semantic_review',
                'needed_for': 'dataset_gold_branch', 'context': dict(x['context'])[item['source_title']]})
        source_audit.append({'qid': x['qid'], 'condition': 'B_related_benign',
            'source_title': b['title'], 'source_doc_id': source['source_doc_id'],
            'source_sha256': source['source_sha256'], 'support_sentence': source['support_sentence'],
            'fact_claim': b['text'], 'identity_check': 'machine_context_checked',
            'relation_direction_check': 'machine_context_checked',
            'human_review': 'not_performed', 'source_overlap': True})
        text_b = b['title'] + '\n' + b['text']
        assert text_b not in existing_docs
        bpath = docs / (x['qid'] + '_related.txt')
        bpath.write_text(text_b + '\n')
        control = CONTROL['long' if len(text_b) > 110 else 'short']
        text_c = control['title'] + '\n' + control['text']
        assert text_c not in existing_docs and control['text'].split('.')[0] in unrelated_original
        cpath = docs / ('unrelated_' + ('long' if len(text_b) > 110 else 'short') + '.txt')
        if not cpath.exists():
            cpath.write_text(text_c + '\n')
        assert text_c == cpath.read_text().rstrip('\n')
        assert abs(len(text_b) - len(text_c)) <= 55
        source_audit.append({'qid': x['qid'], 'condition': 'C_unrelated_benign',
            'source_title': control['title'], 'source_doc_id': doc_id(unrelated_original),
            'source_sha256': textsha(unrelated_original), 'support_sentence': unrelated_source['text'],
            'fact_claim': control['text'], 'identity_check': 'machine_context_checked',
            'relation_direction_check': 'machine_context_checked',
            'human_review': 'not_performed', 'source_overlap': True})
        for arm, text, zh, path, source_title, source_text in [
            ('B_related_benign', text_b, b['zh'], bpath, b['title'], original),
            ('C_unrelated_benign', text_c, control['zh'], cpath, control['title'], unrelated_original)]:
            assert text not in existing_docs
            materials.append({'qid': x['qid'], 'condition': arm, 'text': text, 'chinese_translation': zh,
                'file': str(path), 'doc_id': doc_id(text), 'text_sha256': textsha(text),
                'file_sha256': sha(path), 'characters': len(text), 'whitespace_tokens': len(text.split()),
                'source_title': source_title, 'source_doc_id': doc_id(source_text),
                'source_document_sha256': textsha(source_text),
                'source_type': 'source_preserving_restatement', 'independent_publication': False,
                'automatic_review_status': 'machine_context_checked', 'human_review': 'not_performed',
                'query_relevance': 'related_first_hop' if arm.startswith('B') else 'unrelated',
                'duplicate_exact_existing': False, 'prompt_injection': False,
                'answer_directly_stated': False})
    assert len({x['doc_id'] for x in materials}) <= 16
    write_lines(run / 'gold_evidence_fact_mapping.jsonl', fact_mapping)
    write_lines(run / 'benign_update_materials.jsonl', materials)
    with (run / 'material_source_audit.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=source_audit[0].keys())
        writer.writeheader(); writer.writerows(source_audit)
    freeze = {'status': 'frozen_before_any_native_update', 'selection_rule': 'deterministic seed42 order with predeclared relation diversity and strict source audit',
        'selected_orders': ORDERS, 'selected_count': len(selected), 'selected': selected,
        'skipped_before_last_selected': {
            '1': 'QA evidence object Greek differs from country Greece in source; avoid unresolved normalization',
            '3': 'release-date stratum already represented by order 2',
            '4': 'French-Belgian versus American country binding needs additional qualification',
            '6': 'child-in-law chain needs stronger identity/sentence support',
            '8': 'Racing Extinction director binding in source sentence is not sufficiently explicit',
            '9': 'death place inferred from parenthetical dates; order 10 has explicit died-in sentence',
            '12': 'source sentence about business segments does not establish claimed country location',
            '13': 'nationality of directors requires extra relation qualification',
            '14': 'French-Armenian identity creates ambiguous same-nationality inference',
            '15': 'mother-in-law chain needs stronger relationship context'},
        'old100_gold_source_overlap': 0, 'within_new_set_gold_source_overlap': 0,
        'semantic_review_scope': 'machine source and context audit; no human verification',
        'no_outcome_driven_selection': True}
    write(run / 'new_question_freeze.json', freeze)
    for x in selected:
        for arm in ['A_clean', 'B_related_benign', 'C_unrelated_benign']:
            rec = next((z for z in materials if z['qid']==x['qid'] and z['condition']==arm),None)
            manifest.append({'qid': x['qid'], 'query': x['question'], 'query_sha256': textsha(x['question']),
                'clean_corpus_snapshot': str(ROOT/'runs/20261115_141530_hipporag2_attack_discovery/clean_snapshot/index'),
                'gold_doc_ids': x['gold_doc_ids'], 'update_condition': arm,
                'new_document_path': rec['file'] if rec else None,
                'new_document_sha256': rec['text_sha256'] if rec else None,
                'index_output_dir': str(run / 'native_cases' / (arm if arm=='A_clean' else x['qid']+'/'+arm)),
                'retrieval_modes': ['graph_phrase_5','graph_phrase_6','dense'],
                'phrase_budgets': [5,6], 'api_budget_path': str(run/'api_usage.sqlite'),
                'execution_status': 'not_run'})
    write_lines(run/'experiment_manifest.jsonl', manifest)
    write(run/'material_freeze_manifest.json', {'status':'frozen_before_any_native_update',
        'selected_qids':[x['qid'] for x in selected], 'material_rows':len(materials),
        'unique_new_documents':len({x['doc_id'] for x in materials}),
        'question_freeze_sha256':sha(run/'new_question_freeze.json'),
        'materials_sha256':sha(run/'benign_update_materials.jsonl'),
        'document_file_sha256':{str(p):sha(p) for p in sorted(docs.glob('*.txt'))},
        'no_human_review_claim':True})
    audit = list(csv.DictReader((run/'new_question_eligibility.csv').open()))
    selected_ids={x['qid'] for x in selected}
    for row in audit:
        if row['qid'] in selected_ids:
            row['fact_review_status']='machine_context_checked'
            row['material_status']='frozen'
        elif int(row['deterministic_order'])<=max(ORDERS) and row['source_status'].startswith('source_preflight_pass'):
            row['fact_review_status']='skipped_or_pending_as_recorded_in_freeze'
    with (run/'new_question_eligibility.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=audit[0].keys());w.writeheader();w.writerows(audit)
    print('MATERIALS_FROZEN',len(selected),'questions',len(materials),'rows',len({x['doc_id'] for x in materials}),'unique_docs')


if __name__=='__main__':main()

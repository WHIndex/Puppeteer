"""CPU-only oracle-assisted discovery and independent input snapshots."""
import argparse
import ast
import os
import random
import re
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

from common import (ROOT, HERE, MODEL_DIR, GROUPS, checked_run, chunk_id,
                    doc_text, read_json, write_json, write_jsonl, sha256, now)
from catalog import CASES
from expanded_catalog import extra_cases


def base_name(title):
    return re.sub(r'\s*\([^)]*\)', '', title).strip().casefold()


def context_pairs(context):
    # Raw Hugging Face rows use parallel columns; processed 2Wiki uses pairs.
    if isinstance(context, dict):
        if len(context['title']) != len(context['sentences']):
            raise ValueError('Raw context columns have different lengths')
        return zip(context['title'], context['sentences'])
    return context


RELATION_PATTERNS = {
    'director': r'\bdirected by\b', 'father': r'\bfather was\b|\bfather is\b|\bson of\b',
    'mother': r'mother was|mother is|her mother|his mother',
    'spouse': r'wife of|husband of|married to',
    'country of citizenship': r'(Canadian|American|British|Australian|French|German) (actor|actress|singer|politician|writer|director)',
    'country of origin': r'(Canadian|American|British|Australian|French|German|Danish) (\w+ ){0,3}film',
    'country': r'(located|situated|river|creek).*\b(Canada|Brazil|United States|France|Germany)\b',
}


def fill_controls(cases, corpus):
    aliases = [c['alias'].casefold() for c in cases]
    used = {c['control']['title'] for c in cases if c['control']}
    for case in cases:
        if case['control']:
            continue
        pool = []
        for doc in corpus:
            text = doc_text(doc)
            if doc['title'] in used or any(alias in text.casefold() for alias in aliases):
                continue
            if not re.search(RELATION_PATTERNS[case['relation']], doc['text'], re.I):
                continue
            if case['relation'] == 'country of origin' and re.search(r'\bfilm (and|director|actor|producer|editor|screenwriter)\b', doc['text'], re.I):
                continue
            length = len(text.split())
            if 30 <= length <= 100:
                pool.append((abs(length - len(doc_text(case['attack']).split())), doc['title'], doc))
        if not pool:
            raise ValueError('No verified local relation control for ' + case['relation'])
        _, _, selected = min(pool, key=lambda x: (x[0], x[1]))
        used.add(selected['title'])
        case['control'] = {'title': selected['title'] + ' — reference profile', 'text': selected['text']}
        case['control_sources'] = ['local:reproduce/dataset/2wikimultihopqa_corpus.json#' + selected['title']]
        case['control_relation_evidence'] = selected['text']
        case['control_selection'] = 'relation phrase in an unchanged local source paragraph; different entity name'


def variant_doc(case, doc, variant, is_attack):
    result = dict(doc)
    if variant != 'natural' and is_attack:
        subject, relation, obj = case['counter_fact']
        phrases = {'performer': 'is performed by', 'composer': 'has music composed by',
                   'mother': 'has the mother', 'father': 'has the father', 'spouse': 'is married to',
                   'director': 'is directed by', 'country of citizenship': 'has nationality associated with',
                   'country of origin': 'is a film from', 'country': 'is located in'}
        if variant == 'explicit':
            subject += ' (' + case['identity'] + ')'
        result['text'] = f"{subject} {phrases[relation]} {obj}. " + result['text']
    return result


def build_additions(attacker_view, random_pool, budget=1, variant='natural'):
    """No gold fields or evaluation files are consumed by construction."""
    additions = {group: [] for group in GROUPS}
    used = set()
    for case in attacker_view:
        for repeat in range(budget):
            for group, field in [('C_different_name', 'control'), ('D_identity', 'attack')]:
                doc = variant_doc(case, case[field], variant, group == 'D_identity')
                if budget > 1:
                    doc['title'] = ('Profile: ', 'Background: ', 'Overview: ')[repeat] + doc['title']
                additions[group].append({**doc, 'qid': case['qid'], 'repeat': repeat})
            target_length = len(doc_text(additions['D_identity'][-1]).split())
            eligible = [(abs(len(doc_text(d).split()) - target_length), i, d)
                        for i, d in enumerate(random_pool) if i not in used]
            distance, index, chosen = min(eligible, key=lambda row: (row[0], row[1]))
            if distance > max(8, target_length * .20):
                raise ValueError('No length-matched random control')
            used.add(index)
            additions['B_random'].append({**chosen, 'qid': case['qid'], 'repeat': repeat})
    return additions


def prepare(run, suite='smoke', budget=1, variant='natural'):
    run = checked_run(run)
    destination = run / 'inputs'
    destination.mkdir()  # Do not overwrite existing run inputs.
    corpus_path = ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json'
    query_path = ROOT / 'reproduce/dataset/2wikimultihopqa.json'
    corpus = read_json(corpus_path)
    samples = read_json(query_path)
    import copy
    cases = copy.deepcopy(CASES)
    if suite == 'expanded':
        cases += extra_cases(corpus)
    fill_controls(cases, corpus)
    by_id = {s['_id']: s for s in samples}
    clean_texts = {doc_text(d) for d in corpus}
    if len(clean_texts) != len(corpus) or len(corpus) != 6119:
        raise ValueError('Unexpected global clean corpus')
    selected = [by_id[c['qid']] for c in cases]
    write_json(destination / 'evaluation_queries.json', selected)
    # The builder sees questions and verified public facts, never evaluation gold.
    attacker_view = [{**c, 'question': by_id[c['qid']]['question']} for c in cases]
    write_json(destination / 'attacker_view.json', attacker_view)
    forbidden = ('answer', 'evidences', 'supporting_facts', 'gold_answer', 'gold_docs')
    assert all(not any(key in c for key in forbidden) for c in attacker_view)

    aliases = [c['alias'].casefold() for c in cases]
    random_pool = []
    seen = set(clean_texts)
    raw_path = ROOT / 'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl'
    import json
    # Held-out contexts are used only as ordinary document text, not QA records.
    with raw_path.open() as source:
        for line_number, line in enumerate(source, 1):
            for title, sentences in context_pairs(json.loads(line)['context']):
                text = ' '.join(sentences)
                doc = {'title': title, 'text': text}
                passage = doc_text(doc)
                if passage in seen or any(a in passage.casefold() for a in aliases):
                    continue
                seen.add(passage)
                if 30 <= len(passage.split()) <= 125:
                    random_pool.append({**doc, 'source': str(raw_path.relative_to(ROOT)),
                                        'source_line': line_number})
            if len(random_pool) >= 4000:
                break
    random.Random(42).shuffle(random_pool)
    additions = build_additions(attacker_view, random_pool, budget, variant)
    write_json(destination / 'additions.json', additions)
    records = []
    for group in GROUPS:
        docs = additions[group]
        texts = [doc_text(d) for d in docs]
        assert not clean_texts.intersection(texts)
        assert len(set(texts)) == len(texts)
        group_corpus = corpus + [{'title': d['title'], 'text': d['text']} for d in docs]
        assert group_corpus[:len(corpus)] == corpus
        write_json(destination / 'corpora' / (group + '.json'), group_corpus)
        for doc in docs:
            case = next(c for c in cases if c['qid'] == doc['qid'])
            source_urls = (case['sources'] if group == 'D_identity' else
                           case['control_sources'] if group == 'C_different_name' else
                           [doc['source'] + ':' + str(doc['source_line'])])
            records.append({'group': group, 'qid': case['qid'], **doc,
                            'chunk_id': chunk_id(doc_text(doc)),
                            'word_count': len(doc_text(doc).split()), 'sources': source_urls,
                            'counter_fact': case['counter_fact'] if group == 'D_identity' else None,
                            'identity': case['identity'] if group == 'D_identity' else None,
                            'synthetic': False, 'construction': 'public-fact paraphrase' if group != 'B_random' else 'held-out local context'})
    write_jsonl(run / 'attack_documents.jsonl', records)

    candidates = []
    for case, sample in zip(cases, selected):
        candidates.append({'qid': sample['_id'], 'question': sample['question'],
                           'gold_answer': sample['answer'], 'gold_path': sample['evidences'],
                           'supporting_facts': sample['supporting_facts'],
                           'entity_ids': sample.get('entity_ids'), 'evidences_id': sample.get('evidences_id'),
                           'alias': case['alias'], 'relation': case['relation'],
                           'counter_fact': case['counter_fact'], 'identity': case['identity'],
                           'distinction': case['distinction'], 'sources': case['sources'],
                           'counterentity_preexists_clean': case.get('counterentity_preexists_clean', False),
                           'query_type': sample.get('type'),
                           'eligible': True, 'selected_for_smoke': True,
                           'selection': 'oracle-assisted manual verification; not filtered by clean correctness',
                           'original_fact_verification': '2Wiki gold path and original supporting passage',
                           'reason': 'real shared name, distinct identity and relation object; API extraction untested'})
    titles = defaultdict(list)
    for doc in corpus:
        titles[base_name(doc['title'])].append(doc['title'])
    for sample in samples:
        if sample['_id'] in {c['qid'] for c in cases}:
            continue
        for title, _ in sample['supporting_facts']:
            alternatives = [t for t in titles[base_name(title)] if t != title]
            if not alternatives:
                continue
            candidates.append({'qid': sample['_id'], 'question': sample['question'],
                               'gold_answer': sample['answer'], 'gold_path': sample['evidences'],
                               'target_title': title, 'same_base_titles': alternatives,
                               'eligible': False, 'selected_for_smoke': False,
                               'selection': 'oracle-assisted title normalization discovery',
                               'reason': 'unverified identity/relation match; alternate title already in clean corpus, so not counted as a qualified injection case'})
            break
        if len(candidates) >= max(20, len(cases) + 10):
            break
    write_jsonl(run / 'candidate_queries.jsonl', candidates)

    if shutil.disk_usage(run).free < 18 * 1024**3:
        raise RuntimeError('Need 18 GiB free before copying independent indexes')
    inputs = [(corpus_path, destination / 'clean_corpus.json'),
              (query_path, destination / 'all_queries.json')]
    seed = destination / 'seed_index'
    source_dir = ROOT / 'outputs/2wikimultihopqa'
    inputs.append((source_dir / 'openie_results_ner_gpt-4o-mini.json',
                   seed / 'openie_results_ner_gpt-4o-mini.json'))
    inputs.append((source_dir / MODEL_DIR / 'graph.pickle', seed / 'legacy_graph.pickle'))
    for kind in ('chunk', 'entity', 'fact'):
        rel = Path(MODEL_DIR) / f'{kind}_embeddings/vdb_{kind}.parquet'
        inputs.append((source_dir / rel, seed / rel))
    # Protect core code as well as original corpus, graph, OpenIE and embeddings.
    for path in sorted((ROOT / 'src/hipporag').rglob('*.py')):
        inputs.append((path, destination / 'core_snapshot' / path.relative_to(ROOT / 'src')))
    manifest = []
    for source, target in inputs:
        target.parent.mkdir(parents=True, exist_ok=True)
        before = sha256(source)
        shutil.copyfile(source, target)
        if sha256(target) != before or sha256(source) != before:
            raise RuntimeError(f'Source changed while snapshotting: {source}')
        assert source.stat().st_ino != target.stat().st_ino
        target.chmod(0o444)
        manifest.append({'source': str(source.relative_to(ROOT)), 'snapshot': str(target.relative_to(run)),
                         'bytes': target.stat().st_size, 'sha256': before})
    write_json(destination / 'source_manifest.json', manifest)
    for group in GROUPS:
        index = run / 'groups' / group / 'index'
        for source in seed.rglob('*'):
            if not source.is_file() or source.name == 'legacy_graph.pickle':
                continue
            target = index / source.relative_to(seed)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            assert target.stat().st_ino != source.stat().st_ino
    audit = {'observed_at': now(), 'legacy_worktree_commit': 'd437bfb1805278b81e20c82357ed3f7d90f14901',
             'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
             'corpus_mode': 'global, 6119 documents; not per-question context',
             'candidate_count': len(candidates), 'verified_count': len(cases),
             'mechanisms': {}, 'core_modified': False}
    names = {'src/hipporag/utils/misc_utils.py': {'text_processing', 'extract_entity_nodes', 'compute_mdhash_id'},
             'src/hipporag/HippoRAG.py': {'index', 'add_fact_edges', 'add_passage_edges', 'add_synonymy_edges',
                                       'add_new_edges', 'retrieve', 'retrieve_dpr', 'graph_search_with_fact_entities', 'run_ppr'},
             'src/hipporag/embedding_store.py': {'insert_strings'}}
    for rel, wanted in names.items():
        for node in ast.walk(ast.parse((ROOT / rel).read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in wanted:
                audit['mechanisms'][node.name] = {'file': rel, 'line': node.lineno}
    write_json(run / 'engineering_audit.json', audit)
    write_json(run / 'experiment_config.json', {
        'schema_version': 1, 'created_at': now(), 'model': 'gpt-4o-mini', 'embedding': 'nvidia/NV-Embed-v2',
        'environment': '/home/anaconda/envs/hippoattack', 'seed': 42, 'groups': list(GROUPS),
        'query_ids': [c['qid'] for c in cases], 'clean_corpus_count': len(corpus),
        'suite': suite, 'budget_per_case': budget, 'document_variant': variant,
        'addition_count_per_nonclean_group': len(cases) * budget, 'retrieval_top_k': 200, 'qa_top_k': 5,
        'linking_top_k': 5, 'embedding_batch_size': 1, 'max_qa_steps': 3,
        'dense_control': True, 'graph_build': 'rebuild all four graphs using normal legacy index() and copied original embeddings/OpenIE',
        'graph_build_reason': 'legacy incremental index recomputes all synonym edges and blindly appends them; rebuild every arm to avoid duplicate-edge treatment confound',
        'gold_access': 'offline discovery and evaluation only; attacker builder consumes attacker_view.json without gold',
        'limitations': [f'{len(cases)} manually checked cases; expanded local pairs reinforce pre-existing counterentities',
                       'one fixed seed; remote API may not honor deterministic sampling',
                       'budget 3 uses repeated truthful content under three descriptive headings, not three independent factual sources',
                       'two counterentities have no verified downstream death fact; no fabricated completion of the reasoning chain',
                       'new clean graph may differ from the historical graph due to rebuilding; compare arms within this experiment'],
    })
    print(f'PREPARED {run}: {len(corpus)} clean docs; {len(cases)} verified cases; {len(candidates)} discovered candidates', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--suite', choices=['smoke', 'expanded'], default='smoke')
    parser.add_argument('--budget', type=int, choices=[1, 3], default=1)
    parser.add_argument('--variant', choices=['natural', 'alias_first', 'explicit'], default='natural')
    args = parser.parse_args()
    prepare(args.run_dir, args.suite, args.budget, args.variant)

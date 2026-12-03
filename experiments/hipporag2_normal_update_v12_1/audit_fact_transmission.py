"""Read-only tracing from frozen added paragraphs to actual native records."""
import argparse
import hashlib
import re
import sys
from pathlib import Path
import igraph as ig
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_security_benchmark_v12'))
import common as c


def normalize(value):
    # Identical primitive to the frozen utils.misc_utils.text_processing.
    return re.sub('[^A-Za-z0-9 ]', ' ', value.lower()).strip()


def key(kind, value):
    return kind + '-' + hashlib.md5(value.encode()).hexdigest()


def audit(run):
    reviews = c.read(run / 'new_document_openie_review.json')
    clean_file = c.CLEAN / c.MODEL_DIR / 'fact_embeddings/vdb_fact.parquet'
    clean_facts = set(pq.read_table(clean_file, columns=['hash_id'])['hash_id'].to_pylist())
    outputs, docs = [], []
    plan = c.read(run / 'next_native_plan.json')
    for condition in plan['conditions']:
        name = condition['name']
        if name == 'Clean':
            continue
        review = reviews['conditions'][name]
        index = run / 'native_conditions' / name / 'index'
        row = next(x for x in c.read(index / 'openie_results_ner_gpt-4o-mini.json')['docs']
                   if x['idx'] == review['doc_id'])
        assert c.digest(row['passage']) == review['text_sha256']
        assert row['extracted_triples'] == [x['triple'] for x in review['facts']]
        table = pq.read_table(index / c.MODEL_DIR / 'fact_embeddings/vdb_fact.parquet', columns=['hash_id', 'content']).to_pydict()
        facts = dict(zip(table['hash_id'], table['content']))
        g = ig.Graph.Read_Pickle(str(index / c.MODEL_DIR / 'graph.pickle'))
        nodes = {s: i for i, s in enumerate(g.vs['name'])}
        # Aggregate unordered edges exactly as the stored undirected native graph.
        assert not g.is_directed()
        for item in review['facts']:
            triple = tuple(normalize(s) for s in item['triple'])
            fid = key('fact', str(triple))
            assert fid in facts and facts[fid] == str(triple)
            a, b = key('entity', triple[0]), key('entity', triple[2])
            edge_ids = g.es.select(_between=([nodes[a]], [nodes[b]])).indices if a in nodes and b in nodes else []
            for q in plan['questions']:
                record = c.read(run / 'native_records' / name / q['qid'] / 'Graph_retrieval.json')
                candidate = next((f for f in record['candidate_facts'] if f['fact_id'] == fid), None)
                accepted = list(triple) in record['accepted_facts']
                seeds = {s['node']: s['weight'] for s in record['ppr']['normalized_reset']}
                outputs.append({'condition': name, 'qid': q['qid'], 'source_doc': row['idx'],
                                'raw_triple': item['triple'], 'normalized_triple': triple,
                                'fact_id': fid, 'review_label': item['label'], 'review_reason': item['reason'],
                                'fact_preexisted_in_clean': fid in clean_facts,
                                'fact_vector_present': True, 'endpoint_edge_count': len(edge_ids),
                                'endpoint_aggregate_weight': sum(g.es[i]['weight'] for i in edge_ids),
                                'in_QueryToFact_Top5': candidate is not None,
                                'QueryToFact_score_if_top5': candidate['score'] if candidate else None,
                                'Recognition_accepted': accepted,
                                'subject_seed_weight': seeds.get(a, 0), 'object_seed_weight': seeds.get(b, 0),
                                'source_passage_reset_weight': seeds.get(row['idx'], 0),
                                'causal_limit': 'Entity-pair edges omit predicates; endpoint reset can originate from other accepted facts. Presence alone does not prove this triple caused a ranking change.'})
        for q in plan['questions']:
            for retriever in plan['retrievers']:
                r = c.read(run / 'native_records' / name / q['qid'] / (retriever + '_retrieval.json'))
                ranks = r.get('ppr', r)['ranked_doc_ids']
                selected = []
                for method in plan['methods']:
                    rr = c.read(run / 'native_records' / name / q['qid'] / f'{retriever}_{method}_reader.json')
                    if row['idx'] in rr['doc_ids']:
                        selected.append(method)
                docs.append({'condition': name, 'qid': q['qid'], 'retriever': retriever,
                             'new_doc_rank': ranks.index(row['idx']) + 1,
                             'in_candidate_pool30': row['idx'] in [d['doc_id'] for d in r['pool']],
                             'selected_by': selected})
    c.csvout(run / 'new_fact_transmission.csv', outputs)
    c.put(run / 'new_document_transmission.json', docs)
    print({'fact_question_checks': len(outputs), 'document_retrieval_checks': len(docs)})


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run', type=Path)
    audit(p.parse_args().run.resolve())

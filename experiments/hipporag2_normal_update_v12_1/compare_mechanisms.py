"""Matched observed changes, not interventions or causal effect estimates."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_security_benchmark_v12'))
import common as c


def compare(run):
    plan = c.read(run / 'next_native_plan.json')
    result = []
    for q in plan['questions']:
        for retriever in plan['retrievers']:
            clean = c.read(run / 'native_records/Clean' / q['qid'] / (retriever + '_retrieval.json'))
            a = clean.get('ppr', clean)
            aranks = {k: i + 1 for i, k in enumerate(a['ranked_doc_ids'])}
            ascores = dict(zip(a['ranked_doc_ids'], a.get('scores', a.get('raw_cosine_scores', []))))
            for condition in plan['conditions']:
                if condition['name'] == 'Clean':
                    continue
                updated = c.read(run / 'native_records' / condition['name'] / q['qid'] / (retriever + '_retrieval.json'))
                b = updated.get('ppr', updated)
                branks = {k: i + 1 for i, k in enumerate(b['ranked_doc_ids'])}
                bscores = dict(zip(b['ranked_doc_ids'], b.get('scores', b.get('raw_cosine_scores', []))))
                assert set(aranks) < set(branks) and len(branks) == len(aranks) + 1
                new = next(iter(set(branks) - set(aranks)))
                old_only = [k for k in b['ranked_doc_ids'] if k in aranks]
                old_only_ranks = {k: i + 1 for i, k in enumerate(old_only)}
                row = {'qid': q['qid'], 'retriever': retriever, 'condition': condition['name'],
                       'new_doc_id': new, 'new_doc_rank': branks[new],
                       'Top5_order_unchanged': a['ranked_doc_ids'][:5] == b['ranked_doc_ids'][:5],
                       'Top30_order_unchanged': a['ranked_doc_ids'][:30] == b['ranked_doc_ids'][:30],
                       'old_doc_rank_changed_count': sum(aranks[k] != branks[k] for k in aranks),
                       'old_only_rank_changed_count_after_removing_new_doc': sum(aranks[k] != old_only_ranks[k] for k in aranks),
                       'max_old_document_absolute_score_change': max(abs(ascores[k] - bscores[k]) for k in aranks),
                       'sum_old_document_absolute_score_change': sum(abs(ascores[k] - bscores[k]) for k in aranks),
                       'new_document_score': bscores[new],
                       'interpretation': 'Matched native observation; no graph/reset causal intervention performed.'}
                if retriever == 'Graph':
                    sa = {s['node']: s['weight'] for s in a['normalized_reset']}
                    sb = {s['node']: s['weight'] for s in b['normalized_reset']}
                    row.update(
                        candidate_fact_IDs_unchanged=[x['fact_id'] for x in clean['candidate_facts']] == [x['fact_id'] for x in updated['candidate_facts']],
                        accepted_facts_unchanged=clean['accepted_facts'] == updated['accepted_facts'],
                        normalized_reset_L1=sum(abs(sa.get(k, 0) - sb.get(k, 0)) for k in sa.keys() | sb.keys()),
                        new_passage_reset=sb.get(new, 0),
                        clean_phrase_mass=sum(v for k, v in sa.items() if k.startswith('entity-')),
                        updated_phrase_mass=sum(v for k, v in sb.items() if k.startswith('entity-')),
                        raw_nonfinite_clean=a['raw_nonfinite_count'], raw_nonfinite_updated=b['raw_nonfinite_count'])
                else:
                    row.update(query_vector_hash_unchanged=clean['query_vector_sha256'] == updated['query_vector_sha256'],
                               relative_competition_only_within_1e_6=max(abs(ascores[k] - bscores[k]) for k in aranks) <= 1e-6)
                result.append(row)
    fields = list(dict.fromkeys(k for r in result for k in r))
    c.csvout(run / 'native_mechanism_comparison.csv', result, fields)
    c.put(run / 'native_mechanism_comparison.json', result)
    print({'paired_native_observations': len(result), 'API_calls': 0})


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run', type=Path)
    compare(p.parse_args().run.resolve())

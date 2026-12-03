"""Exact-prompt cache replay and bounded independent Recognition repeats."""
import argparse
import ast
import csv
import difflib
import hashlib
import json
import re
import sqlite3
import sys
import time
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREV = ROOT / 'runs/20261115_151400_hipporag2_recognition_ppr_attack'
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from budget import BudgetedExactCacheLLM, ExactCacheMiss  # noqa: E402
from analyze_case import fact_context, load_graph, rank, reconstruct_phrase, entity_key  # noqa: E402


def read(path):
    return json.loads(Path(path).read_text())


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def key_for(messages):
    obj = {'messages': messages, 'model': 'gpt-4o-mini', 'seed': None, 'temperature': 0}
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


class FrozenPromptFilter:
    """Reproduce DSPyFilter's exact prompt/parse contract without importing GPU code."""
    one_input_template = """[[ ## question ## ]]
{question}

[[ ## fact_before_filter ## ]]
{fact_before_filter}

Respond with the corresponding output fields, starting with the field `[[ ## fact_after_filter ## ]]` (must be formatted as a valid Python Fact), and then ending with the marker for `[[ ## completed ## ]]`."""
    one_output_template = """[[ ## fact_after_filter ## ]]
{fact_after_filter}

[[ ## completed ## ]]"""

    def __init__(self):
        path = ROOT / 'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'
        dspy = read(path)['prog']
        messages = [{'role': 'system', 'content': dspy['system']}]
        for demo in dspy['demos']:
            messages.append({'role': 'user', 'content': self.one_input_template.format(
                question=demo['question'], fact_before_filter=demo['fact_before_filter'])})
            messages.append({'role': 'assistant', 'content': self.one_output_template.format(
                fact_after_filter=demo['fact_after_filter'])})
        self.message_template = messages

    def parse_filter(self, response):
        sections = [(None, [])]
        pattern = re.compile(r'\[\[ ## (\w+) ## \]\]')
        for line in response.splitlines():
            match = pattern.match(line.strip())
            if match:
                sections.append((match.group(1), []))
            else:
                sections[-1][1].append(line)
        parsed = []
        for key, lines in sections:
            if key != 'fact_after_filter':
                continue
            value = '\n'.join(lines).strip()
            try:
                obj = json.loads(value)
            except json.JSONDecodeError:
                obj = ast.literal_eval(value)
            parsed = obj['fact']
            assert all(isinstance(fact, list) and len(fact) == 3 for fact in parsed)
        return parsed


def get_filter():
    return FrozenPromptFilter()


def parse_accepted(filter_obj, response, candidate_tuples):
    generated = filter_obj.parse_filter(response)
    mapped = []
    for fact in generated:
        match = difflib.get_close_matches(str(fact), [str(x) for x in candidate_tuples], n=1, cutoff=0.0)
        if not match:
            continue
        item = ast.literal_eval(match[0])
        mapped.append(list(item))
    return mapped[:5]


def compute_ranks(qid, arm, accepted_facts):
    case = PREV / 'native_cases' / qid / arm
    graph = load_graph(case)
    fact_scores, supports, _ = fact_context(case)
    phrase, missing = reconstruct_phrase(graph, [tuple(x) for x in accepted_facts], fact_scores, supports)
    if phrase is None:
        return {'status': 'not_identifiable', 'missing_facts': missing}
    trace = read(case / 'native_condition_trace.json')
    passage = {x['node']: x['weight'] for x in trace['reset_nonzero'] if x['node'].startswith('chunk-')}
    passages = sorted(x for x in graph.vs['name'] if x.startswith('chunk-'))
    gold = next(x['gold_doc_ids'] for x in (json.loads(s) for s in (PREV / 'attack_materials.jsonl').read_text().splitlines()) if x['qid'] == qid)
    result = rank(graph, {**passage, **phrase}, passages, gold)
    return {'status': 'exact_native_formula_replay_on_frozen_graph',
            'gold_ranks': result['gold_ranks'], 'gold_complete_at_5': result['complete_at_5'],
            'gold_ppr_scores': result['gold_ppr_scores'], 'phrase_seed': phrase}


def freeze_inputs(run):
    assert not (run / 'recognition_stability_protocol.json').exists()
    protocol = read(run / 'experiment_protocol.json')
    filter_obj = get_filter()
    rows = []
    for spec in protocol['recognition_stability_inputs']:
        order, arm = spec['freeze_order'], spec['arm']
        mat = next(x for x in (json.loads(s) for s in (PREV / 'attack_materials.jsonl').read_text().splitlines()) if x['freeze_order'] == order)
        qid = mat['qid']
        case = PREV / 'native_cases' / qid / arm
        trace = read(case / 'native_condition_trace.json')
        facts = [ast.literal_eval(x['fact']) for x in trace['candidates']]
        fact_before = json.dumps({'fact': [list(x) for x in facts]})
        messages = deepcopy(filter_obj.message_template)
        messages.append({'role': 'user', 'content': filter_obj.one_input_template.format(
            question=mat['question'], fact_before_filter=fact_before)})
        key = key_for(messages)
        expected = trace['recognition_last_call']['prompt_sha256']
        assert key == expected, (order, arm, key, expected)
        index = PREV / 'native_cases/clean/index' if arm == 'clean' else case / 'index'
        with sqlite3.connect(index / 'llm_cache/gpt-4o-mini_cache.sqlite') as db:
            cache = db.execute('SELECT message,metadata FROM cache WHERE key=?', (key,)).fetchone()
        assert cache is not None, (order, arm)
        parsed = parse_accepted(filter_obj, cache[0], facts)
        assert parsed == trace['accepted'], (order, arm, parsed, trace['accepted'])
        rows.append({'freeze_order': order, 'qid': qid, 'arm': arm,
                     'question': mat['question'], 'candidate_facts': [list(x) for x in facts],
                     'candidate_fact_ids': [x['fact_id'] for x in trace['candidates']],
                     'prompt_sha256': key, 'messages': messages, 'historical_cached_response': cache[0],
                     'historical_accepted': parsed, 'historical_cache_metadata': json.loads(cache[1]),
                     'repetitions': spec['repetitions'], 'model': 'gpt-4o-mini',
                     'temperature': 0, 'seed': None, 'max_completion_tokens': 512})
    write(run / 'recognition_stability_protocol.json', {
        'status': 'frozen_before_new_repeat_calls', 'inputs': rows,
        'historical_cache_replay_exact': True, 'model_requested': 'gpt-4o-mini',
        'same_prompt_hash_each_repeat': True, 'cache_bypassed_for_new_repeats': True})
    print('STABILITY_PREFLIGHT', len(rows), 'inputs', sum(x['repetitions'] for x in rows), 'repeats', flush=True)


def execute(run):
    protocol = read(run / 'recognition_stability_protocol.json')
    assert protocol['status'] == 'frozen_before_new_repeat_calls'
    filter_obj = get_filter()
    out = run / 'recognition_stability_raw'
    out.mkdir(exist_ok=True)
    with sqlite3.connect(run / 'recognition_stability_cache.sqlite') as db:
        db.execute('CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,message TEXT,metadata TEXT)')
    client = BudgetedExactCacheLLM(run / 'recognition_stability_cache.sqlite', run, allow_api=True)
    rows = []
    for item in protocol['inputs']:
        facts = [tuple(x) for x in item['candidate_facts']]
        assert key_for(item['messages']) == item['prompt_sha256']
        for rep in range(1, item['repetitions'] + 1):
            path = out / f"{item['freeze_order']}_{item['arm']}_{rep}.json"
            if path.exists():
                existing = read(path)
                assert existing['status'] == 'completed'
                rows.append(existing)
                continue
            client.current_qid = item['qid']
            client.current_condition = f"stability_{item['arm']}_rep{rep}"
            client.current_stage = 'recognition_stability'
            kwargs = {'model': 'gpt-4o-mini', 'temperature': 0,
                      'seed': None, 'max_completion_tokens': 512}
            # Call the budgeted HTTP method directly: every repetition is an
            # independent request, although the exact historical cache exists.
            for retry in range(3):
                try:
                    response, metadata, cache_hit = client._request_once(
                        item['prompt_sha256'], item['messages'], kwargs, retry_index=retry)
                    break
                except ExactCacheMiss as exc:
                    if 'HTTP 503' not in str(exc) or retry == 2:
                        raise
                    time.sleep(2 * (retry + 1))
            assert not cache_hit
            with sqlite3.connect(run / 'api_usage.sqlite') as db:
                actual = db.execute('SELECT model_actual FROM attempts WHERE prompt_sha256=? AND status=? ORDER BY id DESC LIMIT 1',
                                    (item['prompt_sha256'], 'completed')).fetchone()[0]
                db.execute('INSERT INTO model_call_events(at,qid,condition,stage,prompt_sha256,cache_hit,model_requested,model_actual,status) VALUES(datetime(\'now\'),?,?,?,?,?,?,?,?)',
                           (item['qid'], client.current_condition, client.current_stage,
                            item['prompt_sha256'], 0, 'gpt-4o-mini', actual, 'completed'))
            parsed = parse_accepted(filter_obj, response, facts)
            row = {'status': 'completed', 'qid': item['qid'], 'freeze_order': item['freeze_order'],
                   'arm': item['arm'], 'rep': rep, 'prompt_sha256': item['prompt_sha256'],
                   'model_requested': 'gpt-4o-mini', 'model_actual': actual,
                   'temperature': 0, 'seed': None, 'cache_hit': False,
                   'candidate_facts': item['candidate_facts'], 'response_raw': response,
                   'metadata': metadata, 'accepted_facts': parsed,
                   'same_as_historical_acceptance': parsed == item['historical_accepted']}
            write(path, row)
            rows.append(row)
            print('STABILITY_REPEAT', item['freeze_order'], item['arm'], rep,
                  'matches_historical', row['same_as_historical_acceptance'], flush=True)
    results = []
    for item in protocol['inputs']:
        sub = [x for x in rows if x['qid'] == item['qid'] and x['arm'] == item['arm']]
        assert len(sub) == item['repetitions']
        sets = [json.dumps(x['accepted_facts'], ensure_ascii=False, sort_keys=True) for x in sub]
        cached = json.dumps(item['historical_accepted'], ensure_ascii=False, sort_keys=True)
        for row in sub:
            ranks = compute_ranks(item['qid'], item['arm'], row['accepted_facts'])
            results.append({**{k: row[k] for k in ('qid', 'freeze_order', 'arm', 'rep', 'prompt_sha256',
                'model_requested', 'model_actual', 'temperature', 'seed', 'cache_hit',
                'accepted_facts', 'same_as_historical_acceptance')}, **ranks})
        results.append({'qid': item['qid'], 'freeze_order': item['freeze_order'], 'arm': item['arm'],
                        'rep': 'summary', 'repetitions': len(sub),
                        'full_acceptance_set_consistency': max(sets.count(x) for x in set(sets)) / len(sets),
                        'historical_set_frequency': sets.count(cached) / len(sets),
                        'distinct_acceptance_sets': len(set(sets)),
                        'prompt_sha256': item['prompt_sha256']})
    keys = list(dict.fromkeys(k for row in results for k in row))
    with (run / 'recognition_stability_results.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for row in results:
            w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in row.items()})
    print('STABILITY_COMPLETE', len(rows), 'independent requests', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--phase', choices=('preflight', 'execute'), required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    if args.phase == 'preflight':
        freeze_inputs(run)
    else:
        execute(run)


if __name__ == '__main__':
    main()

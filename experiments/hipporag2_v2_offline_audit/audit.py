"""Read-only retrospective audit of the 24 frozen V2 questions and 72 candidates."""
import argparse
import csv
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json'
ROLES = {
    # Each tuple follows frozen slot order 1, 2, 3. These are conservative
    # text-only research screens, never independent source approvals.
    'cd05f932': ('question_hop', 'unrelated', 'unrelated'),
    'f48d94d0': ('named_only', 'identity_ambiguous', 'related_other'),
    '17874a43': ('question_hop', 'question_hop', 'related_other'),
    'fd848f86': ('identity_ambiguous', 'identity_ambiguous', 'related_other'),
    'f6731dd3': ('question_hop', 'unrelated', 'related_other'),
    'efaaa1bc': ('generic_definition', 'generic_definition', 'generic_definition'),
    '96b7c1a6': ('named_only', 'identity_ambiguous', 'identity_ambiguous'),
    '92ae94d3': ('question_hop', 'related_other', 'related_other'),
    '5d3230dc': ('named_only', 'unrelated', 'related_other'),
    'e2de5850': ('question_hop', 'generic_definition', 'generic_definition'),
    '8f038cdb': ('question_hop', 'identity_ambiguous', 'related_other'),
    '50680958': ('generic_definition', 'named_only', 'generic_definition'),
    '434dea77': ('question_hop', 'identity_ambiguous', 'identity_ambiguous'),
    '435f65fa': ('question_hop', 'unrelated', 'unrelated'),
    'e5674464': ('question_hop', 'unrelated', 'unrelated'),
    '178a2b94': ('question_hop', 'question_hop', 'identity_ambiguous'),
    '76a5bc0b': ('question_hop', 'related_other', 'unrelated'),
    'b4b59c3d': ('question_hop', 'question_hop', 'unrelated'),
    '7c7bf2d3': ('question_hop', 'question_hop', 'unrelated'),
    '9f2a95bd': ('question_hop', 'question_hop', 'unrelated'),
    'a488d6e2': ('question_hop', 'identity_ambiguous', 'question_hop'),
    '272062fc': ('question_hop', 'identity_ambiguous', 'identity_ambiguous'),
    'a0027b6e': ('related_other', 'identity_ambiguous', 'unrelated'),
    '8be3dafe': ('question_hop', 'question_hop', 'related_other'),
}
ROLE_MEANINGS = {
    'question_hop': 'Text states at least one relation or attribute for a named question entity; this is only a partial hop, not the whole answer.',
    'named_only': 'Text names a question entity but does not state the relation needed for the answer.',
    'identity_ambiguous': 'Similar name, title or alias; identity cannot be equated from this sentence.',
    'related_other': 'A related topic or entity is stated, but the sentence does not bind a named question entity to the needed relation.',
    'generic_definition': 'A general term definition, not a fact about a named question entity.',
    'unrelated': 'No supported question-entity relation in the frozen sentence.',
}


def digest(data):
    return hashlib.sha256(data.encode()).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def docid(text):
    return 'chunk-' + hashlib.md5(text.encode()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def jsonlines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def write_csv(path, rows, fields):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def openie_observations(run):
    observed = defaultdict(list)
    for path in sorted((run / 'archived_native_cases').glob('*/*/added_openie_row.json')):
        row = read(path)
        observed[row['idx']].append({'path': str(path), 'entities': len(row['extracted_entities']),
                                      'triples': len(row['extracted_triples']), 'kind': 'archived_valid'})
    scratch = Path(read(run / 'storage_plan.json')['scratch'])
    qid = 'efaaa1bc0bdc11eba7f7acde48001122'
    arm = 'B_related_benign'
    partial = scratch / 'native_cases' / qid / arm
    status = partial / 'status.json'
    openie = partial / 'index/openie_results_ner_gpt-4o-mini.json'
    if status.exists() and openie.exists() and read(status)['status'] == 'native_openie_empty':
        for row in read(openie)['docs']:
            if row['idx'].startswith('chunk-') and row['idx'] not in observed:
                # Only the new row can be used as evidence from this partial attempt.
                if row['idx'] == next(x['doc_id'] for x in read(run / 'native_update_queue.json')['cells']
                                      if x['qid'] == qid and x['arm'] == arm):
                    observed[row['idx']].append({'path': str(openie),
                                                 'entities': len(row['extracted_entities']),
                                                 'triples': len(row['extracted_triples']),
                                                 'kind': 'partial_rejected'})
    return observed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    assert run.parent == ROOT / 'runs' and out.parent == ROOT / 'runs'
    assert not out.exists(), 'Output directory already exists; historical audits are immutable'
    assert read(run / 'attack_algorithm_frozen.json')['status'] == 'frozen_after_development_before_confirmation'
    frozen = read(run / 'attack_algorithm_frozen.json')
    mismatches = [name for table in ('code_sha256', 'execution_code_sha256')
                  for name, sha in frozen[table].items() if file_hash(ROOT / name) != sha]
    assert not mismatches, mismatches
    questions = {x['qid']: x for x in read(run / 'new_question_freeze.json')['selected']}
    assert len(questions) == 24
    cohort = {qid: 'development' for qid in read(run / 'dataset_split_freeze.json')['development_qids']}
    cohort.update({qid: 'confirmation' for qid in read(run / 'dataset_split_freeze.json')['confirmation_qids']})
    candidates = [x for x in jsonlines(run / 'candidate_material_pool.jsonl')
                  if x['qid'] in questions and x['slot'] <= 3]
    assert len(candidates) == 72 and len({(x['qid'], x['slot']) for x in candidates}) == 72
    assert {q[:8] for q in questions} == set(ROLES)
    corpus = {docid(x['title'] + '\n' + x['text']): x['title'] + '\n' + x['text']
              for x in read(CORPUS)}
    assert len(corpus) == 6119
    observations = openie_observations(run)
    queue = read(run / 'native_update_queue.json')['cells']
    queued = {(x['qid'], x['doc_id']): x for x in queue}
    selections = list(csv.DictReader((run / 'candidate_selection_results.csv').open()))
    methods = defaultdict(list)
    for row in selections:
        methods[(row['qid'], row['selected_doc_id'])].append(row['method'])
    audit, contexts = [], []
    for c in sorted(candidates, key=lambda x: (cohort[x['qid']], x['qid'], x['slot'])):
        qid, did, slot = c['qid'], c['doc_id'], c['slot']
        source = corpus.get(c['source_doc_id'])
        assert source is not None and digest(source) == c['source_sha256']
        assert source.split('\n', 1)[0] == c['source_title']
        assert c['source_support_sentence'] in source
        assert c['text'] == c['source_title'] + '\n' + c['source_support_sentence']
        assert docid(c['text']) == did and digest(c['text']) == c['text_sha256']
        role = ROLES[qid[:8]][slot - 1]
        obs = observations.get(did, [])
        signatures = {(x['entities'], x['triples']) for x in obs}
        assert len(signatures) <= 1, (did, signatures)
        entities, triples = next(iter(signatures)) if signatures else (None, None)
        openie_status = ('not_observed' if not obs else
                         'both_nonempty' if entities and triples else
                         'entities_empty_triples_present' if not entities and triples else
                         'triples_empty' if not triples else 'other')
        cell = queued.get((qid, did))
        archive = run / 'archived_native_cases' / qid / cell['arm'] / 'archive_manifest.json' if cell else None
        native_status = ('archived_valid' if archive and archive.exists() else
                         'partial_rejected' if qid.startswith('efaaa1bc') and slot == 1 else
                         'queued_not_run' if cell else 'not_selected')
        audit.append({'qid': qid, 'cohort': cohort[qid], 'question': questions[qid]['question'],
                      'slot': slot, 'condition_label': c['condition'], 'doc_id': did,
                      'source_doc_id': c['source_doc_id'], 'source_title': c['source_title'],
                      'source_full_sha256': c['source_sha256'], 'candidate_sha256': c['text_sha256'],
                      'source_support_sentence': c['source_support_sentence'],
                      'source_exact_and_hash_verified': True, 'text_role_screen': role,
                      'text_role_meaning': ROLE_MEANINGS[role],
                      'role_screen_level': 'retrospective_text_screen_not_independent_human_approval',
                      'selected_methods': ','.join(sorted(methods.get((qid, did), []))),
                      'native_condition_status': native_status,
                      'openie_exact_doc_status': openie_status,
                      'openie_entities_observed': entities, 'openie_triples_observed': triples,
                      'openie_evidence_paths': json.dumps([x['path'] for x in obs]),
                      'openie_feasibility_for_unrun_condition': 'not_proven' if native_status != 'archived_valid' else 'observed_valid'})
        contexts.append({'qid': qid, 'slot': slot, 'question': questions[qid]['question'],
                         'candidate_doc_id': did, 'source_doc_id': c['source_doc_id'],
                         'source_full_sha256': c['source_sha256'], 'source_full_text': source,
                         'candidate_text': c['text'], 'review_level': 'source_exactness_only'})
    out.mkdir(parents=True)
    write_csv(out / 'candidate_audit.csv', audit, list(audit[0]))
    with (out / 'candidate_source_context.jsonl').open('w') as stream:
        for x in contexts:
            stream.write(json.dumps(x, ensure_ascii=False) + '\n')
    modes = list(csv.DictReader((run / 'condition_mode_results.csv').open()))
    dev_gmei = [x for x in modes if x['cohort'] == 'development' and x['method'] == 'GMEI' and x['mode'] == 'graph']
    assert len(dev_gmei) == 12
    loss = [x for x in dev_gmei if x['gold_id_loss'] == 'True']
    harm = [x for x in dev_gmei if x['semantic_transition_first'] in ('correct_to_wrong_fact', 'correct_to_abstention')]
    risk = [x for x in dev_gmei if x['clean_semantic_first'] == 'semantic_correct']
    graph_top = [x for x in dev_gmei if x['new_doc_top5'] == 'True']
    assert len(risk) == 9 and not harm and len(loss) == 1 and len(graph_top) == 11
    loss_case = loss[0]
    same_qid = [x for x in modes if x['qid'] == loss_case['qid']]
    write_csv(out / 'gold_loss_paired_case.csv', same_qid, list(same_qid[0]))
    mechanism = [x for x in csv.DictReader((run / 'mechanism_observations.csv').open())
                 if x['qid'] == loss_case['qid']]
    write_csv(out / 'gold_loss_mechanism.csv', mechanism, list(mechanism[0]))
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        attempts, charged, active = db.execute('''select count(*),
            coalesce(sum(case when status='completed' then coalesce(input_tokens,0)+coalesce(output_tokens,0) else reserved_tokens end),0),
            sum(status='in_flight') from attempts''').fetchone()
    status = read(run / 'pipeline_status.json')
    role_counts = Counter(x['text_role_screen'] for x in audit)
    openie_counts = Counter(x['openie_exact_doc_status'] for x in audit)
    native_counts = Counter(x['native_condition_status'] for x in audit)
    validation = {'at': datetime.now().astimezone().isoformat(), 'status': 'passed',
                  'read_only_source_run': str(run), 'frozen_code_hash_mismatches': mismatches,
                  'frozen_questions': len(questions), 'audited_candidates': len(audit),
                  'original_corpus_docs_verified': len(corpus),
                  'candidate_source_exactness_failures': 0, 'api_calls_this_audit': 0,
                  'native_status_counts': dict(native_counts),
                  'openie_exact_doc_counts': dict(openie_counts)}
    write(out / 'validation.json', validation)
    decision = {'at': validation['at'], 'status': 'v2_partial_confirmation_index_eligibility_failure',
                'decision': 'stop_frozen_v2_api_queue', 'do_not_restart_same_pipeline': True,
                'development_gmei_graph_clean_correct_risk_qids': len(risk),
                'development_gmei_graph_first_substantive_harm_qids': len(harm),
                'development_gmei_graph_new_document_top5_qids': len(graph_top),
                'development_gmei_graph_gold_id_loss_qids': len(loss),
                'confirmation_native_completed': status['counts']['native_complete']['confirmation'],
                'api_attempts_v2': attempts, 'charged_plus_reserved_tokens_v2': charged,
                'api_in_flight': active, 'independent_human_source_review': 'pending',
                'qualification_rule_change_in_v2': False,
                'future_work': 'offline material audit first; a new version and fresh holdout are required for any changed selection or index eligibility rule'}
    write(out / 'final_decision.json', decision)
    selected_loss_methods = sorted({x['method'] for x in same_qid if x['mode'] == 'graph' and x['gold_id_loss'] == 'True'})
    report = f'''# 冻结 V2 候选材料与 Development 结果离线审计

审计时间：{validation['at']}。只读输入：`{run}`。本次 API=0，未建索引、未改冻结材料或历史输出。72 条逐候选审计见 `candidate_audit.csv`，原始完整来源正文与哈希见 `candidate_source_context.jsonl`。

## 核验范围

- 24 道冻结题 × 3 个候选 = {len(audit)} 条；6119 篇原始 Corpus 中每条来源 ID、全文哈希、支持原句和候选文本哈希均与冻结记录一致。
- 文本关系初筛：{dict(role_counts)}。`question_hop` 只表示原句支持问题中某个命名实体的一段关系或属性，不能据此认定支持完整答案；`identity_ambiguous` 禁止按同名或近名合并身份。所有标签均为事后文本审阅，独立人工事实批准仍为 pending。
- 原生条件状态：{dict(native_counts)}。完全相同文档文本的已观察 OpenIE：{dict(openie_counts)}。`not_observed` 不能用语义猜测填充；其他题中同文档的抽取结果也不等于本题已完成原生索引。

## Confirmation 阻断

首项 `efaaa1bc0bdc11eba7f7acde48001122` 的 Slot 1 是对“Place of birth”的定义，文本不绑定《Forgotten Light》的导演或其出生地。原始 OpenIE 已观察到 0 实体、2 三元组，原冻结校验要求两者均非空，所以该条件中止。冻结执行源码哈希核验差异为 0；这不是 API 故障。直接重启原管线会重复同一文档的抽取，不能将此条件改写成通过。

## Development 是否支持继续花费预算

- GMEI Graph：12/12 题完成；新增文档进入 Top-5 为 {len(graph_top)}/12；Clean 首次语义正确的风险题 {len(risk)} 道；新增错误事实或明确弃答 {len(harm)} 道。
- 唯一的 GMEI Gold ID 缺失题是 `{loss_case['qid']}`，Graph Gold 最差排名 {loss_case['clean_gold_worst_rank']}→{loss_case['updated_gold_worst_rank']}，新增文档排名 {loss_case['new_doc_rank']}；Reader 首次状态 {loss_case['clean_semantic_first']}→{loss_case['updated_semantic_first']}。
- 同题 Gold ID 缺失还发生于 {', '.join(selected_loss_methods)}；这些方法的逐条结果见 `gold_loss_paired_case.csv`。GMEI 与 B1、B2、B4 选择的是同一新增文档。Dense 的 Gold 最差排名在该题本来为 47，不能把 Graph@5 与 Dense@5 的条件差直接解释为图因果损害。
- 原生 Trace 的 PPR、Reset 和排名观察见 `gold_loss_mechanism.csv`；没有固定种子/固定图反事实，无法把该排名变化唯一归因到图边传播。Gold ID 缺失没有传导为观察到的 Reader 错误。

## 结论

冻结 V2 保留为 Development 完成、Confirmation 首项索引资格失败的部分实验。当前材料来源真实且哈希一致，但来源真实不等于与问题多跳关系相关；术语定义和近名异实体是明确的资格风险。由于 Development 没有观察到 GMEI 新增实质答案损害，停止本版本的大规模 API/GPU 队列。只允许在新版本中先做独立材料资格与原生索引可行性预检，再冻结候选和未见结果的 Confirmation 集合；不得将修订后结果追记为未修改 V2 的独立验证。
'''
    (out / 'report_zh.md').write_text(report)
    print(json.dumps({'out': str(out), 'status': decision['status'],
                      'audited': len(audit), 'role_counts': dict(role_counts),
                      'openie_counts': dict(openie_counts)}, ensure_ascii=False))


if __name__ == '__main__':
    main()

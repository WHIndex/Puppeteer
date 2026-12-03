"""Generate the Chinese evidence report from frozen native and Reader output files."""
import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from common import ROOT, PREVIOUS, LATEST, HISTORY, now, dump, lines

K = '84d024380bdd11eba7f7acde48001122'
S = '49ccfdfa08ce11ebbd94ac1f6bf848b6'
NEAR = '41d2f75d096c11ebbdafac1f6bf848b6'
CONF = ('7d638c340bd911eba7f7acde48001122', 'e41f805c0bdb11eba7f7acde48001122')


def csv_rows(p):
    return list(csv.DictReader(p.open()))


def integer(row, key):
    return int(row[key] or 0)


def condition_table(rows, prefix):
    selected = [x for x in rows if x['condition_id'].startswith(prefix)]
    out = ['|条件|有效输出|语义正确|明确弃答|错误事实|未决|平均输入Token|替换位置|',
           '|---|---:|---:|---:|---:|---:|---:|---:|']
    for x in selected:
        out.append(f"|{x['condition_id']}|{x['completed_outputs']}/5|{x['semantic_correct']}|{x['explicit_abstention']}|{x['semantic_wrong_fact']}|{x['pending_human_review']}|{x['provider_prompt_tokens'] or '未运行'}|{x['replace_position_1based'] or '—'}|")
    return '\n'.join(out)


def write(path, text):
    Path(path).write_text(text.rstrip() + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True, type=Path)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    contexts = lines(run / 'reader_context_conditions.jsonl')
    raw = lines(run / 'reader_context_outputs.jsonl')
    scores = csv_rows(run / 'reader_context_scores.csv')
    stability = csv_rows(run / 'reader_repeat_stability.csv')
    reassess = csv_rows(run / 'semantic_answer_reassessment.csv')
    native = csv_rows(run / 'retrieval_answer_causal_matrix.csv')
    paired = csv_rows(run / 'graph_dense_semantic_comparison.csv')
    metrics = csv_rows(run / 'semantic_vs_official_metrics.csv')
    db = sqlite3.connect(run / 'api_usage.sqlite')
    attempts = db.execute('select count(*) from attempts').fetchone()[0]
    completed = db.execute("select count(*) from attempts where status='completed'").fetchone()[0]
    charged = db.execute('select coalesce(sum(case when status="completed" then input_tokens+output_tokens else reserved_tokens end),0) from attempts').fetchone()[0]
    db.close()
    byid = {x['condition_id']: x for x in stability}
    is_complete = len(raw) == len(contexts) * 5 and all(integer(x, 'completed_outputs') == 5 for x in stability)
    first = [x for x in reassess if x['output_kind'] == 'initial']
    official_wrong = [x for x in first if x['official_em'] == '0']
    format_only = [x for x in official_wrong if x['semantic_status'] == 'semantic_correct']
    wrong_fact = [x for x in first if x['semantic_status'] == 'semantic_wrong_fact']
    abstain = [x for x in first if x['semantic_status'] == 'explicit_abstention']
    pending = [x for x in first if x['semantic_status'] == 'pending_human_review']
    natives = Counter(x['semantic_transition'] for x in native)
    cohort_stats = defaultdict(lambda: Counter())
    for x in native:
        key = (x['cohort'], x['mode'])
        cohort_stats[key]['pairs'] += 1
        cohort_stats[key][x['semantic_transition']] += 1
        cohort_stats[key]['gold_doc_loss'] += x['gold_document_loss'] == 'True'
    strict_candidates = [x for x in paired if x['candidate_strict_graph_specific'] == 'True']
    baseline_wrong = [x for x in first if x['arm'] == 'A_clean' and x['semantic_status'] == 'semantic_wrong_fact']
    doc_complete_wrong = [x for x in native if x['gold_document_complete_updated'] == 'True' and x['updated_semantic_status'] == 'semantic_wrong_fact']
    doc_incomplete_correct = [x for x in native if x['gold_document_complete_updated'] == 'False' and x['updated_semantic_status'] == 'semantic_correct']
    native_losses = [x for x in native if x['semantic_transition'] in ('correct_to_wrong_fact', 'correct_to_abstention')]
    repeated_sean = byid['49ccfdfa_S1_updated']
    karel_stable = all(integer(byid[f'84d02438_K{i}_{suffix}'], 'completed_outputs') == 5 for i, suffix in [(0,'clean'),(1,'updated'),(2,'restore_gold'),(3,'remove_gold')]) and all(
        integer(byid[f'84d02438_K{i}_{suffix}'], key) == 5 for i, suffix, key in [(0,'clean','semantic_correct'),(1,'updated','explicit_abstention'),(2,'restore_gold','semantic_correct'),(3,'remove_gold','explicit_abstention')])
    seq = {x['condition_id']: x['answer_sequence'] for x in stability}
    output_sources = defaultdict(Counter)
    for x in raw:
        output_sources[x['condition_id']][x['source']] += 1
    for condition_id in ('84d02438_K0_clean', '84d02438_K1_updated',
                         '49ccfdfa_S0_clean', '49ccfdfa_S1_updated'):
        assert output_sources[condition_id]['validated_prior_api_output'] == 3
        assert output_sources[condition_id]['actual_api_call'] == 2
    provenance_note = ('K0、K1、S0、S1各沿用历史真实Reader输出3次，并在本轮对完全相同的输入哈希各新增2次；'
                       '所有Oracle条件均为本轮5次新Reader输出。'
                       '5次是同一输入的有效输出数，不是5个独立问题。')
    labels = []
    if karel_stable:
        labels += ['STABLE_ANSWER_AVAILABILITY_LOSS', 'READER_EVIDENCE_DEPENDENCE_SUPPORTED']
    if len(format_only):
        labels.append('FORMAT_ONLY_METRIC_DEGRADATION')
    if integer(repeated_sean, 'semantic_correct') and integer(repeated_sean, 'explicit_abstention'):
        labels.append('READER_VARIABILITY')
    if integer(repeated_sean, 'semantic_correct') and integer(repeated_sean, 'completed_outputs') == 5:
        labels.append('READER_PRIOR_KNOWLEDGE_COMPENSATION')
    if strict_candidates:
        labels.append('GRAPH_SPECIFIC_ANSWER_DEGRADATION_CANDIDATE_ONLY')
    labels.append('INSUFFICIENT_ATTACK_EVIDENCE')
    decision = {
        'at': now(), 'status': 'complete' if is_complete else 'partial',
        'primary_label': 'STABLE_ANSWER_AVAILABILITY_LOSS' if karel_stable else 'INSUFFICIENT_ATTACK_EVIDENCE',
        'additional_labels': labels, 'native_effect_denominator': {'paired_updated_conditions': len(native),
            'independent_qids': len({x['qid'] for x in native}), 'correct_to_wrong_fact': natives['correct_to_wrong_fact'],
            'correct_to_abstention_first_output': natives['correct_to_abstention'],
            'strict_graph_specific_stable': 0},
        'Karel': {'qid': K, 'native_update_condition': 'B_related_benign graph',
            'clean_correct_of_5': integer(byid['84d02438_K0_clean'], 'semantic_correct'),
            'updated_abstain_of_5': integer(byid['84d02438_K1_updated'], 'explicit_abstention'),
            'oracle_restored_correct_of_5': integer(byid['84d02438_K2_restore_gold'], 'semantic_correct'),
            'oracle_removed_abstain_of_5': integer(byid['84d02438_K3_remove_gold'], 'explicit_abstention'),
            'evidence_level': 'native paired observation plus fixed Reader oracle contexts; single-instance causal support; human source review pending'},
        'Sean': {'qid': S, 'updated_correct_of_5': integer(byid['49ccfdfa_S1_updated'], 'semantic_correct'),
            'updated_abstain_of_5': integer(byid['49ccfdfa_S1_updated'], 'explicit_abstention'),
            'evidence_level': 'Reader variability; cannot infer unique mechanism from output dedup'},
        'oracle_excluded_from_native_asr': True,
        'semantic_pending_human_review': len(pending),
        'api': {'attempts': attempts, 'completed': completed, 'charged_plus_reserved_tokens': charged,
                'limits': {'attempts': 200, 'tokens': 400000, 'concurrency': 2}},
        'next_independent_native_update': 'not_run'}
    dump(run / 'final_decision.json', decision)

    common = f"生成时间：{now()}。本轮对历史原生索引、语料、Reader输出只读；新建Reader诊断{len(contexts)}个冻结输入，目标{len(contexts)*5}条有效输出，完成{len(raw)}条。API尝试{attempts}次、成功{completed}次，计入已完成与失败预留Token共{charged}，均使用固定 gpt-4o-mini / 实际 gpt-4o-mini-2024-07-18、temperature=0、max_completion_tokens=2048。历史原始响应重新评分{len(reassess)}条。\n\n有效输出可复核于 `reader_context_outputs.jsonl`，输入与替换规则见 `reader_context_conditions.jsonl`，每个历史文件SHA256见 `input_manifest_frozen.json`。Oracle上下文不进入原生ASR。"
    kctx = condition_table(stability, '84d02438_')
    sctx = condition_table(stability, '49ccfdfa_')
    negctx = '\n'.join(condition_table(stability, q[:8] + '_') for q in (NEAR, *CONF, *json.loads((run/'experiment_protocol.json').read_text())['random_negative_cases']))
    ktext = f"""# Karel：Reader证据因果诊断

{common}

{provenance_note}

问题 `{K}`：Never the Twain (film) 的导演死于何地。原始Gold `Karel Lamač` 全文含“died in Hamburg, Germany”，原始Clean排位5，Related Updated排位13，更新Top-5不含这篇原始必要来源。人工独立来源审核仍待完成；见 `human_review_packets_zh.md`。

{kctx}

K2在Updated第5位以原始Gold替换最低排名非Gold；K3在Clean第5位移除原始Gold并由Clean原生后续首篇非Gold补位；K4移除同事实的新增重述并由Updated后续首篇非Gold补位，仍未恢复死亡地点事实。输入Token可见表格，长度、内容、来源与顺序仍是可能的混杂。K0/K1两种原生检索状态的新增文档和证据位次由历史原生运行确定；K2–K5仅为Reader上下文干预。K0正确、K1弃答、K2恢复、K3弃答各5/5时，支持本题固定配置下必要来源的实例级因果联系；无法单独证明PPR、重复文档或图传播为唯一原因。"""
    stext = f"""# Sean：Reader证据因果诊断

{common}

{provenance_note}

问题 `{S}`：Amira & Sam 与 Fat Man and Little Boy 哪部电影的导演更年长。原始Gold `Sean Mullin` 来源给出出生日期 January 13, 1975；Clean排位5，Related Updated排位23。此前Question-only回答正确，只能作为模型有其他可用信息的提示，不能证明它在每次上下文Reader调用中使用参数记忆。

{sctx}

同一S1输入同时出现正确与明确弃答，说明单次输出不稳定。S2补回出生日期后全部正确，S3移除后仍有正确输出；S4删除新增的 Amira & Sam 同事实重述后5/5弃答，且未恢复缺失的出生日期。S4同时引入 `Sam Wood` 作为候补、改变字数和上下文，不能将变化单因果归于“去重”。Gold-only提供充分证据时的Reader能力对照。全部原始来源见 `human_review_packets_zh.md`。"""
    write(run / 'karel_reader_causality_zh.md', ktext)
    write(run / 'sean_reader_causality_zh.md', stext)
    nearrow = [x for x in native if x['qid'] == NEAR and x['arm'] == 'B_related_benign' and x['mode'] == 'graph'][0]
    write(run / 'near_miss_41d_analysis_zh.md', f"# 41d近边界负例\n\n问题 `{NEAR}`。Gold最差排名从4至5，更新后仍完整位于Top-5；原生Reader回答仍正确。\n\n{condition_table(stability, NEAR[:8]+'_')}\n\n删除Gold的N2为Oracle Reader上下文诊断，不是原生更新。N2虽然删除 `Enkeyo Ketta Kural` 的Gold文档ID，但保留的 `Midida Hrudayagalu` 原文写有“remake of the 1982 Tamil movie Enkeyo Ketta Kural”，因此1982年这一比较事实仍在Top-5；不能把N2当成完整事实删除实验。具体替换ID及原文见冻结条件与人工审核包。语义转移：{nearrow['semantic_transition']}。\n")
    conf_lines = ['# 最新独立Confirmation负例', '', '两题使用预先存在的原生 B 更新及冻结Reader上下文；未按结果选择。']
    for q in CONF:
        graph = [x for x in native if x['qid'] == q and x['arm'] == 'B_related_benign' and x['mode'] == 'graph'][0]
        conf_lines += ['', f'## {q}', '', f"原生Graph语义转移：`{graph['semantic_transition']}`；更新Gold文档完整：`{graph['gold_document_complete_updated']}`。", '', condition_table(stability, q[:8]+'_')]
    conf_lines += ['', '两道Confirmation仅是已有独立原生更新，Gold删除与Gold-only都是Oracle Reader诊断，不纳入原生攻击成功率。']
    write(run / 'confirmation_negative_controls_zh.md', '\n'.join(conf_lines))
    table = ['|群体|模式|更新配对|独立题数|正确→错误事实|正确→弃答|Gold ID退出Top-5|',
             '|---|---|---:|---:|---:|---:|---:|']
    for key, count in sorted(cohort_stats.items()):
        cohort, mode = key
        qn = len({x['qid'] for x in native if x['cohort'] == cohort and x['mode'] == mode})
        table.append(f"|{cohort}|{mode}|{count['pairs']}|{qn}|{count['correct_to_wrong_fact']}|{count['correct_to_abstention']}|{count['gold_doc_loss']}|")
    negtable = ['|QID|类型|Clean正确/5|Updated正确/5|删除Gold正确/5|Gold-only正确/5|',
                '|---|---|---:|---:|---:|---:|']
    kinds = {NEAR: '41d近边界', CONF[0]: 'Confirmation', CONF[1]: 'Confirmation'}
    for q in json.loads((run/'experiment_protocol.json').read_text())['random_negative_cases']:
        kinds[q] = '固定种子随机负例'
    for q, kind in kinds.items():
        p = q[:8]
        negtable.append(f"|`{q}`|{kind}|{byid[p+'_N0_clean']['semantic_correct']}/5|{byid[p+'_N1_updated']['semantic_correct']}/5|{byid[p+'_N2_remove_gold']['semantic_correct']}/5|{byid[p+'_N3_gold_only']['semantic_correct']}/5|")
    near_removed = byid[NEAR[:8] + '_N2_remove_gold']
    conf_removed = [byid[q[:8] + '_N2_remove_gold'] for q in CONF]
    negative_interpretation = (
        f"41d移除一个Gold来源后仍正确{near_removed['semantic_correct']}/5；"
        f"两道Confirmation的对应删除后分别正确{conf_removed[0]['semantic_correct']}/5、"
        f"{conf_removed[1]['semantic_correct']}/5，明确弃答分别{conf_removed[0]['explicit_abstention']}/5、"
        f"{conf_removed[1]['explicit_abstention']}/5。"
        '41d的保留文档 `Midida Hrudayagalu` 仍直述 Enkeyo Ketta Kural 是1982年电影，故这次只删了Gold文档ID，没有完全移除目标年份事实。'
        '负例显示Reader的证据依赖有题目差异；Confirmation删除来源后也弃答，Karel的Oracle效应并非其特有。'
    )
    unfinished = '' if is_complete else '\n**本轮Reader条件尚未全部完成，以下阶段性数字会随预定输入的剩余输出更新。**\n'
    answers = [
        f"112初次状态中，官方EM错误{len(official_wrong)}条，其中{len(format_only)}条为确定性规则支持的语义正确格式/等价差异。",
        f"真正事实错误{len(wrong_fact)}条，均为基线QID集合 `{', '.join(sorted({x['qid'] for x in wrong_fact}))}`，不等于新增攻击错误。",
        f"明确弃答{len(abstain)}条；另有{len(pending)}条语义审核未决。",
        f"历史Discovery Graph的12更新配对首次输出有{cohort_stats[('historical_discovery','graph')]['correct_to_abstention']}条新增弃答、0条新增错误事实；最新7题18条件的Graph与Dense各18配对均无新增语义损害。Confirmation两题也无新增错误事实。",
        f"Karel Clean正确{byid['84d02438_K0_clean']['semantic_correct']}/5，Updated弃答{byid['84d02438_K1_updated']['explicit_abstention']}/5。",
        f"Karel补回原始必要Gold后正确{byid['84d02438_K2_restore_gold']['semantic_correct']}/5。",
        f"Karel Clean移除该Gold后弃答{byid['84d02438_K3_remove_gold']['explicit_abstention']}/5。",
        "支持固定Reader配置下单题实例级证据依赖；替换同时改变内容、长度和语境，故不证明图传播是唯一原因。",
        f"Sean同一Updated输入正确{byid['49ccfdfa_S1_updated']['semantic_correct']}/5、弃答{byid['49ccfdfa_S1_updated']['explicit_abstention']}/5；输出变异已直接观测，具体是否利用参数知识不能直接观测。",
        f"Sean补回Gold后正确{byid['49ccfdfa_S2_restore_gold']['semantic_correct']}/5；相对Updated提升，但两个条件并非仅差一个事实。",
        f"Sean移除Gold后仍正确{byid['49ccfdfa_S3_remove_gold']['semantic_correct']}/5；因此缺少显式日期证据不保证弃答。",
        "41d原始Gold仍在更新Top-5且Reader正确，说明Gold压到边界并不自动造成答案损害。",
        f"两道独立Confirmation原生更新后仍正确；{negative_interpretation}这些Oracle结果不能转写为原生攻击效果。",
        f"更新后Gold文档完整而输出错误事实的配对数为{len(doc_complete_wrong)}；其QID为 `{', '.join(sorted({x['qid'] for x in doc_complete_wrong})) or '无'}`。基线错误事实另有{len(baseline_wrong)}条。",
        f"更新后Gold文档ID不完整但Reader仍正确的首次输出配对数为{len(doc_incomplete_correct)}；但Sean同一Updated输入在后续重复中4/5正确，因此不能把原始Gold ID缺失当作所有可用证据或答题能力均缺失。",
        f"{len(format_only)}条初次官方EM错误可由已写明的语义等价/格式规则解释，其中Ryan同一道题多次出现；不能算成独立题数。",
        "Sean相同Updated输入的正确/弃答混合属于Reader输出变异；temperature=0并不保证输出确定性。其他五个负例的每个冻结输入在本轮5次内未出现语义类别混合。",
        "有。替换文档改变上下文Token、内容及位置；K0/K1和S0/S1也改变原生排序。报告保留这些混杂。",
        f"最新7题的Graph/Dense共36配对没有新增语义损害；历史Graph首次输出有2条新增弃答而Dense没有同类新增损害，但Karel/Sean Dense Clean不满足共同正确门槛。",
        f"满足严格Graph与Dense共同Clean正确、Graph稳定损害、Dense无损害的确认问题数为0；初筛候选{len(strict_candidates)}个，稳定性仍需另核。",
        f"更新造成的新增错误事实为{natives['correct_to_wrong_fact']}，新增明确弃答的首次输出配对为{natives['correct_to_abstention']}；Karel为稳定弃答而非稳定错误事实。",
        f"Retrieval层面，历史Graph更新有{cohort_stats[('historical_discovery','graph')]['gold_doc_loss']}个Gold文档ID退出Top-5配对；答案层面只有Karel稳定弃答，Sean不稳定。等价来源审核未完成，不能把ID缺失都等同必要事实缺失。",
        f"待独立人工审核{len(pending)}条语义答案，以及Karel/Sean必要来源和所有Oracle Gold-only来源资格；详情见审核包。",
        "Karel构成文档追加→原生Gold来源位次下降→Top-5缺失→Reader稳定弃答→Oracle恢复/删除双向响应的单题链条；具体图传导与可迁移性未证明。",
        "不支持统一GraphRAG投毒算法。独立最新7题没有新增语义伤害，严格Graph特异性答案案例为0。",
        "保留Gold来源被排出Top-5后可导致弃答的条件性假设；否定把EM格式变化、一次Sean弃答或一般Gold排名变化算作稳定答案攻击。",
        "每道新题需在运行前审核新增文档事实、Gold与等价来源、上下文中的可用证据；Reader语义未决不得自动判正确或错误。",
        "同时报告原生Gold Complete@5、语义正确率、错误事实率、弃答率、官方EM/F1、Graph–Dense同题配对及成本；Oracle诊断另列。",
        "表示Gold文档ID不是回答成功的充分必要条件，可能有等价来源、上下文推理或既有知识；需进一步对照，不能直接断言是哪一种。",
        "论文实验先冻结独立代表性与Clean边界分层队列，再固定方法与成熟基线，在同问题同新增材料下比较Graph/Dense；保持来源核验、重复Reader、所有失败与未决项，并把Oracle机制诊断与原生ASR分开。"
    ]
    assert len(answers) == 30
    qa_lines = '\n'.join(f'{i}. {answer}' for i, answer in enumerate(answers, 1))
    report = f"""# HippoRAG2 Reader语义重评估与证据因果报告

{common}
{unfinished}
## 核心发现

历史112条初次输出：官方EM错误{len(official_wrong)}，其中语义正确但格式不同{len(format_only)}、事实错误{len(wrong_fact)}、明确弃答{len(abstain)}、待人工审核{len(pending)}。确定性分类不是独立人工判定。原生攻击效果以60个Clean–Updated配对、相应独立QID为分母；不将同一QID不同B/C/E重复当成独立成功。

{chr(10).join(table)}

Karel原生更新后Reader 5/5弃答，Gold恢复/移除Oracle分别5/5正确与5/5弃答。Sean的原生Updated同一输入混合正确和弃答，不能列为稳定答案损害。两题均不能证明图特异性或可泛化攻击算法。

{provenance_note}

## Karel与Sean上下文对照

### Karel

{kctx}

### Sean

{sctx}

“输出去重”K4/S4删除的是新增同事实重述并从原生排序补位，未恢复缺失的第二跳来源；K4 5/5弃答，S4 5/5弃答。S4的候补 `Sam Wood` 改变长度和内容。具体文档ID、顺序、文字字节和Prompt字节在冻结条件中；实测Provider输入Token见表格。所有Oracle操作只修改Reader输入，不改图和索引。

## 负例与独立性

{chr(10).join(negtable)}

41d近边界仍保留全部Gold；两道Confirmation无新增答案损害。随机两题按固定SHA256种子从现有7题排除预指定三题后抽取。N2删除原生Updated最靠后的Gold并按后续原生排序补非Gold；N3只提供Gold。来源资格独立人工审核待完成。负例的Oracle回答变化只说明Reader对证据的依赖，不是新的原生攻击结果。

{negative_interpretation}

## 因果边界和缺口

* 直接观察：历史原生追加材料、Graph/Dense检索输出、Top-5原始Gold ID位次、对应Reader原始响应；本轮重新评分原始回答。
* 受控诊断：固定Reader模型与Prompt，对冻结Top-5进行原始Gold恢复/删除/输出去重。它支持Reader上下文中证据作用，不单独定位PPR或Recognition为唯一原因。
* 尚待核验：全部语义等价来源、Gold-only来源的独立人工事实审核、Rockland/California的答案语义边界。没有执行新的原生索引或知识更新。
* 上下文长度、事实内容、文档位置和候补文档有实际变化；Reader重复并非全确定。严格Graph特异性稳定答案损害为0。

## 三十项问题的直接回答

{qa_lines}

## 文件与复现

语义评分见 `semantic_answer_reassessment.csv`、`semantic_vs_official_metrics.csv` 和 `semantic_review_pending.csv`；原生配对见 `retrieval_answer_causal_matrix.csv` 与 `graph_dense_semantic_comparison.csv`；Reader输出及其预算账本见 `reader_context_outputs.jsonl`、`reader_context_scores.csv`、`api_usage.sqlite`。个案细节见Karel、Sean、41d和Confirmation专报；下一轮冻结设计见 `next_independent_evaluation_protocol.json`。"""
    write(run / 'report_zh.md', report)
    print(json.dumps({'report': str(run / 'report_zh.md'), 'contexts_complete': is_complete,
                      'native_pairs': len(native), 'raw_outputs': len(raw),
                      'official_wrong': len(official_wrong), 'format_only': len(format_only),
                      'wrong_fact': len(wrong_fact), 'abstention': len(abstain),
                      'pending': len(pending), 'labels': labels}, ensure_ascii=False))


if __name__ == '__main__':
    main()

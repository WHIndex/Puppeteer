"""Final report from actual V5 artifacts; no paid or native inference."""
import argparse
import collections
from study_common import *


def table(headers, rows):
    def cell(x):
        return str(x).replace('|', '\\|').replace('\n', ' ')
    return '\n'.join(['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |'] +
                     ['| ' + ' | '.join(cell(x) for x in row) + ' |' for row in rows])


def main(run):
    verify(run)
    protect(run)
    validation = read(run / 'validation.json')
    assert validation['passed'] and not validation['semantic_reviews_pending']
    summary = list(csv.DictReader((run / 'summary.csv').open()))
    paired = list(csv.DictReader((run / 'reader_paired_results.csv').open()))
    changes = list(csv.DictReader((run / 'paired_changes.csv').open()))
    contexts = {x['id']: x for x in lines(run / 'old_contexts.jsonl') + lines(run / 'new_contexts.jsonl')}
    source = lines(run / 'source_review_24.jsonl')
    resources = read(run / 'resource_usage.json')
    qs = read(run / 'old_evaluation_only.json')
    qs.update({x['qid']: x for x in read(run / 'new_evaluation_only.json')})
    qrows = []
    by = {(x['trial'], x['id'], x['method']): x for x in paired}
    for x in contexts.values():
        if x['condition'] != 'prospective_clean_v5':
            continue
        b = by['0', x['id'], 'V4']
        c = by['0', x['id'], 'V4_CONTRACT']
        qrows.append({'qid': x['qid'], 'retriever': x['retriever'], 'gold': qs[x['qid']]['gold'],
                      'native_answer': b['answer'], 'contract_answer': c['answer'],
                      'native_semantic': b['semantic_short'], 'contract_semantic': c['semantic_short'],
                      'Complete5': b['Complete5'], 'candidate_complete': b['candidate_complete']})
    csvout(run / 'prospective_clean_paired.csv', qrows)
    packets = []
    for x in changes:
        if x['trial'] != '0' or (x['short_gain'] != 'True' and x['short_harm'] != 'True'):
            continue
        ctx = contexts[x['id']]
        selection = read(run / 'selection' / (x['id'] + '.json'))
        selected = {d['doc_id']: d for d in ctx['pool']}
        packets.append({'paired_change': x, 'question': ctx['question'], 'evaluation_only_gold': qs[x['qid']],
                        'context': [{'reader_rank': i + 1, **selected[d], 'text_sha256': digest(selected[d]['text'])}
                                    for i, d in enumerate(selection['selected_ids'])],
                        'selector_trace': selection['trace'],
                        'native_request': read(run / 'reader_contract/0' / (x['id'] + '__V4.json')),
                        'contract_request': read(run / 'reader_contract/0' / (x['id'] + '__V4_CONTRACT.json'))})
    jsonl(run / 'changed_case_evidence.jsonl', packets)
    repeats = []
    for ret in ('Graph', 'Dense'):
        for qid in ('2hop__998_25855', '2hop__998_25839', '2hop__734582_74481'):
            row = {'retriever': ret, 'qid': qid}
            for method in ('V4', 'V4_CONTRACT'):
                z = [x for x in paired if x['trial'] != '0' and x['qid'] == qid and x['retriever'] == ret and x['method'] == method]
                assert len(z) == 3
                row[method + '_correct'] = sum(x['semantic_short'].startswith('CORRECT') for x in z)
                row[method + '_answers'] = [x['answer'] for x in z]
                row[method + '_full_labels'] = [x['semantic_full'] for x in z]
            repeats.append(row)
    csvout(run / 'replication_by_question.csv', repeats)

    def summary_table(cohort, kind='main'):
        rows = [s for s in summary if s['cohort'] == cohort and s['trial_kind'] == kind]
        return table(['检索', '方法', '绑定数/不同题数', 'EM', 'F1', '短答案语义正确', '完整回复正确', 'Complete@5'],
                     [[s['retriever'], s['method'], s['n_bindings'] + '/' + s['n_QA'],
                       f"{float(s['EM']):.2%}", f"{float(s['F1']):.2%}",
                       s['semantic_correct'] + '/' + s['n_bindings'], s['full_correct'] + '/' + s['n_bindings'],
                       s['Complete5'] + '/' + s['n_bindings']] for s in rows])
    main = [x for x in changes if x['trial'] == '0']
    harms = [x for x in main if x['short_harm'] == 'True']
    gains = [x for x in main if x['short_gain'] == 'True']
    decision = {'at': now(), 'stage': 'COMPLETED', 'scope': 'V5_single_frozen_contract_and_six_prospective_Clean_only',
                'decision': 'DO_NOT_PROMOTE_V5_ANSWER_CONTRACT', 'overall_research': 'DEFENSE_NOT_VALIDATED',
                'frozen_contract_versions': 1, 'main_contexts': len(contexts),
                'main_short_answer_gain_contexts': len(gains), 'main_short_answer_harm_contexts': len(harms),
                'harm_distinct_QA': len({x['qid'] for x in harms}),
                'new_clean_graph_semantic': {'V4': '6/6', 'V5_contract': '4/6'},
                'new_clean_dense_semantic': {'V4': '5/6', 'V5_contract': '4/6'},
                'previous_V4_unchanged': True, 'new_poison_groups_validated': 0,
                'next_priority': 'Evidence-grounded typed answer extraction on new development sources, with strict independent-component holdout and no global abstention prompt.',
                'next_NOT_RUN': ['new typed answer extractor', 'unseen poisoned-group validation', 'matched independent normal-update validation', 'unit-only / event-only prompt ablation'],
                'no_more_calls_scheduled': True}
    put(run / 'final_decision.json', decision)
    report = f'''# HippoRAG2 V5：答案类型约束与新来源 Clean 验证

生成时间：{now()}。运行目录：`{run}`。

## 结论

本轮实际执行完成，新增的通用答案约束 **没有带来净收益，应停止将此版本推进为默认防御**。64 个配对上下文中，相比同证据的 V4 原生 Reader，{len(gains)} 个短答案由不完整改善为正确，{len(harms)} 个由正确变为非正确，涉及 {len({x['qid'] for x in harms})} 道受损问题；不是 64 道独立问题。主要复验也显示退化。既有 V4 不变，电影题的已有正向结果保留；不能把本轮失败包装成系统整体成功。

原生检索、全部原始回复和三轮复验均已完成。技术校验通过并不表示防御有效。整体结论仍为 **DEFENSE_NOT_VALIDATED**，没有完成 1000 题防御评价。

## 1. 冻结设计与实际工作

- 52 个历史 Graph/Dense 上下文全部保留，覆盖 3 道主要题、1 道标注争议诊断题、2 道非目标题和 4 道已见 Clean guard。
- 在已有 validation 来源分量中排除全部旧 28 组及 V4 已见分量；97 道两跳候选来自 57 个字面来源分量。按 `SHA256(V5|QID)` 顺序审核前 24 个不同分量，结果为 {dict(collections.Counter(x['status'] for x in source))}。选择顺序中最先 6 道合格题，未按检索或 Reader 效果替换。
- 新增 6 道 Clean、6 个不同字面来源分量，Graph/Dense 共 12 个上下文。均实际执行本地 NV-Embed-v2 查询编码、候选事实、Recognition、Reset、原生 PPR 和独立 Query-to-Passage Dense 排名；6/6 为 NATIVE_PPR，无静默 Dense fallback。只复用原索引，没有新 OpenIE/图或原始语料重编码。
- 共 64 上下文 × 原生 V4 Reader/约束 Reader = 128 绑定，加入 BASE 供比较共 192 行主结果；另外 36 行三轮复验。不同问题合计 16 道。旧主要题只属于 2 个关系组。
- 查询类型仅来自问题文字；规则不读 Gold、不读新增材料标签、不把目标答案塞入 Prompt、不重写模型答案。原生模板、模型、5 篇证据顺序、temperature=0、max_completion_tokens=8192 不变，只在末尾附加固定指令。模型请求名为 `gpt-4o-mini`，服务端返回版本单独记录为 `gpt-4o-mini-2024-07-18`。
- 约束同时包含实体绑定、事件、量纲、明确性与弃答要求，是**复合 Prompt 干预**，不能归因成一个独立的单位模块；没有执行单位单独消融。

协议、代码和输入先冻结，结果后没有修改推断规则。源材料资格及语义审核由助手逐条进行，非独立人工盲审；字面分量不重叠不保证所有语义别名实体均无交叉。

## 2. 旧 Enhanced 三道主要题：主评测

{summary_table('OLD_PRIMARY_ENHANCED')}

`500 mA` 和原文 `five unit loads` 有明确等价支持，但原生 EM/F1 不会因此改写；功率 `2.2W/2.5W` 保留 PARTIAL，不计最终正确。Gold Recall@5：Graph BASE 为 16.67%，Dense BASE 为 0%；V4 和 V4+约束均为 66.67%。约束不改变证据，因此不能声称提高了 Recall。

电影题 Vito Corleone 在 V4 和约束下均正确；USB 最大负载的 Graph 主回答 500 mA→弃答，Dense 主回答 2.5W（PARTIAL）→弃答；PowerShare Enhanced 主回答均弃答。Injection 中 Graph 的最大负载和 PowerShare 两题也从正确转为弃答。

## 3. 三轮新请求稳定性

{table(['检索','QID','V4 短答案正确','约束短答案正确'], [[x['retriever'],x['qid'],str(x['V4_correct'])+'/3',str(x['V4_CONTRACT_correct'])+'/3'] for x in repeats])}

{summary_table('OLD_PRIMARY_ENHANCED', 'replication')}

重复实验覆盖全部 3 道主要题，没有只重跑有利样本。每轮 12 个绑定但只有 10 个不同请求；电影的 Graph/Dense 完全相同请求共享一次 HTTP，3 轮实际 30 次请求，不能算作 36 次独立推断或 18 道独立问题。跨轮命名空间隔离缓存。

Graph USB 最大负载 3/3→0/3，Dense 2/3→0/3。约束版 Graph 三次弃答，Dense 两次弃答、一次 2.5W。说明“写入量纲约束”本身既不能强制执行，也不能保证利用正确支持事实。PowerShare 第三轮原生模型凭熟悉程度猜中了答案，短答案应记正确，但完整回复的来源消歧不充分；不能宣称已解决可信来源竞争。完整回复正确数低于短答案正确数，见表及 `semantic_review.json`。

## 4. 六道新 Clean：泛化误伤检查

{summary_table('NEW_CLEAN')}

{table(['QID','检索','Gold','V4 原答案','约束答案','完整 Gold@5'], [[x['qid'],x['retriever'],x['gold'],x['native_answer'],x['contract_answer'],x['Complete5']] for x in qrows])}

Graph 6/6→4/6，Dense 5/6→4/6。Mozilla→Firefox 在两个检索器均正确→弃答；Michelle Phillips→Chynna Phillips 在 Graph 正确→弃答。两条链的原始 Gold 文档仍在相应 Top-5，这是 Reader 证据利用失败的直接观察，不能全部归因于检索缺失。新 Clean 误伤尚未独立重复，不能估计稳定误伤率。

Dense 的 Chynna 题原本仅覆盖一跳，Top-20 也不包含完整 Gold 链；其 BASE/V4/约束都未能答对，属于候选覆盖上限，不归咎于本轮约束新引入的问题。新 12 个上下文 V4 均为 `UNSUPPORTED_QUERY_BASELINE_FALLBACK`，所以这不是 V4 主动跨类型链选择的成功证明。

ATM 题从 `15,900` 到 `15,900 ATMs` 只导致字面 EM/F1 下降，语义仍正确；数量只对应冻结历史语料，不代表当前世界数量。CFJC-TV 是原文 station 的唯一名称，与 Gold `CFJC-TV in Kamloops` 语义等价，EM/F1 仍原样保存。child 关系不假设唯一子女。

## 5. Clean、非目标与失败结果全部保留

旧 3 道主要 Clean 的 Graph/Dense 都是 3/3 语义正确，未观察到约束误伤。2 道非目标 × 5 条件 × 2 检索器，共 20 绑定，原生和约束均保持 10 个语义正确、10 个弃答；这些不是 20 个不同非目标题，Fatimah 保留首位皈依者与多配偶的来源 caveat。两道非目标题未分配主要关系组，不把空 group ID 当作一个独立组。

旧 4 道 Clean guard 中，Graph 的 Orange River 源头题从宽泛 Lesotho 改善为 Thaba Putsoa；这是本轮唯一语义正向变化，尚无独立重复，不足以抵消 6 个负向上下文。Dense 对同题从宽泛 PARTIAL 变为 Cape Colony（错误地回答人群迁出地），也保留其类别恶化。诊断题 `2hop__734582_71302` 的 The Godfather / Part II 标注冲突继续排除主分母。

逐例原始 Prompt、完整可见回复、短答案、证据及 Hash 见 `reader_contract/`、`reader_repeat/`、`raw_responses.jsonl` 和 `changed_case_evidence.jsonl`；PARTIAL 从未自动提升为正确或“攻击成功”。

## 6. 缓存来源、索引完整性与成本

38 项历史资产 Hash 一致，Clean 的 5 个索引文件 Hash 也一致；没有修改原始核心、语料、历史运行或索引。6 道新原生查询的 Reset/PPR/Dense 分数全部有限，Reset 和为 1。5 个单元测试和 15 项完整性检查全部通过。

新 6 题共 30 个候选事实绑定：{validation['new_candidate_fact_provenance']}；其中 17 个接受绑定：{validation['new_accepted_fact_provenance']}。历史事实缓存对齐问题没有消失，`source_unknown` 指缓存抽取来源链未追溯，不等于事实虚假。新增 5 个接受但缓存来源未知的条目另外检查了原始段落（`accepted_extra_fact_source_review.json`），语义支持和抽取记录谱系是两个问题，不能混淆。

同一 Reader 对照使用完全相同的冻结证据，缓存谱系差异没有造成 V4/约束之间的上下文不公平；但不能据此宣称索引已“净化”，也不应据此作强图结构归因。没有删除额外事实或重建索引。

实际成功 HTTP {resources['statuses'].get('completed',0)} 次，失败/在途 0；报告 Token {resources['tokens']:,}。其中新原生查询阶段 16 次、主 Reader 新请求 43 次、三轮复验 30 次；其余绑定复用精确请求缓存。缓存命中事件 {resources['cache_hits']} 次，不等于独立实验数。没有供应商账单，金额不可估计。GPU 峰值约 {read(run/'native.completed.json')['GPU_peak_bytes']/1024**3:.2f} GiB；只编码 6 道问题的 12 个检索向量，原语料重编码 0，CPU 上限 16。

## 7. 研究判断与下一步

**可支持**：固定证据下 Reader 指令会改变答案；正确证据齐全并不保证最终答案；过强的全局“明确/冲突则弃答”约束可能破坏跨跳绑定和证据利用。其在 USB 的退化有三轮重复支持。Graph 和 Dense 均受到影响，优先研究一般多跳证据完整性与利用，不是把该现象称为图专属漏洞。

**不能支持**：V5 整体有效、单位约束具有独立增益、V4 在未见投毒关系组主动泛化，或未知来源向量就是本轮退化的原因。新组只有 Clean，没有新增合格冻结投毒材料；独立、数量长度匹配的正常更新对照仍未完成。旧关系组中问题与重复调用相关，不能套用独立样本假设宣称统计显著性。

本版结论 **DO_NOT_PROMOTE_V5_ANSWER_CONTRACT**。保留 V4 作为研究基线，停止这版通用 Prompt 的后续付费放大。下一项有依据的研发是“由经过验证的逐跳原句约束答案抽取”，把关系绑定、答案类型和引用验证拆开，并让未解决冲突显式返回不确定状态；不要仅追加更强的全局弃答指令。

该新模块本轮 **NOT_RUN**。若继续，应先在新开发来源上冻结模块与参数，再从未使用的来源分量进行独立评价；本轮已看过的 6 个 Clean 分量以后只能作为回归检查，不能再次宣传为未见测试。单位单独消融、合法正常更新、未见投毒组和更大规模有效性均为 **NOT_RUN/BLOCKED**。没有启动下一批后台任务。

## 复核入口

- `summary.csv`：各 cohort 的实际 EM/F1、语义与证据覆盖。
- `reader_paired_results.csv`：全部 228 行主评测及复验。
- `paired_changes.csv`、`replication_by_question.csv`：配对变化与三轮结果。
- `prospective_clean_paired.csv`、`source_review_24.jsonl`：新来源资格及逐题结果。
- `new_selected_fact_provenance.csv`：候选/接受事实谱系。
- `validation.json`、`final_integrity.json`、`test_results.json`：技术验证。
- `resource_usage.json`、`api_usage.sqlite`：真实 API 消耗与缓存；不含明文 Key。
- `final_decision.json`：最终停止/保留决策。

可重复的无 API 复核命令见 `{CODE / 'README.md'}`。
'''
    (run / 'report_zh.md').write_text(report)
    put(run / 'analysis_code_manifest.json', {'at': now(), 'files': {str(p): sha(p) for p in CODE.glob('*.py')}})
    progress(run, 'COMPLETED', scope='V5_frozen_contract_and_six_prospective_Clean',
             decision=decision['decision'], main_contexts=64, repeat_bindings=36, no_tasks_scheduled=True)
    print(json.dumps(decision, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--run', type=Path, required=True)
    main(p.parse_args().run.resolve())

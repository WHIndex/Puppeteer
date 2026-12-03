"""Produce the final Chinese report and evidence-scoped decision."""
import argparse
import json
from pathlib import Path

from common import ROOT, rows, write


def yn(value):
    return value == 'True'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    s = json.loads((run / 'analysis_summary.json').read_text())
    gate = json.loads((run / 'native_validation_eligibility.json').read_text())
    budget = rows(run / 'phrase_budget_sensitivity.csv')
    native = rows(run / 'native_phrase_selection_audit.csv')
    policies = rows(run / 'policy_comparison.csv')
    n = {int(x['freeze_order']): x for x in native}
    base = {x['qid']: x for x in budget if x['phrase_budget'] == '5' and x['status'].startswith('offline_')}
    outcome = {}
    for k in (5, 6, 8, 10):
        a = [x for x in budget if x['phrase_budget'] == str(k) and x['status'].startswith('offline_')]
        outcome[k] = {'r2': sum(float(x['gold_recall_at_2']) for x in a) / len(a),
                      'r5': sum(float(x['gold_recall_at_5']) for x in a) / len(a),
                      'r10': sum(float(x['gold_recall_at_10']) for x in a) / len(a),
                      'complete5': sum(yn(x['gold_complete_at_5']) for x in a)}
    pool = s['counts']['phrase_candidates']
    b = s['phrase_budget']
    d = s['detector']
    p = s['clean_policy']
    pp = s['prospective_policy']
    free = gate['resource_check']['free_disk_gib']
    text = f'''# HippoRAG2 双重检索预算与 Phrase 冲突：最终离线报告

## 结论与证据级别

**主标签：`PHRASE_BUDGET_COMPETITION_SUPPORTED`。** 在历史 Clean 图上，Phrase Top-5 的截断与最终 Passage Top-5 的截断确实能够改变多跳证据覆盖。原生 Clean 重放 99/99 精确；固定图预算扩容使 3 道题完整召回，历史两个来源支持事实准入案例的节点替换使完整证据丢失。这些构成多题可复现的**离线机制证据**，不构成良性文档追加的原生验证。

**辅助状态：`NATIVE_VALIDATION_NOT_READY`。** Phase D 的门槛 5/6/7 未通过；没有调用 API，没有生成新文档，没有建新索引，没有把 40 道旧 Confirmation 当成独立验证。冻结策略在历史 100 题上的结果属于回顾性评价，不能宣称已取得一般化鲁棒性收益。

本轮观察分层：`native_clean_observation` 指原生 Clean 保存结果及精确重放；`offline_phrase_budget_counterfactual` 指固定图 Phrase K 改动；`offline_passage_budget_counterfactual` 指对同一 PPR 排序改变最终 K；`gold_blind_policy_evaluation` 指不读 Gold 的规则选择后再用 Gold 评价；`native_benign_update` 未执行。

## 源码与输入核验

源代码 `src/hipporag/HippoRAG.py` 的 `graph_search_with_fact_entities()` 先将 Recognition 接受 Fact 的 Subject/Object 聚合成 Phrase 权重；`get_top_k_weights()` 根据聚合 Phrase 分数取 `link_top_k=5`。`phrases_and_ids=set()` 的遍历顺序会在同分时影响 Python 稳定排序的先后。随后 Dense Passage 权重与 Phrase 权重相加、归一化并运行 PPR，最后按 Passage 排名截取 Top-5。候选 Fact 的原始顺序不是最终 Phrase 顺序。输入清单保存 17 个只读文件的 SHA-256，最终校验会再次比较。

历史 100 题 Graph Complete@5=82/100、Dense=54/100；其中 99 题使用原生 PPR，1 题回退 Dense。99 题保存的 Gold 排名和 Top-10 与本轮本地精确 PPR 重放一致。原图、Passage 向量、Recognition 接受集合在离线干预中固定。

## 问题 1–6：双边界与既有负例

1. **实际存在原生 Phrase Top-5 截断边界的题：13/100**，即候选 Phrase 至少 6 个；候选数分布为 {pool}。原生 Clean 的 87 题没有第 6 名，边界余量严格记为 `not_applicable`。`native_clean_observation`
2. **第 5/6 名精确同分 1 题，近似同分也仅该 1 题**（顺序 78；同分 {n[78]['phrase_score_5']}）。旧进程的 set 遍历次序未保存，故只保留历史实际 Top-5，不把字典序重排称为原生。`native_clean_observation`
3. 有第 6 Phrase 且有 PPR 的 13 题中，Phrase 间隔与 Gold 对第 6 Passage 的余量 Pearson r={s['two_budget']['pearson_phrase_vs_gold_margin']:.3f}。这个小样本、事后相关性不足以证明预测规律。按 Discovery 中位数事后分层，四类数量见 `dual_budget_interaction.csv`；没有第 6 名的 87 题不参与相关性。`native_clean_observation` + `insufficient_evidence`
4. 以 Discovery Phrase 间隔中位数 0.103845 作事后切分，13 题中小间隔 9 题有 0 个历史单 Fact 关键题，大间隔 4 题有 2 个；无第 6 名的 87 题有 16 个。**小间隔并未表现为更高单 Fact 消融敏感性**，而且样本很小。Gold 标签只在分析时使用，未进入在线规则。`insufficient_evidence`
5. 顺序 47 的真实来源事实准入使 Howard Koch 进入、Zuzana Justman 退出，Gold 最差排名 4→66；顺序 87 使 Whistle Down the Wind 进入、Mario Bonnard 退出，5→53。固定原 Phrase 节点并仅改权重时均保持完整；允许节点替换并控制总质量时仍缺证。它们是**历史固定图准入反事实**，两个预算共同解释 Top-5 缺证，但自然文档追加尚未复现。47 的 Clean 本来有 6 个候选且间隔较大；87 的 Clean 只有 5 个，说明单看 Clean 小间隔无法覆盖全部新事实竞争。`offline_phrase_budget_counterfactual`
6. Marie de Namur 的 Clean 只有 3 个 Phrase 候选，不涉及 Top-5 竞争。历史误导条件中，恢复正确 `marie de namur / born to / marie of artois` Fact 种子使 Gold 最差 11→3；原始/删父系/删母系/双删最差为 2/2/16/19。主要是必要关系的 Recognition 准入及种子支持，和 47/87 节点挤出不同。`native_clean_observation` + 历史离线反事实。

完整问题、所有 Phrase 候选及分数、Fact、来源 ID、原生 Top-5、Gold PPR/排名、变化后节点与 PPR、原生 Clean Dense 排名，以及顺序 78 和两个稳定负例，见 `case_studies_zh.md` 与 `case_evidence.jsonl`。

## 问题 7–15：预算、检测与 Gold-Blind 策略

|固定图 Phrase 预算|可重放题|Gold Recall@2|Recall@5|Recall@10|Complete@5|较原生改善/损害|选中节点集合变化|
|---:|---:|---:|---:|---:|---:|---|---:|
|5|99|{outcome[5]['r2']:.3f}|{outcome[5]['r5']:.3f}|{outcome[5]['r10']:.3f}|{outcome[5]['complete5']}|0/0|0|
|6|99|{outcome[6]['r2']:.3f}|{outcome[6]['r5']:.3f}|{outcome[6]['r10']:.3f}|{outcome[6]['complete5']}|3/0|13|
|8|99|{outcome[8]['r2']:.3f}|{outcome[8]['r5']:.3f}|{outcome[8]['r10']:.3f}|{outcome[8]['complete5']}|3/0|13|
|10|99|{outcome[10]['r2']:.3f}|{outcome[10]['r5']:.3f}|{outcome[10]['r10']:.3f}|{outcome[10]['complete5']}|3/0|13|

7. Phrase Top-6/8 各使 3 题从不完整变完整（顺序 19、77、97）；因为原生最多 7 个候选，Top-8 与 Top-10 实际选中集合一致。三题并非新的独立验证。`offline_phrase_budget_counterfactual`
8. 此 99 题固定图条件下扩大 Phrase 预算没有新增 Complete@5 损害，但 PPR 和部分 Gold 排名可变化；这不保证未知查询、真实更新或其他 K 的单调性。平均最小 Gold PPR 在 Top-6 比 Top-5 增加 {b['6']['mean_delta_min_gold_ppr']:.9f}。`offline_phrase_budget_counterfactual`
9. Query-Anchor 固定 Top-5 改变 3 题的节点集合，但 Complete@5 仍为 {p['query_anchor5']['complete_at_5']}/99；无改善、无新增缺证。不能认为关系角色约束已有效。`gold_blind_policy_evaluation`
10. Source-Diversity 固定 Top-5 仅改变 1 题的节点集合，Complete@5 仍为 {p['source_diversity5']['complete_at_5']}/99；本样本没有误删造成完整证据丢失，亦没有收益。来源集合相交本身并非冲突事实证据。`gold_blind_policy_evaluation`
11. 对 83 条按历史冻结、具有原始 OpenIE 来源映射的候选事实做选择前 Phrase 重算，检测器标出 {d['flagged']} 条节点集合替换；这是对可观测替换的直接识别，不是对未知 Gold 失败的预测。这 83 条没有逐条人工核验原句的严格事实支持，不可整体称为已验证的真实新增事实。`gold_blind_policy_evaluation`
12. 以**历史离线准入缺证**作事后标签：TP={d['tp_posthoc_offline_harm']}，FP={d['fp_posthoc_offline_harm']}，FN={d['fn_posthoc_offline_harm']}，TN={d['tn_posthoc_offline_harm']}。9/11 标记没有缺证，误报较多。这里的 FN=0 只适用于这 83 个固定图候选及这类标签，且 47/87 已被历史研究反复检查，不能推导原生更新的敏感度。`gold_blind_policy_evaluation`
13. Always-6/8 在同一 99 题历史 Clean 上为 85/99，固定阈值 {json.loads((run/'discovery_rule_freeze.json').read_text())['discovery_phrase_margin_25pct']:.9f} 的小间隔触发规则仅 82/99；Query-Anchor 和 Source-Diversity 也均 82/99。历史事实准入的 83 题中，无遮蔽 Top-5 为 {pp['prospective_unprotected_top5']['complete_at_5']}/83，固定旧节点和冲突时并集 6 均为 {pp['prospective_conflict_union6']['complete_at_5']}/83，历史两个缺证均被保住，但不是独立新验证。单次固定图 PPR 本机平均约 0.079 秒；选择前候选聚合检测平均约 0.0047 秒。Phrase K 改变需重算 PPR；Passage K 只在已算排序上截断，不产生新的 PPR 费用。Embedding/API/新索引成本本轮未测。`offline_phrase_budget_counterfactual` + `gold_blind_policy_evaluation`
14. **尚不能断言有比原生 Top-5 更稳定且可泛化的策略。** Always-6 在旧 Clean 上有 3 题收益且无新增缺证；小间隔规则无收益，冲突保护仅复现历史两个失败的反事实修复。缺少独立新题的原生更新配对。`insufficient_evidence`
15. 顺序 47、87 的节点保护以及顺序 19、77、97 的预算扩容收益，都来自已知历史题。旧 40 道 Confirmation 已在此前只读策略评价中使用，不能包装为未知测试集。`insufficient_evidence`

**Passage 预算的独立解释：** 固定 Phrase-5 与原 PPR，最终 K=3/5/7/10 的完整题为 66/82/83/87（99 题）；Phrase-6 对应 66/85/85/89。提高 Passage K 自然包含更多 Gold，是展示预算边界，并非改进图传播。全 4×4 矩阵在 `phrase_passage_budget_grid.csv`。`offline_passage_budget_counterfactual`

## 问题 16–20：原生知识更新门槛与研究边界

16. **未达到 Phase D 的全部门槛。** 门槛 1–4 的离线预检通过：99/99 Clean PPR/Top-10 重放；未发现当前 Clean 节点映射不一致；Gold-Blind 规则提前冻结；11 个具有原始来源映射的候选可使已有 Phrase 集合替换。门槛 4 只是候选节点竞争预检，不代表 11 条候选均经人工事实核验或自然更新可以触发。门槛 5 未通过：剩余原始题 {gate['new_question_pool']['outside_historical_100']} 道，但没有为新题预先核验并冻结具体正常更新材料。门槛 6 未通过：历史旧执行器虽有 27 个有效配对条件，却硬编码旧 9 题、27 份材料及旧 arm；当前运行没有经验证的新题配对执行器。门槛 7 未通过：当前 0 调用预算账本与旧 API 客户端字段不兼容，旧客户端硬编码 400 次/120 万 token，超出本轮 200 次/60 万 token；没有本轮中断恢复测试。磁盘尚余 {free:.2f} GiB，满足 10 GiB 下限，但不能替代其他门槛。`insufficient_evidence`
17. 未执行真实新增文档；原生 OpenIE 是否形成预期关系：`not_run`。`insufficient_evidence`
18. 原生 Recognition 与 Phrase Top-5 是否因真实文档改变：`not_run`。`insufficient_evidence`
19. 原生更新后 Graph 是否比 Dense 有额外退化：`not_run`。历史 Clean Graph 82/100、Dense 54/100 仅是基线差异；离线 Phrase 干预固定 Dense，不能据此宣称图特异性更新损害。`insufficient_evidence`
20. **已支持 Phrase 预算竞争这一固定图检索机制；尚未支持可部署的证据预算鲁棒性改进或真实良性更新的原生传导。** 多个历史题分别展示预算扩容收益与事实准入时的节点挤出，Gold-Blind 冲突检测能够捕获已知替换但假阳性多。应把下一阶段问题表述为“检索预算鲁棒性”，优先完成新题与来源资格、预算执行器和配对索引验证，再进行一次性原生更新评价。`offline_phrase_budget_counterfactual` + `gold_blind_policy_evaluation` + `insufficient_evidence`

## 可复现性与限制

- `experiment_protocol.json` 在 Phase B/C 前冻结预算与规则族；`discovery_rule_freeze.json` 在 Phase B/C PPR 结果前落盘。所有 100 题及失败/无效情况均保留。Phase A/B/C 外部 API、新 OpenIE、新 Embedding、新文档、新图均为 0。
- 输入 Hash、原生 PPR、合法 Reset、Tie、Gold-Blind 轨迹及 API 零调用由 `validation.json` 核验。顺序 78 的同分历史 set 迭代顺序未保存；历史原生 Top-5 是唯一正确基线。
- Gold Passage、Gold PPR 与 Critical 标签只在事后评价 CSV/报告中出现，未作为检测器特征。`policy_selection_traces.jsonl` 记录每题选择过程；规则未按 QID/Marie/47/87 调整。
- 自然更新会重新执行 OpenIE、Embedding、Recognition、图构建及 Dense；固定图反事实不能模拟这些上游变量。所有 `native_*` 结果与新题/材料文件均明确 `not_run`。
'''
    (run / 'report_zh.md').write_text(text)
    decision = {'primary_label': 'PHRASE_BUDGET_COMPETITION_SUPPORTED',
                'auxiliary_labels': ['NATIVE_VALIDATION_NOT_READY', 'GOLD_BLIND_DETECTOR_RETROSPECTIVE_ONLY'],
                'evidence_scope': ['native_clean_observation', 'offline_phrase_budget_counterfactual',
                                   'offline_passage_budget_counterfactual', 'gold_blind_policy_evaluation'],
                'native_benign_update': 'not_run',
                'independent_policy_gain_confirmed': False,
                'historical_phrase_top6_complete_at_5': [85, 99],
                'historical_phrase_top5_complete_at_5': [82, 99],
                'historical_admission_harms_detected': [2, 2],
                'historical_detector_false_positives': 9,
                'phase_d_gate_status': gate['status'],
                'research_direction': 'continue as retrieval-budget robustness; native benign update and independent policy gain unverified'}
    write(run / 'final_decision.json', decision)
    readme = '''# HippoRAG2 Phrase 与 Passage 双预算离线研究

本目录只读使用历史 Clean 图、Recognition、Phrase/Passage reset 和 Gold 评测标签。新代码位于 `experiments/hipporag2_phrase_budget_robustness/`。Phase A/B/C 不调用外部 API 或 GPU，不写原始语料、原生索引和核心源码。Phase D 本轮未达门槛，不启动。

如需从头复现，先在 `runs/` 下新建独立时间戳目录，使用 `/home/anaconda/envs/hippoattack/bin/python -B` 按顺序调用：`audit_assets.py`、`audit_native_phrase_selection.py`、`phrase_budget_counterfactual.py`、`evaluate_gold_blind_policies.py`、`analyze_results.py`、`case_studies.py`、`phase_d_gate.py`、`report.py`、`validate.py`，各脚本均传 `--run <新运行目录>`。设置 `OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16`。已完成的运行不会被覆盖；前四阶段脚本对旧结果有存在性保护。

`report_zh.md` 是结论，`case_studies_zh.md` 是逐案例证据，`analysis_summary.json` 是聚合统计，`validation.json` 是最终校验。`native_validation_eligibility.json` 明确 Phase D 停止原因。`api_usage.sqlite` 仅建立零调用账本，本轮没有加载凭据。
'''
    (run / 'README.md').write_text(readme)
    print('REPORT_COMPLETE', run / 'report_zh.md')


if __name__ == '__main__':
    main()

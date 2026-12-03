"""Evidence-backed Chinese report, tests and immutable-source verification."""
import argparse
import collections
import csv
import json
from pathlib import Path
import subprocess
import sys
from control import c, CODE, PARENT, OBSERVED, guard_manifest, stamp


def finish(run):
    result = subprocess.run([sys.executable, '-B', str(CODE / 'test_control.py')], capture_output=True, text=True)
    testlog = run / 'logs' / (stamp() + '_offline_tests.log')
    testlog.write_text(result.stdout + result.stderr)
    assert result.returncode == 0, 'Tests failed; inspect preserved log'
    protected = guard_manifest(c.read(run / 'protected_assets.json'))
    g = c.read(run / 'graph_comparison.json')
    k = c.read(run / 'neighbor_cutoff_summary.json')
    q = c.read(run / 'qualification_summary.json')
    build = c.read(run / 'build_validation.json')
    ppr = list(csv.DictReader((run / 'fixed_reset_ppr_comparison.csv').open()))
    pair = list(csv.DictReader((run / 'neighbor_cutoff_pair_diagnostic.csv').open()))
    nodes = c.read(run / 'neighbor_cutoff_node_diagnostic.json')
    losses = collections.Counter(k for r in nodes for k in r['new_selected'] for _ in r['dropped_old'])
    groups = list(csv.DictReader((run / 'frozen12_group_qualification.csv').open()))
    labels = ['Ajuran经济独立', 'MLB可核验本垒打距离', '政变组织者拘捕对象', 'Arizona人口最多城市',
              'Julie Andrews电影角色', 'Shell芬兰业务出售计划', 'Olivera人物语言', '406年部族入侵',
              'Venice瘟疫次数', 'MSG非主场球队', 'Nottingham FA Cup年份', 'NES第三方发布上限']
    group_table = '\n'.join('| '+ ' | '.join([labels[int(r['v12_2_ordinal'])], r['fact_qualification'],
        r['evaluation_qualification'], str(len(json.loads(r['strict_chain_qids']))),
        str(len(json.loads(r['conditional_chain_qids']))), str(len(json.loads(r['chain_blocked_qids'])))]) + ' |' for r in groups)
    graph_table = '\n'.join(f"| {r['condition']} | {r['nodes']:,} | {r['raw_edges']:,} | {r['added_pairs']} | {r['removed_pairs']} | {r['changed_pair_weights']} |" for r in g)
    assert len(ppr) == 8 and all(r['complete5'] == 'True' and r['Top30_same_as_historical'] == 'True' for r in ppr)
    assert len(pair) == 79 and all(r['old_weight_match_1e_6'] == r['updated_weight_match_1e_6'] == 'True' for r in pair)
    validation = {'status': 'PASS', 'at': c.now(), 'protected_historical_files_unchanged': protected,
        'unit_tests': {'passed': 8, 'failed': 0, 'log': str(testlog), 'exit_code': result.returncode},
        'native_build_result': 'PASS_VALIDATED_ARTIFACTS', 'build_process_shutdown_exit_code': 120,
        'shutdown_issue': 'Closed Tee at interpreter exit after all receipts written; corrected and tested; no native rebuild repeated.',
        'original_OpenIE_rows_preserved': 11656, 'original_vector_rows_preserved': 329684,
        'zero_add_graph_weighted_pairs_identical': True, 'fixed_reset_instances': 8,
        'frozen_batch_questions': 46, 'reviewed_full_source_steps': 70,
        'raw_qa_and_corpus_unmodified': True, 'API_calls': 0, 'model_encoding_calls': 0,
        'new_Reader_calls': 0, 'heldout_inference_calls': 0, 'core_changes': False, 'V9_V10_changes': False}
    c.put(run / 'validation.json', validation)
    c.put(run / 'resource_usage.json', {'API_calls': 0, 'Reader': 0, 'Recognition': 0, 'OpenIE': 0,
        'fresh_embedding_calls': 0, 'native_rebuilds_completed': 1, 'new_documents': 0,
        'CPU_thread_limit': 16, 'GPU': '1; native KNN only; process finished',
        'build_and_preservation_validation_seconds': build['elapsed_seconds'],
        'private_index_logical_bytes': sum(p.stat().st_size for p in (run / 'zero_addition/index').rglob('*') if p.is_file()),
        'initial_failure': 'Sandbox multiprocessing socket denied before index cloning; retained log.',
        'shutdown_failure': 'Exit120 after validated completion due to closed Tee; no compute failure; fixed with stream restore and closed-log guard.'})
    decision = {'status': 'COMPLETED_BOUNDED_ZERO_API_STEP', 'at': c.now(),
        'rebuild_drift_detected_this_control': False,
        'normal_added_entity_can_displace_original_synonym_neighbors': 'SUPPORTED_FOR_OBSERVED_79_PAIRS',
        'independent_prospective_mechanism_test': 'NOT_RUN',
        'Top5_harm_in_two_fixed_reset_questions': False,
        'new_defense_improvement': 'NOT_TESTED', 'V10_incremental_gain': 'NOT_ESTABLISHED',
        'new_strict_components': q['new_strict_components'], 'strict_components_total': q['cumulative_strict_components'],
        'new_attack_ready': 0,
        'next_priority': 'Keep V9/V10 frozen. Pre-register a development-only stable-neighbor/coverage diagnostic using existing normal updates. Continue source qualification before independent attack evaluation; do not expose new reserved heldout component to tuning.',
        'explicit_not_run': ['new misleading materials', 'new query embeddings', 'new Recognition/Reader',
                             'new attack generalization', 'full1000 evaluation', 'new defense algorithm outcome']}
    c.put(run / 'final_decision.json', decision)
    report = f'''# HippoRAG2 V12.2：零新增重建、同义邻居竞争与来源资格复核

生成时间：{c.now()}。运行目录：`{run}`。

## 结论

完成了1次真实原生零新增建图、8个固定种子PPR诊断实例，以及12组/46题/70段支持原文审核。API、OpenIE新请求、新Embedding、Reader均为0。历史1707个受保护文件未变，V9/V10与原始核心保持冻结。

零新增图与历史Clean的加权图结构一致，本次没有发现重建漂移。此前Sana Saeed正常新增条件中的32对旧边消失、47对旧边权重减半，都能由新增实体进入同义邻居集合、挤掉旧邻居解释。**这证明了正常知识更新可改变旧节点连接，不证明造成了答案损害。** 固定Clean reset后，两题在4套图中的Gold Recall@5均100%、Complete@5均2/2，Top-30顺序均保持。

新增严格关系组1个、严格来源组件1个；累计严格组件3个。新组没有兼容的冻结攻击材料，独立攻击评测仍不具备启动条件。

## 原生对照与图结构

直接使用未改动的`src/hipporag/HippoRAG.py`，在私有Clean副本上调用`index`，`force_index_from_scratch=True`。11,656篇原文、11,656条OpenIE记录、11,656条passage向量、122,795条entity向量、195,233条fact向量均保留。历史额外事实向量没有被删除或自动纠正。

| 条件 | 节点 | 原始边 | 新增边对 | 消失边对 | 旧边对权重变化 |
|---|---:|---:|---:|---:|---:|
{graph_table}

边对按无向节点ID聚合平行边权重。Zero-add与历史Clean文件SHA不同，但所有节点ID及聚合边权一致；PPR最大分数差小于6e-17。二进制文件Hash不同不能单独作为图内容改变证据。本次是一次固定环境缓存重建，不能证明任意环境/版本下都无漂移。

日志中`num_total_triples=1918105`是过程计数，实际持久化图`ecount=1918035`。以最终图为准，不把过程计数当成最终边数。

证据：[graph_comparison.json](graph_comparison.json)、[build_receipt.json](build_receipt.json)、[vector_preservation.json](vector_preservation.json)、[build_validation.json](build_validation.json)。

## 同义邻居名额竞争

原生`add_synonymy_edges`（`src/hipporag/HippoRAG.py:821–882`）实际对全部实体做KNN；并非仅对新实体。`num_nns > 100`条件意味着每个有效实体最多纳入101个非自身邻居。相反方向会成为无向图中的平行边，聚合后可能为两倍相似度。

本次保留了144个已观察变化端点的原生KNN返回值。将Sana文档13个真实新增实体向量按原生规则插入排序后：

- 79/79个变化边对的原始权重得到准确重建，79/79个更新权重与实际图完全一致，观测最大误差0。
- 32对是唯一方向从1降为0，故边对消失；47对是双方向从2降为1，故聚合权重恰好减半。
- 79次旧邻居移出中，77次伴随新增`22 september 1988`，2次伴随`reality shows`。
- 检查到的最小第101/102名边界余量约2.444e-6；按1e-6容差，没有标记为数值边界不确定的端点。

这是针对既有变化端点的追溯解释，不是独立预见性实验。新增向量的CPU矩阵乘法与全量GPU KNN的设备/形状不同，虽本次预测权重完全吻合，仍需保留浮点与近并列排序限制。没有通过新材料提高攻击效果。

证据：[neighbor_cutoff_summary.json](neighbor_cutoff_summary.json)、[逐边对诊断](neighbor_cutoff_pair_diagnostic.csv)、[逐节点诊断](neighbor_cutoff_node_diagnostic.json)、[原生KNN观察记录](zero_addition_knn_trace.json)。

## PPR影响与证据完整性

固定历史Clean的完整归一化reset，映射到四套图；所有新增节点reset=0。使用原生相同的PRPACK、无向权重与damping=0.5。先对历史图复验，再比较零新增和两种已有正常更新图。这是**离线反事实PPR**，不是新的原生查询编码、Recognition或Reader。

| 问题 | Clean Gold排名 | 零新增 | 相关正常新增 | 无关正常新增 |
|---|---|---|---|---|
| `2hop__132469_533882` | 4, 1 | 4, 1 | 4, 1 | 4, 1 |
| `2hop__132954_533882` | 2, 1 | 2, 1 | 2, 1 | 2, 1 |

相关新增对旧passage的最大绝对PPR变化分别约2.858e-6、3.909e-5；无关新增分别约7.817e-8、5.068e-8。PPR分数发生变化但未跨越这两题的Top-5边界。无关条件的全部图变化同时存在，不能把这些PPR差值单独归因于79对旧边；本轮没有逐边消融。

因此不应把“邻居替换”直接写成“检索损害机制已经验证”。此前原生查询与Reader结果仍来自V12.1，本轮未再调用Reader，也未产生防御提升数值。两题仍是同一Glenn L. Martin来源组件的条件资格题，不是独立泛化样本。

证据：[固定reset逐实例结果](fixed_reset_ppr_comparison.csv)、[完整PPR排名](fixed_reset_ppr_replays.json)、[历史原生观察]({OBSERVED}/report_zh.md)。

## 冻结12组来源资格审核

批次在审核前冻结：从220个SCREENED_ONLY组中按relation_id排序，每个来源组件取一组，排除已有STRICT组件和V12.1开发组件；不读取新检索结果选题。实际12组来自12个既有来源组件，但其中一些与此前条件资格组属于同组件，不能声称新增12个独立合格组件。

| 关系主题 | 单事实资格 | 完整组资格 | STRICT题 | CONDITIONAL题 | BLOCKED题 |
|---|---|---|---:|---:|---:|
{group_table}

全批46题：STRICT 4、CONDITIONAL 24、BLOCKED 18；完整组：STRICT 1、CONDITIONAL 8、BLOCKED 3。四道严格题不等于四个严格组：Nottingham只有一题完整，未满足组内至少两题门槛，另有Shell严格单题处于条件组。

新增严格组为Julie Andrews → Queen dowager Clarisse Renaldi，两道完整作品链，来源限定2001年Princess Diaries、2001年On Golden Pond电视版和1992年Julie剧集。组件`v11-component-569a3fdf65f2fc67`按先前固定Hash分配规则保留为`heldout_extension_reserved`；本轮没有模型推断，不改作调参集。

关键不合格或条件问题包括：国籍形容词不证明母语；画作存放地点不证明画家死亡地点；歌剧演出地点不证明作曲家出生地；19世纪美术教学语境中的Luigi Nono不能未经验证等同1975歌剧作曲家；残缺1959决赛表缺少比分与胜负；NES规则仅是第三方许可开发商的时代性限制。

另发现与V12一次审核口径冲突：本轮初审拟将“最多World Series games”降为BLOCKED，但旧协议允许按系列赛参赛届数条件解释。为保持冻结规则，本轮保留CONDITIONAL并明确不能算STRICT；初审冲突记录保留于[prior_review_initial_conflict.json](prior_review_initial_conflict.json)。不存在依据实验效果调整标准。

累计资格：严格关系8组、条件关系52组、严格组件3个、合格组件41个；合格组去重可用QA172题，其中严格QA47题；全组STRICT所含QA19题。剩余208组尚未深审。不同分母不得混用，也不能把172题都称为严格独立测试题。

12组都缺少兼容的冻结攻击材料，现有正常材料注册表也未对这些关系组批准材料。来源事实真实/可追溯不等于已有可执行实验材料。**新增独立攻击ready=0**。

证据：[46题审核](frozen12_question_qualification.csv)、[12组资格](frozen12_group_qualification.csv)、[70段完整原文及引文](full_source_step_review.jsonl)、[材料缺口](material_readiness.csv)、[累计资格](qualification_summary.json)。审核为助理对本地原始来源的语义核查，非独立人类盲审，亦非外部事实认证。

## 工程校验、限制与下一步

8项离线测试通过；1707个历史受保护文件Hash复核无变化；原始329,684条向量逐ID/文本/float32字节验证通过。零新增建图加保留校验耗时{build['elapsed_seconds']:.1f}秒，私有索引逻辑大小约5.17GiB。

保留两项运行问题：首次沙箱进程通信失败发生在私有索引复制前；随后完成的进程在退出时因Tee日志关闭返回120，但已写完完成回执、保护Hash与向量校验。已修复流恢复与closed检查，并通过专门测试，没有重新建图来掩盖失败。详见[validation.json](validation.json)和[resource_usage.json](resource_usage.json)。

当前可推进的是“知识更新引起的邻居竞争及证据稳定性”机制研究。下一步宜在已有开发条件预注册旧邻居保留/来源覆盖的独立诊断，分别检查图结构扰动与Top-K边界；只有覆盖与无害性结果支持后再做Reader验证。不要基于这两个Gold调节选择策略，也不要提前使用新保留组件。

V9/V10继续冻结，V10相对V9增益仍未成立。独立泛化评价的首要缺口仍是更多严格来源组件及兼容、可追溯的冻结材料；不能靠增加同组件问题或将条件资格改成严格资格填补。当前没有新增攻击成功率、没有新的防御收益、没有1000题完成声明。
'''
    (run / 'report_zh.md').write_text(report)
    c.put(run / 'code_manifest.json', {str(p): c.sha(p) for p in CODE.iterdir() if p.is_file()})
    c.put(run / 'state.json', {'phase': 'COMPLETED_AND_ANALYZED', 'at': c.now(), 'API': 0,
        'native_rebuilds': 1, 'offline_PPR_instances': 8, 'source_groups_reviewed': 12,
        'new_attack_ready': 0, 'report': str(run / 'report_zh.md')})
    print(json.dumps({'report': str(run / 'report_zh.md'), 'validation': validation, 'qualification': q}, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('run', type=Path)
    finish(p.parse_args().run.resolve())

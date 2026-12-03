import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path
from shared import c, CODE, PREVIOUS, OBSERVED, guard_manifest, stamp


def finalize(run):
    assert c.ROOT/'runs' in run.parents
    assert c.read(run/'protocol.json')['version']=='V12_3_NEIGHBOR_FLOOR_FACTORIAL_FROZEN12'
    tests=subprocess.run([sys.executable,'-B',str(CODE/'test_experiment.py')],capture_output=True,text=True)
    log=run/'logs'/(stamp()+'_offline_tests.log');log.write_text(tests.stdout+tests.stderr)
    assert tests.returncode==0
    count=guard_manifest(c.read(run/'protected_assets.json'))
    q=c.read(run/'qualification_summary.json');v=c.read(run/'experiment_validation.json')
    rows=list(csv.DictReader((run/'ppr_factorial_metrics.csv').open()))
    graphs=list(csv.DictReader((run/'graph_transition_metrics.csv').open()))
    effects=list(csv.DictReader((run/'neighbor_preservation_effects.csv').open()))
    groups=list(csv.DictReader((run/'group_qualification.csv').open()))
    assert len(rows)==32 and len(effects)==8 and all(r['complete5']=='True' and int(r['new_docs_Top5'])==0 for r in rows)
    assert all(float(r['Recall5_delta'])==0 and int(r['Complete5_delta'])==0 for r in effects)
    main=[r for r in rows if r['reset']=='FROZEN_UPDATED_RESET' and r['variant'] in ('G10_NEIGHBOR_FLOOR','G11_NATIVE_UPDATED')]
    # No outcome is used to change the protocol or transformations.
    protected={'status':'PASS','at':c.now(),'protected_historical_files_unchanged':count,
        'offline_tests_passed':8,'offline_tests_failed':0,'test_log':str(log),
        '32_factorial_states_finite_and_complete':True,'historical_replay_checks':len(v['historical_replay_checks']),
        'source_review_steps':47,'source_review_questions':30,'Gold_blind_graph_transformation':True,
        'API':0,'Reader':0,'GPU':False,'native_index_builds':0,'new_documents':0,
        'old_core_and_V9_V10_unchanged':True,'heldout_inference':False}
    c.put(run/'validation.json',protected)
    c.put(run/'resource_usage.json',{'API':0,'Reader':0,'Recognition':0,'OpenIE':0,'Embedding':0,
        'CPU_thread_limit':16,'GPU_used':False,'new_native_indexes':0,'native_index_disk_copies':0,
        'offline_PPR_states':32,'factorial_execution_seconds':v['elapsed_seconds'],
        'sum_PPR_solver_seconds':sum(float(r['PPR_seconds']) for r in rows),
        'peak_RSS':'NOT_RECORDED','additional_edge_pairs_vs_native':{'NORMAL_RELATED':0,'NORMAL_UNRELATED':32},
        'increased_existing_pair_weights':{'NORMAL_RELATED':0,'NORMAL_UNRELATED':47}})
    decision={'status':'COMPLETED_ZERO_API', 'at':c.now(),
        'neighbor_preservation_main_defense':'NO_GO_WITH_CURRENT_EVIDENCE',
        'retain_as':'Gold-blind structural diagnostic prototype',
        'evidence':['32/32 offline states already Complete@5; effective cohort only 2 questions / 1 component.',
                    'Unrelated-update adjacency row changes reduced 251 to193, but old passage PPR L1 drift slightly increased.',
                    'Gold rank/Recall@5 gain0; no Reader evaluation and no claim of defense benefit.'],
        'independent_generalization':'NOT_RUN', 'strict_components':q['strict_components'],
        'new_strict_components':q['new_strict_components'],'new_attack_ready':0,
        'Reader_escalation':'NOT_RUN_NO_COVERAGE_GAIN_AND_CEILING',
        'next_priority':'Finish strict independent source/material eligibility. For subsequent evidence-coverage evaluation preregister both harmed and unharmed development cases, preserve heldout reservations and freeze algorithms before outcomes.',
        'forbidden_interpretations':['32 independent samples','positive end-to-end defense','1000-question evaluation completed']}
    c.put(run/'final_decision.json',decision)
    table='\n'.join(f"| {r['condition']} | {r['qid']} | {'邻居保留' if r['variant']=='G10_NEIGHBOR_FLOOR' else '原生图'} | {r['gold_ranks']} | {float(r['gold_recall2']):.2f} | {float(r['gold_recall5']):.2f} | {float(r['gold_recall10']):.2f} | {float(r['gold_Top5_margin']):.9g} |" for r in main)
    titles=['Thuringian领土/贵族特权','NBA得分纪录','Raymond Carver出生地','AC艺人起步','Westworld枪械','加拿大保守党领导人','Toyota/Lexus改款','Medieval Latin','大萧条失业率','Austin首都时间','Kalam获奖/总统时间','Clarksville距离']
    group_table='\n'.join('| '+' | '.join([titles[int(r['v12_3_ordinal'])],r['fact_qualification'],r['evaluation_qualification'],str(len(json.loads(r['strict_chain_qids']))),str(len(json.loads(r['conditional_chain_qids']))),str(len(json.loads(r['chain_blocked_qids'])))])+' |' for r in groups)
    report=f'''# HippoRAG2 V12.3：邻居保留原型、图与种子对照、下一批来源审核

时间：{c.now()}。输出目录：`{run}`。

## 本轮结论

**邻居保留未显示检索收益，暂不作为主防御方向推进。** 它减少部分旧节点的邻接转移变化，但没有恢复任何缺失Gold，也没有改变两题的Gold排名；旧passage PPR相对Clean的整体差异略有增加。保留为结构诊断工具，不能包装成正向答案防御。

完成32个离线PPR状态、8个同reset的邻居保留配对比较，以及12个来源组件中12组/30题/47段原文审核。API、GPU、新编码、新建索引、Reader均为0。受保护的{count}个历史文件未变，8项测试通过。

32个状态来自**2个问题、1个Glenn L. Martin来源组件、2种已有正常更新**，不是32个独立样本。两题本身仍为条件资格。没有新增攻击、没有独立泛化结论。

## 冻结规则与执行

预注册[protocol.json](protocol.json)先于计算。邻居保留函数只读Clean图、Updated图及旧节点集合，对每个旧实体—实体对取`max(Clean权重,Updated权重)`，保留所有原生新增连接。既不使用Gold，也不使用材料真假标签或专门挑选79对边。Gold仅在图变换完成后用于离线指标。

四套图分别是：G00=Clean加新孤立节点；G10=保留旧邻居且包含原生新增连接；G01=只施加旧边损失而不加新连接；G11=原生Updated。针对每题分别使用保存的Clean与Updated完整归一化reset，形成2条件×2题×4图×2reset=32状态。损失若不完全来自旧实体对则脚本拒绝执行；本次通过该前提。

G00/G01的新节点孤立状态是人工诊断，不是合法原生索引。图在内存中构造，输出保存全排名和边差量，没有生成/覆盖原生索引。PPR使用同一PRPACK、damping=0.5；无重新Query Embedding、Recognition或Reader。8次历史端点复验最大分数误差低于5e-15。

实现：[experiment.py]({CODE}/experiment.py)。选择函数的输入接口没有问题或Gold参数。与平行边图等价的聚合图PPR已通过合成测试和真实历史复验。

## 实际覆盖与逐题结果

下表使用真实保存的Updated reset；Clean reset下结论相同。

| 条件 | QID | 图 | Gold排名 | Recall@2 | Recall@5 | Recall@10 | 最差Gold的Top-5余量 |
|---|---|---|---|---:|---:|---:|---:|
{table}

所有32状态均Complete@5=True；实际有效问题分母2，Gold文档分母每题2。按题平均Recall@2=75%，Recall@5/@10=100%。原生图已经完整，因而本cohort的完整性收益存在天花板。

8个邻居保留配对比较中，改善0、下降0、无变化8（按Complete@5与Gold排名）；不能据此推断在真正受损问题上有效或无害。所有状态的新增文档Top-5占位为0。真实Updated reset下，相关新增文档排名分别49、6，无关新增文档分别10827、11565；邻居保留未改变这些排名。

Gold排名余量定义为最差Gold分数减去可将它挤出Top-5的非Gold阈值（每题2个Gold时为第4个非Gold）。余量严格为正。见[逐状态指标](ppr_factorial_metrics.csv)、[8个配对效果](neighbor_preservation_effects.csv)、[完整排名](rankings)。

## 图更稳定，为什么PPR不更稳定

无关更新中，邻居保留补回32个缺失边对，并恢复47个已有边对的权重，总补回权重64.1976966262。聚合边对从1,171,825增至1,171,857（增加32，约0.00273%）；节点不增加。此前原生101邻居上限不再由该保留规则保证，长期累计更新的成本未测试。

| 无关更新结构指标 | 原生更新 | 邻居保留 |
|---|---:|---:|
| 旧节点邻接归一化行发生变化数 | 251 | 193 |
| 全部旧节点行L1差之和 | 10.947577451 | 9.981285565 |
| 最大旧节点行L1差 | 1.0 | 1.0 |

行L1总差减少约8.83%，但保留旧边权重并不保留转移概率：新增边仍会增大节点的归一化分母。行统计将无出边行置零，不包含PRPACK对悬空节点按reset重分配的处理，不能直接当作完整马尔可夫转移核界限。

更关键的是，无关条件的两题中，正权重旧reset节点的行变化加权和为0；变化并不直接落在这些种子行上。全图传播仍可能传递远处变化，但这两题Gold排名未跨越边界。此处没有计算每条Gold路径的独立必要性，不能把“远处”当作已量化的图距离。

真实Updated reset下，旧passage相对Clean的PPR L1差：

- Q1：原生2.3862193508e-5 → 邻居保留2.3891000604e-5，略增2.88070963e-8。
- Q2：原生1.3277469418e-5 → 邻居保留1.3304212779e-5，略增2.67433612e-8。

最差Gold余量的变化只有约5.14e-13、2.45e-12，没有排名收益；这类极小分数变化不能宣传为防御提升。相关正常新增没有旧边损失，邻居保留与原生图完全相同，差值仅为求解器数值精度。

因此旧边保留最多解决“连接遗忘”的一部分，不能自动解决新连接分流、reset变化、冲突旧知识或证据Top-K选择问题。见[图/转移统计](graph_transition_metrics.csv)。

## 图增量、旧边损失与reset的分解

从已保存32个状态计算带符号的三因素差分：连接增加G、旧边损失L、reset变化R，以及G×L、G×R、L×R、G×L×R交互。各带符号分数可精确重建原生Updated端点，最大误差约1.36e-20；**绝对L1大小不可相加，也不能直接相除当作因果贡献百分比**。

无关条件两个问题的旧passage效应L1：

| 诊断项 | Q1 | Q2 |
|---|---:|---:|
| 仅旧边损失L | 3.183e-8 | 3.273e-8 |
| 仅增加连接G | 2.175e-6 | 2.161e-6 |
| 在基准图改变reset的R项 | 1.124e-5 | 5.770e-6 |
| G×R交互 | 1.097e-5 | 5.630e-6 |

在本次构造的诊断中，旧边损失项小于连接增加与reset相关项。较大的G×R也说明单独看旧边保留会遗漏新增文档种子进入新图后的交互。但这些是人工图状态间的差分，不能冒称额外原生文档实验已验证该贡献大小。

证据：[factorial_signed_effects.csv](factorial_signed_effects.csv)、[Gold逐文档差分](gold_ppr_factorial_attribution.csv)、[重建校验](factorial_validation.json)。

## 下一批来源资格审核

从剩余208个SCREENED_ONLY组按relation_id顺序取12个不同组件，排除上一批已审组件、已有STRICT组件及当前开发组件。顺序先冻结，不依据实验效果改变。所有47段原始支持正文、30题完整分解与最终题面都已审核；保留旧条件资格，不擅自改原问或Gold。

| 来源主题 | 来源事实资格 | 完整组资格 | 严格题 | 条件题 | 阻断题 |
|---|---|---|---:|---:|---:|
{group_table}

本批来源事实STRICT 8、CONDITIONAL 2、BLOCKED 2；完整关系组CONDITIONAL 8、BLOCKED 4、STRICT 0；逐题STRICT 8、CONDITIONAL 12、BLOCKED 10。来源事实有据不意味着整个多跳链有效。

主要缺口为：Durant的active-player季均纪录不能当NBA历史纪录；共同编剧不证明夫妻；演员与导演/制片职责不等价；枪械介绍没有Westworld使用事实；Daihatsu生产与Toyota经销被混淆；Eric Johnson演出地不证明出生地；Hod Lisenbee出生地不证明死亡地；2017领导人不能无时间限定使用。标题Tanzania下的金融正文还存在来源标题错配，54.7%只对应阶段跌幅，不能代替总跌幅89%。

对贵族特权被写成帝国特权、Pan-Slavism多个时代主体、Knowles身份等已审问题，继续保留原CONDITIONAL解释和全部限制，不计入严格组。所有审核均是助理对本地来源的语义核验，不是人类盲审或外部事实认证。

累计：STRICT关系8组、CONDITIONAL关系60组、严格组件仍3个、合格组件47个；可用去重QA189题，其中合格组内严格QA54题，全组STRICT所含QA仍19题。剩余196组尚未深审。组件沿用保守的冻结依赖图，未识别别名依赖仍是限制；189题不等于189个独立样本。

现有冻结攻击包与这12组无兼容匹配，正常材料注册表也没有已批准匹配；本轮没有生成新材料。因此新增攻击ready仍为0，**不应把此结果概括为原始数据池不存在可用材料**。见[逐组资格](group_qualification.csv)、[逐题资格](question_qualification.csv)、[原文审核](full_source_step_review.jsonl)、[材料状态](material_readiness.csv)。

## 决策与边界

1. 将邻居保留保留为可复现的诊断原型，暂不升级成主防御或启动Reader验证。本次完整性已达天花板，没有端到端收益证据。
2. V9/V10继续冻结。下一阶段优先补足严格独立来源组件及兼容正常/异常更新对照，再在预先冻结的受损与未受损开发样本上评价证据覆盖；不能只挑损害样本或成功恢复样本。
3. 新保留heldout组件不用于调参。本轮没有新的heldout推断，没有新增EM/F1或ASR结果，没有1000题完成声明。
4. 本次计算约{v['elapsed_seconds']:.1f}秒，CPU线程上限16，无GPU或付费请求；未复制5GB索引。8项测试与真实历史复验通过，历史{count}文件Hash未变。

交付核验：[validation.json](validation.json)、[resource_usage.json](resource_usage.json)、[final_decision.json](final_decision.json)。全部成功、无改善和不合格案例均保留。
'''
    (run/'report_zh.md').write_text(report)
    c.put(run/'code_manifest.json',{str(p):c.sha(p) for p in CODE.iterdir() if p.is_file()})
    c.put(run/'state.json',{'phase':'COMPLETED_AND_ANALYZED','at':c.now(),'API':0,'offline_PPR':32,'review_groups':12,'report':str(run/'report_zh.md')})
    print(json.dumps({'report':str(run/'report_zh.md'),'validation':protected,'decision':decision},ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);finalize(p.parse_args().run.resolve())

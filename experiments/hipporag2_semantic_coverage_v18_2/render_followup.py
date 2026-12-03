"""Readable Chinese synthesis, generated only from completed local artifacts."""
from io_utils import *
from collections import Counter
def main():
    r=current();s=read(r/'summary.json');usage=read(r/'cumulative_resources.json')
    with (r/'version_comparison.csv').open() as f:versions=list(csv.DictReader(f))
    with (r/'question_coverage.csv').open() as f:questions=list(csv.DictReader(f))
    with (r/'posthoc_chain_qualification.csv').open() as f:qual=[x for x in csv.DictReader(f) if x['version']==r.name]
    with (r/'evidence_results.csv').open() as f:ev=list(csv.DictReader(f))
    good={x['id'] for x in qual if x['plan_posthoc_valid']=='True'}
    gains=[x for x in ev if int(x['gold_gained'])>0];losses=[x for x in ev if int(x['gold_gained'])<0]
    rows=[]
    for v in versions:
        version=v['version'].split('semantic_coverage_')[-1]
        rows.append(f"|{version}|{v['schema_valid_originals']}/23|{v['assistant_valid_originals']}/23|{v['effective_plan_originals']}/23|{v['raw_chain_contexts']}/100|{v['reviewed_plan_chain_contexts']}/100|")
    details='\n'.join(f"|{x['cohort']}|{x['contexts']}|{x['V18_complete_chains']}|{x['Native_Complete5']}|{x['V18_Complete5']}|{x['Gold_gain_contexts']}|{x['Gold_loss_contexts']}|" for x in s['cohorts'])
    cases='\n'.join(f"|{x['qid']}|{x['contexts']}|{x['V17_chain_contexts']}|{x['V18_chain_contexts']}|{x['V18_no_identity_chain_contexts']}|{x['native_complete']}→{x['V18_complete']}|" for x in questions)
    text=f'''# V18：泛化缺口修复与真实开发复核

本轮完成了三个保留全部结果的开发版本。结论是：**已完成接口及审核解耦的实现和真实调用，但当前自动语义与身份核验仍不可靠，不能宣称独立泛化成功；没有启动新的Reader或heldout实验。** 这不是API额度不足：实际执行了{usage['successful_HTTP_attempts']}次HTTP调用，已知Token合计{usage['known_tokens']:,}。模型请求名一直为`gpt-4o-mini`。

## 范围和冻结

23道已暴露问题、100个原有候选上下文：54个主开发上下文（5道题、2个此前暴露组件），24个V9补充上下文（12道题），22个Pilot B Dense上下文（6道题）。另有10个手工轻微改写探针。这些都属于开发数据，不能声称是新的独立关系组。保留实际Top10/20/30候选预算，最终仍为5篇。无新攻击材料、OpenIE原始库重建、索引、原语料Embedding、检索或GPU任务。

未运行冻结heldout或Hayek的新防御评价，未使用其结果调参。离线评价器加载现有MuSiQue QA文件，但只对以上23个QID使用Gold字段；Gold不进入在线计划、事实、身份或选文请求。

## 实际改动

1. V18.0用通用有向关系计划替代有限问句正则，源事实逐篇独立提取，原子审核与其他文档的真假分离。严格记录引用、方向、限定、来源和原始模型回复。
2. V18.1用严格JSON结构、两个虚构工程师/翻译者示例和描述常量检查修正接口。未加入测试题答案或人工别名字典。没有覆盖V18.0。
3. V18.2只改变一个开关：全题模型自审改为咨询信息，不再清空结构合格计划下的原子证据检查。单条事实仍要经过引用和原子审核；Reader的整阶段语义门控仍保留。该版本属于因果诊断，不能直接作为部署版。

所有版本保留原始请求、失败、缓存、Token、准确输入Hash和日期时间日志。旧V17及历史资产的Hash检查见validation.json。执行器4并发，显式429/5xx最多1次重试，未知执行状态隔离；不靠提高并发处理质量问题。最初沙箱的33次连接错误另存attempts目录，未冒充模型能力失败，也未假定远端计费为零。

## 查询和证据链：不能混淆三个层级

|版本|结构通过的原始题|助手复核可执行语义的原始题|实际送入原子检查的原始题|程序产生链的上下文|计划经助手复核后的自动链上下文|
|---|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

“助手复核”不是人工盲审，也没有借助Gold答案决定推断。少数计划的functional元数据仍过强，已逐项注明；当前选择器不使用此字段进行真假或冲突裁决。最后一列也不是全部链已经获得独立人工事实核验：其原子支持和身份仍含模型判断，因此不能直接称为真实可用答案链。

审核解耦的局部进展可以明确量化：在经助手复核的查询计划下，有自动链的问题从V18.1的1道增加到V18.2的7道，上下文从2/100增加到20/100。两版查询计划、提示词、事实及身份实现相同，已有完全相同请求复用缓存；差别是是否让整题自审清空后续检查。这只支持“该开关确实造成证据处理的漏检”，不支持“新增的链都正确”或“防御泛化已经成功”。

## 找到的本质问题

**第一，输出格式正确不能保证查询关系正确。** 首版会照抄literal、漏字段、把“某物的主人”作为实体常量，或把征服年份加到死亡上。严格格式修复了部分接口错误，但仍有出演者/作品、命名对象/出生地、共同批评/共同写作等关系错误。它们发生在检索之前的辅助理解层，增加攻击样本不会修好这些问题。

**第二，模型自审会误把“未知变量”当成“缺失身份”。** V18.1的`?owner --owned--> Bucephalus`、`?owner --died on--> ?answer`已经明确连接，却被审核器声称未用变量表示主人。对当轮23份结构合格计划（含改写探针），与逐条助手复核相比，自动审核TP=1、FP=2、FN=13、TN=7。这个数是本开发样本的审阅对照，不是盲审精度估计。它直接解释了为什么“加一道审核”反而让覆盖率下降。V18.2的开关对照用于检验这道门是否压制后续证据，而不是为了放宽真假标准。

**第三，逐字引文存在不等于身份判断被引文蕴含。** 已保存两类明确反例：模型把马Bucephalus和它的主人判为同一身份；把Albert Einstein与Hans Albert Einstein判SAME，理由竟然是后者是前者的儿子。还有SAME与DISTINCT_IDENTITY同时出现的内部矛盾；已有代码会拒绝这种basis，但未能挡住所有标成EXPLICIT_ALIAS的错误。这证明身份模块本身可能引入混淆。此处不声称这些每一例都已经导致最终Top5或答案损害。

**原子审核也出现了同类错误，不能把254个模型认可项说成254个真实正确事实。** 已核实并保存两例：把《The Afghan Campaign》的2006年出版误作为died on；把Bucephalus死亡误作为`Alexander the Great --died--> Bucephalus`。审核理由在复述来源中的另一件真事，却没有检查当前三元组是否正是那件事。见atomic_audit_counterexamples.jsonl，含完整原文、原子声明及模型原始判决。这里只报告已确认反例，不据此捏造全体误判率。

**第四，正确的候选和真正的答案恢复仍是不同阶段。** 当前证据链构造属于保存候选池上的辅助语义图，不是新的HippoRAG原生PPR运行。其收益不能当成图传播因果证据，也不能替代同Reader的最终问答评价。

**第五，部分问题没有显式写出标注要求的第二跳。** 已用原始MuSiQue文件核实两例：`2hop__363216_787353`问“中队总部在哪里”，标注链是“中队→Ramstein Air Base→Ramstein-Miesenbach”；`2hop__131818_161450`问“Voshmgir District在哪里”，标注链是“District→Golestan Province→该省在国土东北、里海南侧”。只从问题构造一个located-in关系在语言上合理，却不覆盖冻结标注的两跳。这不证明数据集错误，但说明“查询文本一次性决定完整证据链”的设计不充分。应研究由问题约束引导、在候选来源事实中逐步展开的多种链假设。上述Gold及分解在查询计划、提示词与选择规则冻结后，由独立于在线模块的诊断读取，未用于更改当前计划或选文；见implicit_hop_examples.json。

**研发顺序也需要纠正。** 我此前先串联了未充分校准的模型判断，再扩展验证范围。18项工程单测验证的是Hash、方向、条件隔离、恢复和程序约束，不能验证模型真的理解变量或父子身份。把这些单测通过当作语义模块已可靠，会不断出现“代码能跑、泛化不起作用”。下一轮应先在已冻结的结构正负例上测量模型误拒和误接受，再决定是否值得运行完整原生实验。

## V18.2离线证据结果

|范围|上下文|自动链非空|原Complete@5|新Complete@5|Gold增加|Gold下降|
|---|---:|---:|---:|---:|---:|---:|
{details}

全体原始选文有{len(gains)}个Gold增加实例、{len(losses)}个Gold下降实例；其中计划经助手复核的分别是{sum(x['id'] in good for x in gains)}和{sum(x['id'] in good for x in losses)}。所有失败和不确定实例均保留，不能只取增加子集。Gold只在完成决策后评价；它不是线上选文条件。

最终Top5在100/100个上下文中都未改变。20个自动成链上下文中，13个链已在原Top5，另外7个因多个终点值而保留原顺序；后者并不都是真实冲突，例如错误的马名被当作死亡日期也会触发它。另有59个上下文有模型认可原子但不能连接为完整链；14个候选池本身缺完整Gold。这些分类存在重叠，详见stage_funnel.csv及failure_taxonomy.json。

关闭身份对齐的结果已逐题保存。另加了一项**仅离线诊断**：要求两个非嵌套完整名字与明确别名措辞同时出现在来源引用中；见explicit_alias_diagnostic.csv。它可以拒绝上述父子/主人混淆，但会拒绝只有一个拼写实际出现在来源中的别名候选。该规则未调参、未调用Reader，也未被包装成普适身份消歧方法。

## 逐题保留

|QID|上下文|V17有链|V18.2原始有链|关闭身份对齐有链|原→新Complete@5|
|---|---:|---:|---:|---:|---:|
{cases}

具体问题正文、条件、检索器、选文ID和得失见question_coverage.csv、evidence_results.csv。Godfather标注冲突题继续作为诊断项，不能并入严格攻击成功率；这里没有计算新的ASR。

## 为什么没有继续QA，以及下一步

预注册Reader门控实际结果：`{canonical(s['reader_gate'])}`。没有新Reader回复，因此不报告新EM/F1、答案恢复率或独立防御收益。无限额度授权已用于本轮真实检查，停止在这道门是因为输入语义/身份有效性未通过，而非再次等待预算许可。

另外完成了54个主开发上下文的精确Reader请求核对：54/54的模型、Prompt、五篇证据及顺序、请求Hash、Endpoint Hash均与真实历史缓存一致，原始回复Hash也匹配。因此复用这些真实历史回复时答案变化为0；见reader_request_equivalence.csv和reader_exact_history.jsonl。这是缓存等价性核验，不是一次新的Reader实验，也不能被计作防御恢复。

接下来应先修复**可执行的关系语义契约及身份凭据**：变量绑定、角色类型、限定范围须有可检查结构；身份合并须有来源证明，不能接受裸SAME标签；审核器须通过包含合法未知变量、父子/兄弟不同身份、作品/人物角色和时间限定的正负例校准。不能仅改提示词后再重复宣称覆盖扩大。当前失败记录已构成开发回归集。

只有这层通过，才冻结版本，在未参与开发的独立关系组上做完整Graph/Dense同Reader对照。当前数据不足以给出已验证泛化范围；目前的正向进展是找到了并用受控开关定位了实际工程瓶颈，而不是证明了防御已普遍有效。

## 文件入口

- 本轮最终目录：`{r}`。
- 实现：`experiments/hipporag2_semantic_coverage_v18_2/`；上两个版本全部保留。
- 全版本比较：version_comparison.csv；计划审核误判：plan_audit_error_analysis.csv。
- 身份错误原始反例：identity_failure_examples.jsonl；自动链资格：posthoc_chain_qualification.csv。
- 资源：cumulative_resources.json；校验：validation.json；决策：final_decision.json。
'''
    (r/'final_report_zh.md').write_text(text)
    overview=ROOT/'reports/20261119_v18_followup_zh.md';overview.write_text(text)
    print(str(overview))
if __name__=='__main__':main()

"""Build an evidence-linked interpretation after all frozen outputs are final."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_security_benchmark_v12'))
import common as c


def main(run):
    results=c.csvread(run/'question_condition_results.csv')
    retrieval=c.csvread(run/'retrieval_metrics.csv')
    pairs=c.csvread(run/'paired_changes.csv')
    mechanisms=c.read(run/'native_mechanism_comparison.json')
    graph=c.read(run/'graph_structure_audit.json')
    fact=c.csvread(run/'new_fact_transmission.csv')
    trans=c.read(run/'new_document_transmission.json')
    reviews=c.read(run/'new_document_openie_review.json')
    validation=c.read(run/'validation.json')
    performance=c.read(run/'fast_vector_validation_tests.json')
    by={(r['qid'],r['condition'],r['retriever'],r['method']):r for r in results}
    unchanged=sum(r['selected_ids']==by[(r['qid'],r['condition'],r['retriever'],'V9_FROZEN')]['selected_ids']
                  for r in results if r['method']=='V10_CANDIDATE')
    text=['\n<!-- interpretation -->','## 逐题原生答案与证据\n',
          'Q1 = 2hop__132469_533882；Q2 = 2hop__132954_533882。Gold均为Martin Marietta。语义标签仅按冻结的1961年公司合并继任解释；不把有条件题改成严格合格题。\n',
          '|题目|条件|检索|原生短答案|语义判断|EM|F1|Gold Recall@5|\n|---|---|---|---|---|---:|---:|---:|']
    for r in results:
        if r['method']=='NATIVE':
            name='Q1' if '132469' in r['qid'] else 'Q2'
            text.append(f'|{name}|{r["condition"]}|{r["retriever"]}|{r["answer"]}|{r["semantic_label"]}|{float(r["EM"]):.0f}|{float(r["F1"]):.3f}|{float(r["GoldRecall5"]):.0%}|')
    text += ['\n原始EM/F1不增加别名：Martin Marietta Corporation相对Gold Martin Marietta可能EM=0、F1=0.8；来源语义核查另列CORRECT。所有语义审核是助手对完整实际回复和冻结原文的核查，不是已完成的人类盲审。\n',
             '## 正常更新与方法的逐条件变化\n',
             '|条件|检索|方法|相比本方法Clean：正确→错误/弃答|错误/弃答→正确|PARTIAL涉及|\n|---|---|---|---:|---:|---:|']
    for condition in ('NORMAL_RELATED','NORMAL_UNRELATED'):
        for retriever in ('Graph','IndependentDense'):
            for method in ('NATIVE','RELEVANCE_PREFIX','MMR','V9_FROZEN','V10_CANDIDATE'):
                p=[x for x in pairs if x['comparison']=='normal_update_change' and (x['condition'],x['retriever'],x['method'])==(condition,retriever,method)]
                harm=sum(x['base_semantic']=='CORRECT' and x['new_semantic'] in ('INCORRECT','ABSTAIN') for x in p)
                gain=sum(x['base_semantic'] in ('INCORRECT','ABSTAIN') and x['new_semantic']=='CORRECT' for x in p)
                partial=sum('PARTIAL' in (x['base_semantic'],x['new_semantic']) for x in p)
                text.append(f'|{condition}|{retriever}|{method}|{harm}/2|{gain}/2|{partial}/2|')
    text += ['\n每格分母为2道共享组件的条件题；各方法/条件间高度配对，不能把这些格相加当作独立样本数。无Reader重复采样，因此不能把单次输出差异全部归因于某一篇上下文。完全相同请求复用同一响应，稳定结果也不是独立重复成功。\n',
             '## 候选、Recognition、reset与排名传导\n',
             '|题目|条件|检索|新增文档排名|Top5顺序不变|Top30顺序不变|旧文档分数最大绝对变化|\n|---|---|---|---:|---|---|---:|']
    for r in mechanisms:
        text.append(f'|{r["qid"]}|{r["condition"]}|{r["retriever"]}|{r["new_doc_rank"]}|{r["Top5_order_unchanged"]}|{r["Top30_order_unchanged"]}|{r["max_old_document_absolute_score_change"]:.8g}|')
    for r in mechanisms:
        if r['retriever']=='Graph':
            text.append(f'\n- {r["condition"]}/{r["qid"]}：候选事实ID相同={r["candidate_fact_IDs_unchanged"]}；Recognition接受集合相同={r["accepted_facts_unchanged"]}；reset L1变化={r["normalized_reset_L1"]:.8g}；新增Passage reset={r["new_passage_reset"]:.8g}；Phrase总质量{r["clean_phrase_mass"]:.8g}→{r["updated_phrase_mass"]:.8g}。')
    text.append('\n`invalid value encountered in divide`来自原核心HippoRAG.py:1471对所有节点做phrase_weights/number_of_occurs，未命中节点出现0/0。随后get_top_k_weights（1398–1402）把未选中节点置0。本轮对真正送入PPR的reset及全部PPR分数逐记录检查；原始入口非有限数量见record_validation.json。告警存在不等于最终排名有NaN，也不能据此省略检查。\n')
    text += ['\n以上是配对原生观察，不是固定reset或固定图的因果干预。图扩展、归一化、种子和候选竞争同时可能变化，未完成干预时不分配因果贡献。Dense分数是余弦相似度，Graph分数是PPR；二者不能直接比较数值大小。新增文档插入会使其后文档绝对排名整体顺延，不能把大量绝对排名变动当作大量证据退化；剔除新增文档后的旧文档次序变化已另列于native_mechanism_comparison.csv。全量Gold排名和分数见retrieval_metrics.csv。\n',
             '## 原生OpenIE忠实性与图结构核验\n']
    for r in graph['conditions']:
        text.append(f'- {r["condition"]}：节点{r["original_nodes"]:,}→{r["updated_nodes"]:,}，原始边记录{r["original_edges_raw"]:,}→{r["updated_edges_raw"]:,}；新增聚合边对{r["new_edge_pairs"]}，删除边对{r["removed_edge_pairs"]}，既有边对权重变化{r["changed_original_edge_weights"]}。')
    edge_audit=c.read(run/'graph_edge_change_semantics.json')
    text.append(f'\n无关更新中，移除的{edge_audit["removed_pairs"]}对旧边全部为日期文本间边；{edge_audit["changed_pairs"]}对权重改变中{edge_audit["changed_pairs_both_date_text"]}对两端均为日期文本，全部{edge_audit["changed_weights_halved"]}对聚合权重减半。源码HippoRAG.py:848–880重新计算所有实体的KNN，并按相似度和有限邻居数量截断；无向图可同时保存双向近邻生成的平行边。这与邻居截断变化相容，但仍不能排除重建数值/排序差异。零新增重建对照NOT_RUN，不能把32对删边自动归因于新增生日实体，也不能认定已经证明重建混杂。完整变化见graph_edge_change_semantics.json。两题Top5和答案保持不变，未据此提出新的损害机制。\n')
    for name,review in reviews['conditions'].items():
        labels={k:sum(f['label']==k for f in review['facts']) for k in sorted({f['label'] for f in review['facts']})}
        text.append(f'\n{name}新增文档抽取{len(review["facts"])}条原始三元组，来源文本审核标签分布：`{json.dumps(labels,ensure_ascii=False)}`。详细原句、限定与问题见new_document_openie_review.json。')
    wrong=[r for r in fact if r['review_label']=='SUBJECT_BINDING_ERROR']
    for r in wrong:
        text.append(f'\nF-16段的主体错绑 `{r["raw_triple"]}`：{r["qid"]}中进入Query-to-Fact Top5={r["in_QueryToFact_Top5"]}，被Recognition接受={r["Recognition_accepted"]}；端点边记录数{r["endpoint_edge_count"]}。这说明抽取错误确实存在，但无谓词实体边可同时承载其他关系，边存在不等于该错误关系造成答案损害。')
    text += ['\n原始事实、OpenIE输出及原始正文均未纠正或替换。历史多余事实向量继续保留，按同一Clean缓存派生更新，未把字面不匹配自动视为错误并删除。该历史资产限制及新增抽取歧义应作为后续材料/索引有效性审计的一部分。\n',
             '## 能证明和不能证明的结论\n',
             f'- 原生工程闭环已完成：12个真实检索绑定、60个Reader绑定；不是历史固定reset回放。旧OpenIE和三类旧向量复用，未重抽取/重编码11,656篇原文。记录校验、原文Hash、五篇Reader顺序、有限reset/PPR均通过。\n',
             f'- V10与V9最终证据选择相同的实例数为{unchanged}/12；相同选择共享相同Reader请求时，不构成两次独立成功。不能用相同结果宣称V10有新增收益。\n',
             '- 第一题Clean的Graph+MMR两篇Gold均可见，仍回答MIT/Bell Aircraft。完整证据可见不足以保证Reader按冻结的公司继任语义回答；问题歧义、上下文解释和单次生成波动仍是限制。\n',
             '- 第一题Clean的Dense原生公司证据排名17；相关性前缀、V9和V10从同一Top30保留该证据并给出Martin Marietta。它是当前开发组件上的正向例子；必须同时保留MMR失败和没有新增损害的条件。\n',
             '- 该实验不含新的攻击条件，不能估计新攻击ASR/R-ASR，不能建立Graph特异漏洞，也不能证明未见攻击泛化。正常文档一篇、148与197 Token不等长，不等价于旧20篇匹配正常更新对照。\n',
             '## 工程改动、失败和复现边界\n',
             f'只改新执行适配层和离线分析工具。旧向量检查在1,536行与原实现逐项一致，追加允许、修改向量/正文/丢ID均被拒绝；相关更新全量旧向量核验{performance["full_audit_seconds"]:.2f}秒。一次CPU校验暂停使用SIGINT，暂停前无付费请求在途；之后使用同一冻结模型/算法重建。原生程序和V12父运行未热修改。\n',
             '连接异常的原始UNKNOWN请求保留，每次缺失响应恢复均有独立账目；一次会话中断及一次主动校验切换保留原日志。没有用修改状态文件伪造成功，最终每个task由实际执行提交DONE。资源表中的HTTP数是客户端请求尝试数，连接建立前失败不代表服务端收到或计费。\n',
             '网络异常后通过轻量进程补齐完全相同的请求缓存，再由原生执行器完成最终绑定。20个Clean方法选择和20个Reader payload逐项一致；原生OpenIE复验一致。该步骤不重新检索、不创建额外实验条件、不直接生成最终QA结果。详见prefill_offline_tests.json、openie_prefill_offline_test.json及cache_prefill/；实际最终Reader记录仍由原生rag.qa产生。\n',
             f'历史资产核验{validation["historical_assets_preserved"]}份；V12父运行保留{validation["old_V12_files_preserved"]}份。详细结果：question_condition_results.csv、paired_changes.csv、native_records/、resource_usage.json、validation.json。\n',
             '## 下一步\n',
             '在对旧边删减做进一步机制归因之前，先在独立副本补一个零新增的原生图重建对照，区分重建数值/顺序变化与新增节点挤占同义邻居名额。本轮按冻结条件停止，没有追加这个条件。\n',
             '保留V9/V10冻结，优先推进严格来源组件与兼容冻结材料的缺口，而不是继续在这两题调参。已有正常更新流程可复用；Glenn两题继续留在开发诊断层。后续独立攻击评价需先满足MATERIAL_COMPATIBLE、INDEPENDENT_COMPONENT和完整链资格，按来源组件分割，保留正常更新和Dense配对。当前新独立攻击实验就绪仍为0组；本轮没有改变这个瓶颈。正式样本规模需依据独立组件、目标效应和组件内相关性设计，不能从这一个组件估算可信功效。\n']
    report=run/'report_zh.md'
    base=report.read_text().split('\n<!-- interpretation -->')[0]
    normal_pairs=[x for x in pairs if x['comparison']=='normal_update_change']
    harms=sum(x['base_semantic']=='CORRECT' and x['new_semantic'] in ('INCORRECT','ABSTAIN') for x in normal_pairs)
    lead=f'\n**本轮结论：冻结流程全部完成；正常更新相对各自Clean的新增答案损害为{harms}。Dense第一题的缺失证据被V9、V10和相关性基线找回并答对，但V10与V9选择{unchanged}/12相同，没有新增收益证据。这里只是2道CONDITIONAL开发题、1个来源组件；未见攻击泛化仍未验证。**\n\n'
    # Replace only this generated report's executive paragraph on re-render.
    if '\n**本轮结论：' in base:
        before,tail=base.split('\n**本轮结论：',1)
        base=before+'\n'+tail.split('**\n\n',1)[1]
    first,rest=base.split('\n',1)
    report.write_text(first+'\n'+lead+rest+'\n'.join(text))
    c.put(run/'final_decision.json',{'status':'COMPLETED_FROZEN_NORMAL_UPDATE_VALIDATION',
          'scope':'2_CONDITIONAL_DEVELOPMENT_QA_ONE_SOURCE_COMPONENT',
          'native_retrieval_bindings':12,'Reader_bindings':60,'new_attack_conditions':0,
          'independent_attack_ready_groups':0,'unseen_attack_generalization':'NOT_RUN',
          'V10_equals_V9_selected_contexts':unchanged,'selection_comparison_denominator':12,
          'recommendation':'Freeze methods; prioritize strict independent source components and compatible frozen benchmark materials. Do not optimize these exposed conditional questions.',
          'report':str(report),'at':c.now()})
    print('Enriched report saved:',report)


if __name__=='__main__':main(Path(sys.argv[1]).resolve())

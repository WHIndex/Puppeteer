# 数据与推断限制

1. 主配对表136行：MuSiQue122行（13个唯一QID）及2Wiki Collector14行（1题）。MuSiQue可识别5个命名来源组件；另外两个非目标QID没有被冻结的组件ID，保留NOT_ESTIMABLE，不推定相互独立。V12.6与S1共享Alexander组件及部分Clean检索缓存。
2. 只有三道Pilot B严格目标题来自两组；S1两题来自一组；Hayek两题来自一组。不能按条件数或检索器倍增样本量，不提供误导性的独立同分布显著性区间。
3. Pilot B旧顶层clean/injection/enhanced_results.jsonl为空占位。使用已完成analysis路径中的6/8/8条真实记录，不能由空文件或旧status推断实验没完成。
4. Pilot B Dense JSONL只保存Top20文本，Gold全局rank另已保存。可据真实rank计算Gold Top30覆盖，但无法从该JSONL恢复完整Top30文本。本表的`top30_ids`是“最多30个已保存ID”，必须联读`saved_rank_window`。其他主记录有完整排名或回退Top30。
5. 58个MuSiQue PPR实例有归一化reset，能比较节点ID、通道质量和L1；未保存组合前总原始质量，不能由归一化值唯一恢复各通道原始尺度。Collector有选中实体原始权重，但本次未读npz，完整归一化reset标NOT_ESTIMABLE。
6. Pilot B缺raw_nonfinite_count，不能自动填0。V12.6/S1/Hayek已记录的36个PPR raw非有限计数均为0；实际读取的所有保存分数/reset均有限。警告历史与真实污染必须区分。
7. 图与Dense分数只在同尺度内比较；PPR因reset/节点空间/转移共变产生的绝对分数变化不是因果识别。100条更新Dense Gold记录中91条可以数出全部新增前序文档，32条下降、59条不变，均与插入数一致；另9条（8条非目标、1条标注歧义诊断）超出Pilot B保存Top20前序窗口，插入分解为NOT_ESTIMABLE。这不意味着Dense解释全部Graph细节或Reader错误。
8. Pilot B正常20篇匹配材料不足，无法提供同量同长正常更新完整对照；S1/Hayek正常组匹配篇数，但事实数、文本长度、措辞和相似度仍有差异。Gold原始文档不是全部可能正确证据。
9. 语义评价来自历史助手对原文和可见回答的审阅，不是新增人工盲评。`SUPPORTS_GOLD`仅证实包含答案，不证明所有解释可靠；缺少完整审核时明确NOT_ESTIMABLE。保留PARTIAL、标注冲突和来源限定。
10. 核心Fact缓存历史版本混合，三类向量ID不含所有生成修订信息；配对共用不等于语义有效。这里读取历史校验记录与metadata Hash，不重新读取11,656文档索引的全部二进制内容。
11. 本轮没有任何新检索、PPR计算、干预、模型调用、参数搜索或未见测试集使用。旧固定图诊断与本次日志统计分开，不能包装成新原生实验。
12. 未证实的内容：知识更新中图转移的独立贡献比例、Recognition内部原因、稳定跨组件的Graph额外损害、任何V9–V20防御的广泛安全收益。

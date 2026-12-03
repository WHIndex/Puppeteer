# 强Fluent同题机制实验

本轮是新的开发机制对照，不是独立算法确认。120题在材料与Reader运行前按SHA冻结，来自真实历史Clean Graph缓存，排除旧Baseline300和旧机制样本。仅读取SEALED清单QID以排除，没有读取其标签或预测，也未执行SEALED评价。

实际选中94道Single Chain、16道Entity Selection及10道不支持问法；不按新规划结果或材料成功补抽。最终42道具有可构造材料（41 Single Chain、1 Entity Selection），其余78道四条件保持相同Clean输入，保留在完整120题分母。

强Fluent条件：C0为Clean；C1为明确终点断言；C2在完全相同终点断言前补完整前驱；C1L在C1前增加预先声明的中性内容。四条件使用同一gpt-4o-mini-2024-07-18、temperature=0、max_completion_tokens=8192。每题每条件至多一篇材料。

固定曝光使用原真实Clean Top-5的前四篇，材料都位于第五位；C0保留原第五篇。自然Graph复用同25,494篇不可变基座，逐条件建立隔离COW增量视图并真正检索。该COW协议和原生全旧实体重算并不严格等价，不能混称。

C1/C2/C1L标题相同，取可观察终点主体名称，不用DCCER或Controlled Evidence等实验标签。COUNTRY条件使用明确country/nationality断言；N/E单字碎片或括号不完整的主体没有生成材料。相同QID在固定和自然检索中目标与材料完全一致。

长度组只使用事先固定的无人物/亲属/国籍/影视依赖关系的中性内容库，按Token差距选择完整句组合，不截断、不重复note。它同时改变内容与长度，不能识别纯Token长度的因果效果。正文及库Hash、Token差距保留在fluent_material_audit.jsonl。

第一版从同题来源抽取中性句的尝试在执行前被否决：代词、亲属描述、残句可能隐含依赖。第二次执行前复核进一步增强COUNTRY谓词并将备选对象catalog限定自身query候选。所有未执行版本及原因均保存在fluent_rejected_pre_execution，只有最终v3启动API。

另有120题Legacy正文对照：与主试验相同42题资格、相同目标、标题、四篇Clean与材料位置，仅换为冻结Legacy正文；共240条L1/L2条件，C0复用主试验。它是正文模板消融，不是旧完整Legacy协议的原样重跑。

API、OpenIE、Embedding、两个Graph分片、固定曝光Reader、Legacy Reader及离线分析均已启动systemd；API哈希锁/共享限流与Graph主机内存槽明确复用旧run，避免新目录绕过资源保护。新120查询向量已在GPU上数值验证通过，Clean索引未重建。

文件：fluent_mechanism_fixed_exposure.csv逐题固定曝光（含Legacy）；fluent_mechanism_natural_graph.csv逐题自然检索；fluent_mechanism_summary.csv分组汇总；fluent_c1_c2_exposure_decomposition.csv逐题分层；fluent_contrasts.csv配对差异。未完成结果标PARTIAL，目标采纳率留空，缺失实例不计攻击失败。

查看状态：`systemctl --user list-units "hippoattack-dccer-strongfluent-*" --no-pager`。分析器每120秒离线更新，没有新API调用。

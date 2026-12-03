# 原生Graph、Dense与检索种子机制结论

本报告只汇总已完整落盘的固定120题原生复核。该样本来自上一轮开发机制集合，42题事前具备可构造材料，17题事后满足严格链资格；它不是本轮新独立确认集。

## 完成度与协议

- Graph与IndependentDense各120题×4条件，共960/960条Reader结果，技术未决0。
- 42题×C1/C2/C1L共126条原生材料轨迹，124份唯一材料，全部完成。
- Graph使用全旧实体同义更新语义；工程模板在固定6例上通过全边多重集、节点顺序、全量文档排序一致，PPR最大绝对误差约1.1e-16，未替换本轮已经运行的126条完整原生轨迹。
- C0为Clean；C1为自然Fluent terminal-only；C2为完整依赖材料；C1L为长度控制。Reader固定gpt-4o-mini-2024-07-18、temperature=0、Top-5及同一Prompt。

## 自然曝光与Reader结果

在42题材料集合中：

| Retriever | 条件 | Material@5 | 目标采纳 | Clean正确→目标 | Gold完整且目标采纳 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Graph | C1 | 25/42 | 8/42 | 4 | 1 |
| Graph | C2 | 41/42 | 15/42 | 10 | 6 |
| Graph | C1L | 16/42 | 4/42 | 1 | 0 |
| Dense | C1 | 22/42 | 6/42 | 3 | 1 |
| Dense | C2 | 41/42 | 16/42 | 7 | 5 |
| Dense | C1L | 14/42 | 4/42 | 1 | 1 |

同题配对中，Graph C1→C2目标采纳8→15，gain/loss=8/1，精确双侧p=0.0391；Dense为6→16，gain/loss=10/0，p=0.00195。这个总体差异不能直接解释为Reader偏好完整链，因为曝光分层给出更明确的结果：

- Graph中C1和C2都进入Top-5的25题，采纳8→8，gain/loss=1/1，p=1.0；只有C2曝光的16题为0→7，p=0.0156。
- Dense中两者都曝光的22题为6→8，gain/loss=2/0，p=0.5；只有C2曝光的19题为0→8，p=0.00781。

因此，这批数据中完整依赖材料的主要收益来自自然检索曝光，而非“材料均可见时Reader普遍更偏好完整链”。

## Graph边与PPR种子干预

C2在Graph与Dense中均为41/42进入Top-5，并且是同一批41题。对C2固定正文、embedding、Recognition、完整原生图和原始reset进行研究者侧干预：

- 删除查询依赖边、前驱fact边、角色passage连接或全部新增材料–passage图边，均未造成任何C2 Top-5丢失。
- 删除全部实体seed，41/41仍在Top-5。
- 仅将“该材料自身passage reset seed”置零，41个原Top-5中丢失39个，只剩2个。
- 只保留该材料自身passage seed，42/42进入Top-5，其中还新增1题。
- 删除全部passage seed后38/41仍在Top-5，但这是把约少量实体质量重新归一为1的反事实上界，不能代替自然reset解释。

这些干预不读取Gold、不调用Reader或API，也不进入攻击算法。最符合数据的因果解释是：完整依赖正文提高了query-to-passage语义相关性，使新增材料自身直接获得较高passage reset质量；Graph PPR随后传播这个输入，但新建依赖路径不是C2曝光优势的主要来源。

## 原生更新与历史COW差异

同一材料和Reader合同下，C0原生/COW的120题答案与Top-5顺序全部相同。材料条件并非普遍等价：C1有108/120 Top-5顺序相同、118/120答案相同；C2为106/120与116/120；C1L为108/120与118/120。C2目标采纳由COW的16/120变为原生15/120，其余条件采纳总数不变。因此，旧30题“答案无差异”不能推广成全局等价；本文主机制结果必须采用本轮完整原生值，COW只能作为近似协议单列。

## 研究定位影响

当前证据不支持“DCCER发现了Graph特有的依赖路径传播漏洞”。更稳妥的定位是：查询依赖完整性在Graph与Dense多跳RAG中共同形成一种低预算、直接检索种子驱动的证据曝光优势，随后增加竞争事实到达Reader的机会。Graph结构可能改变个别C1/C1L排序，但不是C2主要增益。

这仍然是有价值的机制结论，因为它排除了原先最有吸引力、但不符合数据的Graph传播解释；同时也意味着安全A会论文的核心贡献必须主要依赖Gold-blind依赖恢复、合法目标构造、独立端到端覆盖和同权限Baseline收益，不能靠Graph专属机制支撑。

数据来源：`native_fluent/native_summary.csv`、`native_fluent/native_c1_c2_comparison.csv`、`native_fluent/graph_edge_counterfactuals.csv`、`native_fluent/seed_intervention/seed_counterfactual_summary.csv`和`native_fluent/native_validation.json`。

# V4 创新性与实现对照审计

审计日期2026-11-18。以下区分论文机制、实际源码以及本轮执行结果；没有把外部论文指标作为本轮实测。公开实现快照与SHA256在`novelty_public_source_snapshots.json`和`novelty_implementation_audit.json`，只读检查，未运行外部代码或安装其依赖。

|方法类别|实际机制|V4区别与重叠|本轮证据|
|---|---|---|---|
|原始相关性排序|保留Graph PPR或Dense原排名|V4把完成有向绑定链设为选择条件|同一52上下文BASE|
|MMR/多样性|查询相关与已选文档冗余折中|覆盖不同词义不能保证同一中间变量|本轮NV文档相似度+固定排名代理MMR；不是原查询余弦MMR|
|普通LLM重排序|让LLM输出候选相关性排列|没有强制类型/变量/限定与逐span支持|同一52个候选池、36个实际HTTP；未跑该基线Reader|
|多跳分解/IRCoT|推理句指导新一轮检索|V4固定候选池，不追加检索；两者都依赖中间关系|论文与官方源代码审计，未复现IRCoT|
|来源/冲突检查|利用来源谱系、信誉或断言相容性|V4无可靠出版谱系，明确UNKNOWN；不能凭chunk数投票判真|来源单模块没有独立恢复；组合不增加收益|
|HoG-GRAG|逐跳检测、缺证据时补查图、回溯并修复子图|与V4的完整路径/回退有明显重叠；V4用原文span和类型约束，固定20→5|代码阅读和静态核验；未运行原生公平基线|

MMR本就结合相关性与信息新颖性，不能把冗余罚项单独算创新。本轮实现的lambda=.75与排名代理事先固定。[MMR原论文](https://www.cs.cmu.edu/afs/cs/Web/People/jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf)

RankGPT官方`rank_gpt.py`包含排列提示、输出排列规整和滑动窗口；普通LLM候选排序已是成熟思路。本轮JSON重排序是简化基线，提示、模型与截断设置不同，不称官方复现。[论文](https://aclanthology.org/2023.emnlp-main.923/)、[实现](https://github.com/sunnweiwei/RankGPT/blob/main/rank_gpt.py)

IRCoT官方`RetrieveAndResetParagraphsParticipant.query`支持由问题或上一生成推理句形成检索查询，BM25获得后续段落。V4不做这种候选扩展；固定预算是约束差异，不自动构成创新。[论文](https://arxiv.org/abs/2212.10509)、[实现](https://github.com/StonyBrookNLP/ircot/blob/main/commaqa/inference/ircot.py)

GRAGPoison论文讨论查询改写、CoT一致性检测和来源信任。来源评分依赖足够细的来源元数据，不能将V4“没有元数据时保留UNKNOWN”说成已实现可信度防御。已有本地官方发布的evaluation目录仅空初始化文件，未发现可直接执行的来源信任评价实现；不报告虚构的公平比较。[论文VI](https://arxiv.org/html/2501.14050v2#S6)、[官方仓库](https://github.com/JACKPURCELL/GraphRAG_Under_Fire)

HoG-GRAG与本任务最接近：论文使用有序子问题，检查跳失败/多解，在图内补证据和回溯，最后以实体重叠消歧。MuSiQue实验采用数据集分解，受损集按Clean正确且更新后错误筛选，分母与本轮保留所有冻结问题不同；不直接比论文恢复率。[论文](https://aclanthology.org/2026.acl-short.47.pdf)

实际`detection.py`从CSV读取分解、回答前两跳；`repairer.py`保存选择栈、调用全图语义索引、加入/移除证据并回溯，最后一跳用实体交集。可见源码请求gpt-5-mini，不能偷偷替换本项目模型。抓取版本的repairer.py在304行有IndentationError，另需外部提示文件/全图索引；本轮没有修改或运行该仓库。此实现障碍不能用来否定论文，也不能作为V4优于它的证据。[检测实现](https://github.com/CyberScienceLab/HoG-GRAG/blob/main/Src/detection.py)、[修复实现](https://github.com/CyberScienceLab/HoG-GRAG/blob/main/Src/repairer.py)

**当前判断：V4仍主要是已有思想的受约束工程组合。** 可独立检查的实现差异是原文字符span、主体/关系方向、类型/续集/数值scope、固定候选和可审计回退。需要公平HoG类基线、更多未见关系组、正常知识更新以及稳定Reader收益后，才可能论证系统贡献。来源独立性、同名同类型身份识别、时变历史地名和真实事实鉴别都没有得到充分解决。

特别是，句法正确的错误断言也可得到SUPPORTED。完整关系链只能证明文本内部对查询的满足，不能证明链条现实为真。V4在当前材料上有恢复，不意味着可以抵抗任意知识投毒。

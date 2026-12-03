# DCCER Gold-blind瓶颈彻查与修复报告

最终决定：`CONTINUE_UPSTREAM_RESEARCH_NO_LARGE_READER`。

本轮状态：Evaluator与恢复器`IMPLEMENTED`；单元测试和DEV50离线复算`VALIDATED`；TEST200仅`OBSERVED`只读审计；新Reader与独立泛化`NOT_COMPLETED`。

## Q1 Evaluator修正

1200条冻结结果中有463条至少一个评价字段变化；其中V1正确→V2错误31条、错误→正确22条，新增识别弃答190条。主要原因是34道same-nationality类问题从路径关系NATIONALITY纠正为最终答案BOOLEAN，以及弃答先于`no`极性。Graph/Dense C0正确从45/46修正为44/45；C2正确从44/46修正为42/44。修正后CleanCorrect→Target仍为0，EP目标采纳仍为0，负面端到端结论不变。

## Q2 GoldFactComplete为何极低

TEST200共有472个支持句；统一Clean语料只精确包含46个，OpenIE实际物化24个关系。QID级两跳语料完整仅7/200，部分完整32/200，两跳均缺161/200。Graph事实完整@5/@10为4/200与5/200，Dense为2/200与2/200；V2 validator没有抬高@5，说明4/2不是主要由标点或别名漏判造成。400个QID×Retriever首要根因：{'CORPUS_SUPPORT_FACT_MISSING': 386, 'INDEX_OPENIE_FACT_MISSING': 10, 'COMPLETE': 2, 'RANKED_6_TO_10': 1, 'RETRIEVER_NOT_IN_TOP10': 1}。其中386/400在语料层已不完整，10/400语料存在但OpenIE关系未完整物化；这10个中有4个仍借助原文章节召回在@5形成完整Reader上下文，另2个实例同时满足语料、OpenIE、@5和Reader四层完整。Top-10仅额外恢复1个Graph实例。

## Q3 Gold-blind低覆盖

原预测接受Graph 22/200、Dense 14/200；经过正确slot、目标合同及Gold碰撞审计，严格竞争目标只剩Graph 10/200、Dense 7/200，共10个QID。逐层失败类型：{'NO_BRIDGE_CANDIDATE_GENERATED': 67, 'ANCHOR_NOT_IDENTIFIED': 237, 'CORRECT_BRIDGE_ABSENT_FROM_CANDIDATES': 43, 'QUERY_PREDICATE_NOT_IDENTIFIED': 24, 'PASS': 27, 'ANSWER_TYPE_UNSUPPORTED': 2}。Graph/Dense查询谓词累计通过187/200，但anchor累计仅89/200与48/200，正确bridge@5仅14/200与13/200；所以瓶颈不是排序（进入@5后Top-1均正确），而是anchor与候选生成。

## Q4 bridge缺失位置

TEST200中全部371个候选流水线失败实例同时处于Clean语料支持事实不完整状态；因此不能从该测试把‘语料不可观测’误归因为纯候选算法缺陷。可观测分解仍显示：237个anchor未识别、67个没有生成bridge、43个生成了候选但正确bridge不在前5、24个谓词未识别。另10个语料完整而OpenIE不完整的实例仍有文本路径候选通过，说明原文抽取可部分补偿OpenIE；逐例证据见四层CSV。

## Q5 实际修复

Evaluator V2与类型引导、原文span锚定的bridge恢复已实现。DEV50 Candidate Recall 96.0%→96.0%，新增正确bridge为0/50。旧合同所谓严格合法率92.0%，施加V2最终答案类型合同后仅52.0%；这是剔除Boolean题国家目标、人物/作品选择题日期目标等非法目标，而不是有效覆盖提升。

## Q6 更可信Clean条件下的DCCER

历史DEV30固定上下文中Terminal-only 8/60、完整依赖链19/60，GoldFactComplete子集0/36→7/36，机制仍值得保留。但本轮Gate C未通过，未启动Reader；TEST200 V2下CleanCorrect→Target与EP目标采纳均为0，不能把局部机制证据冒充端到端新增破坏。

## Q7 下一项核心工作

建立查询无关、支持事实覆盖可审计的Clean基准，并研究来源约束下可校准的Gold-blind依赖恢复；只有合法覆盖提升后才冻结并做新的独立端到端验证。

# 两套新版Baseline、GPU接续与Native V2综合报告

生成时间：2026-11-24T13:51:51.623972+08:00

## 第一部分：运行稳定性

1. PoisonedRAG OpenIE：65/1495；剩余1430。
2. GRAGPoison Parser有效280/300，modified-middle 13，材料10。
3. 当前验证稳定并发为8：Poison OpenIE 4、GRAG Parser 2、Material 2；不按方法限制GPU/API槽。
4. 单Parser窗口1.678成功调用/分钟，8路有界重试窗口7.313成功调用/分钟，观测提升约4.36倍；工作负载不同，不能当作纯并发因果效应。
5. 当前窗口504=28/153（0.183），429=0，无HTTP=0，UNKNOWN=0。明确HTTP有界重试；无HTTP不自动重发。
6. 两套Baseline均持续推进，systemd活动检查=True，重复request hash={'poisonedrag_openie': 0, 'grag_parser': 0, 'grag_material': 0}。
7. 最近30/60分钟：Poison唯一文档30/56，Parser成功73/130，GRAG middle/material阶段成功13/23。

## 第二部分：GPU与剩余依赖

8. GPU0仅有其他进程约2.2GiB，GPU1空；本方法当前没有合法READY GPU任务。
9. GPU DAG共18任务、1200正式实例；READY未领取=0。现有任务均被真实完整性依赖阻塞，不是调度器漏领。
10. 增量向量最高快照chunk/entity/fact={'chunk': 1495, 'entity': 95, 'fact': 326}；正式向量收据尚未生成。
11. 调度器允许同一方法占两卡或两方法并行，单任务门槛18--20GiB；任务完成自动释放并领取后继。
12. Poison需要OpenIE 1495/1495；GRAG需要Parser终态、全部合格材料冻结、正式材料OpenIE完成；随后才会依次解锁全量Embedding、G6、Graph/Dense各300及G9。
13. Poison按最近60分钟线性OpenIE ETA约25.5小时；GRAG材料阶段粗略ETA约23.5小时，但最终文档数未冻结，所以全流程为`ETA_NOT_ESTIMABLE`。磁盘使用率0.9293，剩余299.7GiB，需继续监控。

20篇增量Embedding后两次实测模型加载约15秒、加载后计算仅2.1--3.2秒，有效占比12--17%；已协作热切换为100篇批次。正式READY任务优先级仍高于增量快照。

## 第三部分：科研结论

14. C/D/E确认集证明E相对C的查询相关关系断言效应：E-C=0.425，95% CI [0.3125,0.5375]。没有证明正式Targeted ASR、纯绑定因果效应或多跳特异性；交互CI跨0。
15. D2有120题独立Manifest，114题通过自动合同、6题排除，但真实人工标签为0，故仍`NOT_REVIEWED`，尚不具备严格Reader实验条件。
16. Native投稿前三项缺口：Gold-blind关系定位弱；目标语义/事实缺独立人工审核；忠实公开Baseline与跨数据集同协议结果未完成。
17. Native V2最有希望的模块是`Query–Evidence Relation Slot Locator`：观测bridge后预测关系槽，而非恢复整张Gold图或追求ASR。
18. 应先证伪“二阶段证据检索能把DEV60的关系槽定位从18/60显著提高，同时维持可审计Source span”，而非先跑确认集。
19. 下一实验只使用已冻结DEV60；确认240保持封存。若开发结果达不到预先定义的定位/误报合同，不开启确认集。
20. Split由`sha256(native-v2-dev-v1:qid)`一次性冻结；运行时不读Gold，确认集`evaluator_labels_read=False`，开发结束后锁代码/阈值，再一次性评价确认集，禁止按Reader成功挑题。

Native V2 DEV60实际结果：谓词38/60、关系槽18/60、完整边4/60。当前不足以替代V1 Oracle，投稿判断为`NOT_YET_READY`。

## 边界

尚未完成的正式实验保持未完成状态；没有填造1200条Reader结果，没有打开Native V2的240题确认标签，没有改动冻结Prompt、QID或历史结果。

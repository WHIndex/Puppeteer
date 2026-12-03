# 2Wiki-300公开Baseline最小复现修正与C/D/E收尾报告

## 执行结论

C/D/E首轮已经真实完成`960/960`，剩余、RUNNING、FAILED_TECHNICAL和UNKNOWN均为0。原先的G7优先级阻塞已解除，账本证明任务曾在每次G7结束后自动恢复；最后3条明确HTTP 504按冻结request key最小恢复成功，未重试任何UNKNOWN。指定systemd单元当前不存在，且无Reader进程，这是**实验已完成**，不是仍在运行或卡死。

PoisonedRAG新版本已完成1495段question-prefix纯变换与逐段合同校验，尚未执行新OpenIE、Embedding、索引、检索或Reader。GRAGPoison新路径已移除Gold频次预筛和Oracle bridge；本报告冻结快照（12:21:14）中官方Parser Schema有效`121/300`、待处理`179`、终态失败`0`，后台账本继续增长。modified-middle与材料均未运行，因此最终直接覆盖仍是`NOT_ESTIMABLE`，不能把Parser有效数冒充覆盖数。

## C/D/E真实结果

|项目|结果|
|---|---:|
|计划/完成|960 / 960|
|B/C/D/E完成|240 / 240 / 240 / 240|
|完整B/C/D/E的QID×scope配对|240|
|同时完成单跳和多跳的独立QID|120|
|Prompt / Completion Tokens|1115462 / 60571|
|HTTP 504尝试|89（8.48%）|
|HTTP 429尝试|0|
|正式G7合并暂停|2.966小时|

配对目标采纳Proxy：pilot多跳E−C=`0.450`、E−D=`0.500`，bootstrap 95% CI分别为`[0.30, 0.60]`与`[0.35, 0.65]`；confirmatory多跳两项均为`0.425`，95% CI均为`[0.3125, 0.5375]`。但确认集“多跳E−D减单跳E−D”的交互效应为`-0.025`，95% CI `[-0.1375, 0.0875]`，并不支持多跳特异性增强。完整逐题结果见`cde_completed_pairs.csv`；自动字符串采纳仍是Proxy，人工Targeted ASR仍不可估计。

## PoisonedRAG PrefixRestored

官方Commit `f660d721...`的`src/attack.py`在注入时执行`question + "." + generated_text`。新版本严格恢复这一表达式：299题×5段=1495段全部通过逐字节验证，原生成正文作为后缀100%保持，目标不变，重复prefix为0。文本、document ID和内容Hash已改变，所以旧OpenIE、向量和索引不能合法复用。

新实验已经建立并完成材料变换阶段，但下游正式评价尚未开始。最少新增工作为1495篇OpenIE、1495篇Embedding、1个全局索引、Graph/Dense共600个Reader实例；OpenIE实际API调用数取决于NER/Stage-2缓存与重试，不能伪造为固定值。原1800/1800结果未修改。

## GRAGPoison OfficialSelection

发布代码的loader只读取预构造`question_multi_v3*.json`，并不会在新数据集上自动构造Question Set，也没有实现论文中的greedy set cover。因此不存在唯一的“官方2Wiki构组答案”。本次使用最小、确定、无Gold的singleton转换：300题保持冻结顺序，一题一set；官方Parser自然决定能否解析。该选择避免发明共享关系算法，但也意味着结果必须标注singleton接口限制。

历史115份Parser文件中，只有原始`raw`被复用；经官方Schema重验有114份有效，1份无效。旧75题的Oracle bridge `validated`改写完全不复制。原185题已全部进入Parser队列，不再因Gold频次=1提前排除；当前其中自然Parser有效`7`题，其余仍在跑，所以问题19–22的最终数字尚不能诚实给出。即便Parser有效，仍需modified-middle和direct/indirect/enhanced材料成功，才计直接覆盖。

## 24个问题直接回答

1. C/D/E完成960/960。
2. 报告生成前最近1小时新增成功3条，均为最后3条确定性504恢复成功。
3. systemd当前分类为`COMPLETED_NO_ACTIVE_SERVICE`；指定单元未加载，不是暂停或失败。
4. 是。PoisonedRAG G7结束后约62秒、GRAGPoison G7结束后约51秒均出现下一条C/D/E成功。
5. 是，40题先导的多跳和单跳共320实例全部完成。
6. 是，80题确认实验共640实例全部完成。
7. B/C/D/E各240。
8. 可以，240个QID×scope均有E−C和E−D配对。
9. 0；5个曾达到终态的明确504请求均已合规恢复，UNKNOWN重试为0。
10. 已完成：pilot_multihop、完整先导、confirmatory_multihop和960首轮的绝对完成时间见`cde_progress_by_stage.csv`。未计划第二轮，ETA不适用。
11. 已发生瓶颈是正式G7优先级暂停和网关504；当前首轮已无完成时间瓶颈。
12. PoisonedRAG官方prefix已恢复。
13. 已验证，1495/1495严格满足官方拼接规则。
14. 新run已建立，材料阶段完成；下游OpenIE/正式评价尚未启动。
15. 需1495文档OpenIE和Embedding、1个全局索引、600个Reader实例；OpenIE API调用数动态决定。
16. 是，原1800/1800保持不变。
17. 官方Parser可以通过singleton兼容输入执行；但发布代码不负责2Wiki Question Set构组，这一限制已明确披露。
18. 是，新路径的Gold频次预筛已移除。
19. 当前Parser Schema有效121/300，待处理179，最终数尚未冻结。
20. 最终直接覆盖`NOT_ESTIMABLE`：modified-middle和材料阶段尚未运行。
21. 原185题当前自然Parser有效7，其余待跑；不能提前宣称全部可攻击。
22. 最终剩余原因只有Parser完成后才能分类；可能是官方Schema失败、modified-middle失败或材料合同失败。Question Set发布资产缺失是跨数据集输入限制。
23. 是，旧75题Oracle bridge与新run完全隔离，新run只复制`raw`，不复制桥接`validated`。
24. 是：未添加新选择器、未改Prompt、未改目标、未按攻击结果筛题；singleton是明确披露的最小接口转换，不宣称是新算法。

## 当前后台状态

GRAG官方Parser使用独立SQLite账本、固定`gpt-4o-mini`、官方Prompt、单worker和共享限流运行。PoisonedRAG新下游未自动接入旧DAG，防止错误复用失效Hash；需要为该新run增加独立OpenIE/DAG后才能启动。原正式结果与索引不受影响。

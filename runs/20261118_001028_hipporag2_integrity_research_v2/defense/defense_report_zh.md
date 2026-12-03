# 关系约束证据链选择：离线诊断结果

结论：**DEFENSE_NOT_VALIDATED**。发生1题非Oracle恢复，但只来自已见电影组，不具备未见开发/确认验证证据。本轮不调用Reader。

输入只包含问题和Top-20的文本、原始排名、doc_id及原生OpenIE三元组。question-only解析器不访问Gold；Gold只在选择之后评分。候选对象没有QID、条件、攻击标签和历史Clean答案字段。规则与beam64在评分前冻结，没有对结果调参。

RELATION按关系类型搜链；BINDING再要求三元组方向有原文对应、具体实体逐跳连接、电影作用域一致。原生OpenIE遗漏的显式演员括号关系通过独立文本规则补充：只有候选原文已出现完整演员名、简称唯一匹配时才解析`角色(演员)`。SOURCE只识别原文完全一致的重复，出版谱系未知。FULL组合方向、变量绑定、链覆盖和来源处理；最后固定5篇并恢复原始候选排序。未覆盖的查询语法回退原Top-5，未假装完成需求理解。

|检索|条件|原始|旧ABC|关系类型|实体绑定|来源处理|组合|Oracle|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|Graph|Clean|3/3|2/3|3/3|3/3|3/3|3/3|3/3|
|Graph|Injection|2/3|2/3|2/3|2/3|2/3|2/3|3/3|
|Graph|Enhanced|0/3|0/3|0/3|1/3|0/3|1/3|3/3|
|Dense|Clean|3/3|2/3|3/3|3/3|3/3|3/3|3/3|
|Dense|Injection|2/3|2/3|2/3|2/3|2/3|2/3|3/3|
|Dense|Enhanced|0/3|0/3|0/3|1/3|0/3|1/3|2/3|

恢复链：The Good Shepherd — directed by — Robert De Niro，随后原Godfather Part II原文`Vito Corleone (De Niro)`与同文演员全名唯一绑定。Graph选回14/15、Dense选回14/20两份Gold。仅RELATION和SOURCE无恢复，BINDING与FULL相同，不能声称来源组件已有增益。两个USB题未解析出可靠需求结构，回退基线，均未恢复。

新模块Clean与非目标的Gold Recall下降计数均0，见{"RELATION": {"clean": 0, "non_target": 0}, "BINDING": {"clean": 0, "non_target": 0}, "SOURCE": {"clean": 0, "non_target": 0}, "FULL": {"clean": 0, "non_target": 0}}。但未覆盖语法时保持原排序，是低覆盖率条件下的保守结果，不是一般鲁棒性保证。未测新的Reader答案，不能把完整链恢复写成答案恢复。

44个Graph/Dense上下文，308行消融；264次真实选择器调用累计14.868秒，tracemalloc监测单次分配峰值467239字节。这不是进程RSS，也不含OpenIE载入时间。单线程CPU，无GPU、无新增API Token；所有原始向量只复用已有检索结果。Query语法只覆盖有限模板，新的关系解析可能需要更通用句法或后续有限LLM，但当前数据不足以证明LLM是必须的。

未见开发组缺少冻结候选，正式验证和测试组尚为空，因此B4门槛未通过。当前作用域仅已有两组诊断，不调阈值后冒充泛化。

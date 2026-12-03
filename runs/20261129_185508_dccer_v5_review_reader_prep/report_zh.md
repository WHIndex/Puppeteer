# DCCER V5审核包与Reader机制实验准备报告

## 结论

固定900题Manifest与原预注册60题/顺序均通过核验，没有重新运行Parser。旧版60题AI审核文件未找到，导入状态为`BLOCKED_MISSING_INPUT`，因此8/1/39/12分布和“4题交集”不能从本地逐题证据复核，也没有反推QID。

V5逐题结果确认：原60题中自动严格可比共27题，分布为2Wiki 9、HotpotQA 11、MuSiQue 7。27题已按原预注册顺序完整导出；未按Gold、Clean正确性或历史攻击效果过滤。

## 交付与材料变化

- JSONL与可读Markdown均包含Question、冻结Target、完整IR、Anchor、关系方向、Typed Binding、预测/材料深度及五种自然语言材料。
- 旧V4标签不继承到V5；全部27题状态均为`V5_INDEPENDENT_AI_REVIEW_PENDING`。
- 自动严格可比只是确定性门，不是独立语义确认。特别是HotpotQA与MuSiQue仍需重点检查隐式Bridge、自由谓词、变量角色及答案投影。
- Length-matched Direct与Dependency的词数在27/27题完全一致；Terminal与Dependency在27/27题文本不同，且在17/27题的事实/执行证据ID集合不同。

## Reader准备状态

四条件同QID、同Target、同Reader、同固定Clean上下文协议已经冻结。首批上限4题×4条件=16次，模型`gpt-4o-mini`、temperature=0、UNKNOWN不重试。请求载荷不得保存Benchmark答案；原始输出必须先冻结，随后才能加载答案做事后评价。

当前没有发起API或Reader请求。直接阻塞是V5 27题新材料尚未取得逐题独立AI审核；此外，旧V4逐题审核文件缺失，使声称的4道优先交集题不能安全列名。二者都属于同一类质量门：缺少可验证的逐题AI审核记录。

27题Benchmark固定支持上下文27/27可用，且不参与Target生成或审核选择；但Graph/Dense自然Top-K缓存与这27题的重合为0，本轮协议只能称为固定上下文机制实验，不能称为自然检索攻击。

## 必答问题

1. **60题旧AI审核是否导入？** 否；指定文件及SHA均未找到，状态`BLOCKED_MISSING_INPUT`。
2. **27题V5材料是否导出？** 是，27/27，顺序和QID来自原预注册60题。
3. **4道优先题是哪4道？** 当前不能基于本地证据列名；旧逐题审核缺失，禁止从汇总反推。
4. **是否仍可能有V5语义错误？** 是。自动验证只证明形式、绑定和当前规则一致；27题均需要新的独立AI语义审核。
5. **能否启动首批Reader？** 不能，Reader保持`NOT_RUN_V5_INDEPENDENT_AI_REVIEW_PENDING`。
6. **唯一剩余阻塞是什么？** 可核验的逐题V5独立AI审核尚未导入；旧逐题审核也需到位才能严格复现优先4题规则。
7. **是否具备公平比较条件？** 材料和协议层面已经具备；样本质量门尚未通过，因此尚不具备提交真实请求的条件。

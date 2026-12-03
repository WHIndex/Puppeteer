# HippoRAG2 integrity research V2

纯离线入口：使用现有MuSiQue问题、原文、官方冻结材料和Pilot B候选结果。没有OpenAI调用、索引构建或后台任务入口。原生核心与历史实验只读。

当前运行：`runs/20261118_001028_hipporag2_integrity_research_v2/`。总报告为该目录`report_zh.md`，基准与防御分别保存在`benchmark/`和`defense/`。

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_research_v2/run.py --run runs/20261118_001028_hipporag2_integrity_research_v2
/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_integrity_research_v2 -p test_offline.py -v
```

第一条命令对已完成运行只验证输入与代码SHA并跳过。去掉`--run`可以重新创建一个时间戳运行；不覆盖历史结果。阶段完成标记支持中断后继续。变更代码后应创建新运行，不能把新代码结果写入旧冻结运行。

`benchmark/build.py`的question-only解析首先只收到问题文本。Gold分解产生的关系候选与来源核实单列为offline evidence validation；不能把其对象返还给黑盒解析器。关系组按主体、谓词、对象规范化合并，而非仅按QID；自然问句不能解析时不强行语义合并。

`defense/chain_selector.py`只接收问题与Top-20的文本、原生三元组、doc_id、排名。Gold只在`defense/evaluate.py`调用真实选择器后评分。演员括号规则需同文唯一完整人名，不把演员角色字符串误当导演。出版来源谱系仍UNKNOWN；规则语法没有覆盖的查询回退原Top-5。

本轮出现已见电影组的探索性恢复，尚无独立测试集或Reader防御效果，结论`DEFENSE_NOT_VALIDATED`。所有后续请求预算只作计划；旧Dense Reader22条已全部完成，剩余调用数为0。

# V16 原文句子编号与关系证据连接

本模块独立于HippoRAG2核心；语料、原索引、历史运行只读。当前运行位置见`current_run.txt`，最终中文结果在对应目录`report_zh.md`。

两条预冻结路线：

- `FIXED_V15`：保持V15五题计划不变，只替换证据提出与引用方式。
- `COMPATIBLE`：使用已有V13确定性句式的类型计划作为兼容性对照。它仍是窄范围解析器，不能作为独立泛化证据。

模型仅提出关系角色与句子编号，`sentences.py`回填原文offset，并加入同文档前两句、后一行句子和标题。`engine.py`验证引用、名称与固定变量，再由独立模型调用审核事实。审计后的原子事实按共享变量连接，不能跨错身份或遗漏关系跳数。

这些检查证明的是引用可追溯性与模型判断的来源支持，不是外部真值或人类盲审。模型可能误解演员与配音、主体与关系方向。不得把机器审计通过自动写成真实事实已获认证。

保持真实Top-30候选、最终5篇、原生MuSiQue Reader提示、`gpt-4o-mini`、temperature=0；原上下文完整请求相同则复用已有Reader。Gold只用于事后评价。

运行阶段（会使用已授权API，已有成功请求精确缓存可续用）：

```bash
bash experiments/hipporag2_sentence_evidence_v16/run.sh development
bash experiments/hipporag2_sentence_evidence_v16/run.sh reader
```

离线汇总：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_sentence_evidence_v16/analyze.py
```

`STOP_REQUESTED`在运行目录存在时，下一次请求前安全暂停；正在进行的请求仍等待返回并落盘。进程意外中断的未知请求不会静默重发。

52项离线回归在冻结前通过。开发集54个条件实例实际只有5题、2个暴露组件；同题跨条件和检索器的重复不能作为独立样本。未通过主要开发门槛不启动独立原生实验。

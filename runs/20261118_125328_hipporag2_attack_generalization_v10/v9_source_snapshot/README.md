# V9：独立来源组件上的证据完整性验证

本目录实现查询关系计划、原句编号引用校验、第一跳补证、保守年代身份检查及独立 Reader 行为。只读复用 Pilot B 原生 Clean 索引，不修改 HippoRAG 核心。请求模型固定为 `gpt-4o-mini`。

运行：`runs/20261118_112800_hipporag2_independent_integrity_v9`。开发四题来自 V7，先保留两轮失败记录，再冻结代码与协议，按 SHA256 排序从未暴露的验证来源组件固定选取十二题。历史 API 台账、显式开发暴露、原有组件 seen 状态均用于排除；不按查询语法、Gold 或结果选题。锁定测试切分未使用。

比较 BASE（原生 Top5）、RANK30（原生 Top30 内选5）、BRIDGE30（Top20 首跳引导原文标题查找，最多补10并填足30，再选5）。全部使用原生五文档 Reader。支持原句以来源编号恢复，禁止改写引用；通过字面检查仍不等于语义、真实世界身份或真实性已验证。无法解析、无法成链和多答案竞争保留回退结果。身份年代检查仅是限定范围启发式；最终拒答和模型原始回复分别保存。

```bash
# 离线测试，不调用 API
/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_independent_integrity_v9 -p 'test_*.py' -v

# 仅恢复尚未保存的冻结阶段；已完成结果不重复调用
bash experiments/hipporag2_independent_integrity_v9/run.sh native runs/20261118_112800_hipporag2_independent_integrity_v9 1
bash experiments/hipporag2_independent_integrity_v9/run.sh independent runs/20261118_112800_hipporag2_independent_integrity_v9

# 离线评价和完整性复核
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_independent_integrity_v9/evaluate.py --run runs/20261118_112800_hipporag2_independent_integrity_v9
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_independent_integrity_v9/finalize.py --run runs/20261118_112800_hipporag2_independent_integrity_v9
```

模型阶段有进程锁、精确请求缓存、最多三次 HTTP 尝试和有限阶段预算；有不确定在途状态时停止，不能盲目重复请求。设置运行目录 `STOP_REQUESTED` 可在请求之间暂停。每次完整原始请求、原始回复和用量均存储在该运行目录。16线程、已有模型缓存，NV-Embed 仅编码十二个冻结问题，不重编码语料。

`evaluate.py` 不自动把 EM 命中、Gold 源命中或模型提出的关系视作语义正确；需读取保存的、按请求和响应哈希绑定的助手来源审核。此审核不冒充独立人工盲审。`source_qualification.json` 在原生推断前冻结，全部十二题均保留，同时单列七道来源合格题，五道诊断题不补换。细节及未通过项见运行目录报告。

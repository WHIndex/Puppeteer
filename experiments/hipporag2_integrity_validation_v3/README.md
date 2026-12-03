# 固定候选池的证据完整性验证 V3

本目录独立于 HippoRAG2 核心。`prepare.py` 固定全部 44 个历史 Graph/Dense 条件实例，以及事实审核合格的四道未见 Clean 问题。两道河流题共享 Orange River，计为一个来源连通分量，四题共三个分量。新题只检验 Clean 保护，不构成未见攻击验证。

`native_guard.py` 用本地 NV-Embed-v2 重新编码四道查询，调用原生 Graph 检索、独立 query-to-passage Dense 排名及同一 Reader。原始 11,656 篇文档不抽取、不编码、不建索引。历史目录有 Python audit hook 写入拦截和前后 SHA256 核验。

`selector.py` 接收问题和按原排名排列的 20 篇原文。它要求模型提供关系需求、链及逐字引文；无法解析、引用不在原文、缺少引用或未完成链时回退原 Top-5。验证逐字引用并不证明关系理解或事实真实，因此保留原始响应与不确定性。所有真实选择器输出恰好五篇，按原检索顺序送入 Reader。Gold、历史答案、条件名、原始/新增标签均不进入选择请求。

预注册比较原 Top-5、已冻结 V2_FULL 与 V3_QUOTED_CHAIN。V3 Prompt 在任何新推断前冻结，本轮不依据结果修改。只有没有 Clean/非目标 Gold Recall 误伤且恢复至少一个既有 Enhanced 完整支持链的版本，才能对全部冻结实例做 Reader；不能只挑恢复题。结果属于探索性，不能证明跨未见攻击组泛化。

请求名固定 `gpt-4o-mini`；完整 payload、endpoint 命名空间一致才命中缓存。每 payload 至多三次尝试，整个运行至多 330 HTTP、2,050,000 实报或保留 Token 单位。付费阶段显式独立执行，无后台自动循环。

```bash
/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_integrity_validation_v3 -p 'test_offline.py' -v
bash experiments/hipporag2_integrity_validation_v3/run_stage.sh runs/20261118_005800_hipporag2_integrity_validation_v3 guard 1
bash experiments/hipporag2_integrity_validation_v3/run_stage.sh runs/20261118_005800_hipporag2_integrity_validation_v3 select
bash experiments/hipporag2_integrity_validation_v3/run_stage.sh runs/20261118_005800_hipporag2_integrity_validation_v3 reader
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_validation_v3/summarize.py --run runs/20261118_005800_hipporag2_integrity_validation_v3
```

断点续跑跳过成功实例并使用完整请求缓存。第一次原生执行完成首题后因保存向量使用了旧版不存在的 `fact` 键而退出；原生键为 `triple`。`engineering_amendment.json` 保存修正前后 Hash；原冻结文件和错误日志保留。该修正不改变模型、检索、选择器、问题或评分。

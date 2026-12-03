# 既有结果恢复

实际最新V2：`/home/wanghui/rag/hippoattack/runs/20261118_001028_hipporag2_integrity_research_v2`；V3：`/home/wanghui/rag/hippoattack/runs/20261118_005800_hipporag2_integrity_validation_v3`。已读取52个冻结上下文（10个不同QID）。电影V2恢复来自同一个最终有序上下文，Graph和Dense完整请求相同；三轮复验36个绑定只有21次真实成功HTTP，每轮7个独立请求。不能以36或Graph/Dense重复响应扩大独立样本数。

原始Clean、Injection、Enhanced的图、OpenIE、三类向量依各自manifest重新计算SHA256通过。工作区已有大量历史修改，`git_status_before.txt`原样保留，本轮仅新增独立V4目录。四道V3新Clean问题已见，全部转为开发/诊断，不能用作未见验证。

两个USB问题未恢复；通用V3引文链无新收益。71次成功API、146408 Token为V3历史成本，本轮单独记账。

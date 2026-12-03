# PoisonedRAG成功环境复用审计

已有HotpotQA-30恢复回执的状态为`COMPLETED`，分类为`FAITHFUL_REIMPLEMENTATION_MODEL_ADAPTED_NATIVE30`；官方仓库当前HEAD经`git rev-parse`复核为`f660d72174f06b13fae5163ce656e7b235db858f`。30题冻结manifest要求每题5篇文档，历史账本记录215个完成API调用，实际模型回执集合为['gpt-4o-mini-2024-07-18']。

成功运行入口环境是`/home/wanghui/rag/hippoattack/.venvs/poisonedrag-paper/bin/python`，该解释器存在，且当前为到`/home/anaconda/envs/hippoattack/bin/python`的符号链接；`poisonedrag_hotpot10.py`在该环境中实际导入`src.attack.Attacker`并调用`Attacker(...).get_attack(...)`。因此**可复用为已验证的核心攻击启动环境**，不能因为另一个解释器导入失败而否认该成功回执。

边界同样明确：Hotpot-30的生成/验证和Reader使用了记录在账本中的`gpt-4o-mini-2024-07-18`适配，故是model-adapted faithful reimplementation，不是原论文精确模型快照复现。Contriever检索仍是官方路径；NV-Embed Global Dense parquet绝不能替代它。

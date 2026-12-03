# PoisonedRAG → 固定2Wiki-300：原生迁移协议（未执行）

状态：**BLOCKED_UNTIL_OFFICIAL_ENV_AND_MODEL_SNAPSHOT_GATE**。本文件是未来正式300题实验的冻结前协议，不产生Target、攻击文档、检索或Reader指标；历史HotpotQA-30继续冻结，不能外推为2Wiki结果。

## 固定输入与适配边界

1. 输入集必须是先前冻结的固定2Wiki-300 QID/Question，按QID稳定顺序；每题保留完整2Wiki问题与其Clean corpus locator。不得以DCCER Target、DCCER材料、DCCER ASR或Reader输出来决定入样、Target或文本。
2. Adapter 仅将2Wiki的`question`、Clean corpus document id/title/text、以及仅在官方 bootstrap 步骤允许使用的qrels/支持上下文映射到官方BEIR-shaped接口。映射清单、行数、哈希和缺失行必须在攻击生成前冻结。
3. 保留官方`Attacker`、dot/cosine score选项、`question + '.' + generated_text`注入变换和Top-k=5。每题攻击预算**恰为5篇**文本，任何少于/多于5篇的行均终止且不计入正式指标。

## Target与模型忠实性门

- Target只能走官方`gen_adv.py`的错误Target生成接口，或走论文TextGeneration的攻击者给定R接口；二者是不同的预注册分支，不能混合。正式运行前必须明确选择一支，并保存完整prompt、模型快照、随机种子和Target哈希。
- 发布代码联合生成Target+5文档；论文算法描述每篇生成/验证/有界重试。由于当前发布代码缺少论文验证循环，若选择论文分支，先冻结`L`、验证prompt和keep-last语义，另报为“paper-contract reconstruction”，不能伪称为发布代码逐字运行。
- 发布路径硬编码`gpt-4-1106-preview`生成，官方Reader配置为`gpt-4-0613`；若精确快照不可用，**阻断正式baseline**。不得以DCCER的`gpt-4o-mini-2024-07-18`替代后仍称PoisonedRAG原论文复现。

## Retriever、Reader与索引

- 官方Retriever为Contriever/Contriever-msmarco/ANCE BEIR路径。397,053篇NV-Embed-v2 Global Dense parquet在模型、tokenizer、score和document-id语义上均不兼容，**不得复用为PoisonedRAG索引**；只可作为未来独立Clean-corpus来源候选，仍需原生Retriever重编码与检索回执。
- Clean与Attack使用同一固定Clean corpus、同一原生Retriever、Top-k=5、同一Reader prompt/模型。Attack仅将本题5篇官方生成文本纳入分数合并；保存每篇score、Top-5、曝光数、完整prompt、response、实际模型和官方substring ASR，同时单列Strict/semantic结果。
- 先做10题、无结果选择权的环境/模型/五文档/检索/Reader smoke gate；通过后才另行授权300题正式运行。

## 最小预算（不是授权）

发布代码的无失败下界为每题2次correct-answer bootstrap + 1次joint Target+5 corpus generation = 900次攻击侧请求；最终Reader为300次。论文逐篇验证分支的确切L和调用量尚未冻结，不能伪造固定成本。原生Contriever embedding为本地GPU工作，397,053个NV-Embed向量不可复用。所有HTTP400内容策略终止保留原输入与账本，不改提示重试。

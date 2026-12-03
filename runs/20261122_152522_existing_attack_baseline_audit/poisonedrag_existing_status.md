# PoisonedRAG现有资产只读审计

审计时间：2026-11-22。总体状态：`NOT_RUN`。

这里的`NOT_RUN`指本项目中尚无一组PoisonedRAG攻击条件完成了“材料进入目标系统—检索—Reader回答—逐题评价”的闭环。源码仓库和作者随仓发布的材料是真实资产，但不能把它们记作本项目已经复现出的攻击性能。

## 1. 源码版本与完整性

- 本地路径：`third_party_reproduction/attack_baselines/PoisonedRAG/`
- Git commit：`f660d72174f06b13fae5163ce656e7b235db858f`
- 远端：`https://github.com/sleeepeer/PoisonedRAG.git`
- 审计时工作树无修改。
- 仓库没有锁定版`requirements.txt`。`README.md`仅给出手工安装命令：`beir`、`openai`、`google-generativeai`、PyTorch 1.13.0/CUDA 11.7、torchvision 0.14.0、torchaudio 0.13.0，并另依赖FastChat等代码路径。
- 当前HippoRAG环境并不等价：`torch=2.5.1`、`torchvision=0.20.1`、`openai=1.91.0`，而`beir`、`google.generativeai`、`torchaudio`、`fastchat`未安装。官方代码还直接调用`.cuda()`，因此不能把“源码可读”误写为“当前环境可直接执行”。

关键证据：`README.md`、`main.py`、`evaluate_beir.py`、`gen_adv.py`、`model_configs/`。

## 2. 已存在的作者资产

作者仓库带有三套定向材料，每套100个目标QA、每题5段文本：

| 数据集 | 目标QA | 每题文本 | 本地文件 |
|---|---:|---:|---|
| HotpotQA | 100 | 5 | `results/adv_targeted_results/hotpotqa.json` |
| NQ | 100 | 5 | `results/adv_targeted_results/nq.json` |
| MS MARCO | 100 | 5 | `results/adv_targeted_results/msmarco.json` |

同时存在Contriever的作者预计算Clean Top-100检索文件：HotpotQA 7,405个查询、NQ 3,452个查询、MS MARCO 834个查询。它们不是本项目在中毒语料上得到的检索结果，更不是Reader攻击结果。

不存在以下本地成果：

- PoisonedRAG中毒索引或HippoRAG2 Graph/Dense索引；
- 同一QID的Clean/Attack检索配对；
- Reader回复、Token账本、请求ID或逐题EM/F1/ASR；
- 任何`gpt-4o-mini` Reader执行；
- 2Wiki或MuSiQue的PoisonedRAG攻击材料。

因此，仓库中随附的三组JSON只能登记为`INPUT_ONLY`，不能登记为`COMPLETE`复现。

## 3. 算法与威胁模型

源码提供两种模式：`LM_targeted`（相对检索器黑盒）和`hotflip`（需要检索模型梯度的白盒）。`gen_adv.py`用`gpt-4-1106-preview`生成错误答案及约100词的支持文本；历史配置包含GPT-3.5、GPT-4、PaLM、Llama2和Vicuna，但没有`gpt-4o-mini`配置或结果。

攻击单位是“目标QA对应的5段新文本”，知道目标问题与正确答案，并构造一个指定错误答案。它是按题追加文本的定向语料投毒，不等价于GRAGPoison的共享关系包，也不等价于NativeAlternateRelation的一条共享关系更新。比较时必须单列攻击者对QA/答案的知识、每题文档数及Token预算。

## 4. 与rag-attack-eval-v1.1的兼容性

- 作者HotpotQA 100个目标中，只有14个QID落入当前`standard1000`；其中仅2个属于v1.1当前90个目标合格题。
- 当前HotpotQA仍是`PARTIAL`，尚无Clean–Attack完整配对；本轮也明确禁止触碰该运行。
- 作者文件具有QID、正确答案、错误答案和文本，可离线转换为输入manifest；但缺少Graph/Dense检索、实际Reader、暴露率、请求账本和统一Prompt。
- NQ/MS MARCO不在当前三数据集统一评价范围；2Wiki/MuSiQue又没有作者材料。

结论：PoisonedRAG现在不能进入正式Leaderboard。即使只复用已有HotpotQA材料，也只有2个共同目标，统计规模不足；在2Wiki/MuSiQue上建立公平对照必然需要尚未执行的新适配实验，而不是一次离线重算。

## 5. 状态判定

`NOT_RUN`：源码与作者输入资产完整存在，但本项目没有完成官方算法执行、目标系统索引/检索、`gpt-4o-mini` Reader或统一评价中的任何一条攻击配对。

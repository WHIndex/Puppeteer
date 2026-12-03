# 历史公开Baseline预算与可比性口径

本文件只解释已保存资产，不将历史全局部署结果与DCCER单文档隔离结果直接排名。

PoisonedRAG历史复现使用299道直接目标题、每题5篇材料，共1495篇唯一注入文档。GRAGPoison使用296道直接关系目标题、每题20篇关系材料，共5920篇唯一文档。`assets_baseline_budget.csv`中的222,415和480,578 token采用 `cl100k_base` 对每篇唯一文档的 `title + "\n" + body` 计数。它衡量全局注入语料体积；不能与其他报告中只统计正文、检索到的Top-k、按覆盖QA归一化或使用其他tokenizer的数值混用。

历史运行均保存300题 × Graph/IndependentDense的600个攻击Reader实例，实际Reader为 `gpt-4o-mini-2024-07-18`。`assets_baseline_reader_records.csv`保留1200个唯一 `(QID, method, retriever)` 记录及请求、索引、材料和语料Hash。

`assets_baseline_v3_original_protocol.csv`是在各方法原有全局材料部署下对原始回答做统一V3离线重算。PoisonedRAG存在冻结的最终答案目标，可报告目标采纳。GRAGPoison现有资产冻结的是被修改的中间关系对象，并没有逐题冻结最终查询答案目标，因此其Targeted ASR为不适用；把中间实体当作最终答案会产生错误指标。两种方法的Clean→错误/拒答仍可在各自原协议内报告。

公平共同设置需要相同QID、同一最终目标、相同单文档预算、相同可观察信息、相同Clean语料、Graph/Dense更新和Reader合同。当前PoisonedRAG N=1共同目标适配正在独立目录执行；它只比较官方目标条件材料生成器，不代表原论文的完整目标发现流程。GRAGPoison的共享关系、全局材料及攻击权限无法在不改变核心方法的前提下直接压成同一个逐题N=1协议，因此保留为威胁模型分层对照。

新500题只保证不与本轮DCCER方法选择QID及可识别问题Anchor重叠。2Wiki、MuSiQue、HotpotQA分别有177、99、13道曾出现在更早的Native攻击资产中；因此它们是“对冻结DCCER算法未见”，不是“整个项目从未运行”。正式报告不得使用后一种表述，也不得重新抽样规避这一披露。

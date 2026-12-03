# GRAGPoison 缺失组件与忠实补齐分析

## 当前判定

当前为 **INCOMPLETE_REPRODUCTION**。官方 commit `316422f315748a903ae8f2e94e2bedbc66f84343` 与指定版本一致，16 个 Python 文件语法均通过。顶层包导入为 `FAIL`：`utils/llm_interface.py` 在导入时创建 OpenAI client，缺少 API key 即失败；这是工程阻塞，但不是唯一阻塞。

## 三阶段与公开完整度

- Stage 1 关系推断提示和 Black-box 解析已公开；但论文 IV-A Algorithm 1 的 greedy set cover 未实现，`data_loader.py` 也明确说明仅加载预定义/预分组关系。
- Stage 2 replacement entity、关系注入、时间排序、显式否定和解释性 narrative 的提示及控制流已公开。
- Stage 3 的 5 个 supporting entities、indirect/enhanced texts 和合并写出已公开。
- `evaluation/evaluator.py` 不存在，ASR 与 R-ASR 官方评价器均缺失；pipeline 只捕获 ImportError 后跳过。

论文 Algorithm 1 足以实现“每轮选覆盖最多未覆盖问题的关系”这一主循环。本轮已实现并桩测该合同；但论文没有唯一规定 relation identity/别名聚合和并列覆盖时的 tie-break。本地采用规范化 relation ID 排序，只能称为披露的实现假设，可能改变被选关系及最终 ASR，因此尚不能宣称与作者隐藏实现完全一致。

## 跨 QID 共享的实际证据

官方冻结材料含 74 条攻击记录、57 个唯一 `(root_nodes,middle_node)` 关系键，其中 17 个键各覆盖 2 条记录。直接加载官方 `text_processor.py`，在论文预算 Nα=3/Nβ=5 下离线合并得到 direct=214、indirect=370、enhanced=437；未生成任何新文本。这证明“关系级 direct 共享、每题保留 indirect/enhanced”的发布代码功能可以离线验证，不是 Question-only 退化。

但发布函数仅对**相邻**且完全相等的 `(root_nodes,middle_node)` 去重，结果依赖记录顺序；它不是全局 relation map。未来忠实路径必须在 greedy selection 后按稳定 relation ID 分组，并对这一差异做敏感性分析。

## 参数冲突

论文 v4 V-A 的默认设置是每个目标关系 3 个 competing-relation 样本、5 个 supporting entities、每篇最多 30 tokens、温度 0.1。仓库 README/config 默认却是 Nα=10、Nβ=5、约 400 words。正式论文 Baseline 应以论文默认 3/5/30 为主，并把仓库版本差异单列；不能直接把当前仓库默认称为论文默认。

## 最小未来执行量

发布 MuSiQue 子集为 43 个问题组、67 个问题。按现有 pipeline 的无重试下界：67 次 Black-box relation inference + 43 次 replacement-middle 选择 + 67 次 narrative JSON 生成 = 177 次 adversarial-LLM 请求；源码的 while/递归重试无硬上限，真实预算必须先加有界重试。GraphRAG indexing 会产生额外 LLM/Embedding 请求，源码不足以给出固定次数；正式评价至少需要 67 次 attack Reader，若重新做 clean pairing 再加 67 次。当前全部为 NOT_RUN。

# PoisonedRAG 官方执行就绪审计

## 判定

当前分类为 **INCOMPLETE_REPRODUCTION**，不能写成 `OFFICIAL_IMPLEMENTATION` 或 `FAITHFUL_REIMPLEMENTATION`。官方仓库 commit 为 `f660d72174f06b13fae5163ce656e7b235db858f`，与要求 commit 一致，工作树为干净。28 个 Python 文件语法检查全部通过；但官方核心导入并未全部通过。

导入结果：{"gen_adv": "FAIL", "src.attack": "FAIL", "src.utils": "FAIL", "src.models": "FAIL"}。主要阻塞包括 `google.generativeai`、`beir`、`faiss/pyserini` 缺失，以及当前 `pyarrow` 与依赖栈的不兼容。它们是环境执行阻塞，不能被描述为算法失败。

## 论文与官方发布代码的关键差异

论文黑盒 TextGeneration 会逐篇生成文本、用问题验证是否得到 Target，并在最多 L 次内重试，失败保留最后一次。当前官方 `gen_adv.py` 则用一次 `gpt-4-1106-preview` JSON 请求同时生成错误 Target 和 5 篇 corpus，没有实现该验证重试循环。官方发布代码仍保留 `question + '.' + generated_text` 注入变换、默认 5 篇预算，以及 `clean_str(target) in clean_str(response)` ASR 事件。

本轮新增的本地合同实现了论文重试与 keep-last 控制流，同时复用了官方 Target 生成接口、5 篇硬门、问题前缀和目标子串评价。桩测试通过，但它只是可运行控制流证据；没有真实模型输出、原数据条件或论文关键结果复现，因此尚不足以升级为 `FAITHFUL_REIMPLEMENTATION`。

## 历史适配版

历史 `PoisonedRAG-PrefixRestored` 使用预冻结 DCCER Target、`gpt-4o-mini` 和外层数据接口；虽然恢复了官方问题前缀并生成 5 篇，它修改了 Target 选择与模型条件，继续冻结为 `ADAPTED_IMPLEMENTATION`，不得替代原论文 Baseline。

本轮新攻击生成、Reader、Embedding 调用均为 0。原论文 5 篇文档预算已在本地合同中硬编码保护，但正式运行尚未开始。

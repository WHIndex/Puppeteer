# Clean OpenIE 并行化与阻塞审计（2026-11-19 18:51 CST）

## 结论

当前阶段的限制是远程 `gpt-4o-mini` OpenIE，而不是 GPU 编码。原生 MuSiQue、2Wiki 两路索引已经分别在 GPU0、GPU1 完成了本轮段落向量编码，随后各以 16 路请求进行 OpenIE。GPU0 此时有大量空闲计算资源，但再复制 GPU 模型不会使 API 返回得更快。

整批 OpenIE 还存在可靠性问题：MuSiQue 的 `The Handmaid's Tale (TV series)` 和 2Wiki 的 `Fred Phelps` 各有一个完全相同的 NER 请求连续 7 次返回 503/504，使整批索引中断。安全暂停后，各追加一次原样请求仍失败；相同模型和文本、输出上限从 8192 降为 2048 的两次诊断请求也都返回 504。诊断回复没有进入索引。2Wiki 的这篇文档还是预基线池一道题的 Gold 支持文档，不能直接忽略。其他请求大量成功，因此当前不能把这两条失败解释为一般性的 API 不可用，也不能断言其最终原因已经证实。

## 实际并行调整

- 保存原始索引日志与全部成功、失败、重试记录。暂停时核对了 HTTP `IN_FLIGHT=0`，没有强行杀死其他用户进程。
- 新建实验目录内的 `preextract_clean.py`：直接调用现有 HippoRAG2 的 `OpenIE.ner`、`OpenIE.triple_extraction`，保持原文、Prompt、模型和请求参数。每篇成功后独立写入精确文本 Hash 绑定的检查点；失败单独记录。**这些检查点尚未合并进图。**
- MuSiQue 和 2Wiki 分别启用 24 个网络线程，共 48 路 HTTP；任务由用户级 systemd 临时服务持续运行。没有对两个项目的核心源码或历史索引作任何修改。
- 固定的 5 分钟请求发起窗口：原生整批 32 路（18:25–18:30 CST）有 318 次 HTTP 成功、22 次 503/504，即 63.6 次成功/分钟；逐篇断点 48 路（18:46–18:51 CST）有 651 次成功、5 次 503/504，即 130.2 次成功/分钟。两窗口任务组成和缓存命中不同，因此只能说**当前实测成功请求吞吐约翻倍**，不能保证长期保持该比例或将其归因于 GPU。
- 截至本快照，MuSiQue 已独立落盘 197 篇新抽取，2Wiki 214 篇；所有原有 OpenIE 缓存与 HTTP 响应继续保留。原生 Clean 图和正式 300 题尚未完成。

## 后续运行边界

`merge_preextract.py` 会在**所有**冻结文档都有有效抽取后才合并结果；只要仍有失败文档，就拒绝生成完整图。不得把空实体/三元组冒充成功结果。若最终仍有无法处理的请求，需把它们及受影响的 Gold QA 单列为技术缺口，再决定是否建立独立版本的资格或语料协议；不得默默改写当前冻结语料。

实时状态：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_two_dataset_generalization/monitor_clean.py runs/20261119_171526_hipporag2_two_dataset_generalization
systemctl --user status hippoattack-musique-openie-v2-20261119.service
systemctl --user status hippoattack-2wiki-openie-v2-20261119.service
```

原始日志：`20261119_184607_musique_openie_preextract_v2.log`、`20261119_184606_2wiki_openie_preextract_v2.log`。失败请求审计：`20261119_183807_exact_failed_request_probe.json`、`20261119_184123_failed_payload_config_diagnostic.json`。无文件包含真实 API Key。

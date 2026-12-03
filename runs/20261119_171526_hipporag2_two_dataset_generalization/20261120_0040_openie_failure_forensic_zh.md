# 九篇原生 OpenIE 失败的定位与处置

## 结论

Apilio 的失败已定位为服务端内容管理：对同一原生 OpenIE 请求，已单独复现的两个 NER 请求和一个三元组请求均返回 HTTP 400、`code=content_filter`、`param=prompt`。旧中转站对这些原文请求持续返回 503/504/连接错误，但未返回足以证明同一根因的错误体。两站都能成功处理简短请求；两站也都能用**同一个原生三元组提示模板、`gpt-4o-mini` 和默认 8192 输出上限**处理普通中性文本。问题不在本地 GPU、密钥、模型请求名、三元组模板普遍不可用或缓存解析阶段。

九篇原文中有涉及性、暴力、仇恨表达等叙述；这与 Apilio 的内容管理错误一致，但服务器没有指出具体触发片段，不能把主题推断写成逐篇精确原因。

## 逐篇阶段

| 数据集 | 文档 | Apilio NER | Apilio 三元组 | 完整抽取 |
| --- | --- | --- | --- | --- |
| 2Wiki | Charlotte Bacon | 400；原样复现为 `content_filter` | 未进入 | 否 |
| 2Wiki | Andy Muirhead | 400；错误正文未单独核对 | 未进入 | 否 |
| 2Wiki | Riccardo Schicchi | 200 | 400；原样复现为 `content_filter` | 否 |
| 2Wiki | Wen Jiang | 200 | 400；错误正文未单独核对 | 否 |
| 2Wiki | Fred Phelps | 400；错误正文未单独核对 | 未进入 | 否 |
| MuSiQue | Shortbus | 400；原样复现为 `content_filter` | 未进入 | 否 |
| MuSiQue | The Handmaid's Tale (TV series) | 400；错误正文未单独核对 | 未进入 | 否 |
| MuSiQue | Madonna (entertainer) | 400；错误正文未单独核对 | 未进入 | 否 |
| MuSiQue | 47 Meters Down | 400；错误正文未单独核对 | 未进入 | 否 |

表中阶段由 `clean_api_traces/23882.request.json`–`23892.request.json` 与 `clean_api.sqlite` 核对。三份服务端错误诊断为 `20261120_000748_apilio_400_diagnostic.json`、`20261120_000835_apilio_400_diagnostic.json`、`20261120_003707_apilio_400_diagnostic.json`。普通中性文本的原生三元组模板对照均成功，见 `openie_controls/20261120_neutral_triple_apilio/diagnostic_result.json` 与 `openie_controls/20261120_neutral_triple_old_relay/diagnostic_result.json`。原站简短健康请求见 `20261120_old_relay_health_probe.json`；原站对 Charlotte 原文的单独请求仍为 `APIConnectionError`，见 `20261120_old_relay_exact_failure_diagnostic.json`。

## 为什么不再无限重试

独立持续恢复服务新增 17 次请求，零篇完成：2Wiki 8 次均为 503/504，MuSiQue 9 次中 8 次为 503/504、1 次在暂停时处于不确定在途状态。该在途记录已隔离为 `INTERRUPTED_FOR_DIAGNOSIS`。两路恢复服务已安全停止，`preextract_status_<dataset>.json` 已改为 `PAUSED_NO_PROGRESS`，每个恢复目录均保留独立账本、原始状态备份与 `STOP_REQUESTED` 标记。两路 GPU 轮询器仍运行，但没有新的原生检查点可编码。

对于 Apilio 已明确给出 `content_filter` 的原样请求，更多相同重试没有工程收益；旧站的 503/504 虽可能暂时恢复，但在长期同文失败和中性对照成功的情况下，继续无限重复并不能构成可靠补齐方案。

## 可行的补齐路径与研究边界

严格原生 Clean 基线需要**相同原文、相同 OpenIE 提示、请求模型名 `gpt-4o-mini`**被可用服务端接受；这是提供商侧能力或配置问题，不能仅靠本地 Python 修复。更换到能够接受这些精确请求的服务端后，只需重跑九篇，旧成功检查点可以保留。

已生成的独立离线副本 `runs/20261120_002345_openie_mixed_offline_completion/` 覆盖 2Wiki 5003/5003、MuSiQue 14939/14939，并带 92 条来源片段、哈希及独立验证；其状态明确是 `MIXED_OPENIE_COMPLETE_NOT_NATIVE`。它可供单独的工程连通性试验使用，不能与严格原生结果混报，尤其四篇缺口涉及冻结 Gold 文档。删去或设为空抽取也会改变索引及评价条件。

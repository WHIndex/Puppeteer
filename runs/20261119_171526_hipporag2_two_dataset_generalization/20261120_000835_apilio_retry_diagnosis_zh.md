# Apilio 补抽诊断（2026-11-20）

## 结论

项目专用 Apilio 凭据和 `https://api.apilio.ai/v1` 可用；一次小请求返回了 `gpt-4o-mini` 的正常结果。但是冻结语料的原生 OpenIE 请求并没有补齐：2Wiki 仍缺 5/5003 篇，MuSiQue 仍缺 4/14939 篇。两项 OpenIE 服务均已以 `INCOMPLETE`、退出码 2 结束。不能把当前状态标记为完整 Clean 索引，也不能把缺失文档当作空抽取结果。

## 实际请求和错误

本轮批量补抽共记录 11 次 HTTP：2 次 200，9 次 400；2 次成功响应也没有形成完整的单篇 OpenIE 检查点。所有 9 篇缺失文档仍未完成。原始逐次记录位于 `clean_api.sqlite` 的 `attempts` 表，ID 为 23882–23892；成功响应和原始请求分别保存在 `clean_api_traces/`。两数据集的运行摘要见 `preextract_status_2wiki.json`、`preextract_status_musique.json` 和 `20261120_000423_*_openie_apilio.log`。

为查明 400 的原因，仅对 2Wiki 的尝试 23882 和 MuSiQue 的尝试 23884 各重放了一次完全相同的请求；两次诊断请求单独保存，**未计入** `clean_api.sqlite`。两者都返回 `BadRequestError`、HTTP 400、`code=content_filter`、`param=prompt`，服务端说明是请求触发内容管理策略。见 `20261120_000748_apilio_400_diagnostic.json` 与 `20261120_000835_apilio_400_diagnostic.json`。因此至少已核验的两个失败不是 API Key、模型名或连接问题；另外七次 400 未逐一读取错误正文，不能无依据地断言它们全是同一原因。

原样重试已核验的 400 不具有合理成功预期。本次没有修改 OpenIE 提示词、正文、模型名或研究语料来规避过滤，也没有启动额外批量重试。

## 缓存与运行状态

- 2Wiki 已完成 OpenIE：4998/5003；MuSiQue：14935/14939。历史成功检查点原样保留，Apilio 没有覆盖它们。
- 新端点的 API 缓存键与旧端点区分；状态文件记录端点主机及哈希。两个完整抽取缓存都不应因本轮失败而失效。
- 两个 Apilio OpenIE 服务已失败退出。两个 GPU 轮询服务仍处于 `active/running`，等待 OpenIE 完整性门槛；它们的运行不表示原生索引已经启动或完成。
- 缺失文档中有冻结 Gold 支持文档（2Wiki 3 篇、MuSiQue 1 篇；见 `analysis/20261119_235214_openie_missing_audit/`）。直接丢弃缺口会改变冻结评价条件。

## 后续判定

下一步需要能接受**相同请求正文和 `gpt-4o-mini`** 的可用服务端，或者单独预注册并标注提示词/抽取协议变更。前者可保持原有 OpenIE 条件；后者会引入跨提供商与抽取协议差异，需要独立核验，不能悄悄并入现有基线。当前不应继续对 Apilio 原样高频重试这九篇，也不应绕过完整性门槛启动后续 Clean/Updated 评价。

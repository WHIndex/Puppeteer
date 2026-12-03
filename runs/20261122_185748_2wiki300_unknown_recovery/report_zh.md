# 2Wiki-300 UNKNOWN恢复执行报告

更新时间：2026-11-22T19:38:27.439163+08:00

## 当前结论

- 原始UNKNOWN：174条attempt，涉及174个唯一逻辑任务。
- 本地可验证缓存恢复：0；旧UNKNOWN均无HTTP状态、Provider Request ID和完整响应文件。
- 已建立受控重提attempt：46；成功：43；仍未恢复：133。
- 新恢复attempt无HTTP UNKNOWN：0；终态成功率：0.9772727272727273。
- 成功恢复请求平均耗时：35.79674418604651秒；Prompt/Completion tokens：11544/14194。
- 旧请求是否已由供应商处理无法确认，因此所有重提均明确标记潜在重复计费风险。

## 材料进度

- PoisonedRAG：81/299道QA，405/1495份文档；UNKNOWN=0。
- GRAGPoison：解析1/115（永久解析不匹配0），目标关系1/110，材料记录0/115，组材料0/110。
- OpenIE：PoisonedRAG完成文档55；GRAGPoison完成文档0。

## 执行约束

恢复沿用直连SSE、`trust_env=False`、禁用keep-alive、`gpt-4o-mini`和原冻结Prompt。原attempt不修改；新attempt通过`retry_of_attempt_id`连接到同一逻辑任务。GPU调度器和1800条评价矩阵保持不变，部分材料不会进入正式索引。

Native G6当前状态为`FAILED`，已使用重试3/2；其OOM后被改写的准备态OpenIE已由冻结输入确定性恢复，等待GPU连续两轮满足35 GiB安全门后再执行。

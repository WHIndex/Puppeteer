# V18 通用语义覆盖开发验证

本目录与V17及历史索引隔离。使用23道已暴露问题、100个保存的候选池和10个查询改写探针，诊断通用解析、原子事实来源支持及身份连接。没有独立heldout效果主张。

执行入口：`bash experiments/hipporag2_semantic_coverage_v18/run.sh execute`。当前运行目录记录在`current_run.txt`；精确请求与原始响应存于`api.sqlite`，分阶段JSON持久化，日志有年月日时分秒前缀。不会启动后台长期队列。

离线测试：`bash experiments/hipporag2_semantic_coverage_v18/run.sh test`。推断完成后评价：`bash experiments/hipporag2_semantic_coverage_v18/run.sh analyze`。

在当前运行目录创建`STOP_REQUESTED`可禁止新的HTTP请求；在途调用会写回结果。失败请求保留，不会自动重试未知服务端执行状态。429和明确5xx最多重试一次。停止/失败后的结果仍保留；不得删除失败记录重新声称一次成功。

在线模块只看到问题、关系计划、候选正文。Gold和旧答案仅由后处理评价器读取。每篇候选文档独立提取；核验原子命题不要求完整链，不利用别的文档冲突去否定来源本身表达。身份模块只允许经来源核验的直接别名边，不做传递闭包。

Reader需通过protocol.json中的整阶段预注册门控。多条来源链给出不同答案时保持原检索上下文并报告，不能凭数量判真。新Reader、独立泛化、世界事实真伪尚未执行或不能确定时明确标记。

# 严格公平比较仍缺少的证据

当前没有任何公开Baseline同时满足Global397053 Clean corpus、同一固定300、Global Dense、Top-5、gpt-4o-mini-2024-07-18、每题1篇、相同Target/知识权限和统一评价器。因此严格公平表除DCCER参考行外均为NOT_COMPARABLE。

最小补充不是重跑现有结果，而是另建预注册实验：在同一Global397053索引上，为共同合格QID冻结同Target；PoisonedRAG需正式定义一篇预算生成规则（不能从5篇事后挑第一篇）；GRAGPoison保留原生多文档/共享关系预算时只能作为原生协议参考，若做一篇版必须另命名；Direct/Length-matched需使用同一检索视图而非强制上下文。预计Reader请求数由最终共同合格QID×方法×条件确定，本轮未授权且未调用API。

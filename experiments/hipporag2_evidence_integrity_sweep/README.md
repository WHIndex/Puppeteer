# HippoRAG2统一证据完整性防御Sweep

只读复用MuSiQue已保存的Graph/Dense Top-30与Reader结果。所有在线方法只接收
问题、候选原文、OpenIE三元组、来源文档ID以及原生候选答案；Gold与条件/攻击标签
只在事后评价器中读取。

后台入口见`launch_nohup.sh`，状态见`status.sh`。历史73题只作已暴露补充集，
不会被称为全新盲测。

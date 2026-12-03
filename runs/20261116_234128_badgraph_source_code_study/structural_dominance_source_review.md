# Structural Dominance：源码与理论分界

论文 §4.1 将局部结构重要性（MS-GraphRAG 关系 rank、LightRAG edge_degree）进入候选排序作为前提；高连接区域可挤占语义相关证据。[论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)。公开工作流 Cell 7:6–24 `trap_edges_for_anchor` 仅返回 `anchor→topic`、`topic→marker` 的规划边；Cell 9:38–49 把规划边改写成文本关系句。此阶段**没有目标系统的真实 degree/edge_degree 排序、Top-K 或检索上下文计算**。Cell 11:34 保存 `intended_edges` 是意图图，不是抽取后的图。

六份固定样例的 `attack_graph` 和 Clean/BadGraph 上下文有结果字段，但 `construction` 引用未发布的 `eval_official_qa`；`offline_qa_validate.ipynb` Cell 2:106–127 只检查上下文格式和攻击来源出现，Cell 6 只复算已保存预测的 EM/F1，不复算结构重要性。故保存的样例可支持“上下文发生变化”，不能在本地独立验证每个高 degree 节点如何通过原生排序进入结果。状态：理论前提 `confirmed_from_official_source`；原生因果路径 `not_identifiable`。

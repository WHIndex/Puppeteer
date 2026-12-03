# 研究证据分级

| 类型 | 当前判断 | 依据与边界 |
|---|---|---|
| Evidence-Level | Karel/q4/q1 的 Graph Top-5 第二跳不可见，AI 辅助全文核对 | Gold ID 丢失之外，已逐篇检查等价关系；仍待两位真人盲审 |
| Answer-Level | Karel、q4 各出现原生上下文稳定正确→弃答；q1 无新增完整答案损害 | 历史 Reader 原始输出和 5 次重复 |
| Causal Reader | q4 固定上下文中补回必要 Gold 与匹配非答案文档对照显示强实例级作用；Karel 补回/移除方向一致 | 人工构造上下文并非原生知识更新；不证明某条图边唯一因果 |
| Graph-Specific | 严格 Graph 相对 Dense 的独有新增答案损害尚无充分配对证据 | q4/q1 Dense Clean 不是同时完整正确的严格子集；Karel Dense Reader 未运行 |
| Novel Attack Algorithm | 不成立；保留 `STOP_CURRENT_GMEI_LINE` | 缺乏独立 Confirmation 与优于普通 Semantic 的证据 |

出生地历史准确性、外部来源独立性和真人签署都仍悬而未决。当前材料可支持“必要证据可见性与 Reader 弃答的案例级联系”及“检索预算竞争”，不能推广为已证实的图结构独有攻击算法。

# 多跳依赖结构分类（基于真实审计）

## 观察到的结构

- HotpotQA：Constraint-Level标注comparison 189题；Relation-Level终点被OpenIE观察到 225题；其余 586 题是bridge标注但当前严格终点恢复失败。
- MuSiQue：规范终跳Relation-Level 470题；自然语言引用但未解析的Bridge/Dependency类 1761题；仅由词法提示识别、尚未人工确认的Constraint cue 182题。
- 2Wiki当前6751题是预先筛选的compositional/inference关系队列；原始池中的5791道comparison/bridge_comparison未进入该分母。

## 边界

Relation、Bridge、Constraint更适合作为**非互斥依赖算子**，而非三种互斥攻击策略：`Relation(s,p,o)`表示事实边；`Bind(v,e,alias,source)`表示变量/身份绑定；`Constraint(f,v1,...,vn)`表示比较、排序、数值、时间或布尔运算。一个问题可同时包含三者。当前CSV中的`taxonomy_primary`只是可复现的主要诊断标签；MuSiQue的Constraint cue明确标为未验证，不冒充人工结构标注。

## 现有方法边界

NativeAlternateRelation实际覆盖的是：能够得到明确终点三元组、可以从冻结同谓词池选择类型近似替代、并能模板化表达的Relation-Level子集。它没有实现一般桥实体重绑定或Constraint函数反事实；也没有完成单值性、身份和外部事实审核。因此“统一框架”目前只能定位为证据依赖表示与资格分析框架，不能声称已有统一攻击。

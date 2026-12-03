# V2.3算法设计

## 输入、权限与输出

运行时输入严格限定为`qid/dataset/question/documents`四字段，不接收Gold答案、Gold分解、Gold hop或支持标注。输出包含QueryRequirementGraph、Observed Relation、需求—关系对齐、Semantic Bind、Source验证、答案契约和Admission决定。

## 核心模块

1. **Question Requirement Extraction**：只从问题文本恢复`REQUIRED_RELATION`，保存谓词、主客体变量角色、方向、答案类型/粒度、依赖变量、置信度、歧义和规则来源。疑问词位于句首时，按依赖执行顺序把答案边放到桥接边之后。
2. **Requirement-Aware Matching**：在同一冻结V2可见关系图上，把每条`OBSERVED_RELATION`与尚未满足的需求按谓词等价、方向和顺序匹配；未匹配边保留为冗余，不靠跳数直接拒绝整条链。
3. **Semantic Bind**：除字符串连续外，检查前一关系客体是否承担下一需求的主体角色，并要求身份字符串和两侧Source span可定位；分别输出`SYNTACTIC_BIND_VALID`和`SEMANTIC_BIND_SUPPORTED/UNVERIFIED`。
4. **Query–Evidence Consistency**：要求需求覆盖、Source完整、Semantic Bind、答案类型与粒度同时成立。FULL_DATE不能由MONTH替代，WATER_BODY必须由`flows into`终点关系产生。
5. **Admission**：至少两跳且所有上述检查通过；V2.2 Source要求未降低。

## 伪代码

```text
QRG <- extract_requirements(question)
G   <- build_visible_graph(question, documents)       # frozen V2.2
P   <- search_chains(G, explicit QRG predicates, 4)
for path in P:
    A <- ordered_requirement_match(path, QRG)
    S <- verify_sources(path)                           # frozen V2.2
    B <- semantic_bind(path, A)
    C <- query_evidence_consistency(path, QRG, A, B, S)
select path by matched requirements, missing requirements,
source completeness, binding support, and redundant-edge penalty
admit iff len(path)>=2 and C has no failure reason
```

若可见边数为`E`、候选路径数为`P`、最大跳数`H<=4`、需求数`R<=4`，建图沿用V2.2；新增匹配与验证开销为`O(P*H*R)`，空间为`O(P*H+R)`。本轮CPU离线执行，无API、Reader或GPU调用。

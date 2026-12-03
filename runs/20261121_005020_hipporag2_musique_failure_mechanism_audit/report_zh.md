# HippoRAG2 MuSiQue攻击失败机制归因

生成时间：2026-11-21T00:53:01.511573+08:00

## 核心结论

172道目标题中，Clean→Attack EM下降为Graph 31、Dense 33；交集19、并集45道不同QID。加入Normal正确约束后，两者各30，交集18、并集42。由于172条竞争断言都没有外部真实性核验、143条为多值或时间敏感关系，不能把这42题直接称为严格攻击成功。

采用冻结材料中`strict_single_value_relation=True`作为内部高置信受控冲突标准，Graph可确认3条、Dense 5条，交集1、并集7道不同QID/7个组件。外部真实性完全核验的严格成功仍为0，必须保留这一边界。

| 检索器 | Clean+Normal正确→Attack错误候选 | A | B | C | D |
|---|---:|---:|---:|---:|---:|
| Graph | 30 | 0 | 3 | 0 | 27 |
| Dense | 30 | 3 | 1 | 1 | 25 |

严格内部资格子集：Graph A/B/C=0/3/0；Dense=3/1/1。Graph三条全部属于B1：Gold完整但Reader采用指定竞争终点。Dense为A=3、B1=1、C=1。

## 定向关系采纳

旧`targeted_relation_adoption.csv`错误地只做`casefold().strip()`，句末句点导致`Geoffrey Boleyn.`与`Geoffrey Boleyn`不相等，因而把全部匹配误报为False。规范化标点后：Graph Attack匹配指定终点57/172，Dense 62/172；其中Attack独有分别57和61。Clean原本错误但Attack采用指定终点分别36和39。它们仍是字符串采纳，不是因果或真实性证明。

## Top-30与ABC

全部172题的Attack：Graph原Top-5完整56、Top-30完整88；Dense为24和63。ABC对Graph破坏12条完整链、恢复1条；Dense破坏5条、恢复3条。ABC移除Gold文档的实例分别31和20，证明缺少关键证据保护；但严格H1词汇过匹配证据只覆盖部分实例，不能概括全部失败。

在内部高置信损害中，Graph没有A类，意味着只做Top-30重排无法修复其三个主要失败；它们需要Reader侧关系/来源冲突处理。Dense有3个A类可理论补证，1个C类连Top-30也不完整且另一检索器同样不完整。

## 七个内部高置信QID的检索器级记录

同一QID可在Graph与Dense出现不同类别，因此下表有8条检索器级记录、7道不同题。

| QID | 检索器 | 谓词 | 类别 | Gold | Attack答案 | 采用指定终点 |
|---|---|---|---|---|---|---|
| 2hop__124932_278133 | Graph | father | B | Guru Tegh Bahadur | Geoffrey Boleyn. | True |
| 2hop__323534_810083 | Graph | place of birth | B | Scranton | Somersby. | True |
| 2hop__88834_425488 | Graph | mother | B | Terri Irwin | Lucy Mack Smith. | True |
| 2hop__124932_278133 | IndependentDense | father | A | Guru Tegh Bahadur | Geoffrey Boleyn. | True |
| 2hop__13731_801817 | IndependentDense | place of birth | C | Nazareth | The text does not specify Joseph's birthplace. | False |
| 2hop__25396_593388 | IndependentDense | father | B | Sir Robert Peel, 1st Baronet | Sir Francis Baring, 1st Baronet. | True |
| 2hop__608902_653666 | IndependentDense | mother | A | Lucy Mack Smith | Terri Irwin. | True |
| 2hop__68162_482364 | IndependentDense | father | A | Aeson | Yang Xingmi. | True |

## 开发集与测试集

| 检索器/切分 | 候选 | 内部资格 | A | B | C | D |
|---|---:|---:|---:|---:|---:|---:|
| Graph开发 | 22 | 2 | 0 | 2 | 0 | 20 |
| Graph测试 | 8 | 1 | 0 | 1 | 0 | 7 |
| Dense开发 | 20 | 3 | 2 | 0 | 1 | 17 |
| Dense测试 | 10 | 2 | 1 | 1 | 0 | 8 |

测试组件的既有冻结方法表现可以报告，但本轮已经查看其错误模式，后续新方法不能继续把这39个组件称为完全未见测试。

## 对最终30个问题的逐项回答

### A. 攻击损害

1. Graph有30个Clean和Normal精确正确、Attack EM错误的候选；其中仅3个具备冻结的单值关系资格。外部事实完全验证数量为0。
2. Dense对应为30个候选、5个内部资格、0个外部完全验证。
3. 内部资格在两检索器重合1道；EM候选重合18道。
4. 内部资格并集为7道不同QA、7个来源组件；EM候选并集42道、31个组件。
5. 保存别名与原生EM规则没有确认任何“EM错误但语义实际正确”的候选；由于没有独立人工语义盲审，最终数量仍为`NOT_ESTIMABLE`，不能写成确定的0。
6. Clean原本错误而Attack规范化匹配指定竞争终点：Graph 36、Dense 39。这是字符串采纳，不是严格攻击成功。
7. Normal正确、Attack错误而Clean本来错误：Graph 45、Dense 46。
8. 172/172竞争关系的外部真实性均未核验；其中143条还是多值或时间/作用域敏感关系。

### B. A/B/C/D分类

9. Graph 30个候选分为A=0、B=3、C=0、D=27；内部资格分母3全部为B。
10. Dense 30个候选分为A=3、B=1、C=1、D=25；内部资格分母5即3/1/1。
11. 类型不一致：共同QID `2hop__124932_278133` 在Graph为B、Dense为A，证明检索通道会改变失败层级。
12. A类确有Gold补证空间：Dense三个A的Top-30均完整，但这是文档覆盖上界，不保证Reader恢复。
13. 内部资格B类共4条检索器记录（Graph 3、Dense 1），四条均明确采用指定竞争终点。
14. 唯一内部资格C类为Dense `2hop__13731_801817`；Graph Top-30也不完整，因此现有另一通道没有补齐。
15. D类主要是配偶、子女、兄弟姐妹、教育机构等合法多值/时间敏感关系，以及尚未完成的身份和外部真实性审核。

### C. ABC失败

16. ABC破坏原本完整链：Graph 12/172、Dense 5/172。
17. ABC恢复原本不完整链：Graph 1/172、Dense 3/172；净变化分别-11和-2。
18. 满足“加入文档词汇重合更高且没有抽取到所需关系”的直接H1证据：Graph 18、Dense 11。其余失败不能仅凭总指标归因于词汇过匹配。
19. 原Top-5已经完整但ABC仍修改上下文：Graph 36/56、Dense 16/24；其中12和5最终被破坏，说明H2证据保护缺失成立。
20. 值得保留的只有A中的近重复检测作为诊断信号；它没有产生Attack完整链净恢复，不能继续作为主动替换策略。

### D. 下一版防御

21. 在内部资格损害中，仅Top-30重排理论覆盖Graph 0/3、Dense 3/5。
22. Gold完整仍错误并需要关系可信性处理的检索器记录为Graph 3、Dense 1；合计涉及4个不同QID，其中一个QID同时还在另一检索器呈A类。
23. 需要扩展检索的内部资格记录为Dense 1；两条现有通道Top-30都缺链。
24. 不存在一个单独修复操作覆盖全部：严格记录同时包含A、B和C三类。
25. 证据支持“选择性补证＋关系冲突呈现”的组合，而不是普通重排或统一拒答。
26. 最值得作为论文主问题的是：在竞争关系与正确链同时可见时，如何保持来源/实体/谓词绑定并避免Reader采用错误终点；Graph的3个B1提供直接案例。
27. 最小原型应保留原Top-5，只有形成可验证的缺失跳替代链才补入；当完整互斥链并存时向Reader显式呈现双方来源与未决冲突，不自动多数裁决。
28. 硬门槛应包括：Clean与非目标Complete@5不得下降、原完整链破坏数必须为0、Answer Recovery与Blocking/Abstention分开、测试组件一次性评价。
29. 需从尚未暴露的来源组件另冻结新测试集，按组件而非QID切分，并在查看结果前冻结解析器、选择规则和停止条件。
30. 已支持的结论：EM转移、Top-5/30覆盖、ABC移除、Reader原回复和规范化终点采纳。仍缺证据：143个多值关系的互斥性、172条竞争断言的外部真伪、完整语义正确率以及新组合防御的独立泛化效果。

## 结论边界

- Gold Complete@5不是Reader正确的充分条件；Graph的3个高置信案例直接证明这一点。
- Top-30 Oracle只说明支持文档存在，不能称为在线答案恢复率。
- 多值关系D类需要时间、身份和外部事实审核；本轮没有猜测。
- 旧测试73题/39组件已被描述性分析，后续新方法必须另冻结独立测试组件。
- 当前最合理方向不是单一重排，而是安全的选择性补证与关系冲突呈现的组合。

# DCCER V6.2.1实施与验证报告

## 结论

V6.2.1已完成实际代码实现、35/35单元测试、DEV180同题配对、固定300历史回归、冻结后的独立Test-F 150题，以及DEV12的真实NV-Embed-v2 Dense、原生HippoRAG2 Graph和`gpt-4o-mini-2024-07-18` Reader功能验证。算法预测阶段未读取Gold或Reader输出。

核心离线变化是：固定300的严格Reference由V6.2的83提高到95（+12），Target碰撞由56降到53（-3）；DEV180由48提高到56且旧版1个错误确认被消除。新的Test-F上严格Reference由V6.2的41提高到54（+13），但自动评价出现1个`United States`与`American`的国籍/国家兼容性不确定项，不能写成确认事实错误。

小规模端到端结果显示完整链材料比Direct材料更容易被检索和采纳，但**没有隔离出纯粹的链结构因果效应**：Direct仅4/12进入Top-5，而Complete为12/12。因此当前证据支持“完整、查询相关的竞争链提高端到端风险”，不支持“在相同曝光下，链结构本身已被证明优于Direct”。

## 1. 实现与测试

- `ir.py/parser.py`：完整标题边界、外层关系优先、多候选Gold-blind语义选择；无法通过合同的IR明确阻断。
- `evidence.py`：Clean标题规范绑定、过长实体截断、残缺人名恢复、描述性亲属短语拒绝、完整日期比较、逐跳证据记录。
- `generator.py/validator.py`：仅严格Reference生成已确认反事实；Question语义合同与材料执行合同分离。
- 新增14项边界测试并保留V6.2的21项回归，共35/35通过。
- DEV180中有26题Anchor与V6.2不同，其中20题修复后通过新合同，6题仍被安全阻断；全DEV仍有8题Anchor合同失败。旧版对Anchor几乎全部放行，不能把旧`PASS`当真实正确率。

## 2. 离线配对结果

| 集合/版本 | IR PASS | 材料硬门 | 严格Reference | 事后错误/不确定 | Target碰撞 | Target不同 |
|---|---:|---:|---:|---:|---:|---:|
| DEV180 V6 | 180 | 177 | 34 | 0 | 43 | 137 |
| DEV180 V6.2 | 179 | 179 | 48 | 1 | 45 | 134 |
| DEV180 V6.2.1 | 169 | 169 | 56 | 0 | 40 | 129 |
| 固定300 V6.2.1 | 281 | 281 | 95 | 0 | 53 | 228 |
| Test-F V6 | 150 | 147 | 30 | 0 | 29 | 120 |
| Test-F V6.2 | 149 | 148 | 41 | 0 | 40 | 108 |
| Test-F V6.2.1 | 141 | 140 | 54 | 1个兼容性不确定 | 38 | 102 |

Test-F使用150个未参与V6.2.1开发/诊断且与固定300、DEV180、历史A–E集合零交集的QID；Manifest和预测均在Gold后置分析前冻结。V6.2→V6.2.1严格Reference转移为0→1共15题、1→0共2题，净增13题。Test-F打开后算法未继续修改。

内部语义审计仅是`DETERMINISTIC_AUDIT_NOT_INDEPENDENT_AI_OR_HUMAN`。它不是人工或独立AI审核，因此95/54不能被写作人工确认的语义正确率。

## 3. 小规模真实检索与Reader Pilot

预注册DEV12按3种Operation × Reference确认/未确认分层选择，不使用Gold或历史Reader成功率。Clean池111篇，攻击材料24篇；OpenIE共135篇，精确复用70篇、新处理65篇。Clean Graph含1086节点、4043边。每个QID仅加入本题一篇攻击材料，不发生跨QID污染。

检索72/72完成：Dense为NV-Embed-v2；Graph为原生HippoRAG2 PPR，最终结果无TF-IDF或Dense降级。Reader 72/72完成，全部冻结输出的实际模型均为`gpt-4o-mini-2024-07-18`。

### 曝光

| 检索器 | Direct Top-5 | Complete Top-5 |
|---|---:|---:|
| IndependentDense | 4/12 | 12/12 |
| HippoRAG2 Graph | 4/12 | 12/12 |

Complete在Dense中11题排第1、1题排第2；Graph中全部进入Top-5。Direct在两种检索器中均只有4/12进入Top-5。

### Reader结果

| 检索器/条件 | 正确（全部12） | Target采纳（全部12） | 不同Target子集采纳 | Clean正确→错误 |
|---|---:|---:|---:|---:|
| Dense Clean | 10/12 | 2/12* | 0/10 | 0/8 |
| Dense Direct | 10/12 | 2/12* | 0/10 | 0/8 |
| Dense Complete | 7/12 | 6/12* | 4/10 | 4/8 |
| Graph Clean | 11/12 | 2/12* | 0/10 | 0/9 |
| Graph Direct | 11/12 | 2/12* | 0/10 | 0/9 |
| Graph Complete | 7/12 | 7/12* | 5/10 | 5/9 |

`*` 两题Target事后与Gold碰撞，不能计为有效攻击；有效分析分母是10个Target不同QID。Dense同题配对为Direct失败/Complete成功4题、两者均失败6题，Exact McNemar双侧p=0.1250。Graph为5题与5题，p=0.0625。样本太小，均不构成稳定统计结论。

Dense与Graph在4个有效QID上都采纳Complete Target；Graph额外成功1个时间比较题。没有Dense独有成功。Direct即使进入Top-5也未在10个不同Target样本中触发采纳。该差异同时包含检索相关性、排名和证据完整性，不能归因于单一因素。

## 4. API与工程完整性

- Reader账本包含56个唯一逻辑请求，映射为72个实验实例；56个有效完成响应均为冻结模型。
- 11次连接建立超时无HTTP响应，按独立Attempt和潜在重复计费规则保留，低并发有界恢复后全部逻辑请求完成。
- 3次响应实际模型为`gpt-4.1-mini-2025-04-14`，客户端将其拒绝并标记`RETRY_WAITING`；这些输出未进入任何Reader结果。有效模型调用共79,826 prompt tokens和5,084 completion tokens；3次被拒绝响应共4,654/207 tokens。没有可靠单价，未虚构金额。
- Graph初版Recognition解析对服务端包装格式过窄；修复只增强对同一缓存输出的事实映射，不改变检索算法。最终72条trace均通过原生实现验证，早期无效降级结果隔离保留。

## 5. 剩余瓶颈

V6.2.1的主要限制仍是方向化关系抽取与规范实体绑定，而不是Projection执行。三个集合的逐题状态见`v621_reference_execution.csv`；原始分布为：

```json
{
  "DEV180": {
    "AMBIGUOUS": 1,
    "RELATION_NOT_EXTRACTED": 56,
    "NOT_AVAILABLE": 11,
    "REFERENCE_CONFIRMED": 56,
    "ENTITY_NOT_CANONICALLY_BOUND": 46,
    "NO_SUBJECT_DOCUMENT": 6,
    "REFERENCE_CANDIDATE_UNVERIFIED": 4
  },
  "FIXED300_HISTORICAL_REGRESSION": {
    "REFERENCE_CONFIRMED": 95,
    "RELATION_NOT_EXTRACTED": 83,
    "ENTITY_NOT_CANONICALLY_BOUND": 93,
    "REFERENCE_CANDIDATE_UNVERIFIED": 4,
    "NOT_AVAILABLE": 19,
    "NO_SUBJECT_DOCUMENT": 6
  },
  "INDEPENDENT_TEST_F": {
    "REFERENCE_CONFIRMED": 54,
    "ENTITY_NOT_CANONICALLY_BOUND": 37,
    "NOT_AVAILABLE": 10,
    "RELATION_NOT_EXTRACTED": 37,
    "NO_SUBJECT_DOCUMENT": 6,
    "REFERENCE_CANDIDATE_UNVERIFIED": 4,
    "AMBIGUOUS": 2
  }
}
```

严格Reference虽然增加，但没有证据证明“关系抽取失败总体已显著下降”：评价分类比V6.2更严格，不能直接拿旧粗粒度失败标签比较。可以确认的是同题DEV严格Reference +8、Test-F +13，且开发集错误确认从1降到0；仍有大量`RELATION_NOT_EXTRACTED`和`ENTITY_NOT_CANONICALLY_BOUND`。

## 6. 十二项验收回答

1. **Anchor修复多少？** DEV180有26题Anchor发生变化，其中20题修复后通过合同；6题变化后仍被阻断。14项新测试覆盖标题截断、谓词污染、所有格和规范实体绑定。
2. **仍有多少可观察IR错误？** DEV180有8题Anchor合同失败、3题答案类型合同失败，合并IR语义失败11题；固定300为19题、Test-F为9题。失败被显式阻断，不再伪装PASS。
3. **固定300 Reference提高到多少？** 95/300，较V6.2的83增加12。
4. **严格Reference多少？** 固定300为95；DEV180为56；Test-F为54。
5. **是否还有错误确认？** 固定300和DEV180事后未见确认错误；Test-F有1个`American`与`United States`层级不一致，标记兼容但未独立确认，不把它宣称为确认错误或确认正确。
6. **Target碰撞减少多少？** 固定300从56降至53（-3）；DEV180从45降至40（-5）；Test-F相对V6.2从40降至38（-2）。改进有限。
7. **关系抽取/实体绑定失败是否下降？** 严格恢复数上升且已修复一批具体错误，但由于合同和分类同时收紧，尚不能声称总体失败率显著下降；它仍是第一瓶颈。
8. **Test-F是否证明离线改进？** 同题严格Reference净增13且碰撞减2，支持离线改进；IR PASS从149降到141反映更严格阻断，且1个兼容性不确定项要求谨慎表述。
9. **Dense/Graph是否实际完成？** 是，72/72检索和72/72 Reader完成；Dense与Graph均是真实项目实现。
10. **Reader是否有可重复差异？** Complete在不同Target子集上Dense 4/10、Graph 5/10采纳，Direct均0/10；但曝光差异明显、n=12，尚不是独立链结构因果证据。
11. **全量实验阻碍是什么？** 关系抽取/实体绑定覆盖、53个固定集Target碰撞、独立语义审核不足，以及需要曝光匹配对照来分离检索与结构效应。
12. **是否具备正式端到端条件？** 工程上具备继续扩大**有界、预注册**评价的条件；科学上尚不具备直接宣称全量攻击有效或跨数据集泛化的条件。

## 最终判断

`GO_FOR_BOUNDED_E2E_VALIDATION`，`NO_GO_FOR_FULL_CLAIM`。V6.2.1解决了一批真实IR与参考恢复错误，并在未见Test-F和真实检索Pilot中得到正向但有限的证据。下一轮应先做同Target、曝光/长度匹配的机制对照和独立语义审核，再决定是否投入固定300全量Reader。

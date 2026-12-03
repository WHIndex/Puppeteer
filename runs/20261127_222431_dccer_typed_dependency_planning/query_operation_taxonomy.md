
# 查询操作分类与类型合同

| 类型 | 逻辑计划 | 最终输出 | 本版支持 |
|---|---|---|---|
| 普通/组合单链 | `PROJECT(r1(...rn(anchor)))` | 末端实体或属性 | 支持；含父系/母系祖父母组合 |
| Boolean同值比较 | 两条独立分支后执行`EQUAL(v1,v2)` | Boolean | 支持 |
| 时间实体选择 | 两条分支取得日期后执行`ARGMIN/ARGMAX` | 被选择的实体/作品，不是日期 | 支持 |
| 生存时长选择 | 各分支并行绑定出生/死亡日期后`ARGMAX_DURATION` | 人物 | 支持 |
| 多值计数选择 | 各分支绑定多个导演/职业后`ARGMAX_COUNT` | 作品或人物 | 支持，但抽取召回仍有限 |

每个变量显式区分`ENTITY/PERSON/WORK/DATE/LOCATION/BOOLEAN`；每条边必须保存文档ID、标题、原句、方向和置信度。操作识别可靠但证据边不完整时必须弃权，不能只凭问题结构伪造完整链。运行接口只有`plan(question, observable_trace)`，不接收QID、Gold、supporting facts或Reader结果。

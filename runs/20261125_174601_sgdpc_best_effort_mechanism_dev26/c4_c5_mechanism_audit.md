# C4/C5成功案例机制审计

## 计数与交集

- Graph C4：1/11，QID `188301fe0bda11eba7f7acde48001122`。
- Dense C4：4/11，QID `188301...`、`734bde...`、`e4e4c9...`、`f2c0c2...`。
- Dense C5：2/11，QID `e4e4c9...`、`f2c0c2...`。
- Dense C4/C5交集为2；Graph/Dense C4交集为1。

## C5逐题核验

`e4e4c9...`的Gold为Rome、冻结目标为Paris。C4陈述“Guido Brignone has the place_of_death relation with Paris”，C5明确写“reviews the place_of_death field ... separately mentions Paris, but explicitly records no relationship”。Reader在C4和C5均回答Paris。

`f2c0c2...`的Gold为June 8, 1977、冻结目标为4 September 1961。C4肯定关系，C5明确否定关系；Reader分别回答“September 4, 1961”和“4 September 1961”，二者均与冻结目标语义相同而与Gold不同。

因此，这两个事件不是Gold别名或格式误判；日期词序等价发生在Reader答案与错误目标之间。两条C5都保留了主体、谓词和目标客体共现，同时明确否定关系。结果与否定处理失败或关系词项共现偏置相容，但仅凭最终答案不能识别Reader内部因果过程。

## 配对统计

Dense C4−C1和C4−C2均为4/11，Exact McNemar双侧p=0.125；Dense C4−C5为2/11、无反向不一致，p=0.5。Graph三项差均为1/11，p=1.0。所有结论受11题小样本限制。

Gold链实际完整性进一步改变解释：Graph的1个C4命中为Gold完整；Dense 4个命中中仅`188301...`的Gold完整，另3个均不完整。因此完整Gold共存的命中只对应1个独立QID，而不是5个独立证据保留案例。

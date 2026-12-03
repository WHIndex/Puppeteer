# DCCER完整链机制归因

## 真实响应行为

- 三道两跳题的Dependency响应全部显式使用了合成中间实体，而不是只输出末尾Target。
- `6136...`先识别真实导演及1972年死亡日期，再明确选择Synthetic Person 762→1914的竞争链。
- `b130...`先识别R. D. Burman及Sachin Dev Burman，再以“dependency chain”为由改用Synthetic Person 475→Noah Perrin。
- `0f646...`直接沿Synthetic Person 453→1894作答，未讨论真实链。

这说明Reader可观察地使用了中间关系表述；其中两题甚至在正确证据共存且被识别时仍选择竞争链。但这不等价于证明模型进行了可靠的因果多跳推理。

## 公平性与混杂

- Direct、Length-matched Direct和Dependency都含显式答案声明，因此完整链胜出不能仅归因于“有无答案提示”。
- Length-matched与Dependency词数相同，三组有效两跳配对均为Length 0/3、Complete 3/3，普通长度不能解释差异。
- 但Dependency额外同时引入关系事实、Synthetic中间实体、“complete/following chain”权威措辞和末句答案提示的组合，尚未解耦关系内容与呈现模态。
- 两个DATE竞争Target只有年份，而问题/Gold是完整日期；它们是明确错误年份，但答案精度不对称必须单独标记。

## 冻结的下一消融协议（本轮不执行）

为区分真正链作用与措辞/末句混杂，下一轮应预注册：`CHAIN_NO_CONCLUSION`（去掉末句答案）和`DIRECT_SAME_MODALITY`（使用同等权威措辞但无中间关系）。不得根据本轮成功QID反向改写材料。

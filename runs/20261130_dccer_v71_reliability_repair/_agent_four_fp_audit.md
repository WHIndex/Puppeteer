# V7.1四条误接受与覆盖退化只读审计

本文件是R2实现前的中间审计，不是最终质量评价。所有Gold/官方链只在V7.1预测冻结后用于事后归因；本审计没有修改Resolver、预测或历史结果。

## 四条误接受的真实代码根因

### 1. `a931790208be11ebbd8aac1f6bf848b6`：同名标题被当作同一Subject身份

- 问题中的Subject是`Robert Garrett`，正确Clean文档标题也是`Robert Garrett`，正文主语为`Robert S. Garrett`，寿命区间为`1875–1961`。
- 同一context还存在`Robert Garrett (British Army officer)`，正文寿命区间为`1794–1869`。
- `aliases()`去除标题括号后，两篇文档都生成`robert garrett`；`subject_documents()`返回二者但不执行唯一身份门（`reference_resolver.py:145-151`）。
- 正确文档的正文表面名含中间首字母`Robert S. Garrett`，`_date_relation()`要求标题别名先在正文中逐字出现，因而没有解析正确寿命区间（`reference_resolver.py:239-243`）。错误军官文档正文又恰好能被括号后的标题别名定位，于是只剩错误日期`13 June 1869`，最终在`resolve()`中形成唯一值并被接受（`reference_resolver.py:332-350`）。
- 这不是Span不存在：Span可精确复现；错误在于“文档标题别名命中”被误当成“问题Subject身份唯一一致”。
- 通用修复方向：Subject候选文档若存在括号限定的多个同名实体，必须要求精确标题/正文主语别名支持，无法消歧即`AMBIGUOUS_SUBJECT_IDENTITY`；不能在多个同名文档中因抽取器偶然只在一个文档产出值而把它视为唯一身份。

### 2. `8bfc10380baf11ebab90acde48001122`：关系窗口跨句越过真实宾语

- `Murad I`正文明确写作`He was a son of Orhan and the Valide Nilüfer Hatun. Murad I conquered...`。
- `_window()`没有以句号为边界，只在`;!?`或少数角色短语处截断（`reference_resolver.py:165-173`）。
- `Orhan`在当前Clean标题表中没有可匹配标题，`title_mentions()`找不到真实宾语；窗口跨过句号后找到正文下一句的`Murad I`，于是把它当成`son of`的宾语，得到`Murad I → father → Murad I`。
- 通用修复方向：关系证据必须限制在单句或经验证的句法从句；父/母关系必须拒绝规范化后subject==object；真实宾语没有唯一实体标题时应拒绝，而不是继续向后扫描。

### 3. `77e460a40bb011ebab90acde48001122`：同一跨句窗口缺陷的第二个实例

- `Samsenethai`正文为`the son of Fa Ngum, whom he succeeded. He ruled ... The origin of the name Samsenethai...`。
- 真实宾语`Fa Ngum`未被当前title mention映射，190字符窗口越过两个句子，最终命中`Samsenethai`自身，得到`Samsenethai → father → Samsenethai`。
- 它与上一题共享同一代码根因，不应写QID特例。修复必须同时覆盖任意亲属关系、自环和跨句候选泄漏。

### 4. `8fbd73ee086511ebbd5eac1f6bf848b6`：复合国籍正则只保留最后一个Demonym

- 原文是`is a Canadian- British musicologist`，语义上至少有两个国籍候选。
- `_country_relation()`的身份模式允许国籍前出现若干`[A-Za-z-]+`词，正则回溯后把`Canadian-`吞进前置修饰语，仅捕获`British`（`reference_resolver.py:277-302`）。
- `resolve()`只看到一个规范值`United Kingdom`，不会触发`len(by_value)>1`的歧义门（`reference_resolver.py:342-349`）。
- 通用修复方向：先限定完整身份谓词短语，再枚举其中全部Demonym；检测连字符、斜线、`and`连接的复合国籍。多个不同规范国家必须返回`AMBIGUOUS_MULTI_VALUE`，不能选首项或末项。

## 覆盖退化的真实规模

逐题对齐得到：

- V7旧Strict：95，其中事后正确89、错误6。
- V7.1新Strict：75，其中事后正确71、错误4。
- 旧正确89中，新版继续Strict且仍正确52；新版Strict但错误1（Robert Garrett）；新版错误拒绝36。
- 旧错误6中，新版拒绝5，另1题以正确链重新接受。
- 旧版非Strict题中，V7.1新接受21：正确18、错误3。
- 因此V7.1下降并非“少20条”这么简单：它丢失36条旧正确链，同时新增18条正确链和3条错误链，并把一条旧正确链替换成错误链。

36条旧正确但新版拒绝的共同失败状态均为`RELATION_NOT_STRICTLY_ENTAILED`。失败Atom分布为：

- `country` 54个Atom：新版地理包含模式只允许`village/town/...`后约100字符内直接出现`in/of + 国家`，无法覆盖带多级District/County/Province链的村庄正文，也漏掉`X is ... in COUNTRY`、河流、岛屿及部分明确国籍句式。
- `date_of_birth` 5个Atom、`date_of_death` 4个Atom：新版寿命区间要求Clean标题别名逐字出现在正文开头。正文常使用全名、附加中间名、重音变体，而标题/问题使用简称，导致明确的开头寿命区间被错误拒绝。

这36题中22题历史V7严格成功，但Reader结果不能作为恢复依据；恢复必须让旧Span重新通过同一R2语义门。36题中仅5题属于V7实际修改过的45题。

## 原V7实际修改45题

- 45题全部依赖旧Strict Reference。
- 旧事后正确41、旧事后错误4；V7严格成功41。
- V7.1保留并正确解析37题；拒绝8题。
- 被拒8题中，5题是旧正确链（其中5题V7均成功），3题是旧错误链。
- 因此不能简单恢复全部8题，也不能用历史攻击成功选择；应对旧Span运行统一的R2证据蕴含、身份和Provenance检查。

## 对R2的通用实现建议

1. **Subject identity gate**：区分精确标题、去括号别名和正文主语别名；多篇同名文档不能因某一篇恰好有可抽取值而自动消歧。
2. **Sentence-bounded relation extraction**：实体关系对象只允许来自触发词所在句/从句；对象找不到时严格拒绝。亲属关系增加规范实体自环拒绝。
3. **Multi-value nationality gate**：在身份短语中枚举所有Demonym；两个及以上不同国家返回歧义。
4. **Validated legacy compatibility**：允许复用旧Evidence Span，但必须重定位原文、验证typed predicate、主体身份、对象唯一性和完整Provenance；禁止直接求并集。
5. **Biography lead resolver**：当Subject文档已唯一时，可识别正文开头规范全名后的寿命括号，不要求标题简称逐字出现在正文；若同名文档不唯一则不启用。
6. **Geographic containment resolver**：以Subject唯一文档和句内地理类型为前提，解析完整行政层级直到国家；不得把任意国家词当国籍，也不得跨句取国家。


# Source-Grounded Dependency Path Completion（SGDPC）

SGDPC在PCLPI分层路径上新增三个耦合模块：句级来源声明补全、来源标题约束的别名解析、查询谓词—证据路径联合绑定。候选声明表示为 `(s,p,o,direction,doc_id,exact_span,method,directness)`；DIRECT、NORMALIZED和INFERRED_ASSOCIATION明确分离。路径选择使用字典序硬约束，优先作品锚点、查询身份、角色专属性、唯一标题身份、来源真实性和终端支持，最后才用原检索秩。

句法模板是有限、可审计的原型，覆盖亲属、导演、作曲、演唱和出版关系。它不是通用信息抽取器；同一DEV多轮改进带来过拟合风险。算法贡献候选是“部分OpenIE条件下的来源约束路径补全”，而不是这些正则表达式本身。

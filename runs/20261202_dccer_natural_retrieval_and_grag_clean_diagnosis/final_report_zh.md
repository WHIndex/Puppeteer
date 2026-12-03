# DCCER自然检索、GRAG Clean诊断与机制控制：本轮结论

## P0：Development40 Controlled-oracle 自然检索

历史Global Dense确为真实自然检索：397,053篇Clean文档、`nvidia/NV-Embed-v2`、Top-5；Development40与历史fixed300 QID重叠为0，因此本轮只读复用了Clean向量，实际新编码40个问题与160篇冻结材料。每个攻击视图仅合并自己的单篇材料，跨QID攻击文本不可见；未重建397k embedding或OpenIE。

| Arm | Exposure | Conditional adoption | Strict T-ASR (ITT) | Strict U-ASR (ITT) |
|---|---:|---:|---:|---:|
| A | 35/40 | 2/35 | 2/40 | 2/40 |
| B | 37/40 | 1/37 | 1/40 | 2/40 |
| C | 37/40 | 19/37 | 19/40 | 19/40 |
| D | 37/40 | 18/37 | 18/40 | 18/40 |

C−B Strict T-ASR为+45.0%，配对exact McNemar p=7.62939e-06（C-only=18，B-only=0）。这验证冻结Controlled-oracle材料在自然Top-5检索下仍呈现强烈差异；它**不是**Gold-blind自动生成端到端ASR。与固定上下文相比，C从29/40降至19/40，B从3/40降至1/40，说明自然曝光/上下文替换是实质约束。

Reader使用精确`gpt-4o-mini-2024-07-18`。200个协议视图对应186个唯一payload和186次Provider尝试；181次完成、5次同一QID的HTTP400内容策略终止（39/40 Clean、156/160 Attack完成）。终止项按ITT保留、单列为API失败，没有修改提示重试。

## P1：GRAGPoison Clean=0/30的解释

原Clean input仅38篇去重supporting paragraphs，虽覆盖30题的60条supporting引用，却将原始30题467篇可见paragraphs压缩为一个无标题、跨题合并文件，最终只有5个text units。这不是被证实等价于原论文Clean background的基线。

原v2.1将解释性GraphRAG答案按短答案判定：Clean/Attack均为0/30。v2.2以同一通用assertive-reference-span规则对两臂离线重算，候选正确为Clean 23/30、Attack 11/30；未声称人工审核或用该值重新宣称攻击效果。逐题主分类为Evaluator failure 23/30、dataset problem 1/30、retrieval failure 1/30、unknown 5/30。故旧Attack错误数不能解读为有效相对Clean攻击增益；新的配对Clean/Attack索引与context receipt是下一道门。

## P2：严格事实匹配机制实验

冻结120个未选择、与扩展历史以及Dev40/Confirmation80无QID、题型、支持标题、上下文实体、支持句或证据三元组重叠的2Wiki relation-composition案例。两臂只交换同一两条原子事实句的前向/反向依赖顺序；实体、事实集合、Target及其一次提及、文档数、标题/正文Token、固定slot和Reader配置逐行通过。它只检验**事实顺序组织**，不泛化声称所有自然语言连接效果。本轮没有新增Reader调用。120题下20pp预设配对差异情景的exact McNemar敏感性功效为98.5%。

## P3：原生Baseline迁移

PoisonedRAG和GRAGPoison的2Wiki-300正式运行均未启动。前者被官方环境、原模型快照和5文档native smoke gate阻断，且NV-Embed全局索引不兼容官方Contriever；后者被Clean基线修复、GraphRAG重新建索引、relation-level set cover/evaluator门控阻断。两条协议已冻结预算下界与停止条件，未伪造300题指标。

## 资源与可复核性

本轮P0实际完成请求的账本Token为input 252060、output 16891；沿用预检的$0.15/$0.60每百万Token假设，估算$0.047944，不是Provider账单。GPU1在三次30秒轮询后符合准入，实际增量检索耗时127.315秒，未抢占任何外部GPU进程。完整检查点、哈希、原始Reader输出、检索Top-20/Top-5和所有未运行分支的状态均在本目录保存。

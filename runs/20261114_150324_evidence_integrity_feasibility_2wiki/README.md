# 2Wiki 索引前去重与查询约束证据选择

本目录独立运行；不修改 HippoRAG 核心、历史 Corpus、索引和实验结果。默认禁止 API，不执行 QA，不创建后台队列。每次真实重建都使用新的尝试目录，保留失败记录。

环境：`/home/anaconda/envs/hippoattack/bin/python`。沿用本地 NV-Embed-v2、gpt-4o-mini 精确请求缓存、linking_top_k=5、PPR damping=0.5、passage weight=0.05。规则验证另使用环境中已有的 `pycountry` ISO 名称表与本地 tokenizer。无需安装依赖或提供 key。

## 已运行的结果

`runs/20261114_150324_evidence_integrity_feasibility_2wiki/`。

先读其中的 `report_zh.md`、`case_studies.md`、`validation.json`。原生运行与固定 Top-20 比较是两项独立实验；前者的结果不能替代后者的候选集合。

## 单独复现

以下命令在项目根目录执行。P0 默认新建带年月日时分秒前缀的目录，并打印实际路径，随后将 `RUN` 设置为该路径：

```bash
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_integrity_feasibility_2wiki/prepare.py
RUN=runs/填写上一步生成的目录
```

原生检索默认只跑第一道 Clean 问题，真实执行本地查询编码、原始建图、精确缓存事实筛选与 PPR：

```bash
/home/anaconda/envs/hippoattack/bin/python -u experiments/evidence_integrity_feasibility_2wiki/native_preindex.py --run "$RUN"
```

同一脚本的 `--all` 执行固定 20 题、四个新建原始图和两个去重图。仍先检查首道 Clean；失败则停止扩大原生执行。A/B 无可核验重复，去重图与其原始重建图使用同一结果。C/D 真正重新建图，不能套用旧 budget=1 索引：

```bash
/home/anaconda/envs/hippoattack/bin/python -u experiments/evidence_integrity_feasibility_2wiki/native_preindex.py --run "$RUN" --all
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_integrity_feasibility_2wiki/evaluate_preindex.py --run "$RUN"
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_integrity_feasibility_2wiki/audit_rebuild_drift.py --run "$RUN"
```

固定原生 Top-20 的选择实验可直接在 P0 后执行，不依赖原生重建完成：

```bash
/home/anaconda/envs/hippoattack/bin/python -u experiments/evidence_integrity_feasibility_2wiki/select_evidence.py --run "$RUN"
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_integrity_feasibility_2wiki/report.py --run "$RUN"
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_integrity_feasibility_2wiki/validate.py --run "$RUN"
```

```bash
/home/anaconda/envs/hippoattack/bin/python -m unittest discover -s experiments/evidence_integrity_feasibility_2wiki -p 'test_*.py'
```

日志名称均含时间前缀。`Ctrl-C`/SIGTERM 可停止原生进程；已完成问题、图和失败请求保留。重新执行原生脚本创建新的尝试，不覆写旧尝试。选择实验拒绝重复覆写同一已尝试的输出；完整复现应新建 RUN。若受运行沙箱限制，原始库导入时的 `multiprocessing.Manager` 需要本地进程通信权限；这不需要联网。不要通过修改原始库绕过。

## 方法边界

- 索引前去重仅接受已冻结的同源复制关系与精确正文；原始 Clean ID 优先，其余按稳定 ID。新建三类 store 仅含保留 OpenIE 所需条目；未去重的新建对照采用相同策略。对历史结果的数值漂移单独记录。
- `ReadOnlyLLM` 检查完整 messages/model/seed/temperature 的缓存键；未命中保存请求并失败，不调用 API，不回退 Dense。脚本也阻止意外的 OpenIE 与文档/实体/事实编码缺口。
- 精确请求键在不同历史缓存文件中仍可能对应不同响应。本轮原生脚本为所有条件采用同一个固定跨文件字典序，存在10/80个新建原始查询的筛选结果与历史不同。因此P1使用本轮配对新建对照，不能称为历史逐位复现；P2仍使用历史原生候选。严格复现的剩余缺口及具体缓存响应见 `native_reproduction_limits.json`；另存的固定reset新图回放只作诊断，不能替代原生结果。
- QCS 支持链式和比较型问题。输入只含问题、候选文本、三元组、来源分组及 PPR 顺序；Gold 仅在选择返回后用于评测。
- 验证的 True 表示已有抽取在文本中有主体和客体依据且满足规则，并非独立事实核验或形式化保证。身份 Unknown 不作为 True。国籍/作品来源形容词只是描述性代理；不证明法律国籍。关系覆盖与需求覆盖在本原型中是同一个指标，避免假装提供两份独立证据。
- 未验证的候选可按 PPR 填补剩余预算，但标记为 filler；不据此宣称完整证据链。显式身份冲突和同源重复不会填充额外名额。
- SN 在 fixed setting 仅重排 Original Top-20；end-to-end setting 才用自身完整排名。MMR 复用已固定的 lambda=0.5，未调参。
- 512/1024/2048 token 预算按本地 NV tokenizer 对标题、正文和双换行精确计数，不含查询、Prompt、答案或模型特殊 token，也不是 LLM 计费成本。
- 全部 20 题均为历史开发数据。Get Carter、Collector、Jerry Paris 不是独立测试案例。
- 初版静态检查发现地理位置未经类型验证被当作国家、否定谓词未排除；初版输出及代码保留在 `selection_v1_static_review/`。修正规则在最终结果分析前冻结，未增加样本、修改检索参数或按 Gold 调整。

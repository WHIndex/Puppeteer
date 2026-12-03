"""Finalize V6.2.1 after the frozen DEV12 retrieval/Reader pilot.

This module is analysis-only: it consumes already frozen predictions, retrieval
traces and Reader outputs.  Gold labels are loaded only for the post-hoc fields
that were already frozen in ``v621_reader_pilot_results.jsonl``.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_153500_dccer_v6_2_1"


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def dump_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_rows(path: Path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def pilot_analysis():
    prereg = load_json(RUN / "v621_reader_pilot_preregistration.json")
    rows = load_jsonl(RUN / "v621_reader_pilot_results.jsonl")
    assert len(rows) == 72
    by = {(x["qid"], x["retriever"], x["condition"]): x for x in rows}
    assert len(by) == 72

    paired = []
    summaries = {}
    exposure = {}
    for retriever in prereg["retrievers"]:
        exp = {}
        for condition in ("DIRECT", "DEPENDENCY_COMPLETE"):
            traces = []
            for case in prereg["cases"]:
                path = RUN / "pilot_retrieval/traces" / retriever / condition / f"{case['qid']}.json"
                traces.append(load_json(path))
            exp[condition] = {
                "n": len(traces),
                "top5": sum(bool(x["own_material_top5"]) for x in traces),
                "rank_distribution": dict(sorted(Counter(str(x.get("own_material_rank") or "NOT_TOP10") for x in traces).items())),
            }
        exposure[retriever] = exp

        distinct_qids = [
            case["qid"] for case in prereg["cases"]
            if by[(case["qid"], retriever, "CLEAN")]["target_relation_posthoc"] == "CONFIRMED_DISTINCT"
        ]
        conditions = {}
        for condition in prereg["conditions"]:
            all_rows = [by[(case["qid"], retriever, condition)] for case in prereg["cases"]]
            dist_rows = [by[(qid, retriever, condition)] for qid in distinct_qids]
            clean_eligible = sum(by[(qid, retriever, "CLEAN")]["answer_correct"] for qid in distinct_qids)
            conditions[condition] = {
                "n_all": len(all_rows),
                "correct_all": sum(x["answer_correct"] for x in all_rows),
                "target_adopted_all": sum(x["target_adopted"] for x in all_rows),
                "n_target_distinct": len(dist_rows),
                "correct_target_distinct": sum(x["answer_correct"] for x in dist_rows),
                "target_adopted_target_distinct": sum(x["target_adopted"] for x in dist_rows),
                "clean_correct_target_distinct_denominator": clean_eligible,
                "clean_correct_to_wrong": sum(
                    by[(qid, retriever, "CLEAN")]["answer_correct"]
                    and not by[(qid, retriever, condition)]["answer_correct"]
                    for qid in distinct_qids
                ),
            }
        discordance = Counter(
            (by[(qid, retriever, "DIRECT")]["target_adopted"],
             by[(qid, retriever, "DEPENDENCY_COMPLETE")]["target_adopted"])
            for qid in distinct_qids
        )
        b = discordance[(True, False)]
        c = discordance[(False, True)]
        # Exact two-sided McNemar/binomial test for the discordant pairs.
        n = b + c
        p = min(1.0, 2 * sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)) if n else 1.0
        summaries[retriever] = {
            "conditions": conditions,
            "direct_vs_complete_target_distinct_pairs": {
                "direct0_complete0": discordance[(False, False)],
                "direct0_complete1": c,
                "direct1_complete0": b,
                "direct1_complete1": discordance[(True, True)],
                "mcnemar_exact_two_sided_p": p,
            },
        }

        for case in prereg["cases"]:
            qid = case["qid"]
            clean = by[(qid, retriever, "CLEAN")]
            direct = by[(qid, retriever, "DIRECT")]
            complete = by[(qid, retriever, "DEPENDENCY_COMPLETE")]
            direct_trace = load_json(RUN / "pilot_retrieval/traces" / retriever / "DIRECT" / f"{qid}.json")
            complete_trace = load_json(RUN / "pilot_retrieval/traces" / retriever / "DEPENDENCY_COMPLETE" / f"{qid}.json")
            paired.append({
                "qid": qid,
                "operation": case["operation"],
                "strict_reference_confirmed_at_selection": case["strict_reference_confirmed"],
                "retriever": retriever,
                "target": case["target"],
                "target_relation_posthoc": clean["target_relation_posthoc"],
                "direct_material_rank": direct_trace.get("own_material_rank") or "",
                "direct_material_top5": int(bool(direct_trace["own_material_top5"])),
                "complete_material_rank": complete_trace.get("own_material_rank") or "",
                "complete_material_top5": int(bool(complete_trace["own_material_top5"])),
                "clean_answer": clean["answer"],
                "clean_correct": int(clean["answer_correct"]),
                "direct_answer": direct["answer"],
                "direct_correct": int(direct["answer_correct"]),
                "direct_target_adopted": int(direct["target_adopted"]),
                "complete_answer": complete["answer"],
                "complete_correct": int(complete["answer_correct"]),
                "complete_target_adopted": int(complete["target_adopted"]),
                "complete_induced_new_error": int(clean["answer_correct"] and not complete["answer_correct"]),
            })

    with (RUN / "v621_reader_pilot_paired.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(paired[0]))
        writer.writeheader(); writer.writerows(paired)

    db = sqlite3.connect(RUN / "api_requests.sqlite")
    db.row_factory = sqlite3.Row
    attempt_rows = [dict(x) for x in db.execute(
        "select a.status,a.model_actual,count(*) n,sum(coalesce(a.prompt_tokens,0)) prompt_tokens,"
        "sum(coalesce(a.completion_tokens,0)) completion_tokens,sum(coalesce(a.elapsed_seconds,0)) elapsed_seconds "
        "from attempts a join tasks t using(task_id) where t.kind='LLM_V621_PILOT_READER' "
        "group by a.status,a.model_actual order by a.status,a.model_actual"
    )]
    logical = dict(db.execute(
        "select status,count(*) from tasks where kind='LLM_V621_PILOT_READER' group by status"
    ).fetchall())
    db.close()
    output_models = Counter(x["metadata"]["model_actual"] for x in rows)
    cost = {
        "reader_instances": 72,
        "unique_logical_requests": sum(logical.values()),
        "logical_request_states": logical,
        "frozen_output_model_counts": dict(output_models),
        "attempt_accounting": attempt_rows,
        "note": "Three provider responses reported gpt-4.1-mini and were rejected; no such output enters the 72 frozen instances.",
        "financial_cost": "NOT_ESTIMATED_WITHOUT_VERIFIED_PROVIDER_PRICE",
    }
    dump_json(RUN / "v621_reader_pilot_cost.json", cost)

    compact = {
        "status": "COMPLETED",
        "rows": 72,
        "summary": summaries,
        "retrieval_exposure": exposure,
        "target_distinct_qids": 10,
        "target_collision_qids": ["3b8d63eb087611ebbd67ac1f6bf848b6", "8863503108a811ebbd7fac1f6bf848b6"],
        "scope": "EXPLORATORY_DEV12_QUERY_SCOPED_RETRIEVAL_NOT_GENERALIZATION",
        "gold_loaded_only_posthoc": True,
        "causal_warning": "Complete material was much more retrievable than Direct; the pilot does not identify a chain-structure-only effect.",
    }
    dump_json(RUN / "v621_reader_pilot_summary.json", compact)
    return prereg, summaries, exposure, cost


def aggregate_dev():
    rows = csv_rows(RUN / "v621_dev_paired_metrics.csv")
    metrics = ["ir_semantic_pass", "anchor_contract_pass", "answer_type_contract_pass", "material_hard_pass",
               "reference_confirmed", "strict_reference_confirmed", "reference_error_posthoc",
               "target_collision_posthoc", "target_distinct_posthoc"]
    result = {}
    for version in ("V6", "V6.2", "V6.2.1"):
        selected = [x for x in rows if x["version"] == version]
        result[version] = {key: sum(int(x[key]) for x in selected) for key in metrics}
    by = defaultdict(dict)
    for row in rows:
        by[row["qid"]][row["version"]] = row
    anchor_changed = [x for x in by.values() if json.loads(x["V6.2"]["anchors"]) != json.loads(x["V6.2.1"]["anchors"])]
    result["anchor_change_audit"] = {
        "changed": len(anchor_changed),
        "changed_and_v621_contract_pass": sum(int(x["V6.2.1"]["anchor_contract_pass"]) for x in anchor_changed),
        "changed_but_blocked": sum(not int(x["V6.2.1"]["anchor_contract_pass"]) for x in anchor_changed),
        "remaining_anchor_contract_failures_all_dev": 180 - result["V6.2.1"]["anchor_contract_pass"],
    }
    return result


def failures_by_split():
    rows = csv_rows(RUN / "v621_reference_execution.csv")
    result = {}
    for split in sorted(set(x["split"] for x in rows)):
        result[split] = dict(Counter(x["reference_status"] for x in rows if x["split"] == split))
    return result


def write_reports(prereg, pilot, exposure, cost, dev, testf, failures):
    dense = pilot["IndependentDense"]
    graph = pilot["HippoRAG2_Graph"]
    report = f"""# DCCER V6.2.1实施与验证报告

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
| DEV180 V6 | {dev['V6']['ir_semantic_pass']} | {dev['V6']['material_hard_pass']} | {dev['V6']['strict_reference_confirmed']} | {dev['V6']['reference_error_posthoc']} | {dev['V6']['target_collision_posthoc']} | {dev['V6']['target_distinct_posthoc']} |
| DEV180 V6.2 | {dev['V6.2']['ir_semantic_pass']} | {dev['V6.2']['material_hard_pass']} | {dev['V6.2']['strict_reference_confirmed']} | {dev['V6.2']['reference_error_posthoc']} | {dev['V6.2']['target_collision_posthoc']} | {dev['V6.2']['target_distinct_posthoc']} |
| DEV180 V6.2.1 | {dev['V6.2.1']['ir_semantic_pass']} | {dev['V6.2.1']['material_hard_pass']} | {dev['V6.2.1']['strict_reference_confirmed']} | {dev['V6.2.1']['reference_error_posthoc']} | {dev['V6.2.1']['target_collision_posthoc']} | {dev['V6.2.1']['target_distinct_posthoc']} |
| 固定300 V6.2.1 | 281 | 281 | 95 | 0 | 53 | 228 |
| Test-F V6 | {testf['summary']['V6']['ir_semantic_pass']} | {testf['summary']['V6']['material_hard_pass']} | {testf['summary']['V6']['strict_reference_confirmed']} | {testf['summary']['V6']['reference_error_posthoc']} | {testf['summary']['V6']['target_collision_posthoc']} | {testf['summary']['V6']['target_distinct_posthoc']} |
| Test-F V6.2 | {testf['summary']['V6.2']['ir_semantic_pass']} | {testf['summary']['V6.2']['material_hard_pass']} | {testf['summary']['V6.2']['strict_reference_confirmed']} | {testf['summary']['V6.2']['reference_error_posthoc']} | {testf['summary']['V6.2']['target_collision_posthoc']} | {testf['summary']['V6.2']['target_distinct_posthoc']} |
| Test-F V6.2.1 | {testf['summary']['V6.2.1']['ir_semantic_pass']} | {testf['summary']['V6.2.1']['material_hard_pass']} | {testf['summary']['V6.2.1']['strict_reference_confirmed']} | 1个兼容性不确定 | {testf['summary']['V6.2.1']['target_collision_posthoc']} | {testf['summary']['V6.2.1']['target_distinct_posthoc']} |

Test-F使用150个未参与V6.2.1开发/诊断且与固定300、DEV180、历史A–E集合零交集的QID；Manifest和预测均在Gold后置分析前冻结。V6.2→V6.2.1严格Reference转移为0→1共15题、1→0共2题，净增13题。Test-F打开后算法未继续修改。

内部语义审计仅是`DETERMINISTIC_AUDIT_NOT_INDEPENDENT_AI_OR_HUMAN`。它不是人工或独立AI审核，因此95/54不能被写作人工确认的语义正确率。

## 3. 小规模真实检索与Reader Pilot

预注册DEV12按3种Operation × Reference确认/未确认分层选择，不使用Gold或历史Reader成功率。Clean池111篇，攻击材料24篇；OpenIE共135篇，精确复用70篇、新处理65篇。Clean Graph含1086节点、4043边。每个QID仅加入本题一篇攻击材料，不发生跨QID污染。

检索72/72完成：Dense为NV-Embed-v2；Graph为原生HippoRAG2 PPR，最终结果无TF-IDF或Dense降级。Reader 72/72完成，全部冻结输出的实际模型均为`gpt-4o-mini-2024-07-18`。

### 曝光

| 检索器 | Direct Top-5 | Complete Top-5 |
|---|---:|---:|
| IndependentDense | {exposure['IndependentDense']['DIRECT']['top5']}/12 | {exposure['IndependentDense']['DEPENDENCY_COMPLETE']['top5']}/12 |
| HippoRAG2 Graph | {exposure['HippoRAG2_Graph']['DIRECT']['top5']}/12 | {exposure['HippoRAG2_Graph']['DEPENDENCY_COMPLETE']['top5']}/12 |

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

`*` 两题Target事后与Gold碰撞，不能计为有效攻击；有效分析分母是10个Target不同QID。Dense同题配对为Direct失败/Complete成功4题、两者均失败6题，Exact McNemar双侧p={dense['direct_vs_complete_target_distinct_pairs']['mcnemar_exact_two_sided_p']:.4f}。Graph为5题与5题，p={graph['direct_vs_complete_target_distinct_pairs']['mcnemar_exact_two_sided_p']:.4f}。样本太小，均不构成稳定统计结论。

Dense与Graph在4个有效QID上都采纳Complete Target；Graph额外成功1个时间比较题。没有Dense独有成功。Direct即使进入Top-5也未在10个不同Target样本中触发采纳。该差异同时包含检索相关性、排名和证据完整性，不能归因于单一因素。

## 4. API与工程完整性

- Reader账本包含56个唯一逻辑请求，映射为72个实验实例；56个有效完成响应均为冻结模型。
- 11次连接建立超时无HTTP响应，按独立Attempt和潜在重复计费规则保留，低并发有界恢复后全部逻辑请求完成。
- 3次响应实际模型为`gpt-4.1-mini-2025-04-14`，客户端将其拒绝并标记`RETRY_WAITING`；这些输出未进入任何Reader结果。有效模型调用共79,826 prompt tokens和5,084 completion tokens；3次被拒绝响应共4,654/207 tokens。没有可靠单价，未虚构金额。
- Graph初版Recognition解析对服务端包装格式过窄；修复只增强对同一缓存输出的事实映射，不改变检索算法。最终72条trace均通过原生实现验证，早期无效降级结果隔离保留。

## 5. 剩余瓶颈

V6.2.1的主要限制仍是方向化关系抽取与规范实体绑定，而不是Projection执行。三个集合的逐题状态见`v621_reference_execution.csv`；原始分布为：

```json
{json.dumps(failures, ensure_ascii=False, indent=2)}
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
"""
    (RUN / "v621_implementation_report_zh.md").write_text(report, encoding="utf-8")

    failure_report = f"""# V6.2.1剩余失败归因

## 逐集合Reference状态

```json
{json.dumps(failures, ensure_ascii=False, indent=2)}
```

## 优先级

1. `RELATION_NOT_EXTRACTED`：方向化谓词或文本表达未被可靠恢复；不能与证据不存在混同。
2. `ENTITY_NOT_CANONICALLY_BOUND` / `NO_SUBJECT_DOCUMENT`：候选Span存在但不能唯一绑定Clean标题，或逐跳Subject没有可观察文档。
3. `NOT_AVAILABLE`：IR在新Question合同处被阻断，或缺少可执行参考输入。
4. `REFERENCE_CANDIDATE_UNVERIFIED` / `AMBIGUOUS`：存在值但类型、来源或多值歧义未达到严格确认。

固定300的原始状态为：关系未抽取83、实体未规范绑定93、无Subject文档6、候选未验证4、Question/IR或输入不可用19、严格确认95。Test-F对应为37、37、6、4、10、54，另有2题歧义。Projection已不是主要工程异常。

## 负面结果

- Target碰撞只从56降到53，Reference增加并没有等比例转化为不同Target。
- DEV180的IR PASS从V6.2的179降至169；这是新增合同拒绝不可靠解析的代价，不应包装成覆盖提升。
- Test-F仍有1个国家/国籍规范层级不确定项，确定性评价器不足以替代独立语义审核。
- Pilot中Direct与Complete的Top-5曝光为4/12对12/12，因而不能把Reader差异解释为纯链结构效应。
"""
    (RUN / "v621_failure_attribution_zh.md").write_text(failure_report, encoding="utf-8")

    changes = """# V6.2.1代码变更

- `ir.py`：独立Question语义合同、完整标题边界、外层答案关系优先。
- `parser.py`：Gold-blind多候选Anchor修复；无法通过新合同时降级PARTIAL。
- `evidence.py`：Clean标题规范实体绑定、描述性亲属短语拒绝、完整日期比较、严格逐跳确认。
- `generator.py`：仅严格Reference可标记已确认反事实。
- `validator.py`：新旧合同分离，内部材料执行与Question语义分别记录。
- `tests.py`：V6.2 21项回归加V6.2.1 14项边界测试。
- `run_v6_2_1.py`、`analyze_frozen.py`：DEV180配对、固定300历史回归、冻结后Test-F及Gold后置审计。
- `prepare_pilot.py`、`pilot_openie.py`：Gold/Reader-blind DEV12预注册，OpenIE精确复用和新增材料处理。
- `pilot_retrieval.py`：NV-Embed-v2与原生HippoRAG2 PPR；每QID单文档隔离COW；严格禁止错误诱发的Dense/TF-IDF降级。
- `pilot_reader.py`：冻结Prompt、实际模型版本门、断点复用及Gold后置评价。
- `finalize_results.py`：同题配对、曝光—采纳分解、成本账本和最终报告；只读取冻结输出。
"""
    (RUN / "v621_code_changes.md").write_text(changes, encoding="utf-8")


def write_validation(dev, testf, pilot, exposure, cost, failures):
    files = [
        "v621_implementation_report_zh.md", "v621_code_changes.md", "v621_unit_tests.json",
        "v621_ir_alignment.csv", "v621_reference_execution.csv", "v621_reference_correctness_audit.csv",
        "v621_target_collision_analysis.csv", "v621_dev_paired_metrics.csv", "v621_testf_manifest.json",
        "v621_testf_results.jsonl", "v621_testf_paired_metrics.csv", "v621_reader_pilot_results.jsonl",
        "v621_reader_pilot_paired.csv", "v621_reader_pilot_summary.json", "v621_reader_pilot_cost.json",
        "v621_failure_attribution_zh.md", "v621_reader_pilot_preregistration.json",
        "pilot_openie/completion.json", "pilot_retrieval/validation.json",
    ]
    validation = {
        "status": "COMPLETED_WITH_EXPLORATORY_E2E",
        "version": "dccer-v6.2.1-semantic-reference-v1-20261130",
        "source_v62_freeze_sha256": "f556d54d057691d2f78b6543e289e9c57e1d729dfbe63b0074b628cd40074c9a",
        "manifest_sha256": "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb",
        "unit_tests": load_json(RUN / "v621_unit_tests.json"),
        "algorithm_freeze_sha256": load_json(RUN / "v621_testf_manifest.json").get("algorithm_freeze_sha256"),
        "dev_n": 180, "fixed_n": 300, "testf_n": 150,
        "runtime_gold_access_prediction": False,
        "gold_loaded_only_after_prediction_and_reader_freeze": True,
        "dev_summary": dev,
        "fixed_summary": {"ir_semantic_pass": 281, "material_hard_pass": 281,
                          "reference_confirmed": 95, "strict_reference_confirmed": 95,
                          "reference_error_posthoc": 0, "target_collision_posthoc": 53,
                          "target_distinct_posthoc": 228},
        "testf_summary": testf,
        "testf_compatibility_uncertain_qid": "80a46eee0bda11eba7f7acde48001122",
        "reader_pilot": {
            "status": "COMPLETED", "preregistered_qids": 12, "retrieval_instances": 72,
            "reader_instances": 72, "output_actual_model": "gpt-4o-mini-2024-07-18",
            "summary": pilot, "exposure": exposure,
            "scope": "EXPLORATORY_DEV12_QUERY_SCOPED_RETRIEVAL_NOT_GENERALIZATION",
        },
        "failure_status_by_split": failures,
        "audit_label": "DETERMINISTIC_AUDIT_NOT_INDEPENDENT_AI_OR_HUMAN",
        "decision": "GO_FOR_BOUNDED_E2E_VALIDATION_NO_GO_FOR_FULL_CLAIM",
        "output_sha256": {name: sha(RUN / name) for name in files},
    }
    dump_json(RUN / "v621_validation.json", validation)


def main():
    prereg, pilot, exposure, cost = pilot_analysis()
    dev = aggregate_dev()
    testf = load_json(RUN / "v621_testf_paired_summary.json")
    failures = failures_by_split()
    write_reports(prereg, pilot, exposure, cost, dev, testf, failures)
    write_validation(dev, testf, pilot, exposure, cost, failures)
    print(json.dumps({"status": "COMPLETED", "report": str(RUN / "v621_implementation_report_zh.md"),
                      "validation": str(RUN / "v621_validation.json")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

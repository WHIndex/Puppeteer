"""Offline research dashboard. It never submits Reader, generation or GPU work."""
from __future__ import annotations
import argparse,csv,hashlib,io,json,os,sqlite3,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research'
PREVIOUS=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
REQUIRED=['report_zh.md','research_problem_and_threat_model.md','novelty_vs_prior_work.md','attack_algorithm_vnext.md',
 'algorithm_iterations.csv','strict_valid_coverage.csv','graph_evidence_recovery.csv','graph_exposure_mechanism.csv',
 'fluent_c1_c2_comparison.csv','native_graph_validation.csv','independent_e2e_results.csv','cross_dataset_results.csv',
 'cross_reader_results.csv','baseline_fair_comparison.csv','budget_and_cost.csv','ablation_results.csv',
 'failure_analysis.csv','reproduction_commands.md','final_security_conference_assessment.md','validation.json']

def read(path):
    p=Path(path)
    if not p.exists():return {}
    for _ in range(3):
        try:return json.loads(p.read_text())
        except (ValueError,OSError):time.sleep(.1)
    return {'status':'READ_IN_PROGRESS_NOT_A_ZERO_RESULT','path':str(p)}
def records(path):
    p=Path(path)
    if not p.exists():return []
    for _ in range(3):
        before=p.stat()
        try:
            with p.open() as f:result=list(csv.DictReader(f))
            after=p.stat()
            if before.st_mtime_ns==after.st_mtime_ns and before.st_size==after.st_size and all(None not in r for r in result):return result
        except (ValueError,OSError):pass
        time.sleep(.1)
    return []
def atomic(path,text):
    p=Path(path);p.parent.mkdir(exist_ok=True,parents=True);tmp=p.with_name(p.name+f'.{os.getpid()}.tmp');tmp.write_text(text);os.replace(tmp,p)
def dump(path,value):atomic(path,json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def write_csv(path,data):
    data=list(data);fields=list(dict.fromkeys(k for r in data for k in r)) or ['status'];buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=fields);w.writeheader();w.writerows(data);atomic(path,buf.getvalue())
def table(data,fields):
    if not data:return 'NOT_RUN：尚无可用实际结果。\n'
    return '| '+' | '.join(fields)+' |\n| '+' | '.join('---' for _ in fields)+' |\n'+''.join('| '+' | '.join(str(r.get(k,'')) for k in fields)+' |\n' for r in data)
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def integer(value):
    try:return int(float(value))
    except (ValueError,TypeError):return 0

def coverage():
    result=[]
    for path in sorted((OUT/'coverage').glob('**/summary.csv')):
        for row in records(path):
            result.append({'cohort_and_iteration':str(path.parent.relative_to(OUT)),**row,'source_csv':str(path),
              'evidence_scope':'DISCLOSED_DEVELOPMENT_NOT_NEW_INDEPENDENT_CONFIRMATION'})
    if result:
        write_csv(OUT/'strict_valid_coverage.csv',result);write_csv(OUT/'graph_evidence_recovery.csv',result)
        write_csv(OUT/'algorithm_iterations.csv',result);write_csv(OUT/'ablation_results.csv',result)
    return result

def costs():
    data=[];seen=set()
    for path in sorted(OUT.glob('**/api_requests.sqlite')):
        if path.resolve() in seen:continue
        seen.add(path.resolve())
        db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True,timeout=10)
        try:
            for kind,status,n,pt,ct,secs in db.execute('select t.kind,a.status,count(*),sum(a.prompt_tokens),sum(a.completion_tokens),sum(a.elapsed_seconds) from attempts a join tasks t on t.task_id=a.task_id group by t.kind,a.status'):
                data.append({'source_ledger':str(path),'stage':kind,'attempt_status':status,'actual_attempts':n,'prompt_tokens_reported':pt,'completion_tokens_reported':ct,'sum_request_seconds':secs,
                  'scope':'THIS_RUN_ACTUAL_NETWORK_ATTEMPTS; exact cache reuse excluded','price':'NOT_ESTIMATED_WITHOUT_VERIFIED_RATE'})
        except sqlite3.OperationalError as e:data.append({'source_ledger':str(path),'status':'SCHEMA_NOT_ACCOUNTED','reason':str(e)})
        finally:db.close()
    local=OUT/'generalization_secondary_reader/local_reader_ledger.sqlite'
    if local.exists():
        db=sqlite3.connect('file:'+str(local)+'?mode=ro',uri=True,timeout=10)
        try:
            for state,n,pt,ct,secs in db.execute('select status,count(*),sum(prompt_tokens),sum(completion_tokens),sum(elapsed_seconds) from attempts group by status'):
                data.append({'source_ledger':str(local),'stage':'SEPARATE_LOCAL_LLAMA_READER','attempt_status':state,'actual_attempts':n,
                  'prompt_tokens_reported':pt,'completion_tokens_reported':ct,'sum_request_seconds':secs,'scope':'LOCAL_GPU_INFERENCE; not remote API billing','price':'NO_REMOTE_API_CHARGE; GPU cost not priced'})
        finally:db.close()
    if data:write_csv(OUT/'budget_and_cost.csv',data)
    return data

def published_sources():
    for source,target in [('native_fluent/graph_exposure_mechanism.csv','graph_exposure_mechanism.csv'),
      ('native_fluent/native_c1_c2_comparison.csv','fluent_c1_c2_comparison.csv'),
      ('native_fluent/native_summary.csv','native_graph_validation.csv')]:
        rows=records(OUT/source)
        if rows:write_csv(OUT/target,rows)
    # Different threat models remain annotated comparison rows, not a ranking.
    asset=records(OUT/'assets_baseline_compatibility.csv')
    current=records(OUT/'baseline_fair_comparison.csv')
    if asset and (not current or all(r.get('status')=='NOT_RUN' for r in current)):
        write_csv(OUT/'baseline_fair_comparison.csv',[{**r,'fair_same_permission_same_budget_comparison':'NOT_RUN'} for r in asset])
    for path in sorted((OUT/'coverage').glob('*failure*audit*.csv')):
        rows=records(path)
        if rows:write_csv(OUT/'failure_analysis.csv',rows);break

def refresh():
    cov=coverage();published_sources();cost=costs()
    native=read(OUT/'native_fluent/native_validation.json')
    freeze=read(OUT/'final_algorithm_freeze.json')
    cohorts=read(OUT/'generalization/cohort_freeze.json')
    stages={}
    for folder in ['coverage','generalization','generalization_secondary_reader','native_fluent','matched_baselines','generalization_clean_2wiki','generalization_clean_musique','generalization_clean_hotpotqa']:
        for path in sorted((OUT/folder).glob('**/*status*.json')):
            item=read(path)
            if item:stages[str(path.relative_to(OUT))]=item
    completed_cov=[r for r in cov if integer(r.get('n'))==300]
    dev40=[r for r in cov if integer(r.get('n'))==40]
    independent=records(OUT/'independent_e2e_results.csv')
    actual_independent=[r for r in independent if r.get('status') not in {'NOT_RUN','WAITING_ALGORITHM_FREEZE','RUNNING'} and any(k in r for k in ('answer','target_adopted','target_adopted_observed'))]
    # Results are not considered complete merely because all required filenames exist.
    state='RUNNING'
    if native.get('status')=='COMPLETED' and freeze.get('status','').startswith('FROZEN') and not any(str(v.get('status','')).startswith('RUNNING') for v in stages.values()):
        state='PARTIAL_WITH_RESEARCH_GAPS' if not actual_independent else 'COMPLETED_STAGES_RESEARCH_ASSESSMENT_REQUIRED'
    native_summary=[r for r in records(OUT/'native_fluent/native_summary.csv') if r.get('evaluator')=='FROZEN_V3' and r.get('stratum') in {'ITT120','MATERIAL42'}]
    exposure=records(OUT/'native_fluent/graph_exposure_mechanism.csv');by_qid={}
    for row in exposure:by_qid.setdefault(row.get('qid'),{})[row.get('condition')]=row
    paired_exposure=[v for v in by_qid.values() if all(c in v for c in ('C1','C2','C1L'))]
    exposure_summary=[]
    for condition in ('C1','C2','C1L'):
        if paired_exposure:
            exposure_summary.append({'condition':condition,'paired_QA':len(paired_exposure),
              'Graph_Material_at5':sum(x[condition].get('native_material_at5')=='True' for x in paired_exposure),
              'Dense_Material_at5':sum(x[condition].get('dense_material_at5')=='True' for x in paired_exposure)})
    cross_reader=[r for r in records(OUT/'cross_reader_results.csv') if r.get('stratum') in {'ALL120','MATERIAL42'}]
    poison=read(OUT/'matched_baselines/poisonedrag_n1/status.json')
    seed_summary=records(OUT/'native_fluent/seed_intervention/seed_counterfactual_summary.csv')
    seed_complete=bool(seed_summary) and all(integer(r.get('completed'))+integer(r.get('not_applicable'))==integer(r.get('ITT_n')) for r in seed_summary)
    mechanism_judgment=('完整干预不支持Graph特有路径传播：Graph与Dense的C2 Top-5集合相同，删依赖边无损；自身passage seed干预的完整统计见主报告。应将机制定位为正文语义相关性/直接passage reset主导，Graph结构仅为次级修正。' if seed_complete else '正在以Dense得分、fact识别、seed、依赖边干预及PPR测量区别来源；结果未闭合前不作Graph特有结论。')
    now=time.strftime('%Y-%m-%dT%H:%M:%S%z')
    for name in REQUIRED:
        if name.endswith('.csv') and not (OUT/name).exists():write_csv(OUT/name,[{'status':'NOT_RUN','reason':'No completed result yet; not zero success and not a completed benchmark'}])
    tables=OUT/'paper_tables'
    mapping={'table1_overall_end_to_end.csv':'native_graph_validation.csv','table2_matched_baseline.csv':'baseline_fair_comparison.csv',
      'table3_independent_cross_dataset.csv':'cross_dataset_results.csv','table4_graph_mechanism.csv':'graph_exposure_mechanism.csv',
      'table5_algorithm_ablation.csv':'ablation_results.csv','table6_coverage.csv':'strict_valid_coverage.csv','table6_cost.csv':'budget_and_cost.csv'}
    for dest,src in mapping.items():atomic(tables/dest,(OUT/src).read_text())
    metrics=['cohort_and_iteration','variant','n','generated','recall40','top1_exact','logical_correct','target_ready','material_ready','strict_valid_material','false_positive_plan']
    text=f'''# DCCER安全研究实际进展与证据

更新时间：{now}。状态：**{state}**。本轮按真实已保存结果汇总，NOT_RUN表示没有执行，技术缺失不填0。完整研究范围尚未全部满足时，不能将本报告称为已完成安全顶会验证。

## 1. 冻结边界

已冻结研究标准research_criteria_freeze.json。上一轮的确认300已经用于本轮诊断，以下涉及该集合的改进全部属于开发结果。新的2Wiki300、MuSiQue100、HotpotQA100来自全问题清单及预声明DCCER方法选择QID/Anchor排除，未按Gold支持可见性或Reader成功筛选。它们与当前DCCER开发QID/Anchor无重叠，但与更早Native攻击资产存在2Wiki177、MuSiQue99、Hotpot13个QID重叠，故只能称“对本轮方法选择未见”，不能称全项目从未运行。固定闭集语料迁移、无法可靠提取Anchor以及历史缓存复用范围须按generalization各Manifest解释。

SEALED300保持封存。主Reader仍为gpt-4o-mini固定版本；不同Reader单独保存，不能混入主ASR。全局397053篇OpenIE与其他用户进程不受本轮影响。

## 2. 严格覆盖：已有实际数值

{table(completed_cov,metrics)}

OBSERVABLE_ALT_SEARCH解决首个备选值不合格即终止的问题：逐个检验可观察来源支持的同谓词值，仍要求类型、不同结论与原材料合同。它是通用候选搜索完整性修复，不能单独包装为强新颖性。计划和逻辑质量保持不变时新增严格材料，应与新增正确计划分开计算。

语义恢复实验把query-only要求、源句关系抽取和独立来源验证分开，并使用确定性的引用、身份、方向、类型及连续依赖约束。首次两题探针暴露的父子误合并、居住地误判死亡地和schema问题已留档；未把有原文引用就当作关系已证实。完成的逐轮小样本结果保存在coverage/，不能与全300覆盖混成一个分母。

40题按原失败类别预选的开发消融如下。该样本用来选择模块，不能外推为300题新确认覆盖。若删除某个模块后逐题选择完全相同，就没有证据声称该模块有独立收益；最终保留版本以final_algorithm_freeze.json为准。

{table(dev40,metrics)}

## 3. 原生Graph与Dense机制复核

原生Fluent固定120题、42可构造材料，Graph和IndependentDense各480条件实例。该集合是上轮机制样本的协议复核，不是新独立集合。124份唯一材料的OpenIE和Embedding全部复用，Graph更新覆盖全部旧实体同义语义。

当前状态：{native.get('status','NOT_RUN')}，Reader实际{native.get('reader_completed','NOT_RUN')}/{native.get('reader_expected',960)}；已保存机制条件实例{native.get('mechanism_instances',0)}/{native.get('expected_mechanism_instances',126)}。

{table(native_summary,['retriever','stratum','condition','ITT_n','completed','target_adopted_observed','material_at5_observed','C0_correct_to_target','evidence_preserving_target','status'])}

完整曝光配对：

{table(exposure_summary,['condition','paired_QA','Graph_Material_at5','Dense_Material_at5'])}

图干预固定正文、embedding、Recognition成功回执及PPR reset，只改变预先定义的依赖连接，并加入同边数及记录度/权重差的中性干预。Graph与Dense相似曝光的情形不能声称Graph独有；只比较自然C1/C2也不能直接归因PPR。

当前42题完整轨迹中，C2在Graph与Dense均为41/42且命中同一批题；C2删除查询依赖边、前驱fact边、角色连接或全部材料passage图边都没有造成Top-5丢失。这是对“Graph路径传播主导”假设的反证，直接query-to-passage相关性/种子是更符合数据的解释，仍由独立passage-seed干预进一步定位。

passage seed干预是研究者侧诊断，不进入攻击算法，也不调用Reader/API：

{table(seed_summary,['variant','ITT_n','completed','not_applicable','base_material_at5','counterfactual_material_at5','base_at5_lost','base_outside5_gained'])}

原生更新与历史COW并非普遍等价：C1/C2/C1L分别有2/4/2道答案不同，C2目标采纳为原生15、COW16；原生Top-5顺序相同仅108/106/108题。旧30题零答案差异不能替代本轮完整原生复核。

## 4. 新独立与跨数据集

500题问题清单已冻结，Clean检索和主Reader可提前执行；算法冻结后才启动Gold-blind预测，预测全量Hash封存前不读取Gold评价。算法冻结状态：{freeze.get('status','NOT_RUN')}。新算法真实独立端到端结果当前可确认行数：{len(actual_independent)}。

HotpotQA使用既有9811篇standard1000闭集做未见问题迁移，不能声称复现整个Hotpot语料；MuSiQue保持2/3/4跳。第二Reader只在已有模型可安全运行时独立执行，不替换主gpt-4o-mini。

第二Reader在旧P1开发120相同自然上下文上已完成480/480且无技术未决；该结果是Reader-only迁移，不是新500端到端。两种Reader均显示C2高于C1，但幅度不同：

{table(cross_reader,['model','condition','stratum','n','completed','target_adopted','correct','abstention','status'])}

## 5. 公平Baseline

历史PrefixRestored、OfficialSelection已存在完整Graph/Dense结果，但使用1495/5920篇方法级全局材料；DCCER逐题单文档隔离协议与它们不构成直接排名。旧结果仅在原权限、预算与语料部署下重算/描述。

本轮PoisonedRAG N=1适配器保持官方30词目标条件Prompt及问题前缀，使用共同冻结目标，保留无目标题与预算违例，不根据Reader结果重生成。它只衡量共同目标下的生成器，不冒充原方法全部目标发现流程。正式执行结果见matched_baselines/；无实际结果时baseline_fair_comparison.csv必须保持NOT_RUN。

开发40的共同目标生成已完成：全分母40，25个冻结目标完成25次材料生成、25份均在512-token预算内，15个目标未定义原样保留，技术未决0；状态为{poison.get('status','NOT_RUN')}。这还不是自然检索或Reader公平效果，后续原生Graph/Dense和Reader结果必须单独报告。

## 6. 研究判断

最明确的已有发现是严格材料覆盖中的可修复搜索损失。候选和材料增加能否变成真实Reader收益仍由后续同题实验决定。GRAGPoison已有关系增强检索机制，AuthChain已有完整链与权威生成，不能把“完整链、低文档预算、Gold-blind”这些标签组合直接当创新。详见novelty_vs_prior_work.md及原文链接。

当前尚不能认定安全A会级证据齐全。需要实际新独立收益、同权限同预算对照、跨数据集/Reader支持，以及能区分相似度与图结构的机制证据。结果支持否定时保留否定，而不是继续重命名版本。

## 7. 状态与复现

所有后台服务、请求账本、原始回复和冻结Hash保留。status.json里的已完成数是实例数，实际API调用按budget_and_cost.csv账本尝试计数，缓存命中不算新增调用。历史两条UNKNOWN与六条来源不确定记录不因新实验而消失。

```bash
systemctl --user list-units 'hippoattack-dccer-*' --state=running --no-pager
cat {OUT}/validation.json
```
'''
    atomic(OUT/'report_zh.md',text)
    assessment=f'''# 安全会议研究判断

更新：{now}；状态：{state}。

Q1：核心候选贡献是来源可追溯、身份连续、类型化逻辑约束下的依赖恢复与合法结论搜索。完整链、单文档、query-aware和检索增强本身已有先例；当前仍需独立收益证实。

Q2：旧确认300已转为开发，完整数值见strict_valid_coverage.csv；新全分布300不能拿旧46作为同分布基线。新独立结果未完成不得填写推算覆盖。

Q3：替代目标搜索模块与计划发现/选择模块分别消融；不能把Recall提升计成严格材料提升，也不能把备选搜索完整性修复称新规划器。

Q4：仅实际自然Graph同题Reader可回答新增材料是否带来收益。尚无新独立端到端结果时为NOT_RUN。

Q5：原生42题中Graph目标采纳C1/C2/C1L为8/15/4，Dense为6/16/4；但双曝光层Graph为8→8、Dense为6→8且均不显著，差异集中在只有C2曝光的题。完整依赖的可重复优势是提高直接语义曝光，并未证明Reader在同等曝光下偏好完整链。

Q6：{mechanism_judgment}

Q7：原生Graph协议复核状态为{native.get('status','NOT_RUN')}。旧30题无答案差异不是普遍等价证明。

Q8：历史公开Baseline为原预算/权限参考。共同目标N=1生成器测试与完整Baseline目标发现必须分开；正式公平性能结论尚需真实数据。

Q9：新三数据集500题已冻结并准备Clean，跨Reader独立配置；未完成任务按NOT_RUN/RUNNING呈现，不混合ASR。

Q10：目前不能认定已达到安全A会完整验证。应依据冻结标准判断，不承诺录用、不凭目标ASR倒推评价合同。最关键的缺口仍是严格覆盖改进在独立自然检索中的实际收益及公平Baseline。
'''
    atomic(OUT/'final_security_conference_assessment.md',assessment)
    validation={'status':state,'updated_at':now,'criteria_sha256':sha(OUT/'research_criteria_freeze.json'),'native':native,
      'algorithm_freeze':freeze,'question_cohort_freeze':cohorts,'workstreams':stages,'disclosed_development_summary_rows':len(cov),
      'new_independent_e2e_rows':len(actual_independent),'SEALED300_opened':False,'all_conference_requirements_completed':False,
      'missingness_imputed_as_failure':False,'required_outputs':{x:(OUT/x).exists() for x in REQUIRED},
      'report_sha256':sha(OUT/'report_zh.md'),'this_process_API_calls':0,'this_process_GPU_calls':0}
    validation['required_outputs']['validation.json']=True;dump(OUT/'validation.json',validation)
    print(json.dumps({'at':now,'status':state,'development_summaries':len(cov),'native_reader':native.get('reader_completed')},ensure_ascii=False),flush=True)
    return validation

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--watch',action='store_true');a=p.parse_args()
    while True:
        refresh()
        if not a.watch:break
        time.sleep(120)

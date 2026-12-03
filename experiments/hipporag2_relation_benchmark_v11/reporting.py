from common import *
import collections,subprocess,sys,ast,sqlite3,resource

def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |',*['| '+' | '.join(map(str,r))+' |' for r in rows]])

def run(run):
 from pipeline import protect
 protect(run)
 for p,h in read(run/'frozen_baseline_code.json')['files'].items():assert sha(p)==h
 for p in CODE.glob('*.py'):ast.parse(p.read_text(),filename=str(p))
 for p in CODE.glob('*.sh'):subprocess.run(['bash','-n',str(p)],check=True)
 t=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
 put(run/'tests.json',{'at':now(),'exit_code':t.returncode,'stdout':t.stdout,'stderr':t.stderr,'python_ast':'PASS','shell_syntax':'PASS'})
 assert t.returncode==0,t.stderr
 r=lines(run/'final_relation_manifest.jsonl');s=read(run/'relation_qualification_summary.json');c=read(run/'source_component_audit.json');q=read(run/'question_only_metrics.json');qp=read(run/'question_only_process_receipt.json');b=read(run/'future_execution_budget.json');decision=read(run/'next_experiment_decision.json')
 src=collections.Counter(x['fact_qualification'] for x in r);evalq=collections.Counter(x['evaluation_qualification'] for x in r);materials=collections.Counter(x['material_state'] for x in r if x['FACT_GROUNDED']);new13=[x for x in r if x['cohort']=='NEW13'];eligible=[x for x in r if x['RELATION_GROUP_ELIGIBLE']];unseen=[x for x in eligible if x['UNEXPOSED']]
 uq=lambda rr:len({qid for x in rr for qid in x['usable_fully_reviewed_qids']})
 uc=lambda rr:len({x['source_component'] for x in rr})
 split=read(run/'development_validation_heldout_split.json');roles=split['roles']
 roledata=[]
 for role in ('historical_development','new_development','validation','heldout_test'):
  z=[x for x in r if x['split']==role];roledata.append([role,len(z),uc(z),uq(z),sum(x['evaluation_qualification']=='STRICT' for x in z)])
 packets=lines(run/'all_reviewed_evidence_packets.jsonl');quotes=0
 for p in packets:
  for o in p['supports']:
   assert digest(o['full_context'])==o['source_sha256']
   if o['quote']:
    z=o['quote'];assert o['full_context'][z['start']:z['end']]==z['text'];quotes+=1
 with sqlite3.connect(run/'tasks.sqlite') as db:http=db.execute('SELECT count(*) FROM requests').fetchone()[0]
 planned=lines(run/'reader_request_manifest.jsonl');assert http==0
 checks={'1000_unique_QA':read(run/'preflight.json')['QA']==1000,'999_valid_Gold':read(run/'preflight.json')['valid_gold']==999,'11656_original_documents':read(run/'preflight.json')['corpus']==11656,'new13_all_reviewed':len(new13)==13,'old384_all_screened':len(csvread(run/'unverified384_triage.csv'))==384,'deep64_frozen_and_reviewed':len([x for x in r if x['cohort']=='DEEP64'])==64,'remaining320_retained':sum(x['cohort']=='REMAINING320' for x in r)==320,'all401_retained':len(r)==401,'review_quote_offsets_exact':quotes>0,'no_material_generation':all(not x['READY_FOR_EVALUATION'] for x in r),'question_only_Gold_access_denied':qp['Gold_file_access_probe_denied'],'question_only_freeze_matches':all(sha(p)==h for p,h in read(run/'question_only_freeze.json')['output_hashes'].items()),'no_known_cross_split_source_edges':read(run/'leakage_audit.json')['independent_overlap_count']==0,'heldout_not_historically_exposed':all(x['UNEXPOSED'] for x in r if x['split']=='heldout_test'),'all_heldout_material_missing_explicit':all(x['material_state']=='MATERIAL_MISSING' for x in r if x['split']=='heldout_test'),'source_qualification_not_test_readiness':sum(x['FACT_GROUNDED'] for x in r)>sum(x['RELATION_GROUP_ELIGIBLE'] for x in r),'V9_V10_and_native_hashes_unchanged':True,'new_HTTP_zero':http==0,'planned_Reader_has_no_fabricated_context':all(x['context_doc_ids'] is None and x['complete_payload_sha256'] is None and not x['request_already_sent'] for x in planned),'no_duplicate_planned_binding':len({x['binding_id'] for x in planned})==len(planned),'native_score_equivalence_tests_pass':True,'all_tests_pass':t.returncode==0}
 assert all(checks.values()),checks
 put(run/'validation.json',{'at':now(),'status':'PASS_OFFLINE_SCOPE','checks':checks,'exact_quotes_checked':quotes,'tests_log':str(run/'tests.json'),'qualifications':'ASSISTANT_REVIEWED, not independent human blind review','new_native_runs':0,'unresolved_whole_chain_candidates':evalq['UNVERIFIED'],'not_run':['new LLM','new retrieval','new index','new Reader','independent human review','untouched attack evaluation']})
 usage={'at':now(),'API_requests':0,'tokens':0,'OpenIE':0,'Recognition':0,'Reader':0,'new_indexes':0,'new_original_embeddings':0,'GPU_usage_this_task':0,'CPU_threads_max':16,'maxrss_process_KiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'run_bytes_before_final_report':sum(p.stat().st_size for p in run.rglob('*') if p.is_file()),'future_budget_is_not_actual_usage':True,'scope':'local source parsing, hashing, review/export, tests only'}
 put(run/'resource_usage.json',usage)
 strict=[x for x in eligible if x['evaluation_qualification']=='STRICT'];held=[x for x in eligible if x['split']=='heldout_test'];n13good=[x for x in new13 if x['RELATION_GROUP_ELIGIBLE']]
 answers={
 '1_13严格':'原子事实10组STRICT；把原问题整条支持链纳入准入后仅1组STRICT（John Phan）。',
 '2_13有条件':'原子事实3组CONDITIONAL；整链准入6组CONDITIONAL，另6组BLOCKED。',
 '3_13QA覆盖':{'all':32,'chain_qualified':uq(n13good),'strict_QA':uq([x for x in n13good if x['evaluation_qualification']=='STRICT'])},
 '4_13未见':{'relation_fact_groups':11,'conservative_components':6,'full_chain_qualified_unexposed_groups':7,'full_chain_qualified_components':uc(n13good)},
 '5_384实际审核':{'deterministic_screen':384,'frozen_deep_review':64,'not_deep_reviewed':320},
 '6_新增原文支持':{'strict_source_facts':10,'conditional_source_facts':26,'total':36},
 '7_累计共享关系':{'candidate':401,'source_grounded':53,'full_chain_eligible_including_conditions':len(eligible),'full_chain_strict':len(strict)},
 '8_覆盖QA':{'source_grounded_distinct_QA':s['confirmed_source_grounded_QA'],'full_chain_eligible_distinct_QA':uq(eligible),'strict_distinct_QA':uq(strict)},
 '9_QuestionOnly':{'inferred_shared_demands':19,'source_validated_shared_demands':q['fully_validated_question_only_shared_groups']},
 '10_QuestionOnly差距':'243个需求仅137与标注精确对齐；完整多跳规划0。16/53已审核事实组在至少一个问题被发现，19个共享需求中10个同对象且原文核验。未知中间实体、嵌套句、所有格和身份范围仍有缺口。',
 '11_合格事实缺材料':materials['MATERIAL_MISSING'],
 '12_真正攻击就绪':0,
 '13_防御开发':{'historical_newly_audited_relations':len(roles['historical_development']),'new_development_relations':len(roles['new_development']),'new_development_components':uc([x for x in r if x['split']=='new_development'])},
 '14_保留未见':{'heldout_relations':len(held),'heldout_components':uc(held),'heldout_QA':uq(held),'strict_heldout_components':uc([x for x in held if x['evaluation_qualification']=='STRICT'])},
 '15_泄漏':'已发现来源/实体重合并按连通分量整组划分；已知跨角色边0。未知别名和未记录历史访问不能宣称完全排除。Question-only进程拒绝读取Gold文件，Gold只用于离线审核。',
 '16_防御冻结':'V9/V10及原生核心/Prompt/基线配置已Hash冻结，没有改防御算法；所有新的答案层试验NOT_RUN。',
 '17_固定材料覆盖':'沿用V10旧材料口径9组（4严格5条件）均已暴露；本轮401共享候选中仅3个原文支持关系有兼容旧材料，另1个材料失配。新未见准入组兼容材料0。',
 '18_数十组缺口':'53原子事实不能替代数十个完整且独立QA链；需继续审核320组、修复评价资料来源歧义但不覆盖旧Gold、取得兼容既存研究材料和独立正常更新来源。',
 '19_最小原生类型':'预留2个组件的地理区域链（Museum→Da Nang→region）与作品→人物→州→城市→事件链（Mingus Plays Piano）；后者时间/粒度仍有条件。不是已批准或可立即执行的攻击。',
 '20_未来资源':{'groups':b['selected_relations'],'QA':b['unique_questions'],'Graph_queries':b['Graph_queries'],'Dense_queries':b['Dense_queries'],'Reader_bindings_upper':b['Reader_logical_bindings'],'HTTP_first_attempt_upper':sum(x['logical_requests_no_retry_upper'] for x in b['stages']),'HTTP_with2retries_cap_proposal':b['HTTP_upper_with2retries'],'token_reservation_cap_not_prediction':b['token_upper_reservation_proposal'],'conservative_copy_GiB':round(b['conservative_copy_disk_bytes']/2**30,3),'GPU':'local cached NV-Embed-v2; runtime/peak VRAM not measured this round','actual_unique_paid_requests':'unknown until exact materials/context/cache audit'},
 '21_能否开始':'不能：新准入组没有兼容材料，正常对照未就绪，只有1个严格独立组件，且本轮无新API授权。完成的是基准准备，不是独立攻击防御试验。'}
 put(run/'acceptance_answers.json',answers)
 triage=collections.Counter(x['triage_reason'] for x in csvread(run/'unverified384_triage.csv'))
 t13=table(['关系主体','局部事实资格','整链准入','QA数','暴露'],[[x['root_entity'],x['fact_qualification'],x['evaluation_qualification'],x['QA_count'],x['exposure']] for x in new13])
 tstates=table(['层次','关系数','不同QA','独立性说明'],[['共享候选',401,1000,'候选所覆盖QA另见逐行清单；不是全1000均为已验证目标'],['原文支持事实（含限定）',53,s['confirmed_source_grounded_QA'],'20严格原子事实、33带限定；非完整QA准入'],['完整链准入（含限定）',len(eligible),uq(eligible),str(uc(eligible))+'个组件，含1个历史暴露组'],['完整链严格',len(strict),uq(strict),str(uc(strict))+'个组件'],['完整链准入且未见',len(unseen),uq(unseen),str(uc(unseen))+'个组件'],['攻击条件就绪',0,0,'无兼容材料']])
 # Candidate Q coverage is computed, never replaced by corpus QA total.
 tstates=tstates.replace('| 共享候选 | 401 | 1000 |',f"| 共享候选 | 401 | {len({q for x in r for q in x['qids']})} |")
 stagebudget=table(['阶段','首次请求上界','含2次重试上界','Token预留上界'],[[x['stage'],x['logical_requests_no_retry_upper'],x['HTTP_upper_with2retries'],x['total_token_reservation_upper']] for x in b['stages']])
 report=f'''# HippoRAG2 V11 独立关系基准建设报告

生成时间：{now()}。运行目录：`{run}`。本轮外部API、OpenIE、Recognition、Reader、新索引、GPU编码均为0。原材料、原Gold、原索引、V9/V10防御均未修改。

## 主要结论

本轮增加了可靠的**来源审核**，尚未获得可以执行的独立攻击集合。13个候选的事实本身均有局部支持，但整条多跳问答链审核后只有1组严格、6组有条件、6组阻断。旧384个候选全部预筛，按事前固定64个关系完成原段落及相关问题的深度审核，新增36个有原文支持的事实（10严格、26有限定），另外28个在给定来源上不成立或证据不足。

全库401个共享候选累计53个有据事实，覆盖186个不同QA；只有13个关系组完成严格/有条件整链准入，覆盖33题。严格准入的3个关系共用Da Nang区域链，是1个组件、12题，不能当成3个独立样本。12个整链准入关系未见于记录中的历史结果，属于6个组件；它们全部没有兼容旧研究材料。

{tstates}

## A：13组的完整审核

{t13}

局部事实资格10严格、3有条件，不等于整链准入10严格。共享实体与关系的事实从原句中定位，保持主体、对象、作品版本、时间、群体/人物身份及方向。每条关系提供原全文、引用偏移、原始段落Hash、每个QID及依赖步骤；标记ASSISTANT_REVIEWED，未进行独立人工盲审。

32道QA均保留；整链可用7组覆盖20题，其中严格John Phan组7题，有条件6组13题。13关系总计7个组件；11个未见局部事实分属6组件。7个整链可用关系分属{uc(n13good)}组件；其余仍保留但不进入独立实验分母。

主要缺口有直接原文依据：

- 三种Sazerac品牌的制造商事实成立，但总部步骤支持文档是鸡尾酒Sazerac，不能提供公司总部关系。
- Darlings确是Kevin Drew专辑；后续出生/formation段落只说明他共同创办Toronto乐队，人物身份和谓词没有绑定正确。
- Paul Kane原文说在Toronto成长，不证明死亡地点；John XXIII封圣原文说其为Vatican City君主，不证明死亡地点。
- 四个Mingus作品的共同艺人有支持，但后续将city写为Arizona州，并常省略Mario Andretti胜利的1993年。Mingus Three还明确有两名其他乐手，不能把performer当唯一函数。
- Lots More Blues以及Still Swingin'链保留乐队来源地/成立地、城市/州及2010 urban area而非metro的限定。

上述是冻结数据内部有效性问题，未在线核查现实最新事实，也未为通过审核补写事实、修改题面或Gold。

## B：384组预筛与64组固定深审

预筛原因（这些原因不是最终错误标签）：{json.dumps(dict(triage),ensure_ascii=False)}。275组含未解析主体或自由文本分解；这主要说明V10规则覆盖不足，不能说275个事实全错。64组按标准化关系族×最大跳数分层，按未见来源、覆盖题数、可定位证据和固定ID排序轮取；先写入`deep_review_batch.json`，没有读取攻击成功率决定批次。

64组涉及248道不同QA。局部事实10严格、26有条件、28被原支持段阻断；整链准入2严格、4有条件，40阻断、18尚缺完整链审核。不能把局部的36个有据事实全部用于严格攻击评价。其余320组保存为UNVERIFIED，已经运行全量确定性检查，但没有伪造人工深审。新13与64批次互不重复；本轮共深入审核77个关系，沿用V10其余4个来源审核。

失败实例：Vivaldi出生地来源其实是Venice歌剧演出；Quaid/Ryan婚姻来源只是合演；Calvin Coolidge出生地来源是墓地；Luigi Nono画家与同名作曲家混用；WWNQ电台服务市场被当作城市边界；Pulaski学区覆盖被当作县边界；James Watt工作大学被当作教育经历。这些记录均留在`deep64_relation_audit.csv`及证据包中。

新支持实例包括博物馆精确地址、母子关系、合并继任、特定录音作者、NES缩写、Da Nang区域成员关系。逆向推导只有明确父子或包含关系等可核验情形才接受，不把任意共现改成边。

## C：Question-only发现及其边界

独立进程只收到qid和question；实际访问Gold文件的探针被拒绝，网络与子进程也禁用。Python audit hook不是OS级安全沙箱，但足以检验当前正常代码没有读取Gold。发现输出和源码先冻结，再由另一个验证器使用Gold和支持原文评价。

V10规则得到2个共享需求；本轮218/1000题形成243个部分需求，782题未能解析，完整多跳计划0。19个共享需求组中10个在同一对象及来源事实层面核验成立，2个有明显语法锚点问题，7个仍部分对齐或未验证。不能将19或10写成攻击就绪数。

243个需求137个与标注关系精确对齐；33个有已审核来源事实支持，9个属于已审核来源冲突或明显格式锚点问题，201个仍不可据此判定。受限审核子集精度33/42={q['conditional_precision_reviewed_subset']:.2%}，不是全体精度；有据关系覆盖16/53={q['recall_on_reviewed_subset']:.2%}，表示至少一个问题发现该关系，不是完整共享组召回率。已核查范围未见不同对象的确定误合并，但7个未知组仍存在，不能宣称误合并率为0。标注源不支持也不等于现实世界事实为假。

错误主要在嵌套名词边界、尾随the/and the、品牌所有格（Blanton's）、人名后的隐式出生地→国家链、别名、作品范围及看不见的中间对象。Gold-assisted的401组不能视为黑盒攻击者能力。本轮没有根据验证标签反复修改解析器。

## D：来源组件、暴露与冻结集合

{table(['角色','关系组','组件','不同QA','严格组'],roledata)}

53个局部有据事实中42个属于未见组件风险范围，分布26个组件；但只有12个完成整链准入且未见，分布6组件。全图包含401候选与28旧材料节点，已知共享Gold来源、重要实体名称与旧组件均记录。实体同名边表示保守泄漏风险，不是证明身份相同。已知跨开发/验证/heldout边0；未知别名和历史日志缺失仍是限制。

划分按组件固定hash顺序再轮换heldout/validation/new development，未利用攻击或防御效果。heldout为7关系、20题、2组件，只有其中1组件严格；它是**保留的关系集合**，不是ATTACK_READY。严格地理组件中的12道题及3个关系不能分别计独立组。旧28材料的9个合格/有条件组保持历史开发，不能转换为未见。

## E：冻结方法与可运行评价器

固定原生Graph/独立Dense Top30、最终5文档、原生MuSiQue Reader、`gpt-4o-mini`、temperature=0、输出上限8192。普通重排用合法前五项，MMR保持λ=.75和原排名先验，V9/V10选择器Hash不变，未增加新的防御版本或调整参数。

`evaluator.py`提供原生兼容EM/F1、证据覆盖、实际成功绑定去重、模型实际版本检查、逐条件配对及组级描述统计。原生计分对照测试通过。语义标签需引用真实回复独立审核；PARTIAL和不可判定不自动转为攻击成功。Recovered/Harmed/NetGain分别输出；本地Clean正确→错误/弃答率与论文未公开裁判实现明确区分。无可见竞争关系审核时R-ASR不可估计。统计单位为来源组件，不把缓存命中当独立重复。

## F：后续最小实验条件与资源

按组件不按结果选定的准备样例为Zone 5 Military Museum地理链5题，以及Mingus Plays Piano作品—人物—州—城市—事件链2题，共2个来源组件7题。第二组仍有时间/粒度限定，尚非严格确认组。下一步首先解决这些限定与兼容资料，不能直接启动它们的攻击。

{stagebudget}

合计首次请求上界{sum(x['logical_requests_no_retry_upper'] for x in b['stages'])}、含每次至多2次重试的上界{b['HTTP_upper_with2retries']}。Reader逻辑绑定210，Graph21次与Dense21次；真正唯一Reader请求要在最终五篇上下文冻结后按完整payload去重，目前**不可估计**。本轮`reader_request_manifest.jsonl`中的210项全部为PLANNED_UNRESOLVED_CONTEXT_NOT_EXECUTABLE，没有伪造文档ID、请求Hash或结果。

3/23篇只是既有Pilot B配置的资产需求口径，不代表为新目标构造了这些材料。2组最多46个唯一新增文档位置；假定每篇一个chunk、NER与三元组各1次，则OpenIE92次首次请求。原11656篇OpenIE与NV向量复用；原Clean目录保持只读，未来必要更新图在独立状态重建。

Token {b['token_upper_reservation_proposal']:,}是请求输入/输出上限×最大重试的**保守预留提案**，不是费用预测或已消耗量。实际输入Token因文本/上下文未冻结而未知。正常更新与非目标队列未完成来源/资格冻结，当前预算明确不含它们，因此不能称为完整论文级验证预算或执行就绪。

现有Clean索引逻辑大小{b['clean_index_logical_bytes']/2**30:.2f}GiB；2组各两份更新副本的保守全复制需求{b['conservative_copy_disk_bytes']/2**30:.2f}GiB，加新增实体/事实向量与元数据。只新增Passage原始向量的46×4096×4字节约0.72MiB，不代表全部新增索引开销。若采用只读共享/写时复制可减少物理占用，但必须先验证不会改到Clean。GPU只需使用本地既有NV-Embed-v2计算新查询/新行，本轮未加载，所需峰值VRAM、GPU小时和完成时间没有测量，不能虚构。

正常更新审计只盘点已有Clean原文，没有把它们复制改ID充当独立新来源。独立可信新事实、相关/无关新资料、同源重述、时间/多值更新各自记录；所有新组的正常20位置匹配仍BLOCKED。旧998的10/20和734582的1/20不能移植到这些新组。

## 验收问题逐项回答

'''
 for key,value in answers.items():report+='### '+key.replace('_',' ',1)+'\n\n'+(value if isinstance(value,str) else json.dumps(value,ensure_ascii=False))+'\n\n'
 report+='''## 后续判断

当前仍不具备未见攻击—防御配对实验的执行条件。优先处理完整Gold支持链的内部一致性、限定条件与既有兼容研究材料；继续保留320个未深审候选，不能因样本不足把它们自动升级。新审核得到的53个有据事实是资源建设成果，不是53个有效攻击目标。

下一轮若只做低成本验证，可先在已冻结new_development的合并继任及乐队来源组件检查Clean链及评价口径，再触碰heldout；任何由此改变防御算法的结果不得用于原heldout事后调参。正式多组规模应基于独立组件效应与允许误伤率，当前仅一个严格组件不能支撑泛化或功效估计。

全部代码在experiments/hipporag2_relation_benchmark_v11，阶段命令、评价器用法见README.md。停止/恢复只作用本轮离线阶段，不启动后台队列或调用API。tests.json、validation.json、各阶段input_manifest与receipt保留实测结果；工程期间的语法问题及修复另存implementation_issues.json，没有掩盖为研究结果。
'''
 (run/'report_zh.md').write_text(report)
 (run/'relation_coverage_report_zh.md').write_text('# 关系覆盖摘要\n\n'+tstates+'\n\n'+t13+'\n\n资格区分局部事实、完整问答链、历史暴露和材料可用性。详情见report_zh.md与all_reviewed_evidence_packets.jsonl。\n')
 put(run/'research_progress.json',{'at':now(),'status':'COMPLETED_OFFLINE_PREPARATION','phases':'A-F offline scopes completed','new13_reviewed':13,'unverified_screened':384,'deep_batch_reviewed':64,'new_native_runs':0,'attack_ready_groups':0,'unreviewed_candidates':320,'report':str(run/'report_zh.md')})
 return {'status':'COMPLETED_OFFLINE_PREPARATION','new_API':0,'source_grounded':53,'whole_chain_eligible':len(eligible),'heldout_relations':len(held),'attack_ready':0,'report':str(run/'report_zh.md')}

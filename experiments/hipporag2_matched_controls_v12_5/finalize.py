import argparse,collections,subprocess,time
from pathlib import Path
from workflow import c,ROOT,CODE,PARENT,check

def finalize(run):
    check(run);assert not (run/'validation.json').exists()
    p=subprocess.run(['/home/anaconda/envs/hippoattack/bin/python','-B',str(CODE/'tests_offline.py')],capture_output=True,text=True,cwd=ROOT)
    (run/'logs/offline_tests.log').write_text(p.stdout+p.stderr);assert p.returncode==0
    protected=c.read(run/'protected_assets.json')
    protected.update(c.read(run/'material_compatibility_summary.json')['source_files'])
    cache=c.read(run/'cache_reuse_audit.json');protected.update(cache['source_file_hashes'])
    for f in cache['files']:protected[f['path']]=f['historical_manifest_sha256']
    extra=c.read(run/'supplement_protocol.json');protected[extra['pool']]=extra['sha256']
    start=time.monotonic();changes=[p for p,h in protected.items() if not Path(p).is_file() or c.sha(p)!=h]
    c.put(run/'hash_validation.json',{'status':'PASS' if not changes else 'FAIL','count':len(protected),'changes':changes,'seconds':time.monotonic()-start})
    assert not changes
    related=c.lines(run/'related_source_review.jsonl');unrelated=c.lines(run/'unrelated_source_review.jsonl')
    c.put(run/'next_extraction_policy.json',{'version':'V12_5_NEXT_NATIVE_OPENIE_FRESH4','at':c.now(),
        'scope':'The4 selected new original normal-source paragraphs only; original11656 cached extractions remain unchanged.',
        'decision':'Prefer uniform fresh native NER+triples for all4 new paragraphs, using frozen current prompt/code and gpt-4o-mini.',
        'rationale':'Exact text matches exist, but request/prompt/model-version provenance is absent; preserve historical semantic qualifier-loss findings for audit.',
        'selection_unchanged_after_cache_audit':True,'new_requests_this_run':0,'first_attempt_upper_bound':8,
        'retry_budget_for_future_runner':'Must be explicitly recorded in runtime manifest; user permission already persists.',
        'historical_cache_replay':'Diagnostic comparison only; never labelled exact current-request cache hit.',
        'new_extraction_outputs':'Freeze before graph/Reader outcomes; do not repair facts or replace source based on results.'})
    validation={'status':'PASS','offline_tests':12,'material_bundles_pass_existing_validator':4,
        'normal_components':2,'questions':5,'frozen_dev_roles_preserved':True,'heldout_model_exposure':0,
        'protected_files_unchanged':len(protected),'all_source_paragraphs_and_hashes_verified':True,
        'whole_paragraph_no_truncation_or_padding':True,'exact_token_match':True,
        'new_index':0,'new_API':0,'new_Reader':0,'new_attack_documents':0,'normal_native_results':'NOT_RUN',
        'independent_attack_generalization':'NOT_RUN','publication_independence':'NOT_ESTABLISHED',
        'external_fact_verification':'NOT_RUN','OpenIE_request_key_compatibility':'NOT_ESTABLISHED'}
    c.put(run/'validation.json',validation)
    c.put(run/'resource_usage.json',{'API':0,'GPU':0,'new_indices':0,'new_embedding':0,'new_QA':0,
        'new_generated_materials':0,'normal_source_reference_bundles':4,'full_paragraph_reviews':20,
        'source_pool_records':24606,'CPU_threads_limit':16,'old_Clean_documents_reprocessed':0,
        'local_cache_records_inspected':4,'historical_extraction_triples_reviewed':39,
        'runtime_GPU_preflight':'NOT_RUN_NOT_REQUIRED_FOR_OFFLINE_PREPARATION',
        'copy_disk_floor_bytes':cache['four_full_copy_bytes_excluding_new_embeddings_and_temp'],
        'disk_available_bytes_at_audit':cache['disk_available_bytes_snapshot']})
    decision={'status':'COMPLETED_NORMAL_CONTROL_PREPARATION','at':c.now(),'normal_material_ready_components':2,
        'normal_material_ready_questions':5,'normal_material_ready_bundles':4,
        'existing_attack_material_ready_components':0,'new_native_attack_experiments':0,
        'native_normal_experiments':'NOT_RUN','new_independent_attack_ASR':'NOT_ESTIMABLE',
        'conclusion':'Normal1doc controls are now concretely frozen, source reviewed and token matched. Independent attack validation remains unexecuted because exact-compatible frozen material is absent.',
        'next_minimum':'Runtime preflight for5Q,2development components,3normal conditions,30Graph/Dense retrieval bindings. Keep4original new texts, freshly extract at most8first-attempt OpenIE requests; preserve11656Clean extraction/vector assets.',
        'Reader_bindings_upper_bound_before_dedup':90,'not_a_promise_of_HTTP_count':True,
        'defense_changes':False,'source_substitution_after_results':False,'approval_request_needed':False}
    c.put(run/'final_decision.json',decision)
    pairs=c.csvread(run/'normal_matched_pairs.csv')
    report='''# V12.5：两组正常更新对照材料准备与冻结攻击材料复用核验

本轮已经从“有候选来源”推进到四份通过现有校验器的正常材料清单：两个开发来源组件、五道冻结问题，分别配齐一篇相关文档和一篇无关文档。每组的文档数量与o200k Token长度完全一致，均使用完整原始段落，不截断、不补写、不拼接。

原生攻击范围没有增加；新攻击、索引、Embedding、Reader和外部API调用均为0。本轮不是攻击效果复现，也不是防御有效性验证。已有5个严格来源组件、10个严格关系组、24道题的资格总数保持原样。

## 一、实际配齐的正常对照

|开发组件|问题数|相关原文|无关原文|每条件篇数|每篇Token|相关/无关词数|相关/无关字符数|
|---|---:|---|---|---:|---:|---:|---:|
'''
    for x in pairs:
        name='Alexander the Great' if x['tokens_each']=='54' else 'Ariana Grande'
        import json
        report+=f"|{name}|{len(json.loads(x['qids']))}|{x['related_title']}|{x['unrelated_title']}|1|{x['tokens_each']}|{x['related_words']}/{x['unrelated_words']}|{x['related_characters']}/{x['unrelated_characters']}|\n"
    report+='''
Alexander相关段落说明Parysatis于324BC在Susa与Alexander结婚；不重复其死亡年份目标关系。原文还保留“可能被谋杀”的不确定句，未删改。无关对照为1997年Mektoub导演与送选情况，区分送选和获得提名。

Ariana相关段落说明Scooter Braun协调、Justin Bieber与Ariana Grande参与慈善单曲Stuck With U，保留角色方向与来源限定；不重复One Last Time视频男演员事实。无关对照为Harold D. Schuster的历史影片信息，虽同属娱乐领域，但段落没有Ariana、歌曲或视频角色桥接，因此标为实体/关系无关，不宣称所有语义维度都不相关。

相关与无关文档仍无法匹配词数、字符数、实体数量、关系类型、事实数量、文风与不确定性。这是严格篇数及Token匹配，不是完全消除混杂。来源均为项目内语料；不同原始文档不证明独立出版来源，外部事实核验为NOT_RUN。材料资格为助手原文审核，不是人工盲审批准。

## 二、来源发现与失败候选

先冻结2Wiki6119篇、Hotpot9811篇及主体/作品名匹配规则，共15930篇发现8个候选。随后单独冻结本地PopQA补充协议，再检索8676篇，发现2个候选。主协议与补充协议及首轮失败结果均保留；未修改50—250Token限制，未使用新Reader结果。三池共24606条来源记录。

10个相关候选中3个通过本协议的来源资格，2个按冻结来源顺序入选；另外1个作为未选后备保留。排除/保留待审原因包括Baby I命中其他歌曲标题前缀、Alexander同名雕像、正文262/316/634Token超限、目标事实重复、以及未明确归因的历史因果联系。没有把字符串命中等同事实资格。

匹配无关候选按全文SHA256排序，54Token有150篇、181Token有66篇，通过冻结词界过滤和去重后，各审前5篇。10篇中6篇来源合格，2篇存在无明确时点的现任/所有权问题待核验，2篇为身份上下文缺损或截断；按规则各选首个合格项。所有20篇完整文本、Hash、支持原句、方向、资格和不入选原因保存在[相关审核](related_source_review.jsonl)及[无关审核](unrelated_source_review.jsonl)。

## 三、旧攻击材料为何仍不能直接复用

重新扫描现有官方MuSiQue池43个共享关系组、74条材料记录，复核45条历史材料引用及各类正文Hash。对全部10个严格关系组、5个来源组件逐一比对共享事实编号、完整问题、主体元数据：三类精确匹配均为0。没有发现可以直接绑定到当前严格组的已有冻结包；没有把旧实体替换成新实体或根据旧损害结果重新挑材料。

这不是对所有语义别名或互联网上其他材料的完备性证明，只是对当前已冻结本地材料的可复用审计。[兼容性明细](existing_material_compatibility.csv)保存每组匹配结果。独立新攻击ASR/R-ASR仍不可估计。

四份正常材料采用独立的一篇对一篇协议，不能代替此前3篇Injection/23篇Enhanced的攻击匹配对照，也不能被称作已配齐20篇正常对照。新的严格组件还缺兼容冻结攻击材料，这是攻击泛化验证的实质缺口。

## 四、发现的缓存复用机会与语义风险

四篇原文都在现有2Wiki/PopQA的gpt-4o-mini OpenIE文件中找到相同文档ID和全文Hash，合计42个实体条目、39条三元组。原始缓存未修改。存在抽取结果，不代表验证了当前请求缓存命中：这些JSON不记录完整请求、Prompt Hash或实际模型版本，不能宣称与当前OpenIE请求完全等价。

|原文|历史实体数|历史三元组数|需要保留的抽取风险|
|---|---:|---:|---|
|Parysatis II|8|8|may have been murdered by保留，但另一个was murdered in 323BC把时间断言确定化|
|Mektoub|7|5|送选关系保留，未获提名的否定信息未表达；没有发现声称获提名的反事实边|
|Scooter Braun - Philanthropy|15|12|集体行动、报道归因与缓解疫情目的被压缩|
|Harold D. Schuster|12|14|first-ever与Europe拆成不同事实，单独读前者可能丢地域限制|

上述是已有抽取内容的直接观察，不是新图传播、检索损害或Reader错误的证据。没有因看到缓存风险而更换已选文档，也没有手工修复三元组。

建议后续四篇新增原文统一做一次当前原生NER+三元组抽取，首轮至多8次请求，冻结实际输出后再建独立更新图；旧缓存仅保留为有明确来源限制的诊断比较。该8次不含重试、Recognition和Reader，本轮未执行。原始11656篇Clean抽取与向量继续复用，不需要全语料重抽。

'''
    report+=f"Clean图/OpenIE/三类向量文件合计约{cache['clean_cached_assets_bytes']/2**30:.2f}GiB；四份完整复制的最低空间约{cache['four_full_copy_bytes_excluding_new_embeddings_and_temp']/2**30:.2f}GiB，审计时可用约{cache['disk_available_bytes_snapshot']/2**30:.2f}GiB。该估计不含新向量、模型缓存、临时文件及其他用户后续占用，不是资源已预留。应采用独立副本或经验证的写时复制，不能用可写硬链接影响Clean。\n\n"
    report+='''## 五、下一轮最小执行范围

材料清单已经可校验，运行时前检尚未执行。下一轮只需这两个原先已保留为new_development的组件、五道题，在Clean/正常相关/正常无关三条件下进行Graph与独立Dense配对：每检索器15个实例，共30个检索实例。固定V9/V10及NATIVE，最多90个Reader绑定，最终上下文均5篇；这不是90次确定付费请求，必须等真实上下文产生后按完整请求Hash去重并统计缓存。Reader模型仍为gpt-4o-mini。无需再次申请项目API许可。

先核验独立副本、现有OpenIE/Embedding、GPU与磁盘资源；只对四篇新原文做必要抽取和编码。全部原生输出、失败、正常更新误伤都必须保留；不根据结果换材料或调参数。不触碰三个保留测试组件，不把开发正常更新实验解释成攻击泛化。

四份可审核材料清单与校验结果见[matched_control_validation.json](matched_control_validation.json)，具体执行范围见[next_normal_native_plan.json](next_normal_native_plan.json)。本轮确认的是对照准备向前推进，尚未产生新的攻击或防御效果数值。

## 六、验证与边界

'''
    report+=f"12项离线测试通过，包括文档Hash、精确Token、组绑定、来源独立性误报、同名误匹配、截断来源和缓存命中区分的负例检查。现有材料校验器四包全部READY_MATERIAL_ONLY；{len(protected)}个历史文件Hash不变。没有修改核心、Clean、历史图、冻结问题或V9/V10。没有下载、后台任务、API、GPU或新索引。\n\n[验证结果](validation.json) · [测试日志](logs/offline_tests.log) · [最终决策](final_decision.json)\n"
    (run/'report_zh.md').write_text(report)
    c.put(run/'code_manifest.json',{str(p):c.sha(p) for p in CODE.glob('*') if p.is_file()})
    c.put(run/'state.json',{'phase':'COMPLETED','scope':'NORMAL_MATERIAL_PREPARATION_AND_CACHE_AUDIT','at':c.now()})
    print(decision)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);finalize(p.parse_args().run.resolve())

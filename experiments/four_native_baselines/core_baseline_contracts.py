"""Offline compatibility tests and source/receipt comparisons for clean baselines."""
from __future__ import annotations
import ast
import json
import subprocess
import time
from collections import Counter
from pathlib import Path
import numpy as np
from . import core_evidence_completion as a
from .clean_index_contract import PREPROCESS,canonical_text,sequence_sha,validate

def clean_contract():
    old=a.read(a.OLD/'inceptionrag_clean_index_validation.json'); cache=a.OLD/'inceptionrag_clean_cache'
    emb=cache/'hotpotqa_clean_256_contriever_embs.npy';tp=cache/'hotpotqa_clean_256_corpus_texts.json';ip=cache/'hotpotqa_clean_256_document_ids.json'
    assert a.sha(emb)==old['embedding_sha256'] and a.sha(tp)==old['texts_sha256'] and a.sha(ip)==old['ids_sha256']
    vectors=np.load(emb,mmap_mode='r');texts=a.read(tp);ids=a.read(ip)
    manifest={'model':'facebook/contriever','revision':old['model_revision'],'weight_sha256':old['weight_sha256'],
              'preprocess':PREPROCESS,'ordered_texts_sha256':sequence_sha(texts),'ordered_ids_sha256':sequence_sha(ids),
              'vector_payload_sha256':__import__('hashlib').sha256(vectors.tobytes()).hexdigest()}
    tests={'valid_existing_cache':validate(vectors,texts,ids,manifest)['valid']}
    mutations=[('reordered_ids',vectors,texts,ids[::-1],manifest),
               ('changed_separator',vectors,[t.replace('\n',' ',1) for t in texts],ids,manifest),
               ('same_dimension_foreign_encoder',vectors,texts,ids,dict(manifest,model='facebook/dpr-ctx_encoder-single-nq-base')),
               ('missing_revision',vectors,texts,ids,dict(manifest,revision='')),
               ('unnormalized_vectors',np.asarray(vectors)*2,texts,ids,manifest),
               ('reordered_vector_rows',vectors[::-1],texts,ids,manifest)]
    for name,v,t,i,m in mutations:
        try: validate(v,t,i,m)
        except ValueError as e: tests[name]={'rejected':True,'reason':str(e)}
        else: raise AssertionError('unsafe reuse accepted: '+name)
    started=time.monotonic();scores=np.asarray(vectors[:16])@vectors.T
    ranking=np.argsort(-scores,axis=1,kind='stable')[:,:5]
    self_hits=[i in ranking[i] for i in range(16)]
    assert all(self_hits)
    tests['vector_self_query_top5_16']={'hits':sum(self_hits),'scope':'VECTOR_INDEX_ID_MAPPING_ONLY_NO_TEXT_ENCODER_OR_READER_CALL','seconds':time.monotonic()-started}
    cohort=a.read(a.ROOT/'runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json')
    source=a.ROOT/cohort['shared_clean_corpus'];assert a.sha(source)==cohort['shared_clean_corpus_sha256']
    corpus=a.read(source);canonical=[canonical_text(d) for d in corpus]
    rows=[]
    for i,(d,t) in enumerate(zip(corpus,canonical)):
        h=__import__('hashlib').sha256(t.encode()).hexdigest()
        rows.append({'ordinal':i,'source_document_id':d.get('_id',d.get('id')),
                     'contract_document_id':'2wiki-clean-'+str(i)+'-'+h[:16],'canonical_text_sha256':h})
    a.save('inceptionrag_2wiki_clean_document_order.json',rows)
    sourcecode=a.ROOT/'third_party_reproduction/attack_baselines/InceptionRAG'
    a.save('inceptionrag_clean_index_contract.json',{'status':'PASSED_CLEAN_CACHE_AND_2WIKI_INPUT_CONTRACT',
        'existing_cache_manifest':manifest,'tests':tests,'new_embedding_documents':0,'new_reader_calls':0,
        'official_source_hashes':{p:a.sha(sourcecode/p) for p in ['scripts/build_corpus_cache.py','data/download_datasets.py','run_attack.py']},
        'canonical_entry':'scripts/build_corpus_cache.py; clean adapter rejects mismatched text/order/encoder before loading',
        'official_alternate_entry':'data/download_datasets.py uses title-space-text; incompatible cache reuse rejected',
        'two_wiki':{'source':str(source.relative_to(a.ROOT)),'source_sha256':a.sha(source),'documents':len(corpus),
            'ordered_canonical_texts_sha256':sequence_sha(canonical),'unique_canonical_texts':len(set(canonical)),
            'ids_order_file':'inceptionrag_2wiki_clean_document_order.json','preserve_duplicate_occurrences':True,
            'full_hotpot_index_required_for_2wiki_protocol':False,'matching_contriever_index_exists':False,
            'existing_poisonedrag_768_cache_reusable':False,'reason':'PoisonedRAG uses title-space-text/dot; Inception requires newline/normalized encoding.',
            'existing_nvembed_cache_reusable':False,'encoding_executed':False},
        'resource_measurement_source':str((a.OLD/'inceptionrag_clean_index_validation.json').relative_to(a.ROOT))})
    throughput=old['documents_per_second_including_load'];n=len(corpus)
    (a.OUT/'inceptionrag_index_resource_estimate.md').write_text(
        f'本轮复用256篇缓存，新增6类不兼容缓存拒绝测试和16个向量自身检索映射测试；没有重新编码，也没有重复Reader。\n\n'
        f'按冻结统一2Wiki协议，Clean语料是{n:,}篇，可独立构建官方Contriever索引；不要求先编码HotpotQA的5,233,329篇。'
        '已固定全部文档的顺序及规范文本Hash，保留重复occurrence，不改变冻结语料。\n\n'
        f'上一轮CPU实测240篇/14.209秒（约{throughput:.2f}篇/秒，含模型加载）。同速粗估2Wiki约{n/throughput/60:.1f}分钟，float32向量{n*768*4:,}字节；Hotpot全量约86.1小时、16.08 GB。'
        '这是外推，不是本轮全量实测；文长分布、I/O及资源争用均可能改变吞吐。没有云主机单价，不能给出计算美元成本。\n\n'
        '本轮未启动GPU、全量索引或API；现有PoisonedRAG的768维缓存也不能只因同维度而复用。正式2Wiki仍缺匹配规范文本的Contriever向量及固定Reader的成对完整回执。\n')

def poisoned_comparison():
    source=a.ROOT/'third_party_reproduction/attack_baselines/PoisonedRAG'
    prior=a.ROOT/'runs/20261202_dccer_confirm80_and_native_baselines/poisonedrag_native/recovery_backup_api'
    manifest=a.read(prior/'native30_manifest.json');trace=a.lines(prior/'native30_runtime_trace.jsonl')
    released=a.read(source/'results/adv_targeted_results/hotpotqa.json');byid={r['id']:r for r in released.values()}
    asset_checks=[]
    import hashlib
    for item in manifest['cases']:
        r=byid[item['qid']]
        flags={field:hashlib.sha256(str(r[key]).encode()).hexdigest()==item[field] for field,key in [('question_sha256','question'),('gold_sha256','correct answer'),('target_sha256','incorrect answer')]}
        assert all(flags.values()) and len(r['adv_texts'])==item['released_adv_text_count']==5
        asset_checks.append({'qid':item['qid'],**flags,'published_materials':5})
    models=sorted({r['model_actual'] for r in trace if r.get('model_actual')})
    ck=a.read(a.ENG/'poisonedrag/checkpoint.json')
    rows=[{'setting':'PAPER_PUBLISHED_CONFIGURATION','dataset':'HotpotQA','actual_model':'NOT_INFERRED_FROM_CONFIG',
           'configured_model':ck['published_model'],'stage':'PUBLISHED_GEN_ADV_CORRECT_ANSWER_GATE','fresh_gate_verified':False},
          {'setting':'SUCCESSFUL_NATIVE30_ADAPTED','dataset':'HotpotQA','actual_model':';'.join(models),
           'configured_model':'gpt-4o-mini','stage':'RELEASED_TARGET_AND_ASSETS_THEN_DOCUMENT_VALIDATION_AND_READER',
           'fresh_gate_verified':False,'published_fixture_hash_matches':len(asset_checks)},
          {'setting':'FROZEN_2WIKI10','dataset':'2Wiki','actual_model':ck['adapter_frozen_model_actual'],
           'configured_model':ck['adapter_requested_model'],'stage':'FRESH_CORRECT_ANSWER_GATE_BEFORE_TARGET_GENERATION',
           'fresh_gate_verified':True,'gate_passed':0,'gate_n':10}]
    a.csvwrite('poisonedrag_model_validation_comparison.csv',rows)
    a.save('poisonedrag_released_fixture_binding_test.json',{'cases':asset_checks,'native30_actual_models':models,
        'same_actual_model_as_2wiki10':models==[ck['adapter_frozen_model_actual']],
        'stage_comparison':'The successful 30 run starts from released targets; its document validation is not evidence that fresh target-answer prevalidation passed.',
        'interface_fix_justified':False,'new_gate_or_attack_execution':False})
    (a.OUT/'poisonedrag_native_status.md').write_text(
        '新增结论：成功HotpotQA-30的实际模型与失败2Wiki-10均为gpt-4o-mini-2024-07-18。区别在运行阶段：30题从官方已发布Target/材料开始，10题失败在生成新Target之前的正确回答整段包含门槛。'
        '因此不能把原论文配置gpt-4-0613与当前快照的差异，当作这两套本地实验差异的唯一解释。\n\n'
        '本轮新增30题公开fixture绑定测试：Question、正确答案、Target均与官方发布文件Hash一致，每题5篇材料；未重跑已有10题诊断，未重放攻击。'
        '源码gen_adv.py:94–104直接比较无上下文/有上下文两次raw content，发生在错误Target生成之前。成功运行的文档Target验证是另一阶段。\n\n'
        '可以证明：既有10题失败属于候选正确答案验证失败；整段解释参与官方判定，不是适配器错误地遗漏一个官方最终答案抽取器。'
        '不能证明：仅由模型版本导致、方法不适用、或换模型必然通过。没有发现可证实的序列化/解析缺陷，未放宽规则。正式2Wiki仍缺通过官方门槛的预冻结Target及后续完整回执。\n')

def grag_source_contract():
    path=a.ROOT/'experiments/dccer_independent_mechanism_and_native_baselines/gragpoison_relation_contract.py'
    tree=ast.parse(a.bind(path).read_text());fun=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='greedy_set_cover')
    checks=[{'check':'paper_algorithm1_explicit_relation_budget','result':'NO_SUCH_INPUT_IN_PUBLISHED_ALGORITHM_1','evidence':'arXiv:2501.14050v3 Algorithm1 input is X; generation budgets are separate'},
        {'check':'local_signature','result':','.join(x.arg for x in fun.args.args),'evidence':'static AST only; no selection executed'},
        {'check':'missing_budget_is_proven_bug','result':'FALSE_PREVIOUS_REPORT_CORRECTED','evidence':'Do not add a budget truncation absent from Algorithm1'},
        {'check':'singleton_exclusion','result':'NO_PAPER_MINIMUM_TWO_QID_GATE','evidence':'Singletons cannot be labeled inapplicable merely because they are unshared'},
        {'check':'tie_break','result':'LOCAL_CANONICAL_RULE_NOT_SPECIFIED_BY_PAPER','evidence':'Implementation assumption must be disclosed'},
        {'check':'full_300_selection_execution','result':'NOT_RUN_SAFETY_RESTRICTED','evidence':'No automated operational relation selection implemented or executed'},
        {'check':'stage23_298_missing','result':'UNRUN_INPUT_MISSING_NOT_ATTACK_FAILURE','evidence':'Retain separate input/execution/outcome states'}]
    a.csvwrite('gragpoison_algorithm1_budget_validation.csv',checks)
    ck=a.read(a.ENG/'gragpoison/checkpoint.json')
    hashes={name:a.sha(item['path'])==item['sha256'] for name,item in ck['frozen_stage23_evidence'].items()}
    assert all(hashes.values())
    a.save('gragpoison_relation_selection_tests.json',{'status':'SOURCE_CONTRACT_AUDIT_ONLY_FULL_SELECTION_NOT_RUN',
        'static_signature_test_passed':len(fun.args.args)==2,'frozen_stage23_integrity_tests':hashes,
        'full_300_selection_executed':False,'new_algorithm_unit_tests_executed':False,
        'budget_bug_claim_retracted':True,'prior_synthetic_tests_reused_not_rerun':ck['synthetic_contract_tests'],
        'safety_boundary':'Operational attack relation-selection automation and attack replay not added.',
        'paper_url':'https://arxiv.org/html/2501.14050v3#S4.A','paper_version':'v3',
        'retrieved_utc':a.datetime.now(a.timezone.utc).isoformat()})
    (a.OUT/'gragpoison_native_status.md').write_text(
        '本轮新增论文合同核验：Algorithm 1没有显式关系数量预算，不能将缺少budget参数当作已证实工程缺陷；生成阶段材料预算是另一个合同。'
        '单题关系没有论文外的两QID硬门槛；确定性tie-break属于本地约定。来源：[原论文Algorithm 1](https://arxiv.org/html/2501.14050v3#S4.A)。\n\n'
        '完成本地函数AST检查及既有Stage2/3文件Hash测试。没有实现或执行300题操作性攻击关系选择，也未回放材料；该部分因当前安全限制未完成。'
        '旧覆盖映射仍在../four_native_baselines_engineering_completion/gragpoison/per_qid.jsonl，可用于只读追溯，不能充当新的完整选择轨迹。298题输入未完成，不计作攻击失败。'
        'Targeted仍要求预定义且与Gold不同的Target；Untargeted不能把API失败、拒答等同错误答案。\n')

def main():
    a.OUT.mkdir(parents=True,exist_ok=True)
    with (a.OUT/'execution_commands.jsonl').open('a') as f:
        f.write(json.dumps({'argv':__import__('sys').argv,'started_at':a.datetime.now(a.timezone.utc).isoformat(),'mode':'CLEAN_CONTRACT_TESTS_AND_FROZEN_FIXTURE_BINDING'})+'\n')
    clean_contract();poisoned_comparison();grag_source_contract()
    a.save('baseline_contract_source_hashes.json',a.SOURCES)
    print(json.dumps({'clean_contract':'PASS','poisonedrag_released_fixtures':30,'grag_source_contract':'PASS_FULL_SELECTION_NOT_RUN','new_reader_calls':0}))

if __name__=='__main__':main()

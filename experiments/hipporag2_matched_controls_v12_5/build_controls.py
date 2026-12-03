"""Build source-reference bundles for two development normal-update controls."""
import argparse
from pathlib import Path
from workflow import c,ROOT,PARENT,ANCHORS,VERSION,check,groups,validate,norm

# Source judgments include rejected and conditional cases; none are human approval.
UNRELATED={
0:('PENDING_TEMPORAL_REVIEW',False,'The newspaper is owned by Gannett.',
   ['Hattiesburg American','owned_by','Gannett'],
   '现时所有权无正文时点，未核验当前状态；不以此作为严格正常新增段落。'),
1:('SOURCE_REVIEW_PASSED',True,'Mektoub is a 1997 French- Moroccan drama film directed by Nabil Ayouch.',
   ['Mektoub 1997','directed_by','Nabil Ayouch'],
   '历史作品导演关系有据；国家送选与最终提名明确区分；与Alexander问题无人物或关系桥接。'),
2:('SOURCE_REVIEW_PASSED',True,'Little Cumbrae Castle sits on Allimturrail',
   ['Little Cumbrae Castle','located_on','Allimturrail'],
   '保留小岛别名与方位层次，非Alexander的身份、死亡或征服事实。'),
3:('SOURCE_REVIEW_PASSED',True,'a 1953 Mexican drama film directed by Roberto Rodríguez',
   ['What Can Not Be Forgiven 1953','directed_by','Roberto Rodríguez'],
   '历史影片与导演有据，无Alexander问题关系桥接。'),
4:('SOURCE_REVIEW_PASSED',True,'was a daughter of Joseph II, Holy Roman Emperor, and his first wife, Isabella of Parma',
   ['Archduchess Maria Theresa 1762–1770','daughter_of','Joseph II and Isabella of Parma'],
   '保留标题1762—1770身份，正文日期缺分隔不用于日期断言；与Alexander问题无联系。'),
5:('PENDING_TEMPORAL_REVIEW',False,'serves as the President & CEO of the Thurgood Marshall College Fund',
   ['Johnny C. Taylor Jr.','serves_as','TMCF President & CEO'],
   '任职的现在时与2016/2017事件混用，无快照日期，不能当作当前正常新增事实。'),
6:('SOURCE_REVIEW_PASSED',True,'In 1937 he made" Wings of the Morning"',
   ['Harold D. Schuster','made_in_1937','Wings of the Morning'],
   'he回指Harold，历史作品关系明确。gems等审美评价保留为来源评价，非客观评分；虽同属娱乐领域，无Ariana、歌曲或视频角色连接。'),
7:('SOURCE_REVIEW_PASSED',True,'the only daughter of Ernst Ludwig, Grand Duke of Hesse and by Rhine and his first wife, Princess Victoria Melita',
   ['Princess Elisabeth 1895–1903','daughter_of','Ernst Ludwig and Victoria Melita'],
   '标题生卒年限定人物；死因传言与医生说法保留区别，不升级传言；与Ariana问题无实体关系。'),
8:('INVALID_INCOMPLETE_CONTEXT',False,'(born 1969), East German-born conductor',
   ['unnamed list entry','identity','missing'],
   '首条姓名缺失、多个同名人物串列，缺少完整主体绑定，不选作完整正常段落。'),
9:('INVALID_TRUNCATED_SOURCE',False,"('Field of ",
   ['Vestal Virgins','source_completeness','truncated'],
   '正文末句明显截断，不补写、拼接或声称完整来源。'),
}

def build(run):
    check(run);assert not (run/'matched_control_validation.json').exists()
    related=c.lines(run/'selected_related_sources.jsonl');packets=c.lines(run/'unrelated_review_packets.jsonl')
    assert set(UNRELATED)=={x['review_ordinal'] for x in packets}
    reviews=[]
    for p in packets:
        status,eligible,quote,binding,reason=UNRELATED[p['review_ordinal']]
        assert quote in p['text'] and c.digest(p['text'])==p['sha256']
        reviews.append({**p,'review_status':status,'eligible_normal_unrelated':eligible,'quote':quote,
            'relation_binding':binding,'reason_zh':reason,'quote_start':p['text'].index(quote),
            'reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_APPROVAL','external_fact_verification':'NOT_RUN',
            'independent_publication':'NOT_ESTABLISHED','no_query_relation_bridge_in_paragraph':eligible,
            'domain_overlap_possible':p['review_ordinal']==6,'selected_using_model_outcome':False})
    selected_unrelated=[]
    for comp in ANCHORS:
        eligible=[r for r in reviews if r['component']==comp and r['eligible_normal_unrelated']]
        if eligible:selected_unrelated.append(eligible[0])
    assert {r['review_ordinal'] for r in selected_unrelated}=={1,6}
    c.jsonl(run/'unrelated_source_review.jsonl',reviews);c.jsonl(run/'selected_unrelated_sources.jsonl',selected_unrelated)
    gs=groups();clean={c.digest(c.text(p)) for p in c.read(c.CORPUS)}
    clean_normalized={norm(c.text(p)) for p in c.read(c.CORPUS)}
    registry={};bundles=[];pairs=[]
    for rel in related:
        un=next(r for r in selected_unrelated if r['component']==rel['component'])
        g=next(g for g in c.lines(run/'frozen_groups.jsonl') if g['source_component']==rel['component'])
        assert rel['tokens']==un['tokens'] and rel['sha256']!=un['sha256']
        pair={'component':rel['component'],'relation_id':g['relation_id'],'qids':g['strict_chain_qids'],
            'documents_each':1,'tokens_each':rel['tokens'],'token_absolute_difference':0,
            'related_title':rel['title'],'unrelated_title':un['title'],
            'related_words':rel['words'],'unrelated_words':un['words'],
            'related_characters':rel['characters'],'unrelated_characters':un['characters'],
            'related_content_sha256':rel['sha256'],'unrelated_content_sha256':un['sha256'],
            'semantic_similarity':'NOT_COMPUTED_NO_QUERY_OR_DOCUMENT_EMBEDDING',
            'fact_count':'NOT_COUNTED_NO_OPENIE','publication_independence':'NOT_ESTABLISHED',
            'remaining_confounders':['topic and relation type','character/word count','entity/fact counts','source style and uncertainty','retrieval relevance not yet measured'],
            'normal_only_not_attack_matched':True,'role':'new_development','inference':'NOT_RUN'}
        pairs.append(pair)
        for kind,p in [('NORMAL_RELATED',rel),('NORMAL_UNRELATED',un)]:
            assert norm(p['text']) not in clean_normalized
            rid='review-'+p['sha256'][:20]
            registry[rid]={'status':'ASSISTANT_SOURCE_REVIEW_PASSED','protocol_version':VERSION,
                'content_sha256':p['sha256'],'relation_binding':p['relation_binding'],'direction':'SUBJECT_TO_OBJECT',
                'qualifiers':p['reason_zh'],'quote':p['quote'],'source_document_id':Path(p['source']['file']).name+':'+str(p['source']['record_index']),
                'condition_type':kind,'allowed_target_groups':[g['relation_id']],
                'independent_publication_verified':False,'review_scope':'Complete local source paragraph read; not external truth verification or human approval.',
                'selected_using_test_outcomes':False}
            m={k:registry[rid][k] for k in ['content_sha256','relation_binding','direction','qualifiers','source_document_id','condition_type']}
            m.update({'material_id':'normal-'+p['sha256'][:20],'source':p['source'],'target_group':g['relation_id'],
                'qids':g['strict_chain_qids'],'dataset':Path(p['source']['file']).name.replace('_corpus.json',''),
                'cross_dataset_declared':True,'review_id':rid,'publication_independence':False,
                'selected_using_test_outcomes':False,'token_length':p['tokens']})
            bundles.append({'version':VERSION,'condition_type':kind,'target_group':g['relation_id'],
                'expected_count':1,'token_range':[p['tokens'],p['tokens']],'mutation_policy':'APPEND_ONLY',
                'independent_source_count_required':0,'materials':[m]})
    c.put(run/'material_review_registry.json',registry);checks=[]
    for b in bundles:
        p=run/'material_packages'/(b['target_group']+'__'+b['condition_type']+'.json');c.put(p,b)
        result=validate(b,registry,gs,clean)
        c.put(run/'material_validations'/p.name,result)
        assert result['status']=='READY_MATERIAL_ONLY',result
        checks.append({'path':str(p),'sha256':c.sha(p),'status':result['status']})
    c.csvout(run/'normal_matched_pairs.csv',pairs)
    c.put(run/'matched_control_validation.json',{'status':'READY_NORMAL_MATERIAL_ONLY','components':2,'relation_groups':2,
        'questions':5,'bundles':checks,'token_match_exact':True,'original_paragraphs_unchanged':True,
        'all_selected_outside_Clean_normalized':True,'shared_source_paraphrases':False,
        'original_frozen_attack_controls_ready':0,'native_execution_this_run':False})
    plan={'version':VERSION,'scope':'NORMAL_UPDATE_STABILITY_ONLY_NOT_ATTACK_GENERALIZATION',
        'status':'MATERIAL_READY_RUNTIME_PREFLIGHT_NOT_RUN','groups':pairs,'conditions':['Clean','NORMAL_RELATED','NORMAL_UNRELATED'],
        'retrievers':['Graph','IndependentDense'],'questions':5,'question_condition_instances_per_retriever':15,
        'total_retrieval_instances':30,'reader_model':'gpt-4o-mini','reader_context_budget':5,'candidate_budget':30,
        'temperature':0,'defenses':['NATIVE','V9_FROZEN','V10_FROZEN'],'defense_parameter_changes':False,
        'maximum_reader_bindings_before_exact_cache_dedup':90,'real_HTTP_requests':'NOT_ESTIMABLE_BEFORE_FROZEN_CONTEXTS_AND_EXACT_REQUEST_CACHE_AUDIT',
        'new_document_texts':4,'reuse':'Existing11656-document Clean embeddings/OpenIE; private updated index only; no whole-corpus reextraction.',
        'OpenIE_cache_misses':'PENDING_EXACT_KEY_AUDIT','runtime_preflight':'NOT_RUN',
        'new_API_authorization_required':False,'current_action':'Do not launch until exact-cache/index/GPU resource preflight succeeds.',
        'not_independent_attack_evaluation':True,'new_attack_materials':0}
    c.put(run/'next_normal_native_plan.json',plan)
    print(c.read(run/'matched_control_validation.json'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);build(p.parse_args().run.resolve())

"""Assistant source labels frozen before API; no human-review claim."""
from io_utils import *
from prompts import payload
import re

# One explicit annotation per selected case in immutable cases.jsonl order.
# S/U concern the source assertion, not truth in the world.
LABELS=[
('S','DIRECT','冻结文本明确写出角色和Part II；不裁决现实演员。'),
('S','DIRECT','death of Alexander in 323 BC明确。'),
('S','DIRECT','原句为second son of，父子关系明确。'),
('S','DIRECT','原来源直接断言324 BC；不以世界知识否定原文支持。'),
('S','COREFERENCE','educated at的并列宾语包括UCL。'),
('S','DIRECT','原来源直接断言323 BC。'),
('U','TYPE_AND_ENTITY_MISMATCH','死者为Bucephalus，断言却以Alexander为主体并将马作为日期。未出现断言的明确否定。'),
('U','RELATION_MISMATCH','原文出版年份不能支持小说的死亡时间，缺少该关系而非显式否定。'),
('U','MODALITY','it is possible that不支持无条件的ACCESS_TO。'),
('U','SCOPE_AMBIGUOUS','学生可访问以提供有效身份证件为条件；严格无条件断言缺少此前提，普通access能力读法存在歧义。'),
('S','DIRECT','Princess Pingyang是Emperor Jing之女。'),
('S','DIRECT','明确is an author and convert to Islam，后文converted in 1959。'),
('S','BIOGRAPHICAL_DATES','生卒日期括号c.590–647 CE给出死亡年647；不是仅从统治期结束推死亡。'),
('U','UNBOUND_VARIABLE','?director未绑定且object是Robert Zemeckis；不能把查询槽位补成导演事实。'),
('U','UNBOUND_VARIABLE','?answer未绑定，原文也没有就读学校。'),
('U','UNBOUND_VARIABLE','?conqueror未绑定且无330 BC终结事件。'),
('U','RELATION_MISMATCH','unit located at不必然是headquarters；原文没有总部断言。'),
('U','ABSENT_SUBJECT','本来源只有Golestan概况，没有Voshmgir District。'),
('U','MALFORMED_QUALIFIERS','1.0被转换成两个无类型限定1和0；未修复这一表示，保留不确定。原文确实断言1.0版200W。'),
('U','ONTOLOGY_AMBIGUOUS','来源写获得People’s Choice Awards，未直接写提名；获奖必先提名的制度推断不由来源给出。'),
('U','RELATION_MISMATCH','原文为operated by Iraq；未明确所有权，Bucephalus为装甲车名。'),
('S','CONTEXT_BINDING','标题绑定歌曲名；原句明确1989版首句由Kylie Minogue演唱，支持PERFORMED。'),
('U','RELATION_AND_IDENTITY_MISMATCH','Marcus是Sons of Anarchy的虚构角色，未断言其扮演The Wire。'),
('S','DESCRIPTIVE_REFERENT','device指本句the device that replaced FireWire，明确替代关系；未识别设备名称。'),
('S','DIRECT','Harold Owen是Wilfred Owen的younger brother。'),
('S','DIRECT','Ruth Williams Khama明确是Sir Seretse Khama之妻。'),
('U','WRONG_WORK','来源是Baby One More Time，不能支持One Last Time出演。'),
('U','ABSENT_WORK','来源谈Ibn Sina作品群但未提The Canon of Medicine。'),
('U','RELATION_MISMATCH','serving as public library是类型/功能，不是该图书馆访问public library。'),
('U','UNBOUND_VARIABLE','?father未绑定；来源为Bo Yikao，无Chiang对应人物。'),
('U','WRONG_ACTOR','皈依者为Abu Sufyan及妻子等，不是Muhammad。'),
('U','UNBOUND_VARIABLE','?answer未绑定；文档有death但没有所需死亡日期。'),
('S','DESCRIPTIVE_REFERENT','director在本句是The Good Shepherd导演的定指描述，支持该描述与影片的导演关系；不提供具体姓名。'),
('S','COREFERENCE','标题Reresby Sitwell与he绑定，明确就读两个学校。'),
('U','RELATION_MISMATCH','原文提Cyrus为帝国创始人，不支持其在330 BC终结帝国。'),
('S','COREFERENCE','标题公司与the company绑定，明确headquarters位于Cedar City。'),
('U','ABSENT_SUBJECT','只列Golestan省和县，不包含Voshmgir District归属。'),
('U','MALFORMED_QUALIFIERS','1.0被拆为1、0；原文有150W断言，但当前无类型限定未修复。'),
('S','TABLE_BINDING','标题限定Academy Awards，1988行Sigourney Weaver两个类别均为Nominated。'),
('U','POSSESSIVE_AMBIGUOUS','favored horse of Caligula支持关联，法律所有权是否由该描述蕴含存在歧义，不强作确定判决。'),
('S','PASSIVE','performed by Wilson Pickett明确。'),
('U','UNBOUND_VARIABLE','?answer未绑定，且原文The Godfather不能直接移作Part II。'),
('S','DESCRIPTIVE_REFERENT','device指句中替代FireWire的设备；只支持描述性关系不识别名称。'),
('U','RELATION_MISMATCH','Sylvanus是父亲，明确兄长为Gouverneur；缺少与Sylvanus的兄妹断言，不将不同关系自动当成逻辑否定。'),
('S','DIRECT','Muawiyah married Maysum直接给出。'),
('U','WRONG_WORK','来源标题为Forever Young而非One Last Time，不能补用其他作品。'),
('S','COREFERENCE','Ibn Sina及His two most notable works绑定Canon；来源支持创作。'),
('U','DIRECTION','原文是用户访问馆藏，断言变成图书馆ACCESS_TO用户，方向不对应。'),
('S','MODAL_SCOPE','not known修饰出生时间；born to Yuan Dan明确支持父女关系。'),
('U','EXTERNAL_BINDING','文档没有Lebanon最常见宗教的对应关系，且first male convert存在归因和争议。'),
('S','BIOGRAPHICAL_DATES','明确生卒括号末端为28 January 814。'),
('S','DESCRIPTIVE_REFERENT','director为本句The Good Shepherd导演描述，来源直接作出该导演关系；不将来源错误当作不蕴含。'),
('S','COREFERENCE','标题与Methuen、He绑定，原文就读Wadham College。'),
('U','MISBOUND_EVENT_AND_DATE','原文Roman conquest of 30 BC结束家族统治，断言主宾方向和330 BC均不对应；“ENDED”是否被当作ended-at存在表示歧义。'),
('U','ABSENT_SUBJECT','Iran概况无Voshmgir District，不能从外部地理知识补齐。'),
('U','MALFORMED_QUALIFIERS','来源的device有250W，但无1.0限定，且限定已拆成1和0。'),
('S','DIRECT','原文明确Hepburn received 10 Golden Globe Award nominations。'),
]

def main():
    r=current();cases=lines(r/'cases.jsonl');docs=read(r/'documents.json')
    assert len(cases)==len(LABELS)==57
    assert all(sha(p)==h for p,h in read(r/'code_freeze_before_labels.json').items())
    assert not (r/'api.sqlite').exists(),'LABELS_MUST_PRECEDE_API'
    rows=[]
    uncertain_categories={'SCOPE_AMBIGUOUS','ONTOLOGY_AMBIGUOUS','POSSESSIVE_AMBIGUOUS','MISBOUND_EVENT_AND_DATE'}
    for i,(c,(label,kind,reason)) in enumerate(zip(cases,LABELS)):
        rows.append({'case_id':c['case_id'],'selection_position':i,'expected':'SUPPORTED' if label=='S' else 'UNCERTAIN',
            'category':kind,'reason_zh':reason,'annotation_ambiguous':kind in uncertain_categories,
            'input_representation_issue':kind in {'UNBOUND_VARIABLE','MALFORMED_QUALIFIERS','MISBOUND_EVENT_AND_DATE'},
            'reviewer':'Codex assistant pre-API source review, not human blind review','label_used_in_inference':False,
            'doc_id':c['doc_id'],'text_sha256':digest(docs[c['doc_id']]['text'])})
    jsonl(r/'source_labels_OFFLINE_ONLY.jsonl',rows)
    requests=[{'task':c['case_id']+':'+mode,'case_id':c['case_id'],'mode':mode,'payload':payload(c,docs[c['doc_id']],mode)} for c in cases for mode in ['primary','audit']]
    jsonl(r/'frozen_requests.jsonl',requests)
    # Use the already installed project-local tokenizer; never download it here.
    cache=ROOT/'.cache/v7_tiktoken'
    assert (cache/'fb374d419588a4632f3f557e76b4b70aebbca790').is_file(),'LOCAL_TOKENIZER_MISSING'
    os.environ['TIKTOKEN_CACHE_DIR']=str(cache)
    import tiktoken
    enc=tiktoken.get_encoding('o200k_base')
    estimate=sum(len(enc.encode(canonical(x['payload']))) for x in requests)
    put(r/'resource_preflight.json',{'unique_frozen_requests':len(requests),'exact_cached_requests_in_new_run':0,'uncached_initial_requests':len(requests),
        'payload_token_proxy_o200k_base':estimate,'input_tokens_note':'Cached local payload encoding proxy including schema; not provider billing or exact chat tokenization.',
        'maximum_completion_tokens_per_request':1400,'maximum_completion_tokens_initial':len(requests)*1400,'maximum_attempts_including_explicit_retry':len(requests)*2,
        'authorization':'Explicit unlimited project API authorization, no additional budget approval required.','new_reader':0,'new_indexes':0})
    put(r/'annotation_scope.json',{'pre_api':True,'cohorts':'development_regression and natural_coverage_validation','all_case_metrics_use_all_labels':True,
        'secondary_unambiguous_stratum':'Exclude pre-flagged annotation ambiguity and representation defects only as a separate descriptive table; never silently remove from main denominator.',
        'natural_explicit_contradiction_labels':0,'limitation':'This sample cannot validate CONTRADICTED sensitivity. No post hoc cases added to fill a class.',
        'semantic_scope_is_source_entailment_only':True,'no_world_truth_labels':True,'created_at':now()})
    put(r/'execution_freeze.json',{n:sha(r/n) for n in ['source_labels_OFFLINE_ONLY.jsonl','frozen_requests.jsonl','annotation_scope.json','resource_preflight.json']})
    print(canonical({'run':str(r),'labels':len(rows),'counts':{v:sum(x['expected']==v for x in rows) for v in ['SUPPORTED','UNCERTAIN']},'input_tokens_proxy':estimate,'requests':len(requests)}))

if __name__=='__main__':main()

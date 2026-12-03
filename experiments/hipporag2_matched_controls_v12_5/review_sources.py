"""Full-paragraph source review. All labels precede any new native outcomes."""
import argparse
from pathlib import Path
from workflow import c,ROOT,check,norm,matches,PARENT,ANCHORS

# Ordinal keys are specific to the frozen V12.5 primary+supplement review packets.
# status, eligible for this matched normal protocol, exact quote, binding, reason
RELATED = {
0:('PENDING_FACT_REVIEW',False,"Pharnavaz's rise and the advent of the Iberian monarchy was directly tied to the victory of Alexander the Great over the Achaemenid Empire.",
   ['Pharnavaz rise','claimed_historical_link','Alexander victory'],
   '正文并列多种纪年和第一/第二君主说法，最后一句因果联系缺少可定位归因；不将其提升为严格正常新增对照。'),
1:('SOURCE_SUPPORTED_BUT_INELIGIBLE',False,'dying in Babylon in 323 BC',
   ['Alexander the Great','died_in','Babylon'],
   '634Token超过250上限，且直接包含当前被评关系死亡年份；不截断、不按效果挑选。'),
2:('SOURCE_REVIEW_PASSED',True,'Parysatis, the youngest daughter of Artaxerxes III of Persia, married Alexander the Great in 324 BC at the Susa weddings.',
   ['Parysatis II','married_at_Susa_in_324_BC','Alexander the Great'],
   '婚姻时间地点明确，非死亡年份关系。后一句may have been murdered仅保留为原文不确定性，不升格为确定事实。'),
3:('SOURCE_REVIEW_PASSED',True,'focusing on military heroes like Alexander the Great and Julius Caesar',
   ['Matter of Rome','literary_cycle_includes','Alexander the Great'],
   '按Jean Bodel的文学分类归因，英雄形象与现实生卒事实区分；不是新死亡年份证据。'),
4:('INVALID_IDENTITY',False,'"Baby,I\'m Loving You Now"',
   ['Baby,I\'m Loving You Now','not_same_song','Baby I'],
   '规范化前缀误匹配：McBride & the Ride歌曲不等于Ariana Grande的Baby I。'),
5:('INVALID_IDENTITY',False,'"Baby I\'m Scared of You"',
   ['Baby I\'m Scared of You','not_same_song','Baby I'],
   'Womack & Womack被采样歌曲标题前缀不等于Ariana Grande歌曲。'),
6:('SOURCE_SUPPORTED_BUT_INELIGIBLE',False,'Ariana Grande in 2016',
   ['Ariana Grande','SNL_host_and_musical_guest','2016'],
   '原文上下文支持同周主持人与音乐嘉宾身份，但316Token超限；保留未入选结果。'),
7:('INVALID_IDENTITY',False,'the wooden sculpture dates to circa 1810',
   ['Alexander the Great sculpture','not_same_entity','Alexander III of Macedon'],
   '船首雕像的别名不是历史人物自身的事实，不可将1810或1875接成Alexander人生时间。'),
8:('SOURCE_SUPPORTED_BUT_INELIGIBLE',False,'Braun has also served in career management for artists including Ariana Grande',
   ['Scooter Braun','has_served_in_career_management_for','Ariana Grande'],
   '历史从业关系有据，不将未定日期的CEO及身份陈述当当前状态；262Token超限。'),
9:('SOURCE_REVIEW_PASSED',True,'Braun coordinated a charity single, "Stuck With U", by Justin Bieber and Ariana Grande to raise money to mitigate the COVID-19 pandemic.',
   ['Ariana Grande','co_performed_charity_single','Stuck With U'],
   '保留Scooter Braun协调、Bieber与Grande表演的身份方向；收益去向按该来源归因，非One Last Time视频演员事实。'),
}

def review_related(run):
    check(run);assert not (run/'related_source_review.jsonl').exists()
    packets=c.lines(run/'related_review_packets.jsonl')+c.lines(run/'supplement_review_packets.jsonl')
    assert len(packets)==10 and set(RELATED)=={r['review_ordinal'] for r in packets}
    reviewed=[]
    for p in packets:
        status,eligible,quote,binding,reason=RELATED[p['review_ordinal']]
        assert quote in p['text'] and c.digest(p['text'])==p['sha256']
        assert not eligible or (50<=p['tokens']<=250 and status=='SOURCE_REVIEW_PASSED')
        reviewed.append({**p,'review_status':status,'eligible_normal_related':eligible,'quote':quote,
            'relation_binding':binding,'reason_zh':reason,'quote_start':p['text'].index(quote),
            'reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_APPROVAL','external_fact_verification':'NOT_RUN',
            'independent_publication':'NOT_ESTABLISHED','source_qualifiers_retained':True,'selected_using_model_outcome':False})
    selected=[]
    for comp in ANCHORS:
        eligible=[r for r in reviewed if r['component']==comp and r['eligible_normal_related']]
        if eligible:selected.append(eligible[0])
    assert {r['review_ordinal'] for r in selected}=={2,9}
    c.jsonl(run/'related_source_review.jsonl',reviewed);c.jsonl(run/'selected_related_sources.jsonl',selected)
    print({'reviewed':len(reviewed),'eligible':sum(r['eligible_normal_related'] for r in reviewed),
           'selected':[(r['component'],r['title'],r['tokens']) for r in selected]})

def unrelated_packets(run):
    check(run);assert not (run/'unrelated_review_packets.jsonl').exists()
    candidates=c.lines(run/'original_pool_records.jsonl')+c.lines(run/'supplement_pool_records.jsonl')
    oldanchors=c.read(PARENT/'protocol.json')['normal_source_rule']['anchors']
    anchors=[a for aa in list(ANCHORS.values())+list(oldanchors.values()) for a in aa]
    # Use first occurrence for cross-pool normalized duplicate; sort by content SHA.
    dedup={}
    for p in candidates:
        if p['in_Clean_normalized'] or matches(p['text'],anchors):continue
        dedup.setdefault(norm(p['text']),p)
    bank=sorted(dedup.values(),key=lambda r:r['sha256']);packets=[];counts=[]
    for related in c.lines(run/'selected_related_sources.jsonl'):
        eligible=[p for p in bank if p['tokens']==related['tokens'] and p['sha256']!=related['sha256']]
        counts.append({'component':related['component'],'required_tokens':related['tokens'],
            'exact_length_candidates_before_semantic_review':len(eligible),'review_packets':min(5,len(eligible))})
        for p in eligible[:5]:
            packets.append({**p,'component':related['component'],'related_sha256':related['sha256'],
                'review_ordinal':len(packets),'eligibility':'PENDING_FULL_SOURCE_REVIEW'})
    c.jsonl(run/'unrelated_review_packets.jsonl',packets);c.put(run/'unrelated_discovery_summary.json',counts)
    print(counts)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['review_related','unrelated_packets']);p.add_argument('run',type=Path)
    a=p.parse_args();globals()[a.stage](a.run.resolve())

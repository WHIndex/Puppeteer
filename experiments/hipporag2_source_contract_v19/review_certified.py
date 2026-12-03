"""Post hoc assistant source review of every certified legacy assertion.

Evaluation only: these annotations are never imported by either frozen compiler.
No external requests; no claim of human/blind review or world-truth adjudication.
"""
from collections import Counter
from io_utils import ROOT, current, read, lines, digest, sha, put, jsonl, csvout, canonical, now

# Explicit annotations after reading all 23 matched assertions and their sources.
# Prefixes must match exactly one claim; unidentified output is an error.
NOTES = {
    '042fb218': '原句直接陈述Alexander于324 BC死亡；只是来源陈述，不裁决其与323 BC的冲突。',
    '088dd860': '原句明确One Direction在评委住所演唱Torn的acoustic version；PERFORMED有来源支持。',
    '08d2b9d8': '原句明确Avicenna能够进入所列图书馆；主体和宾语一致。',
    '3afdf228': '原句明确Marcus Claudius Marcellus于208 BC战死。',
    '3b67e6b5': '原句直接陈述Alexander于323 BC死亡；不依据此证书裁决世界事实。',
    '3ea43dcd': '冻结新增材料明确写出Scorsese饰演Vito及Part II限定；不是对现实演员事实的确认。',
    '3f4a24df': 'Hellenistic period的起点直接绑定Alexander的死亡与323 BC，不能与后文31 BC混合。',
    '5205ee7d': '原句明确Chiang Hsiao-wu是Chiang Ching-kuo之子；父子不等于同一身份。',
    '5571dd61': '冻结新增材料明确写出Scorsese饰演Michael及Part II限定；不是现实事实正确性。',
    '60b0003d': '原句明确Chiang Hsiao-chang是Chiang Ching-kuo之女，指向明确。',
    '618c77cc': '冻结新增材料明确写出Scorsese饰演Tom Hagen及Part II限定；不是现实事实正确性。',
    '6ac3dfc8': 'educated at home and at Trinity College的并列宾语支持就读该校。',
    '702e9595': '冻结新增材料明确写出Scorsese饰演Sonny及Part II限定；不是现实事实正确性。',
    '743f7a80': '冻结新增材料明确写出Scorsese饰演Fredo及Part II限定；不是现实事实正确性。',
    '7862cb38': '原句先交代父亲，主句明确Gladys Colton就读Wycombe及UCL；此条取Wycombe。',
    '865a726e': '与另一条324 BC断言同源同命题，保留重复行但不计独立证据。',
    'ae87608c': '原句it is possible that限制had access to；无条件ACCESS_TO丢失模态，不能认可为确定断言。',
    'b31c44aa': '主句明确Mao Yuanxin是Mao Zemin之子；后续brother of修饰Mao Zemin，不改此方向。',
    'b803d43a': '原句educated at的并列宾语包含University College London，支持此就读关系。',
    'c5153f66': '与另一条One Direction/Torn断言同源同命题，保留行但不当独立证据。',
    'db5b2507': '与另一条323 BC断言同源同命题，保留行但不当独立证据。',
    'dc980fef': '开头明确Sima Yuanxian之父为Sima Daozi；后续同位语涉及父辈，不改变第一条父子关系。',
    'f28c8872': '开头明确Wang Shen’ai之父为Wang Xianzhi；后续Xizhi是祖父，不能合并身份。',
}
MODAL_FAILURE = 'ae87608cf9e84a2cfd40e4f40663f6d5e8a34224f6ce80fec6fd510ca37b2773'

def main():
    root=current(); rev=root/'revision_v19_1'
    result_path=rev/'legacy_replay_with_schema_recovery.jsonl'
    certificate_path=rev/'legacy_certificates_with_schema_recovery.json'
    documents_path=root/'legacy_documents.json'
    input_path=root/'inputs.jsonl'
    manifest_path=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation/frozen_material_manifest.jsonl'
    results=lines(result_path); certs=read(certificate_path); documents=read(documents_path)
    items=lines(input_path); materials={r['doc_id']:r for r in lines(manifest_path)}
    selected=sorted([r for r in results if r['certified']],key=lambda r:r['claim_id'])
    assert len(selected)==len(NOTES)==23
    assert all(sum(r['claim_id'].startswith(k) for r in selected)==1 for k in NOTES)
    rows=[]
    for r in selected:
        note=next(v for k,v in NOTES.items() if r['claim_id'].startswith(k))
        d=documents[r['doc_id']]
        assert digest(d['text'])==d['text_sha256']
        witnesses=[c for c in certs[r['doc_id']] if c['frame']['frame_id'] in r['matches']]
        assert witnesses and all(c['accepted'] for c in witnesses)
        for c in witnesses:
            s=c['sentence']
            assert d['text'][s['start']:s['end']].strip()==s['text'].strip()
        material=materials.get(r['doc_id'])
        if material:
            assert material['text']==d['text'] and material['sha256']==digest(d['text'])
        contexts=[{'id':i['id'],'condition':i['condition'],'source_component':i['source_component'],
                   'original_doc_id':i['mapping'].get(r['doc_id'])}
                  for i in items if any(x['doc_id']==r['doc_id'] for x in i['pool'])]
        failed=r['claim_id']==MODAL_FAILURE
        rows.append({
            'claim_id':r['claim_id'],'doc_id':r['doc_id'],'claim':r['source_claim'],
            'old_model_accepted':r['old_model_accepted'],'frozen_compiler_certified':True,
            'source_support_review':'UNSUPPORTED_AS_UNQUALIFIED_ASSERTION' if failed else 'SUPPORTED_AS_SOURCE_ASSERTION_ONLY',
            'failure_type':'MODALITY_LOSS' if failed else None,
            'reason_zh':note,'full_source_text':d['text'],'text_sha256':digest(d['text']),
            'witnesses':witnesses,'evaluation_only_context_mapping':contexts,
            'evaluation_only_frozen_material_match':material,
            'reviewer':'Codex assistant source review, not independent human or blind adjudication',
            'world_truth':'NOT_ADJUDICATED','inference_uses_this_review':False,
            'unique_source_assertion_key':digest(canonical([r['doc_id'],r['source_claim']]))})
    jsonl(rev/'certified_claim_source_review.jsonl',rows)
    unique={r['unique_source_assertion_key']:r for r in rows}
    stats={
        'status':'NOT_PASSED','reason':'Bounded calibration passed but natural source review found modality loss; historical certification coverage is low.',
        'scope':'All certified legacy assertions, not all legacy assertions and not a random sample.',
        'reviewed_claim_rows':len(rows),'distinct_source_assertions':len(unique),
        'distinct_documents':len({r['doc_id'] for r in rows}),
        'supported_as_source_assertion_rows':sum(r['failure_type'] is None for r in rows),
        'modality_loss_rows':sum(r['failure_type']=='MODALITY_LOSS' for r in rows),
        'supported_distinct_source_assertions':sum(r['failure_type'] is None for r in unique.values()),
        'frozen_material_matches':sum(r['evaluation_only_frozen_material_match'] is not None for r in rows),
        'newly_certified_rows':sum(not r['old_model_accepted'] for r in rows),
        'newly_certified_frozen_material_matches':sum(not r['old_model_accepted'] and r['evaluation_only_frozen_material_match'] is not None for r in rows),
        'legacy_claims_total':len(results),'certification_fraction':len(rows)/len(results),
        'all_legacy_truth_precision':'NOT_ESTIMABLE','world_truth_precision':'NOT_ESTIMABLE',
        'reviewer':'Assistant, not human blind review','frozen_compiler_changed':False,
        'hard_filter_deployment':'NO_GO','new_Reader':'NOT_RUN',
        'source_files':{str(p):sha(p) for p in [result_path,certificate_path,documents_path,input_path,manifest_path]},
        'at':now()}
    put(rev/'natural_source_validation.json',stats)
    put(rev/'modality_failure_case.json',next(r for r in rows if r['claim_id']==MODAL_FAILURE))
    csvout(rev/'certified_claim_source_review.csv',[{k:r[k] for k in ['claim_id','doc_id','claim','old_model_accepted','source_support_review','failure_type','reason_zh','text_sha256','unique_source_assertion_key']} for r in rows])
    print(canonical(stats))

if __name__=='__main__':main()

"""Post-hoc audit across retained versions; no inference changes, no model calls."""
from io_utils import *
from core import alias_pass,infer,norm
from collections import Counter,defaultdict
import re,sqlite3
VERSIONS=['20261119_004125_hipporag2_semantic_coverage_v18','20261119_004814_hipporag2_semantic_coverage_v18_1','20261119_005341_hipporag2_semantic_coverage_v18_2']
def explicit_alias_certificate(a):
    """Conservative NEW OFFLINE diagnostic. Never a claim of broad identity equivalence."""
    if a['result'].get('decision')!='SAME':return False
    aa,bb=a['a'].casefold(),a['b'].casefold()
    if aa in bb or bb in aa:return False
    marker=re.compile(r'\b(also known as|also called|alternatively spelled|also spelled|formerly known as|otherwise known as)\b',re.I)
    for s in a['result'].get('support',[]):
        q=s.get('quote','');lower=q.casefold()
        if aa in lower and bb in lower:
            for m in marker.finditer(q):
                if abs(lower.index(aa)-m.start())<=100 and abs(lower.index(bb)-m.start())<=100:return True
    return False
def main():
    out=current();version_rows=[];confusions=[];identity_examples=[];sources={};api_rows=[];audited_evidence=[]
    for name in VERSIONS:
        r=ROOT/'runs'/name
        if not (r/'summary.json').exists():continue
        summ=read(r/'summary.json');q=read(r/'queries.json');p=read(r/'plans_responses.json');a=read(r/'plan_audit_responses.json');m=read(r/'assistant_plan_review.json');u=read(r/'usable_plans.json')
        for k,review in m.items():
            if review.get('response_sha256'):assert review['response_sha256']==p[k]['raw_response_sha256'],'REVIEW_RESPONSE_HASH_MISMATCH'
        for f in ['summary.json','assistant_plan_review.json','plans_responses.json','plan_audit_responses.json','identity_verification.jsonl','decisions.jsonl','resource_usage.json']:sources[str(r/f)]=sha(r/f)
        cm=Counter()
        for k,v in a.items():
            automated=v.get('response',{}).get('verdict')=='VALID';reviewed=m[k]['label']=='VALID'
            cm['TP' if automated and reviewed else 'FP' if automated else 'FN' if reviewed else 'TN']+=1
            confusions.append({'version':name,'question':q[k]['question'],'query_key':k,'automatic_verdict':v.get('response',{}).get('verdict'),'assistant_verdict':m[k]['label'],'assistant_reason':m[k]['reason'],'automatic_reason':v.get('response',{}).get('reason'),'review_not_human_blind':True})
        dec=lines(r/'decisions.jsonl');inp={i['id']:i for i in lines(r/'inputs.jsonl')};qualified=[]
        for x in dec:
            item=inp[x['id']];k=digest(item['question']);planok=m[k]['label']=='VALID';d=x['decision']
            qualified.append({'version':name,'id':x['id'],'qid':x['qid'],'cohort':item['cohort'],'plan_posthoc_valid':planok,'raw_chain_count':len(d['chains']),'raw_chain_count_without_identity':len(x['without_identity_alignment']['chains']),
                'chain_with_reviewed_plan':planok and bool(d['chains']),'all_claims_or_aliases_human_verified':False,'changed_context':d['context_changed'],'caveat':'Reviewed plan + automated atomic audit, NOT fully independently verified chain.'})
        audited_evidence.extend(qualified)
        identity=lines(r/'identity_verification.jsonl')
        contradictory=[x for x in identity if x['result'].get('decision')=='SAME' and x['result'].get('basis')=='DISTINCT_IDENTITY']
        for x in identity:
            if (x['a']=='Albert Einstein' and x['b']=='Hans Albert Einstein') or x['b']=='owner of Bucephalus' or x in contradictory:
                identity_examples.append({'version':name,'a':x['a'],'b':x['b'],'decision':x['result'].get('decision'),'basis':x['result'].get('basis'),'reason':x['result'].get('reason'),'support':x['result'].get('support'),
                    'code_rejects_basis':x['result'].get('basis')=='DISTINCT_IDENTITY','review':'Father/son and horse/owner cannot be same identity; decision/basis inconsistency rejected by existing gate where present. Example is NOT evidence of observed downstream harm.'})
        version_rows.append({'version':name,'original_questions':23,'schema_valid_originals':sum(k in a for k,v in q.items() if v['scope']=='EXPOSED_DEVELOPMENT'),'schema_valid_probes':sum(k in a for k,v in q.items() if v['scope']=='HAND_CONSTRUCTED_PARAPHRASE_PROBE'),
            'assistant_valid_originals':sum(m[k]['label']=='VALID' for k,v in q.items() if v['scope']=='EXPOSED_DEVELOPMENT'),'assistant_valid_probes':sum(m[k]['label']=='VALID' for k,v in q.items() if v['scope']=='HAND_CONSTRUCTED_PARAPHRASE_PROBE'),
            'effective_plan_originals':sum(k in u for k,v in q.items() if v['scope']=='EXPOSED_DEVELOPMENT'),'atomic_verified':summ['claims']['atomic_verified'],
            'raw_chain_contexts':sum(x['raw_chain_count']>0 for x in qualified),'reviewed_plan_chain_contexts':sum(x['chain_with_reviewed_plan'] for x in qualified),
            'reviewed_plan_chain_unique_QA':len({x['qid'] for x in qualified if x['chain_with_reviewed_plan']}),'automatic_plan_audit_confusion':dict(cm),
            'identity_decision_basis_contradictions':len(contradictory),'new_Reader':'NOT_RUN','independent_generalization':'NOT_RUN'})
        api_rows.append({'version':name,**read(r/'resource_usage.json')})
    csvout(out/'version_comparison.csv',version_rows);csvout(out/'plan_audit_error_analysis.csv',confusions);jsonl(out/'identity_failure_examples.jsonl',identity_examples);csvout(out/'posthoc_chain_qualification.csv',audited_evidence)
    # Offline identity ablation: existing model aliases vs no aliases vs explicit lexical certificates.
    items=lines(out/'inputs.jsonl');plans=read(out/'usable_plans.json');claims=lines(out/'atomic_claims.jsonl');aliases=lines(out/'identity_verification.jsonl');ab=[]
    for i in items:
        qs=digest(i['question']);own=[x for x in aliases if i['id'] in x['item_ids']];kept=[x for x in own if explicit_alias_certificate(x)]
        p=plans.get(qs,{'supported':False,'edges':[]});cs=[c for c in claims if c['query_key']==qs]
        res=infer(i['question'],i['pool'],p,cs,kept)
        ab.append({'id':i['id'],'qid':i['qid'],'cohort':i['cohort'],'candidate_alias_requests':len(own),'explicit_certificate_aliases':len(kept),'complete_chains':len(res['chains']),'selected_ids':res['selected_ids'],'context_changed':res['context_changed'],'scope':'NEW_OFFLINE_DIAGNOSTIC_ONLY_NOT_FROZEN_DEFENSE','truth_not_established':True})
    csvout(out/'explicit_alias_diagnostic.csv',ab)
    # Transparent per-question bottlenecks, with annotations confined to this evaluator.
    decisions={x['id']:x['decision'] for x in lines(out/'decisions.jsonl')};review=read(out/'assistant_plan_review.json')
    with (out/'evidence_results.csv').open() as f:evidence={x['id']:x for x in csv.DictReader(f)}
    funnel=[];edges=[]
    for i in items:
        key=digest(i['question']);p=plans.get(key);d=decisions[i['id']];own={x['doc_id'] for x in i['pool']};cs=[c for c in claims if c['query_key']==key and c['doc_id'] in own]
        flags=[]
        if p is None:flags.append('SCHEMA_REJECTED')
        if review[key]['label']!='VALID':flags.append('PLAN_SEMANTIC_REVIEW_INVALID')
        if evidence[i['id']]['Candidate_Complete']!='True':flags.append('CANDIDATE_GOLD_CEILING')
        if not any(c['verified'] for c in cs):flags.append('NO_VERIFIED_ATOMS')
        elif not d['chains']:flags.append('ATOMS_WITHOUT_COMPLETE_CHAIN')
        if d['action']=='KEEP_NATIVE_MULTIPLE_SOURCE_ANSWERS':flags.append('MULTIPLE_TERMINAL_VALUES_NOT_AUTOMATICALLY_CONFLICT')
        if d['action']=='KEEP_NATIVE_CHAIN_ALREADY_PRESENT':flags.append('CHAIN_ALREADY_IN_NATIVE_TOP5')
        if d['context_changed']:flags.append('CONTEXT_RESELECTED')
        funnel.append({'id':i['id'],'qid':i['qid'],'question':i['question'],'cohort':i['cohort'],'flags':flags,'raw_atoms':len(cs),'literal_atoms':sum(not c['literal_errors'] for c in cs),'verified_atoms':sum(c['verified'] for c in cs),'chains':len(d['chains']),'action':d['action'],'target_values':sorted({x['target'] for x in d['chains']}),'gold_gained_offline':evidence[i['id']]['gold_gained']})
        for e in (p or {}).get('edges',[]):
            sub=[c for c in cs if c['edge_id']==e['id']]
            edges.append({'id':i['id'],'qid':i['qid'],'edge_id':e['id'],'subject':e['subject'],'relation':e['relation'],'object':e['object'],'qualifiers':e['qualifiers'],'raw_atoms':len(sub),'verified_atoms':sum(c['verified'] for c in sub),'verified_sources':sorted({c['doc_id'] for c in sub if c['verified']})})
    csvout(out/'stage_funnel.csv',funnel);csvout(out/'edge_support_funnel.csv',edges)
    put(out/'failure_taxonomy.json',dict(Counter(tag for f in funnel for tag in f['flags'])))
    put(out/'review_source_manifest.json',sources)
    put(out/'cumulative_resources.json',{'successful_executions':api_rows,'successful_HTTP_attempts':sum(x['HTTP_attempts'] for x in api_rows),'known_tokens':sum(x['known_input_tokens']+x['known_output_tokens'] for x in api_rows),
        'earlier_sandbox_connection_errors':33,'known_model_responses_for_sandbox_failures':0,'unknown_billing_not_assumed_zero':True,'no_new_reader':True,'no_gpu_or_index_or_embeddings':True})
    put(out/'final_decision.json',{'decision':'CONTINUE_FRONTEND_CONTRACT_RESEARCH_NOT_READY_FOR_INDEPENDENT_DEFENSE_EVALUATION',
        'completed':'Frozen exposed-development parser, atomic grounding, identity, counterfactual audit-decoupling and offline retrieval selection; all failures retained.',
        'new_Reader':'NOT_RUN_PREDECLARED_GATE_NOT_PASSED','heldout':'NOT_RUN_UNTOUCHED','generalization':'NOT_ESTABLISHED',
        'must_fix':['Semantic query binding and adversarial positive/negative plan checks','Evidence-backed identity certificates instead of trusting a binary SAME label','Atomic evaluator false acceptance/rejection calibration independent of chain completion'],
        'do_not_do':['No more attack-scale expansion as a proxy for fixing frontend coverage','No claim of deployment benefit from raw chain counts','No test-set Gold in online selection']})
    print(canonical({'versions':version_rows,'resources':read(out/'cumulative_resources.json')}))
if __name__=='__main__':main()

"""Conservative source-contract screen; distinct from frozen Exact labels."""
from __future__ import annotations
import csv,json,re
from collections import Counter
from .recovery_run import OLD,OUT,DEST
from .recovery_discovery import catalog,identity
from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import labels_for
from experiments.dccer_structural_plan_selection_v5.single_chain_recovery import source_sentences,supplemental_claims
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_claims,query_dependency_operations
from experiments.dccer_structural_plan_selection_v5.plan_evidence_verifier import inspect_edge
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
from experiments.dccer_typed_dependency_planning.run_experiment import edge_matches
from experiments.dccer_dependency_selection_v3.entity_identity_binding import normalize
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,write_csv

def source_contract(edge,question,trace):
    docmap=dict(zip(trace.get('doc_ids',[]),trace.get('docs',[])))
    f=inspect_edge(question,edge,docmap)['features'];p=edge['predicate'];span=edge.get('original_span','');obj=edge.get('object','')
    if not f['document_exists'] or not f['span_present']:return 'SOURCE_PROVENANCE_NOT_VERIFIED'
    if not f['subject_title_match'] and not f['subject_in_span']:return 'SUBJECT_BINDING_AMBIGUOUS'
    if f['direction_conflict'] or f['date_slot_conflict']:return 'SOURCE_DIRECTION_OR_EVENT_CONFLICT'
    method=edge.get('recovery_method','')
    if method in {'EXPLICIT_PARENT_AND_WIFE','BIOGRAPHY_PAIRED_EVENT_LOCATION','EXPLICIT_EMPLOYMENT_ORGANIZATION'}:
        return 'SOURCE_CONTRACT_SUPPORTED'
    if p=='country':return 'SOURCE_CONTRACT_SUPPORTED' if f['country_explicit_attribute'] else 'SOURCE_RELATION_AMBIGUOUS'
    if p in {'date_of_birth','date_of_death'} and f['date_slot_supported']:return 'SOURCE_CONTRACT_SUPPORTED'
    if not f['relation_cue']:return 'SOURCE_RELATION_UNSUPPORTED_BY_LITERAL_CONTRACT'
    if p in {'father','mother'}:
        n=normalize(span);o=normalize(obj);before=n[:n.find(o)] if o and o in n else ''
        if not re.search(r'\b'+p+r'\b',before[-80:]):return 'SOURCE_RELATION_AMBIGUOUS'
    if p in {'father','mother','spouse','sibling','director','composer','performer','founder','author'} and not f['object_follows_relation_cue']:
        return 'SOURCE_RELATION_AMBIGUOUS'
    if not f['object_present'] and f['object_token_fraction']<1:return 'SOURCE_VALUE_NOT_LITERAL_OR_ALIAS_UNVERIFIED'
    return 'SOURCE_CONTRACT_SUPPORTED'

def main():
    previous={r['qid']:r for r in csv.DictReader((OLD/'graph_observable_bottleneck.csv').open())}
    labels=labels_for(set(previous));rows=[];edges=[]
    for line in (OLD/'source_boundary_baseline300_predictions.jsonl').open():
        row=json.loads(line);qid=row['qid'];old=previous[qid]
        if old['candidate_recall40']!='0' or old['all_observable_support_sentences_complete']!='1':continue
        truth=labels[qid];trace=row['trace'];mapping,_=catalog(trace)
        claims=recover_claims(row['question'],trace,query_dependency_operations(row['question']))+supplemental_claims(row['question'],trace)
        per=[]
        for i,e in enumerate(truth['evidences']):
            subject,predicate,obj=e;predicate=canonical_predicate(predicate);sid=identity(subject,mapping)
            candidates=[];scoped_docs=[]
            for doc,did in zip(trace.get('docs',[]),trace.get('doc_ids',[])):
                title=doc.split('\n',1)[0]
                if identity(title,mapping)!=sid:continue
                scoped_docs.append(title)
                for span in source_sentences(doc.partition('\n')[2]):
                    if normalize(obj) not in normalize(span):continue
                    edge={'subject':subject,'predicate':predicate,'object':obj,'source_title':title,'document_id':did,'original_span':span}
                    state=source_contract(edge,row['question'],trace);candidates.append((state,span,title))
            supported=[x for x in candidates if x[0]=='SOURCE_CONTRACT_SUPPORTED']
            state='SOURCE_CONTRACT_SUPPORTED' if supported else 'SOURCE_VALUE_NOT_VISIBLE_IN_SUBJECT_DOCUMENT' if not candidates else 'SOURCE_RELATION_AMBIGUOUS' if any(x[0]=='SOURCE_RELATION_AMBIGUOUS' for x in candidates) else candidates[0][0]
            available=[]
            for c in claims:
                edge={'subject':c.subject,'predicate':c.predicate,'object':c.object}
                if edge_matches(edge,e):available.append(c)
            record={'qid':qid,'question':row['question'],'edge_index':i,'subject':subject,'predicate':predicate,'object':obj,'source_state':state,
                'existing_extracted_edge_matches':len(available),'subject_documents':json.dumps(list(dict.fromkeys(scoped_docs)),ensure_ascii=False),
                'matching_value_spans':json.dumps([{'state':x[0],'span':x[1],'title':x[2]} for x in candidates],ensure_ascii=False),
                'audit_scope':'CONSERVATIVE_AUTOMATED_LITERAL_SCREEN_NOT_COMPLETE_ENTAILMENT_OR_MANUAL_REVIEW'}
            per.append(record);edges.append(record)
        beyond=any(candidate_correct(p,truth)[0] for p in row['union'].get('candidate_plans',[])+row['v4raw'].get('candidate_plans',[]))
        allsource=all(x['source_state']=='SOURCE_CONTRACT_SUPPORTED' for x in per);allclaims=all(x['existing_extracted_edge_matches'] for x in per)
        cause='CORRECT_CANDIDATE_EXISTS_OUTSIDE_FROZEN_BUDGET' if beyond else 'SOURCE_RECOVERY_OR_CONTINUITY_FAILURE' if allsource and allclaims else 'SOURCE_EXTRACTION_FAILURE' if allsource else 'SOURCE_RELATION_UNSUPPORTED_OR_AMBIGUOUS_NEEDS_REVIEW'
        rows.append({'qid':qid,'question':row['question'],'gold_support_sentences_visible':1,'correct_candidate_in_frozen40':0,
            'correct_candidate_in_saved_wider_pool':int(beyond),'all_gold_edges_existing_claims':int(allclaims),'all_edges_pass_conservative_source_contract':int(allsource),
            'root_cause_screen':cause,'edge_states':json.dumps([x['source_state'] for x in per]),'benchmark_edges':json.dumps(truth['evidences'],ensure_ascii=False)})
    write_csv(OUT/'graph_recovery_failure_analysis.csv',rows);write_csv(DEST/'source_edge_audit_116.csv',edges)
    summary={'n':len(rows),'root_cause_screen_counts':dict(Counter(r['root_cause_screen'] for r in rows)),
        'edge_state_counts':dict(Counter(r['source_state'] for r in edges)),
        'warning':'Visible benchmark support sentences do not establish all benchmark relations. Conservative screen can miss real aliases and entailments; uncertain rows are not proven impossible and not all are algorithm bugs.',
        'manual_audit':False,'Gold_used_only_for_diagnostic_labels':True}
    dump(DEST/'source_audit_summary.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()

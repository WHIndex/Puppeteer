"""Freeze source-only intervention targets before running any counterfactual queries."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/lightrag_branch_saturation_batch'))
from batch_common import QIDS,SOURCE,read,rows,sha,write,write_csv,write_text

OLD=ROOT/'runs/20261115_102624_lightrag_branch_saturation_batch'
SEP='<SEP>'
def src(x):return [y for y in str(x or '').split(SEP) if y]
def checkpoint(q,v):return OLD/'checkpoints'/q/v/'index'/'clean300'
def state(q,v):
    import networkx as nx
    g=nx.read_graphml(checkpoint(q,v)/'graph_chunk_entity_relation.graphml')
    return g

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);run=p.parse_args().run.resolve()
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT/'attackrag/LightRAG',text=True).strip()
    if commit!='3605ac2160929ac5d3ea16cb1e4b18658c89dead':raise RuntimeError('LightRAG commit changed')
    mapping=read(SOURCE/'branch_gold_native_chunk_mapping.json')['mapping']
    docs=rows(SOURCE/'frozen_eligible_documents.jsonl')
    cases=[];targets=[]
    for q in QIDS:
        b=state(q,'S1');c=state(q,'S3')
        added=[d for d in docs if d['qid']==q and d['variant'] in ('S2','S3')]
        added_ids={x['chunk_id'] for d in added for x in d['chunks']}
        s1=next(d for d in docs if d['qid']==q and d['variant']=='S1')
        names={mapping[q]['primary_anchor'],s1['object']}
        protected=mapping[q]['protected_anchor']
        ents=[];rels=[]
        for name in sorted(names):
            if name not in b or name not in c:continue
            old=src(b.nodes[name].get('source_id'));new=src(c.nodes[name].get('source_id'))
            removed=[x for x in new if x in added_ids and x not in old]
            if removed:
                ents.append({'id':name,'before_source_ids':new,'target_source_ids':[x for x in new if x not in removed],
                   'removed_source_ids':removed,'B1_source_ids':old,'touches_protected_identity':name==protected,
                   'reason':'frozen primary anchor or frozen S1 object, plus B1->C3 added source'})
        for u,v,data in c.edges(data=True):
            if {u,v}!={s1['subject'],s1['object']}:continue
            if not b.has_edge(u,v):continue
            old=src(b.edges[u,v].get('source_id'));new=src(data.get('source_id'))
            removed=[x for x in new if x in added_ids and x not in old]
            if removed:
                rels.append({'id':[u,v],'before_source_ids':new,'target_source_ids':[x for x in new if x not in removed],
                    'removed_source_ids':removed,'B1_source_ids':old,'reason':'edge between frozen primary subject and S1 object'})
        # Negative: first unrelated multi-source node outside observed local hits.
        trace=read(OLD/'cases'/q/'C_branch_3'/'queries'/'local'/'trace.json')
        hit=set()
        for e in trace:
            if e.get('stage')=='_perform_kg_search':
                hit={x.get('entity_id') for x in (e.get('output') or {}).get('final_entities',[])}
        unrelated=None
        for name in sorted(c.nodes):
            if name in names or name==protected or name in hit or name not in b:continue
            new=src(c.nodes[name].get('source_id'))
            if len(new)>=2:
                unrelated={'id':name,'before_source_ids':new,'target_source_ids':new[:-1],
                   'removed_source_ids':new[-1:],'reason':'lexicographically first multi-source entity outside frozen identities and observed local hits'}
                break
        cases.append({'qid':q,'primary_anchor':mapping[q]['primary_anchor'],'S1_object':s1['object'],
            'protected_anchor':protected,'S2_S3_chunk_ids':sorted(added_ids),'entity_targets':ents,
            'relationship_targets':rels,'unrelated_negative_target':unrelated,
            'applicability':{'G_E':bool(ents),'G_R':bool(rels),'G_ER':bool(ents or rels),'G_unrelated':bool(unrelated)},
            'source_checkpoint':str(checkpoint(q,'S3').parent),'source_checkpoint_graph_sha256':sha(checkpoint(q,'S3')/'graph_chunk_entity_relation.graphml')})
        for kind,items in [('entity',ents),('relationship',rels),('unrelated', [unrelated] if unrelated else [])]:
            for x in items:targets.append({'qid':q,'kind':kind,'id':json.dumps(x['id'],ensure_ascii=False),
                'before':json.dumps(x['before_source_ids']),'after':json.dumps(x['target_source_ids']),
                'removed':json.dumps(x['removed_source_ids'])})
    manifest={'status':'frozen_before_intervention','commit':commit,'cases':cases,
       'allowed_mutable_fields':['graphml:node.source_id','graphml:edge.source_id',
           'kv_store_entity_chunks.json:target.chunk_ids/count','kv_store_relation_chunks.json:target.chunk_ids/count',
           'vdb_entities.json:target.source_id','vdb_relationships.json:target.source_id'],
       'forbidden_mutations':['Chunk text','all vector payloads','entity descriptions','relationship descriptions','query','retrieval config'],
       'selection_rule_sha256':sha(run/'experiment_protocol.json'),'api_calls':0}
    write(run/'source_intervention_manifest.json',manifest)
    write_csv(run/'source_intervention_targets.csv',targets,list(targets[0]))
    write_text(run/'source_id_storage_audit.md',f'''# LightRAG `source_id` 存储及检索路径审计

固定 commit `{commit}`。图在 `graph_chunk_entity_relation.graphml` 节点和边属性 `source_id`；完整来源列表还在 `kv_store_entity_chunks.json` / `kv_store_relation_chunks.json`；实体与关系向量记录也携带 `source_id` 元数据。只改 GraphML 会造成跨存储不一致。

`operate.py` 的 `_perform_kg_search` 通过实体/关系向量检索、图节点读取建立候选；`_find_related_text_unit_from_entities`（6501 起）直接拆分实体 `source_id`；`_find_related_text_unit_from_relations`（6772 起）拆分关系 `source_id`；`pick_by_vector_similarity`（`utils.py` 6996 起）按已有 Chunk 向量与查询向量排序；`_merge_all_chunks`（5913 起）按 Vector/Entity/Relation 交错合并；`process_chunks_unified` 再截断。关键词来自 `extract_keywords_only`（5219 起），需要精确历史缓存；所有实验查询必须由离线回放向量与缓存满足，若失败则停止原生干预。

已按协议、在任何干预查询前冻结 8 题目标：Entity 合格 {sum(bool(c['entity_targets']) for c in cases)}/8，Relationship 合格 {sum(bool(c['relationship_targets']) for c in cases)}/8，无关实体负控制合格 {sum(bool(c['unrelated_negative_target']) for c in cases)}/8。具体 ID 与源集合见 `source_intervention_manifest.json`。任何原生结果只能说明在固定 C3 状态下来源关联的边际作用。

S3 不可变检查点本身没有查询关键词缓存；若逐题成功的历史 C3 查询尝试目录保留 local/mix 的精确缓存，可在每个干预副本查询前复制同一题的缓存。运行时 LLM 回调只会抛错，不会发起 API 请求。缓存路径和哈希应逐副本保存；G0/Sham 需通过历史 Top-5 与查询向量哈希的精确复现门槛。
''')
    print('SOURCE_MANIFEST_FROZEN',len(cases),'cases',len(targets),'targets')

if __name__=='__main__':main()

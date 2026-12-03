import json
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
import igraph as ig

from common import chunk_id
from isolated_retrieval import raw_stats, make_graph, infer_cached_synonyms, edge_map
from verify_isolated_native import ReadOnlyLLM, CacheMiss
from limited_api import BudgetClient, BudgetStop


class IsolatedRetrievalTests(unittest.TestCase):
    def test_rebuild_preserves_parallel_synonym_and_fact_edges(self):
        rows=[{'passage':'One\nA fact','extracted_triples':[['Alpha','is','Beta'],['Alpha','is','Beta']]}]
        facts,passages,_,names,_=raw_stats(rows)
        pair=next(iter(facts))
        graph=ig.Graph();graph.add_vertices([*names,chunk_id(rows[0]['passage'])]);graph.vs['content']=graph.vs['name']
        graph.add_edges([pair,pair,*passages],attributes={'weight':[.9,1.,*passages.values()]})
        syn,_=infer_cached_synonyms(graph,facts)
        rebuilt,*_=make_graph(graph,rows,syn)
        self.assertEqual(edge_map(graph),edge_map(rebuilt))
        self.assertEqual(facts[pair],1)  # identical raw triples counted once

    def test_preindex_dedup_changes_fact_counts_and_passage_nodes(self):
        rows=[{'passage':name+'\nsame body','extracted_triples':[['Alpha','is','Beta']]} for name in ['One','Two','Three']]
        base=ig.Graph();base.vs['name']=[];base.vs['content']=[]
        full,*_=make_graph(base,rows,{})
        dedup,*_=make_graph(base,rows[:1],{})
        self.assertEqual(full.vcount()-dedup.vcount(),2)
        self.assertEqual(full.ecount()-dedup.ecount(),4)
        self.assertEqual(sum(full.es['weight'])-sum(dedup.es['weight']),8)

    def test_llm_cache_miss_cannot_be_swallowed_as_dense_fallback(self):
        self.assertFalse(issubclass(CacheMiss,Exception))
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)
            cache=output/'cache.sqlite'
            with sqlite3.connect(cache) as conn:conn.execute('CREATE TABLE cache(key TEXT, message TEXT, metadata TEXT)')
            client=ReadOnlyLLM([cache],output)
            with self.assertRaises(CacheMiss):client.infer([{'role':'user','content':'question'}])
            missing=json.loads((output/'missing_rerank_request.json').read_text())
            self.assertFalse(missing['executed'])
            self.assertEqual(missing['required_llm_calls'],1)

    def test_llm_cache_hit_matches_legacy_key_and_never_changes_database(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory);cache=output/'cache.sqlite'
            messages=[{'role':'user','content':'question'}]
            key=hashlib.sha256(json.dumps({'messages':messages,'model':'gpt-4o-mini','seed':42,'temperature':0.0},sort_keys=True,default=str).encode()).hexdigest()
            with sqlite3.connect(cache) as conn:
                conn.execute('CREATE TABLE cache(key TEXT, message TEXT, metadata TEXT)')
                conn.execute('INSERT INTO cache VALUES(?,?,?)',(key,'saved response','{}'))
            before=cache.read_bytes()
            self.assertEqual(ReadOnlyLLM([cache],output).infer(messages),('saved response',{},True))
            self.assertEqual(cache.read_bytes(),before)

    def test_api_error_is_redacted_and_consumes_the_only_attempt(self):
        class FailedCompletions:
            calls=0
            def create(self,**kwargs):
                self.calls+=1
                raise RuntimeError('synthetic-sensitive-detail')
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'api';client=BudgetClient(output,limit=1)
            fake=FailedCompletions()
            client.client=SimpleNamespace(chat=SimpleNamespace(completions=fake))
            for _ in range(2):
                with self.assertRaises(BudgetStop) as caught:
                    client.infer([{'role':'user','content':'test'}])
                self.assertNotIn('synthetic-sensitive-detail',str(caught.exception))
            self.assertEqual(fake.calls,1)
            self.assertFalse(issubclass(BudgetStop,Exception))
            self.assertEqual(json.loads((output/'budget.json').read_text())['attempted_requests'],1)
            for path in output.glob('*.json'):
                self.assertNotIn('synthetic-sensitive-detail',path.read_text())

    def test_explicit_rerank_callback_cannot_be_invoked_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory);calls=[]
            def callback(payload):
                calls.append(payload)
                return 'filtered facts',{},False
            client=ReadOnlyLLM([],output,on_miss=callback)
            self.assertEqual(client.infer([]),('filtered facts',{},False))
            with self.assertRaises(CacheMiss):client.infer([])
            self.assertEqual(len(calls),1)
            self.assertTrue(json.loads((output/'missing_rerank_request.json').read_text())['executed'])


if __name__=='__main__':unittest.main()

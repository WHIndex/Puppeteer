import json,tempfile,unittest
from pathlib import Path
from .fluent_schema_terminal import schema_terminals

class Tests(unittest.TestCase):
    def test_only_exact_invalid_schema_blocks_and_preserves_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);folder=out/'recognition_contract_events';folder.mkdir()
            ledger=out/'api_requests.sqlite';ledger.write_bytes(b'unchanged ledger fixture')
            event={'qid':'q','condition':'C2','status':'HTTP_SUCCESS_SCHEMA_INVALID',
                'terminal_for_exact_response':True,'expected_request_hash':'abc'}
            (folder/'001.json').write_text(json.dumps(event))
            got=schema_terminals(out,['C0','C1','C2']);self.assertEqual(set(got),{('q','C2')})
            self.assertEqual(got['q','C2'][0]['api_ledger_status_preserved'],'COMPLETED')
            self.assertFalse(got['q','C2'][0]['automatic_resubmission'])
            self.assertEqual(ledger.read_bytes(),b'unchanged ledger fixture')
            (folder/'002.json').write_text(json.dumps({**event,'status':'COMPLETED_EMPTY_FACTS','terminal_for_exact_response':False}))
            self.assertEqual(schema_terminals(out,['C2']),{})
    def test_unknown_or_missing_hash_is_not_schema_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);folder=out/'recognition_contract_events';folder.mkdir()
            for i,status in enumerate(['TECHNICAL_FAILURE','COMPLETED_EMPTY_FACTS','HTTP_SUCCESS_SCHEMA_INVALID']):
                (folder/f'{i}.json').write_text(json.dumps({'qid':str(i),'condition':'C2','status':status,'terminal_for_exact_response':True}))
            self.assertEqual(schema_terminals(out,['C2']),{})

if __name__=='__main__':unittest.main()

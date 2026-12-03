import hashlib,json,tempfile,unittest
from pathlib import Path
from .network_recovery import classify,BASE,canonical,set_control
from .network_admission import acquire,release,AdmissionDeferred


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        payload={'model':'gpt-4o-mini','messages':[{'role':'user','content':'Offline fixture'}],'temperature':0,'max_completion_tokens':8192}
        key=hashlib.sha256((BASE+'\n'+canonical(payload)).encode()).hexdigest()
        self.task={'status':'UNKNOWN','request_hash':key,'payload_json':canonical(payload),'attempts':1}
        self.attempt={'status':'UNKNOWN','attempt':1,'attempt_id':1,'exception_chain':'APITimeoutError<-ConnectTimeout<-ConnectTimeout<-TimeoutError',
                      'transport_mode':'STREAM_DIRECT_NO_ENV_PROXY'}

    def test_exclusive_presend_connect_timeout(self):self.assertTrue(classify(self.task,self.attempt)['eligible'])
    def test_read_timeout_never_recovered(self):
        self.attempt['exception_chain']='ReadTimeout<-ReadTimeout<-TimeoutError'
        self.assertFalse(classify(self.task,self.attempt)['eligible'])
    def test_partial_sse_never_recovered(self):
        self.attempt['first_chunk_seconds']=2.0
        self.assertFalse(classify(self.task,self.attempt)['eligible'])
    def test_server_id_blocks_recovery(self):
        self.attempt['provider_request_id']='received-by-server'
        self.assertFalse(classify(self.task,self.attempt)['eligible'])
    def test_proxy_not_assumed_equivalent(self):
        self.attempt['transport_mode']='STREAM_EXPLICIT_PROXY_10808'
        self.assertFalse(classify(self.task,self.attempt)['eligible'])
    def test_retry_cap_is_not_reset(self):
        self.task['attempts']=3;self.attempt['attempt']=3
        self.assertIn('ORIGINAL_BOUNDED_RETRY_WINDOW_EXHAUSTED',classify(self.task,self.attempt)['reasons'])
    def test_payload_binding_required(self):
        self.task['request_hash']='wrong'
        self.assertFalse(classify(self.task,self.attempt)['eligible'])


class AdmissionTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_paused_does_not_consume_request(self):
        set_control(self.root,'PAUSED')
        with self.assertRaises(AdmissionDeferred):acquire(self.root,'fixture')
    def test_exactly_two_probes_then_recovery(self):
        set_control(self.root,'PROBE');a,x=acquire(self.root,'a');b,y=acquire(self.root,'b')
        with self.assertRaises(AdmissionDeferred):acquire(self.root,'c')
        release(self.root,a,x,True,200);release(self.root,b,y,True,200)
        self.assertEqual(json.loads((self.root/'api_admission_control.json').read_text())['mode'],'NORMAL')
    def test_three_network_failures_open_circuit(self):
        set_control(self.root,'NORMAL')
        for n in range(3):
            token,slot=acquire(self.root,str(n));release(self.root,token,slot,False,None,'ConnectTimeout')
        self.assertEqual(json.loads((self.root/'api_admission_control.json').read_text())['mode'],'OPEN')
        with self.assertRaises(AdmissionDeferred):acquire(self.root,'next')
    def test_policy_filtered_query_not_global_network_outage(self):
        set_control(self.root,'NORMAL');token,slot=acquire(self.root,'filtered')
        release(self.root,token,slot,False,400,'BadRequestError')
        self.assertEqual(json.loads((self.root/'api_admission_control.json').read_text())['mode'],'NORMAL')


if __name__=='__main__':unittest.main()

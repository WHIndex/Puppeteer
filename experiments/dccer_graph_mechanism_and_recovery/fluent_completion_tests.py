import unittest
from .fluent_analysis import completion_state

class Tests(unittest.TestCase):
    def test_answer_complete_cannot_hide_invalid_retrieval(self):
        status,pending,invalid=completion_state([{'status':'COMPLETED'}],[{'status':'COMPLETED'}],
            [{'reader_completed':1,'recognition_audit_status':'HTTP_SUCCESS_SCHEMA_INVALID','recognition_strict_verified':0}])
        self.assertEqual(status,'STOPPED_WITH_UNRESOLVED_INSTANCES');self.assertEqual((pending,invalid),(0,1))
    def test_report_waits_for_final_trace_audit_then_completes(self):
        row={'reader_completed':1,'recognition_audit_status':'PENDING_RECEIPT_AUDIT','recognition_strict_verified':0}
        self.assertEqual(completion_state([{'status':'PARTIAL_NOT_FINAL'}],[{'status':'COMPLETED'}],[row])[0],'RUNNING_RECOGNITION_AUDIT_PENDING')
        row.update(recognition_audit_status='VERIFIED_NONEMPTY_FACTS',recognition_strict_verified=1)
        self.assertEqual(completion_state([{'status':'COMPLETED'}],[{'status':'COMPLETED'}],[row])[0],'COMPLETED')
    def test_unknown_missing_answer_never_becomes_success(self):
        row={'reader_completed':0,'recognition_audit_status':'NON_SUCCESS_RECOGNITION_RECEIPT','recognition_strict_verified':0}
        self.assertEqual(completion_state([{'status':'PARTIAL_NOT_FINAL'}],[{'status':'STOPPED_WITH_UNRESOLVED_INSTANCES'}],[row])[0],'STOPPED_WITH_UNRESOLVED_INSTANCES')

if __name__=='__main__':unittest.main()

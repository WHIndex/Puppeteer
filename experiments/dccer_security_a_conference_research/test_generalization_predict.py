import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from . import generalization_predict as gp

class TestGeneralizationPredictionProtocol(unittest.TestCase):
    def test_forbidden_labels_are_explicit(self):
        self.assertTrue({'gold','answer','supporting_facts'} <= gp.FORBIDDEN)
    def test_terminal_policy(self):
        class DB:
            def execute(self,*a):
                class R:
                    def fetchone(self):return ('UNKNOWN',) if 'select status' in a[0] else (None,)
                return R()
        class C:last={'key':'x'};db=DB()
        self.assertEqual(gp.terminal_reason(C(),RuntimeError()),'UNKNOWN_NO_AUTOMATIC_RESUBMISSION')
    def test_question_denominator(self):
        rows=gp.questions()
        self.assertEqual(len(rows),500);self.assertEqual(len({r['qid'] for r in rows}),500)
        self.assertFalse(any(gp.FORBIDDEN.intersection(r) for r in rows))

if __name__=='__main__':unittest.main()

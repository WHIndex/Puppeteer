import tempfile
import unittest
from pathlib import Path

from .journal import AuditJournal, atomic_json, verified_edit, fingerprint_files


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.journal = AuditJournal(self.root, 'frozen-input-code-config')

    def operation(self):
        p = self.root/'result.json'; atomic_json(p, {'real_observation': 'fixture'})
        return [p]

    def test_second_run_reuses_committed_result(self):
        self.assertEqual(self.journal.run('one', self.operation)['status'], 'EXECUTED')
        self.assertEqual(self.journal.run('one', lambda: self.fail('rerun'))['status'], 'REUSED_COMMITTED')

    def test_changed_artifact_detected(self):
        self.journal.run('one', self.operation)
        (self.root/'result.json').write_text('{}')
        with self.assertRaisesRegex(RuntimeError, 'ARTIFACT'):
            self.journal.run('one', self.operation)

    def test_changed_source_binding_refuses_resume(self):
        self.journal.run('one', self.operation)
        with self.assertRaisesRegex(RuntimeError, 'SOURCE_OR_CONFIG'):
            AuditJournal(self.root, 'changed').run('two', self.operation)

    def test_failures_not_retried(self):
        def failure(): raise ValueError('fixture failure')
        with self.assertRaises(ValueError): self.journal.run('one', failure)
        with self.assertRaisesRegex(RuntimeError, 'NO_AUTOMATIC_RETRY'):
            self.journal.run('one', self.operation)

    def test_interruption_recovery_is_bounded(self):
        state = self.journal.load(); state['tasks']['one']={'status':'RUNNING','attempts':1}
        atomic_json(self.journal.path, state)
        self.assertEqual(self.journal.run('one', self.operation)['attempts'], 2)

    def test_interrupted_attempt_limit(self):
        state = self.journal.load(); state['tasks']['one']={'status':'RUNNING','attempts':2}
        atomic_json(self.journal.path, state)
        with self.assertRaisesRegex(RuntimeError, 'ATTEMPT_LIMIT'):
            self.journal.run('one', self.operation)

    def test_lock_prevents_parallel_controller(self):
        with self.journal.locked():
            with self.assertRaises(BlockingIOError):
                self.journal.run('one', self.operation)

    def test_no_output_not_success(self):
        with self.assertRaisesRegex(RuntimeError, 'NO_REVIEWABLE_OUTPUT'):
            self.journal.run('one', lambda: [])

    def test_regression_restores_existing_source(self):
        p=self.root/'source.py';p.write_bytes(b'original\n')
        with self.assertRaisesRegex(RuntimeError, 'REGRESSION_FAILED'):
            verified_edit([p], lambda:p.write_bytes(b'bad edit'), lambda:False)
        self.assertEqual(p.read_bytes(),b'original\n')

    def test_regression_removes_failed_new_file(self):
        p=self.root/'new.py'
        with self.assertRaises(RuntimeError):
            verified_edit([p],lambda:p.write_text('invalid'),lambda:False)
        self.assertFalse(p.exists())

    def test_success_preserves_explicit_edit(self):
        p=self.root/'source.py';p.write_text('old')
        verified_edit([p],lambda:p.write_text('new'),lambda:True)
        self.assertEqual(p.read_text(),'new')

    def test_raw_input_change_changes_binding(self):
        p=self.root/'data.json';p.write_text('first')
        before,hashes=fingerprint_files([p]);p.write_text('changed')
        after,_=fingerprint_files([p])
        self.assertNotEqual(before,after)
        with self.assertRaisesRegex(RuntimeError,'SOURCE_HASH_CHANGED'):
            fingerprint_files([p],hashes)

    def test_empty_completed_checkpoint_is_not_success(self):
        state=self.journal.load()
        state['tasks']['one']={'status':'COMPLETED','attempts':1,'output_hashes':{}}
        atomic_json(self.journal.path,state)
        with self.assertRaisesRegex(RuntimeError,'WITHOUT_ARTIFACTS'):
            self.journal.run('one',self.operation)


if __name__=='__main__':
    unittest.main(verbosity=2)

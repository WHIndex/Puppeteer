import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from budget_client import BudgetClient, BudgetStop


def reply(content="ok"):
    return {"model": "gpt-4o-mini", "usage": {"prompt_tokens": 12, "completion_tokens": 3},
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}]}


class BudgetClientTests(unittest.TestCase):
    def authorization(self, attempts=3):
        return {"HTTP_cap": attempts, "token_cap": 100000000, "max_attempts_per_key": 3}

    def test_exact_payload_cached_without_second_http(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            c = BudgetClient(Path(tmp), self.authorization(), transport=lambda p: (calls.append(p), reply())[1])
            messages = [{"role": "user", "content": "same"}]
            self.assertFalse(c.infer(messages)[2])
            self.assertTrue(c.infer(messages)[2])
            self.assertEqual(len(calls), 1)
            self.assertEqual(c.summary()["HTTP_attempts"], 1)
            c2 = BudgetClient(Path(tmp), self.authorization(), transport=lambda p: self.fail("unexpected HTTP"))
            self.assertTrue(c2.infer(messages)[2])

    def test_transient_504_is_recorded_and_retried_under_cap(self):
        calls = 0
        class ServerFailure(Exception):
            status_code = 504
        def transport(_):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ServerFailure("gateway timeout")
            return reply()
        with tempfile.TemporaryDirectory() as tmp:
            c = BudgetClient(Path(tmp), self.authorization(), transport=transport)
            c.infer([{"role": "user", "content": "retry"}])
            self.assertEqual(c.summary()["HTTP_attempts"], 2)
            self.assertEqual(c.summary()["states"], {"DONE": 1, "UNKNOWN": 1})

    def test_persistent_policy_uses_bounded_backoff_and_eventually_succeeds(self):
        calls = 0
        class ServerFailure(Exception):
            status_code = 503
        def transport(_):
            nonlocal calls
            calls += 1
            if calls < 3:
                raise ServerFailure("temporary")
            return reply()
        with tempfile.TemporaryDirectory() as tmp, patch("budget_client.time.sleep") as sleep:
            policy = dict(self.authorization(attempts=10), max_attempts_per_key=10,
                          retry_sleep_initial_seconds=30, retry_sleep_cap_seconds=60)
            c = BudgetClient(Path(tmp), policy, transport=transport)
            c.infer([{"role": "user", "content": "persistent"}])
            self.assertEqual(c.summary()["HTTP_attempts"], 3)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [30, 60])

    def test_budget_cap_blocks_new_payload_and_stop_file_blocks_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = BudgetClient(Path(tmp), self.authorization(attempts=1), transport=lambda _: reply())
            c.infer([{"role": "user", "content": "one"}])
            with self.assertRaises(BudgetStop):
                c.infer([{"role": "user", "content": "two"}])
            self.assertEqual(c.summary()["HTTP_attempts"], 1)
            (Path(tmp) / "STOP_REQUESTED").touch()
            with self.assertRaises(BudgetStop):
                c.infer([{"role": "user", "content": "one"}])

    def test_apilio_endpoint_is_exact_and_does_not_require_network_to_initialize(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict("os.environ", {"OPENAI_BASE_URL": "https://api.apilio.ai/v1",
                                        "OPENAI_API_KEY": "test-only"}):
                client = BudgetClient(Path(tmp), self.authorization())
                self.assertEqual(client.endpoint, "https://api.apilio.ai/v1")
            with patch.dict("os.environ", {"OPENAI_BASE_URL": "https://api.apilio.ai/other",
                                        "OPENAI_API_KEY": "test-only"}):
                with self.assertRaises(BudgetStop):
                    BudgetClient(Path(tmp), self.authorization())


if __name__ == "__main__":
    unittest.main()

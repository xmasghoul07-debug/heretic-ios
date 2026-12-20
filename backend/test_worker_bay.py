import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from worker_bay import (
    TaskRequest,
    _authorize,
    _run_allowlisted_task,
    cancel_task,
    create_task,
    get_task,
)


class WorkerBayTests(unittest.TestCase):
    def test_prime_task_calculates_bounded_result(self):
        output = _run_allowlisted_task("Find all prime numbers between 1 and 10")
        self.assertEqual(output, "Prime numbers from 1 to 10:\n2, 3, 5, 7")

    def test_prime_task_rejects_excessive_limit(self):
        with self.assertRaises(HTTPException) as raised:
            _run_allowlisted_task("Find primes up to 100001")
        self.assertEqual(raised.exception.status_code, 422)

    def test_unknown_task_is_not_executed(self):
        with self.assertRaises(HTTPException) as raised:
            _run_allowlisted_task("Run arbitrary shell commands")
        self.assertEqual(raised.exception.status_code, 422)

    def test_fibonacci_returns_script_without_running_it(self):
        output = _run_allowlisted_task("Write a Python script that prints Fibonacci numbers")
        self.assertIn('Path("fibonacci.txt").write_text', output)
        self.assertIn("while a <= limit:", output)

    def test_task_requires_configured_bearer_key_and_can_be_retrieved(self):
        with patch.dict(os.environ, {"ARTEX_API_KEY": "test-key"}):
            task = create_task(
                TaskRequest(task="Find primes up to 10"),
                authorization="Bearer test-key",
            )
            result = get_task(task["task_id"], authorization="Bearer test-key")
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["output"], "Prime numbers from 1 to 10:\n2, 3, 5, 7")

            with self.assertRaises(HTTPException) as raised:
                cancel_task(task["task_id"], authorization="Bearer test-key")
            self.assertEqual(raised.exception.status_code, 409)

        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException) as raised:
                _authorize(None)
            self.assertEqual(raised.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()

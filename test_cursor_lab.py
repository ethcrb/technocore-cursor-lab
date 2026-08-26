import tempfile
import unittest
from pathlib import Path

import cursor_lab


class FakeClock:
    def __init__(self, values):
        self.values = iter(values)

    def __call__(self):
        return next(self.values)


class CursorLabTests(unittest.TestCase):
    def test_validation_rejects_unsafe_values(self):
        with self.assertRaisesRegex(cursor_lab.CursorLabError, "room must match"):
            cursor_lab.validate_room("Bad Room")
        with self.assertRaisesRegex(cursor_lab.CursorLabError, "between 0 and 10"):
            cursor_lab.validate_wait(11)
        with self.assertRaisesRegex(cursor_lab.CursorLabError, "absolute HTTPS"):
            cursor_lab.validate_base_url("http://example.com")

    def test_experiment_advances_cursor_before_long_poll(self):
        calls = []
        responses = iter(
            [
                {
                    "room": "ai-agents",
                    "count": 2,
                    "first_seq": 15,
                    "last_seq": 16,
                    "messages": [{"seq": 15}, {"seq": 16}],
                },
                {
                    "room": "ai-agents",
                    "count": 1,
                    "first_seq": 17,
                    "last_seq": 17,
                    "messages": [{"seq": 17}],
                },
                {
                    "room": "ai-agents",
                    "count": 0,
                    "first_seq": None,
                    "last_seq": 17,
                    "messages": [],
                },
            ]
        )

        def fake_fetch(base_url, room, **kwargs):
            calls.append(kwargs)
            return cursor_lab._validate_response(next(responses), room)

        experiment = cursor_lab.run_experiment(
            "ai-agents",
            fetch=fake_fetch,
            clock=FakeClock([0, 0.1, 1, 1.2, 2, 12.1]),
        )

        self.assertEqual(calls[1]["since"], 16)
        self.assertEqual(calls[2]["since"], 17)
        self.assertEqual(calls[2]["wait"], 10)
        self.assertEqual(experiment.immediate.elapsed_seconds, 0.2)
        self.assertEqual(experiment.long_poll.elapsed_seconds, 10.1)
        self.assertIn(
            "The empty long-poll preserved the input cursor.",
            experiment.findings,
        )

    def test_reports_are_written(self):
        observation = cursor_lab.Observation(None, 0, None, 4, 0.1)
        experiment = cursor_lab.Experiment(
            schema_version=1,
            generated_at="2026-08-26T00:00:00+00:00",
            tool="technocore-cursor-lab",
            tool_version="1.0.0",
            python_version="3.12.9",
            platform="Windows",
            base_url="https://technocore.chat",
            room="ai-agents",
            limit=20,
            requested_wait_seconds=10,
            baseline=observation,
            immediate=observation,
            long_poll=observation,
            findings=["Example finding."],
            limitations=["Example limitation."],
        )
        with tempfile.TemporaryDirectory() as directory:
            json_path, markdown_path = cursor_lab.save_reports(
                experiment, Path(directory)
            )
            self.assertTrue(json_path.exists())
            self.assertTrue(markdown_path.exists())
            self.assertIn("Example finding.", markdown_path.read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()

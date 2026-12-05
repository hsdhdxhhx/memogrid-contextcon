"""End-to-end tests for the 4-agent pipeline and 15-task reproducible benchmark."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from memogrid.agents import AGENT_ROSTER
from memogrid.benchmark import BenchmarkRunner
from memogrid.meko_client import MekoConfig


class TestAgentsAndBenchmark(unittest.TestCase):
    def test_four_specialized_agents_defined(self) -> None:
        names = [a["name"] for a in AGENT_ROSTER]
        self.assertEqual(
            names,
            ["TriageAgent", "InvestigatorAgent", "ResolverAgent", "AuditorAgent"],
        )

    def test_full_15_task_benchmark_reduces_tokens_and_improves_quality(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = MekoConfig(
                mode="local",
                datapack_id="bench-test-dp",
                local_db_path=str(tmp_path / "meko.db"),
            )
            runner = BenchmarkRunner(config=cfg)
            report = runner.run(
                results_dir=tmp_path / "results",
                web_dir=tmp_path / "web",
            )

            # 15 tasks, 30 decision traces (15 Meko + 15 Baseline)
            self.assertEqual(report.task_count, 15)
            self.assertEqual(len(report.decision_traces), 30)
            self.assertEqual(len(report.per_task_comparison), 15)

            # Substantial measurable token, cost, and latency reductions
            self.assertGreater(report.token_reduction_pct, 75.0)
            self.assertGreater(report.prompt_token_reduction_pct, 80.0)
            self.assertGreater(report.cost_reduction_pct, 65.0)
            self.assertGreater(report.latency_reduction_pct, 20.0)

            # Equal or higher quality in Meko mode
            self.assertGreaterEqual(
                report.meko_summary.avg_quality_score,
                report.baseline_summary.avg_quality_score,
            )

            # Learning reuse: 5 distilled in Round 1, 10 reused in Rounds 2 & 3
            self.assertEqual(report.meko_summary.unique_learnings_created, 5)
            self.assertEqual(report.meko_summary.learning_reuse_hits, 10)

            # Every Meko trace has 4 steps and a 60-second human-readable explanation
            meko_traces = [t for t in report.decision_traces if t.mode == "meko"]
            self.assertEqual(len(meko_traces), 15)
            for tr in meko_traces:
                self.assertEqual(len(tr.steps), 4)
                self.assertTrue(len(tr.explanation_60s) > 40)
                self.assertIsNotNone(tr.artifact_id)

            # Verify exported artifacts exist and parse cleanly
            json_report = json.loads(
                (tmp_path / "results" / "benchmark_report.json").read_text(encoding="utf-8")
            )
            self.assertEqual(json_report["task_count"], 15)
            self.assertTrue((tmp_path / "results" / "benchmark_report.md").is_file())
            self.assertTrue((tmp_path / "web" / "data.js").is_file())


if __name__ == "__main__":
    unittest.main()

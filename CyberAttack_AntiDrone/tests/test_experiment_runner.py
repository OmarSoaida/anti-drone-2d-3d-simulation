import csv
import tempfile
import unittest
from unittest.mock import patch

from analytics.experiment_runner import ExperimentRunner


class ExperimentRunnerTests(unittest.TestCase):
    def test_paired_trial_exports_metrics_and_attack_timeline(self):
        with tempfile.TemporaryDirectory() as directory:
            result = ExperimentRunner(
                trials=1,
                pre_attack_seconds=0.2,
                attack_duration_seconds=4.0,
                output_directory=directory
            ).run(scenarios=["Communication Delay"])

            records = {
                row["scenario"]: row for row in result["trials"]
            }
            baseline = records["Baseline"]
            attacked = records["Communication Delay"]

            self.assertEqual(baseline["mission_outcome"], "COMPLETED")
            self.assertEqual(
                attacked["mission_outcome"], "COMPLETED_LATE"
            )
            self.assertGreater(attacked["detection_delay"], 0)
            self.assertLess(
                attacked["detection_delay"],
                3.0
            )
            self.assertEqual(attacked["decision_latency"], 0.0)
            self.assertEqual(attacked["false_negatives"], 0)
            self.assertEqual(attacked["safety_outcome"],
                             "WITHIN SIMULATED LIMITS")

            summaries = {
                row["scenario"]: row for row in result["summary"]
            }
            delay_summary = summaries["Communication Delay"]
            self.assertEqual(delay_summary["mission_completion_rate_percent"],
                             100.0)
            self.assertEqual(
                delay_summary["on_time_mission_completion_rate_percent"],
                0.0
            )
            self.assertEqual(
                delay_summary["mission_disruption_rate_percent"], 100.0
            )
            self.assertEqual(
                sum(delay_summary[key] for key in (
                    "true_positives", "false_positives",
                    "true_negatives", "false_negatives"
                )),
                sum(attacked[key] for key in (
                    "true_positives", "false_positives",
                    "true_negatives", "false_negatives"
                ))
            )
            self.assertEqual(delay_summary["precision_percent"], 100.0)
            self.assertEqual(delay_summary["recall_percent"], 100.0)
            self.assertIsNotNone(delay_summary["f1_score_percent"])
            self.assertEqual(
                delay_summary["mean_decision_latency_seconds"], 0.0
            )

            with open(
                result["files"]["summary"], newline="", encoding="utf-8"
            ) as file:
                exported_summaries = list(csv.DictReader(file))
            self.assertEqual(len(exported_summaries), 2)

            with open(
                result["files"]["samples"], newline="", encoding="utf-8"
            ) as file:
                samples = list(csv.DictReader(file))
            classified_samples = sum(
                record["true_positives"] + record["false_negatives"]
                + record["false_positives"] + record["true_negatives"]
                for record in result["trials"]
            )
            self.assertEqual(len(samples), classified_samples)

            with open(
                result["files"]["timeline"], newline="", encoding="utf-8"
            ) as file:
                timeline = list(csv.DictReader(file))
            events = [
                row["event"] for row in timeline
                if row["scenario"] == "Communication Delay"
            ]
            self.assertIn("threat_identified", events)
            self.assertIn("authorization_safety_check", events)
            self.assertIn("attack_started", events)
            self.assertIn("first_detection", events)
            self.assertIn("first_decision", events)
            self.assertIn("mission_completed", events)

            figures = ExperimentRunner.export_figures(
                result["samples"], result["summary"], directory
            )
            self.assertIn("summary", figures)
            self.assertIn("comparison_communication_delay", figures)
            self.assertIn("timeline_communication_delay", figures)
            for fig_path in figures.values():
                with open(fig_path, "rb") as image_file:
                    self.assertTrue(image_file.read(8).startswith(b"\x89PNG"))

    def test_runner_rejects_scenarios_outside_preapproved_catalog(self):
        runner = ExperimentRunner(
            trials=1, pre_attack_seconds=0, attack_duration_seconds=0.1
        )
        with self.assertRaisesRegex(ValueError, "Unapproved"):
            runner.run(scenarios=["Unlisted Scenario"])

    def test_runner_rejects_route_endpoint_outside_safety_bounds(self):
        with patch("analytics.experiment_runner.config.UAV_START_X", -1):
            with self.assertRaisesRegex(ValueError, "inside the safety"):
                ExperimentRunner(trials=1)

    def test_runner_requires_a_safe_baseline_before_attack_trials(self):
        runner = ExperimentRunner(
            trials=1, pre_attack_seconds=0, attack_duration_seconds=0.1
        )
        with patch(
            "analytics.experiment_runner.SafetyMonitor.check",
            return_value=["UNSAFE"]
        ):
            with self.assertRaisesRegex(RuntimeError, "safety constraints"):
                runner.run(scenarios=["Communication Delay"])


if __name__ == "__main__":
    unittest.main()

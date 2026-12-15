import csv
import tempfile
import unittest

from analytics.metrics import MetricsCollector
from analytics.graphs import SimulationGraphs
from logs.csv_logger import CSVLogger
from security.decision_engine import DecisionEngine


class AttackGraphDataTests(unittest.TestCase):
    def test_metrics_and_csv_include_deviation_and_attack_phase(self):
        metrics = MetricsCollector()
        metrics.start(0)
        metrics.record(
            actual_x=10,
            actual_y=10,
            reported_x=14,
            reported_y=7,
            progress=12.5,
            attack_name="GPS Spoofing",
            alerts=["GPS anomaly"],
            simulation_time=1.2,
            attack_phase="during_attack",
            reported_progress=8.5,
            decision="THREAT DETECTED",
            attack_start_time=0.7,
            actual_telemetry={
                "x": 10,
                "y": 10,
                "altitude": 50,
                "speed": 1,
                "progress": 12.5,
                "status": "Flying",
                "control_status": "FOLLOWING SPOOFED GPS"
            },
            reported_telemetry={
                "x": 14,
                "y": 7,
                "altitude": 145,
                "speed": 0.5,
                "progress": 8.5,
                "status": "Flying",
                "communication_status": "DEGRADED",
                "communication_delay": 5,
                "packet_loss": True,
                "altitude_status": "SPOOFED"
            }
        )

        with tempfile.TemporaryDirectory() as directory:
            logger = CSVLogger(directory=directory)
            logger.log(
                telemetry={
                    "x": 14,
                    "y": 7,
                    "altitude": 145,
                    "speed": 0.5,
                    "progress": 8.5,
                    "status": "Flying",
                    "communication_status": "DEGRADED",
                    "communication_delay": 5,
                    "packet_loss": True,
                    "altitude_status": "SPOOFED"
                },
                attack="GPS Spoofing",
                alerts=["GPS anomaly"],
                violations=[],
                decision="ELEVATED",
                simulation_time=1.2,
                actual_x=10,
                actual_y=10,
                deviation=metrics.samples[0]["deviation"],
                route_deviation=metrics.samples[0]["route_deviation"],
                attack_phase=metrics.samples[0]["attack_phase"],
                actual_telemetry={
                    "altitude": 50,
                    "speed": 1,
                    "progress": 12.5,
                    "status": "Flying",
                    "control_status": "FOLLOWING SPOOFED GPS"
                },
                event_metrics=metrics.samples[0]
            )

            with open(logger.filename, newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))

        self.assertEqual(metrics.samples[0]["deviation"], 5.0)
        self.assertEqual(metrics.samples[0]["attack_phase"], "during_attack")
        self.assertEqual(metrics.samples[0]["detection_delay"], 0.5)
        self.assertEqual(metrics.samples[0]["decision_delay"], 0.5)
        self.assertEqual(metrics.samples[0]["decision_latency"], 0)
        self.assertEqual(rows[0]["deviation"], "5.0")
        self.assertEqual(rows[0]["attack_phase"], "during_attack")
        self.assertEqual(rows[0]["decision_latency"], "0.0")
        self.assertEqual(rows[0]["reported_x"], "14")
        self.assertEqual(rows[0]["actual_altitude"], "50")
        self.assertEqual(rows[0]["reported_altitude"], "145")
        self.assertEqual(rows[0]["actual_speed"], "1")
        self.assertEqual(rows[0]["reported_speed"], "0.5")
        self.assertEqual(rows[0]["actual_progress"], "12.5")
        self.assertEqual(rows[0]["reported_progress"], "8.5")
        self.assertEqual(rows[0]["communication_delay"], "5")
        self.assertEqual(rows[0]["packet_loss"], "True")
        self.assertEqual(rows[0]["actual_status"], "Flying")
        self.assertEqual(rows[0]["reported_status"], "Flying")
        self.assertEqual(rows[0]["control_status"], "FOLLOWING SPOOFED GPS")
        self.assertEqual(rows[0]["mission_outcome"], "IN PROGRESS")
        self.assertEqual(rows[0]["route_deviation"], "0.0")
        self.assertEqual(rows[0]["detection_delay"], "0.5")
        self.assertEqual(rows[0]["data_classification"], "SIMULATED, NOT MEASURED")

    def test_graph_data_distinguishes_altitude_attack_from_route_and_progress(self):
        metrics = MetricsCollector()
        metrics.start(0)
        metrics.record(
            actual_x=10,
            actual_y=10,
            reported_x=10,
            reported_y=10,
            progress=20,
            attack_name="Altitude Spoofing",
            alerts=["ALTITUDE ANOMALY"],
            simulation_time=1,
            attack_phase="during_attack",
            actual_telemetry={
                "altitude": 50,
                "speed": 1,
                "progress": 20,
                "status": "Flying"
            },
            reported_telemetry={
                "altitude": 145,
                "speed": 1,
                "progress": 20,
                "status": "Flying",
                "altitude_status": "SPOOFED"
            }
        )

        sample = metrics.samples[0]
        series = SimulationGraphs.telemetry_series([sample])

        self.assertGreater(series["altitude"][0], 0)
        self.assertEqual(series["position"][0], 0)
        self.assertEqual(series["progress"][0], 0)
        self.assertIn(
            "No position disagreement",
            SimulationGraphs.attack_annotation([sample], "path")
        )
        self.assertIn(
            "Altitude Spoofing",
            SimulationGraphs.attack_annotation([sample], "telemetry")
        )
        self.assertIn(
            "Peak reported-progress difference: 0.0",
            SimulationGraphs.attack_annotation([sample], "progress")
        )

    def test_path_annotation_explains_overlapping_reported_attack_samples(self):
        annotation = SimulationGraphs.attack_annotation(
            [{
                "attack": "Signal Jamming",
                "deviation": 0.0,
                "route_deviation": 0.0,
                "control_status": "SAFE HOLD: PACKET LOSS",
                "mission_outcome": "HELD"
            }],
            "path"
        )

        self.assertIn("marked with X on the reported path", annotation)
        self.assertIn("overlap can reflect safe hold", annotation)

    def test_safe_hold_outcome_is_included_in_metrics_and_csv(self):
        actual = {
            "x": 10,
            "y": 10,
            "altitude": 50,
            "speed": 0,
            "progress": 0,
            "status": "Flying",
            "control_status": "SAFE HOLD: PACKET LOSS"
        }
        metrics = MetricsCollector()
        metrics.record(
            actual_x=10,
            actual_y=10,
            reported_x=10,
            reported_y=10,
            progress=0,
            attack_name="Signal Jamming",
            alerts=[],
            simulation_time=0.2,
            actual_telemetry=actual,
            reported_telemetry={
                "x": 10,
                "y": 10,
                "progress": 0,
                "packet_loss": True
            }
        )

        with tempfile.TemporaryDirectory() as directory:
            logger = CSVLogger(directory=directory)
            logger.log(
                telemetry={"x": 10, "y": 10, "progress": 0,
                           "packet_loss": True},
                attack="Signal Jamming",
                alerts=[],
                violations=[],
                decision="ELEVATED",
                simulation_time=0.2,
                actual_x=10,
                actual_y=10,
                route_deviation=metrics.samples[0]["route_deviation"],
                actual_telemetry=actual
            )
            with open(logger.filename, newline="", encoding="utf-8") as file:
                row = next(csv.DictReader(file))

        self.assertEqual(metrics.get_summary()["mission_outcome"], "HELD")
        self.assertEqual(row["control_status"], "SAFE HOLD: PACKET LOSS")
        self.assertEqual(row["mission_outcome"], "HELD")
        self.assertEqual(row["route_deviation"], "0.0")

    def test_graph_data_exposes_communication_delay_and_packet_loss(self):
        metrics = MetricsCollector()
        metrics.start(0)
        metrics.record(
            actual_x=10,
            actual_y=10,
            reported_x=10,
            reported_y=10,
            progress=10,
            attack_name="Signal Jamming",
            alerts=["COMMUNICATION DEGRADED"],
            simulation_time=1,
            attack_phase="during_attack",
            actual_telemetry={"altitude": 50, "speed": 1, "progress": 10},
            reported_telemetry={
                "altitude": 50,
                "speed": 1,
                "progress": 10,
                "communication_status": "DEGRADED",
                "communication_delay": 2,
                "packet_loss": True,
                "jamming_status": "JAMMED"
            }
        )

        sample = metrics.samples[0]
        series = SimulationGraphs.telemetry_series([sample])
        annotation = SimulationGraphs.attack_annotation([sample], "telemetry")

        self.assertAlmostEqual(series["communication_delay"][0], 200 / 3)
        self.assertEqual(series["packet_loss"][0], 100)
        self.assertIn("packet loss 100%", annotation)
        self.assertIn("Communication delay", annotation)

    def test_all_attack_types_are_explained_on_each_graph(self):
        attack_names = (
            "GPS Spoofing",
            "Communication Delay",
            "Replay Attack",
            "Signal Jamming",
            "Altitude Spoofing",
            "Man-in-the-Middle"
        )
        sample = {
            "time": 1,
            "actual_x": 10,
            "actual_y": 10,
            "reported_x": 10,
            "reported_y": 10,
            "progress": 10,
            "reported_progress": 10,
            "deviation": 0,
            "attack_phase": "during_attack",
            "actual_altitude": 50,
            "reported_altitude": 50,
            "actual_speed": 1,
            "reported_speed": 1,
            "communication_delay": 0,
            "packet_loss": False
        }

        for attack in attack_names:
            sample["attack"] = attack
            for graph in ("path", "telemetry", "progress"):
                with self.subTest(attack=attack, graph=graph):
                    annotation = SimulationGraphs.attack_annotation(
                        [sample], graph
                    )
                    self.assertIn(f"{attack}:", annotation)
                    self.assertNotIn(
                        "Synthetic telemetry effect recorded",
                        annotation
                    )

    def test_baseline_comparison_assessment_and_protected_area_check(self):
        self.assertFalse(MetricsCollector.is_in_protected_area(10, 10))
        self.assertTrue(MetricsCollector.is_in_protected_area(70, 70))
        self.assertTrue(MetricsCollector.is_in_protected_area(90, 90))

        baseline = [
            {"time": 10.0, "actual_status": "Flying", "route_deviation": 0.0},
            {"time": 113.2, "actual_status": "Mission Completed", "route_deviation": 0.0}
        ]
        delayed_diverted = [
            {"time": 10.0, "actual_status": "Flying", "attack": "GPS Spoofing",
             "control_status": "FOLLOWING SPOOFED GPS", "route_deviation": 2.5,
             "deviation": 19.0, "safety_violations": []},
            {"time": 113.5, "actual_status": "Mission Completed", "attack": "None",
             "control_status": "NOMINAL", "route_deviation": 0.0,
             "deviation": 0.0, "safety_violations": []}
        ]
        assessment = MetricsCollector.assess_vs_baseline(
            baseline, delayed_diverted
        )
        self.assertTrue(assessment["mission_disrupted"])
        self.assertEqual(assessment["delay_seconds"], 0.3)
        self.assertEqual(
            assessment["verdict"],
            "MISSION FAILED — DISRUPTED (DELAYED AND DIVERTED)"
        )
        self.assertEqual(assessment["safety_outcome"], "WITHIN SIMULATED LIMITS")

        on_time = [
            {"time": 113.2, "actual_status": "Mission Completed", "attack": "None",
             "control_status": "NOMINAL", "route_deviation": 0.0,
             "deviation": 0.0, "safety_violations": []}
        ]
        on_time_assessment = MetricsCollector.assess_vs_baseline(baseline, on_time)
        self.assertFalse(on_time_assessment["mission_disrupted"])
        self.assertEqual(
            on_time_assessment["verdict"],
            "NOT DISRUPTED (COMPLETED ON TIME)"
        )

    def test_decision_engine_threat_id_authorization_and_classifier_summary(self):
        engine = DecisionEngine()
        approach = engine.identify_threat({"x": 10, "y": 10})
        self.assertTrue(approach["threat_identified"])
        self.assertEqual(approach["status"], "UNAUTHORIZED APPROACH")

        breach = engine.identify_threat({"x": 85, "y": 85})
        self.assertEqual(breach["status"], "RESTRICTED SITE BREACH")

        auth_ok = engine.authorize_action(
            "GPS Spoofing", {"x": 20, "y": 20, "altitude": 50}
        )
        self.assertTrue(auth_ok["authorized"])
        auth_bad = engine.authorize_action(
            "GPS Spoofing", {"x": 120, "y": 20, "altitude": 50}
        )
        self.assertFalse(auth_bad["authorized"])
        with self.assertRaises(ValueError):
            engine.authorize_action("Unlisted", {"x": 10, "y": 10, "altitude": 50})

        metrics = MetricsCollector()
        metrics.start(0)
        metrics.record(10, 10, 10, 10, 5, None, [], 0.1)
        metrics.record(11, 11, 20, 20, 10, "GPS Spoofing", ["GPS SPOOFING DETECTED"], 0.2)
        summary = metrics.get_summary()
        self.assertEqual(summary["true_positives"], 1)
        self.assertEqual(summary["true_negatives"], 1)
        self.assertEqual(summary["false_positives"], 0)
        self.assertEqual(summary["false_negatives"], 0)
        self.assertEqual(summary["accuracy"], 100.0)
        self.assertEqual(summary["precision"], 100.0)
        self.assertEqual(summary["recall"], 100.0)
        self.assertEqual(summary["f1_score"], 100.0)


if __name__ == "__main__":
    unittest.main()

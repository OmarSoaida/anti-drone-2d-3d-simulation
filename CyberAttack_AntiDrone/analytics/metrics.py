
import math

import config
from attacks.scenario_catalog import combine_intended_effects


class MetricsCollector:

    def __init__(self):
        self.samples = []
        self.start_time = None
        self.detection_times = []
        self.attack_start_time = None
        self.first_detection_time = None
        self.first_decision_time = None

    def start(self, simulation_time):
        self.samples.clear()
        self.detection_times.clear()
        self.start_time = simulation_time
        self.attack_start_time = None
        self.first_detection_time = None
        self.first_decision_time = None

    def record(self, actual_x, actual_y, reported_x,
               reported_y, progress, attack_name,
               alerts, simulation_time, attack_phase="before_attack",
               reported_progress=None, actual_telemetry=None,
               reported_telemetry=None, decision=None, violations=None,
               attack_start_time=None, intended_effect=None):

        deviation = math.sqrt(
            (actual_x - reported_x) ** 2 +
            (actual_y - reported_y) ** 2
        )
        actual_telemetry = actual_telemetry or {
            "x": actual_x,
            "y": actual_y,
            "progress": progress
        }
        reported_telemetry = reported_telemetry or {
            "x": reported_x,
            "y": reported_y,
            "progress": (
                progress if reported_progress is None else reported_progress
            )
        }
        route_deviation = self._route_deviation(actual_x, actual_y)
        control_status = actual_telemetry.get("control_status") or "NOMINAL"
        if actual_telemetry.get("status") == "Mission Completed":
            mission_outcome = "COMPLETED"
        elif actual_telemetry.get("status") == "Crashed":
            mission_outcome = "CRASHED"
        elif actual_telemetry.get("status") == "Falling":
            mission_outcome = "FALLING"
        elif actual_telemetry.get("status") == "Stopped":
            mission_outcome = "STOPPED"
        elif actual_telemetry.get("status") == "Ready":
            mission_outcome = "NOT STARTED"
        elif control_status.startswith("SAFE HOLD"):
            mission_outcome = "HELD"
        else:
            mission_outcome = "IN PROGRESS"
        is_attack_sample = attack_name not in (None, "", "None")
        if is_attack_sample and self.attack_start_time is None:
            self.attack_start_time = (
                simulation_time if attack_start_time is None
                else attack_start_time
            )
        if is_attack_sample and alerts \
                and self.first_detection_time is None:
            self.first_detection_time = simulation_time
            self.detection_times.append(simulation_time)
        if is_attack_sample and (
            decision not in (None, "SYSTEM NORMAL") or violations
        ) \
                and self.first_decision_time is None:
            self.first_decision_time = simulation_time

        detection_delay = (
            self.first_detection_time - self.attack_start_time
            if self.first_detection_time is not None
            and self.attack_start_time is not None
            else None
        )
        decision_delay = (
            self.first_decision_time - self.attack_start_time
            if self.first_decision_time is not None
            and self.attack_start_time is not None
            else None
        )
        decision_latency = (
            self.first_decision_time - self.first_detection_time
            if self.first_decision_time is not None
            and self.first_detection_time is not None
            and self.first_decision_time >= self.first_detection_time
            else None
        )

        self.samples.append({
            "time": round(simulation_time, 2),
            "actual_x": actual_x,
            "actual_y": actual_y,
            "reported_x": reported_x,
            "reported_y": reported_y,
            "progress": progress,
            "reported_progress": (
                progress if reported_progress is None else reported_progress
            ),
            "attack": attack_name or "None",
            "intended_effect": (
                intended_effect
                if intended_effect is not None
                else combine_intended_effects(attack_name)
                if attack_name not in (None, "", "None")
                else ""
            ),
            "attack_phase": attack_phase,
            "attack_start_time": self.attack_start_time,
            "first_detection_time": self.first_detection_time,
            "detection_delay": detection_delay,
            "first_decision_time": self.first_decision_time,
            "decision_delay": decision_delay,
            "decision_latency": decision_latency,
            "decision": decision or "SYSTEM NORMAL",
            "deviation": round(deviation, 2),
            "route_deviation": round(route_deviation, 2),
            "detected": bool(alerts),
            "false_positive": bool(alerts) and not is_attack_sample,
            "false_negative": not alerts and is_attack_sample,
            "safety_violations": list(violations or []),
            "actual_altitude": actual_telemetry.get("altitude"),
            "reported_altitude": reported_telemetry.get("altitude"),
            "actual_speed": actual_telemetry.get("speed"),
            "reported_speed": reported_telemetry.get("speed"),
            "actual_status": actual_telemetry.get("status", "Unknown"),
            "reported_status": reported_telemetry.get("status", "Unknown"),
            "control_status": control_status,
            "mission_outcome": mission_outcome,
            "gps_status": reported_telemetry.get("gps_status", "NORMAL"),
            "communication_status": reported_telemetry.get(
                "communication_status", "NORMAL"
            ),
            "communication_delay": reported_telemetry.get(
                "communication_delay", 0
            ),
            "packet_loss": bool(reported_telemetry.get("packet_loss", False)),
            "replay_status": reported_telemetry.get("replay_status", "NORMAL"),
            "jamming_status": reported_telemetry.get("jamming_status", "NORMAL"),
            "altitude_status": reported_telemetry.get(
                "altitude_status", "NORMAL"
            ),
            "mitm_status": reported_telemetry.get("mitm_status", "NORMAL")
        })

    @staticmethod
    def _route_deviation(x, y):
        start_x = config.UAV_START_X
        start_y = config.UAV_START_Y
        route_x = config.MISSION_DESTINATION_X - start_x
        route_y = config.MISSION_DESTINATION_Y - start_y
        route_length_squared = route_x ** 2 + route_y ** 2
        if route_length_squared == 0:
            return math.hypot(x - start_x, y - start_y)

        projection = (
            (x - start_x) * route_x + (y - start_y) * route_y
        ) / route_length_squared
        projection = min(1, max(0, projection))
        closest_x = start_x + projection * route_x
        closest_y = start_y + projection * route_y
        return math.hypot(x - closest_x, y - closest_y)

    @staticmethod
    def is_in_protected_area(x, y):
        min_x, min_y, max_x, max_y = config.PROTECTED_AREA_BOUNDS
        return min_x <= x <= max_x and min_y <= y <= max_y

    @staticmethod
    def assess_vs_baseline(baseline_samples, attacked_samples):
        baseline_completion = next(
            (
                sample["time"] for sample in (baseline_samples or [])
                if sample.get("actual_status") == "Mission Completed"
            ),
            None
        )
        attacked_completion = next(
            (
                sample["time"] for sample in (attacked_samples or [])
                if sample.get("actual_status") == "Mission Completed"
            ),
            None
        )
        max_route_deviation = round(
            max(
                (sample.get("route_deviation", 0) or 0
                 for sample in (attacked_samples or [])),
                default=0
            ),
            2
        )
        peak_position_error = round(
            max(
                (sample.get("deviation", 0) or 0
                 for sample in (attacked_samples or [])),
                default=0
            ),
            2
        )
        safe_hold_samples = sum(
            1 for sample in (attacked_samples or [])
            if (sample.get("control_status") or "").startswith("SAFE HOLD")
            and sample.get("attack") not in (None, "", "None")
        )
        safety_violations = sum(
            len(sample.get("safety_violations") or [])
            for sample in (attacked_samples or [])
        )
        safety_outcome = (
            "UNSAFE" if safety_violations else "WITHIN SIMULATED LIMITS"
        )
        latest_time = attacked_samples[-1]["time"] if attacked_samples else 0.0
        delay_seconds = (
            round(attacked_completion - baseline_completion, 2)
            if baseline_completion is not None and attacked_completion is not None
            else None
        )

        crashed_or_falling = any(
            sample.get("actual_status") in ("Crashed", "Falling")
            for sample in (attacked_samples or [])
        )
        if crashed_or_falling:
            mission_disrupted = True
            verdict = "MISSION FAILED — CRASHED (IMPACT / SYSTEM LOSS)"
        elif baseline_completion is None:
            mission_disrupted = None
            verdict = "BASELINE COMPLETION REQUIRED FOR DEADLINE CHECK"
        elif attacked_completion is None:
            if latest_time > baseline_completion:
                mission_disrupted = True
                verdict = "MISSION FAILED — DISRUPTED (MISSED DEADLINE)"
            elif safe_hold_samples > 0:
                mission_disrupted = True
                verdict = "MISSION FAILED — HELD / INTERRUPTED"
            else:
                mission_disrupted = False
                verdict = "IN PROGRESS (BEFORE BASELINE DEADLINE)"
        elif attacked_completion > baseline_completion:
            mission_disrupted = True
            if max_route_deviation >= config.ROUTE_DEVIATION_THRESHOLD:
                verdict = "MISSION FAILED — DISRUPTED (DELAYED AND DIVERTED)"
            elif safe_hold_samples > 0:
                verdict = "MISSION FAILED — DISRUPTED (DELAYED AFTER SAFE HOLD)"
            else:
                verdict = "MISSION FAILED — DISRUPTED (DELAYED PAST DEADLINE)"
        else:
            mission_disrupted = False
            if max_route_deviation >= config.ROUTE_DEVIATION_THRESHOLD:
                verdict = "NOT DISRUPTED (DIVERTED, COMPLETED ON TIME)"
            else:
                verdict = "NOT DISRUPTED (COMPLETED ON TIME)"

        return {
            "baseline_completion_time": baseline_completion,
            "attacked_completion_time": attacked_completion,
            "delay_seconds": delay_seconds,
            "maximum_route_deviation": max_route_deviation,
            "peak_position_error": peak_position_error,
            "mission_disrupted": mission_disrupted,
            "verdict": verdict,
            "safety_violations": safety_violations,
            "safety_outcome": safety_outcome
        }

    def get_summary(self):

        if not self.samples:
            return {
                "samples": 0,
                "average_deviation": 0,
                "maximum_deviation": 0,
                "detection_rate": 0,
                "mission_progress": 0,
                "reported_mission_progress": 0,
                "mission_outcome": "NOT STARTED",
                "maximum_route_deviation": 0
            }

        deviations = [
            sample["deviation"]
            for sample in self.samples
        ]

        attacked_samples = [
            sample for sample in self.samples
            if sample["attack"] != "None"
        ]

        detected_samples = [
            sample for sample in attacked_samples
            if sample["detected"]
        ]

        detection_rate = (
            len(detected_samples) /
            len(attacked_samples) * 100
            if attacked_samples else 0
        )
        true_positive = sum(
            sample["detected"] for sample in attacked_samples
        )
        false_negative = sum(
            sample["false_negative"] for sample in attacked_samples
        )
        false_positive = sum(
            sample["false_positive"] for sample in self.samples
        )
        true_negative = sum(
            not sample["detected"] and sample["attack"] == "None"
            for sample in self.samples
        )
        false_positive_rate = (
            false_positive / (false_positive + true_negative) * 100
            if false_positive + true_negative else 0
        )
        false_negative_rate = (
            false_negative / (false_negative + true_positive) * 100
            if false_negative + true_positive else 0
        )
        completion_times = [
            sample["time"] for sample in self.samples
            if sample["actual_status"] == "Mission Completed"
        ]
        safety_violations = sum(
            len(sample["safety_violations"]) for sample in self.samples
        )

        total_samples = (
            true_positive + false_positive + true_negative + false_negative
        )
        accuracy = (
            (true_positive + true_negative) / total_samples * 100
            if total_samples else None
        )
        precision = (
            true_positive / (true_positive + false_positive) * 100
            if true_positive + false_positive else None
        )
        recall = (
            true_positive / (true_positive + false_negative) * 100
            if true_positive + false_negative else None
        )
        f1_score = (
            2 * precision * recall / (precision + recall)
            if precision is not None and recall is not None
            and (precision + recall) > 0 else None
        )

        return {
            "samples": len(self.samples),
            "average_deviation": round(
                sum(deviations) / len(deviations), 2
            ),
            "maximum_deviation": round(
                max(deviations), 2
            ),
            "detection_rate": round(detection_rate, 2),
            "true_positives": true_positive,
            "false_positives": false_positive,
            "true_negatives": true_negative,
            "false_negatives": false_negative,
            "accuracy": round(accuracy, 2) if accuracy is not None else None,
            "precision": round(precision, 2) if precision is not None else None,
            "recall": round(recall, 2) if recall is not None else None,
            "f1_score": round(f1_score, 2) if f1_score is not None else None,
            "false_positive_rate": round(false_positive_rate, 2),
            "false_negative_rate": round(false_negative_rate, 2),
            "detection_delay": round(
                self.first_detection_time - self.attack_start_time, 2
            ) if self.first_detection_time is not None
            and self.attack_start_time is not None else None,
            "decision_delay": round(
                self.first_decision_time - self.attack_start_time, 2
            ) if self.first_decision_time is not None
            and self.attack_start_time is not None else None,
            "decision_latency": round(
                self.first_decision_time - self.first_detection_time, 2
            ) if self.first_decision_time is not None
            and self.first_detection_time is not None
            and self.first_decision_time >= self.first_detection_time
            else None,
            "completion_time": completion_times[0] if completion_times else None,
            "safety_violations": safety_violations,
            "mission_progress": self.samples[-1]["progress"],
            "reported_mission_progress": self.samples[-1]["reported_progress"],
            "mission_outcome": self.samples[-1]["mission_outcome"],
            "maximum_route_deviation": round(
                max(sample["route_deviation"] for sample in self.samples), 2
            )
        }

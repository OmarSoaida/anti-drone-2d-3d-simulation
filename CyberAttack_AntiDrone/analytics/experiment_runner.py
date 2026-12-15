import argparse
import csv
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import config
from analytics.metrics import MetricsCollector
from attacks.scenario_catalog import (
    ATTACK_INTENDED_EFFECTS, ATTACK_SCENARIOS, STATEFUL_ATTACK_TYPES
)
from security.decision_engine import DecisionEngine
from security.detector import AnomalyDetector
from security.safety import SafetyMonitor
from simulation.engine import SimulationEngine


SAMPLE_FIELDS = (
    "scenario", "trial", "time", "attack_phase", "attack",
    "intended_effect",
    "attack_start_time", "first_detection_time", "detection_delay",
    "first_decision_time", "decision_delay", "decision_latency", "decision",
    "actual_x", "actual_y", "reported_x", "reported_y",
    "deviation", "route_deviation", "actual_altitude", "reported_altitude",
    "actual_speed", "reported_speed", "progress", "reported_progress",
    "actual_status", "reported_status", "control_status", "mission_outcome",
    "detected", "false_positive", "false_negative", "gps_status",
    "communication_status", "communication_delay", "packet_loss",
    "replay_status", "jamming_status", "altitude_status", "mitm_status",
    "safety_violations"
)

TRIAL_FIELDS = (
    "scenario", "trial", "intended_effect", "attack_start_time",
    "attack_end_time", "baseline_deadline", "first_detection_time",
    "detection_delay", "first_decision_time", "decision_delay",
    "decision_latency",
    "completion_time", "mission_outcome", "effect_assessment",
    "mission_success", "mission_disrupted", "peak_position_error",
    "maximum_route_deviation", "true_positives", "false_negatives",
    "false_positives", "true_negatives", "safety_violation_count",
    "safety_outcome"
)

SUMMARY_FIELDS = (
    "scenario", "trials", "mission_completion_rate_percent",
    "on_time_mission_completion_rate_percent",
    "mission_disruption_rate_percent", "eventual_completion_rate_percent",
    "mean_completion_time_seconds", "mean_detection_delay_seconds",
    "mean_decision_delay_seconds", "mean_decision_latency_seconds",
    "mean_peak_position_error",
    "maximum_route_deviation", "true_positives", "false_positives",
    "true_negatives", "false_negatives", "accuracy_percent",
    "precision_percent", "recall_percent", "f1_score_percent",
    "false_positive_rate_percent", "false_negative_rate_percent",
    "trials_with_safety_violations",
    "total_safety_violations", "baseline_deadline_seconds"
)

TIMELINE_FIELDS = (
    "scenario", "trial", "simulation_time", "event", "details"
)


class ExperimentRunner:
    """Runs paired, deterministic offline baseline and attack trials."""

    def __init__(
        self,
        trials=3,
        pre_attack_seconds=5.0,
        attack_duration_seconds=15.0,
        output_directory=None
    ):
        if trials < 1:
            raise ValueError("trials must be at least 1")
        if pre_attack_seconds < 0:
            raise ValueError("pre_attack_seconds cannot be negative")
        if attack_duration_seconds <= 0:
            raise ValueError("attack_duration_seconds must be positive")

        self.time_step = (
            config.SIMULATION_INTERVAL / 1000 * config.SIMULATION_SPEED
        )
        if self.time_step <= 0:
            raise ValueError("simulation time step must be positive")
        if config.UAV_SPEED <= 0:
            raise ValueError("UAV_SPEED must be positive")

        self.trials = trials
        self.pre_attack_seconds = pre_attack_seconds
        self.attack_duration_seconds = attack_duration_seconds
        self.output_directory = Path(
            output_directory or Path(config.LOG_DIRECTORY) / "experiments"
        )
        self.pre_attack_ticks = math.ceil(
            pre_attack_seconds / self.time_step
        )
        self.attack_ticks = max(
            1, math.ceil(attack_duration_seconds / self.time_step)
        )
        self.nominal_duration = math.hypot(
            config.MISSION_DESTINATION_X - config.UAV_START_X,
            config.MISSION_DESTINATION_Y - config.UAV_START_Y
        ) / config.UAV_SPEED
        route_endpoints = (
            (config.UAV_START_X, config.UAV_START_Y),
            (config.MISSION_DESTINATION_X, config.MISSION_DESTINATION_Y)
        )
        if any(
            not (
                config.SAFE_BOUNDARY_MIN <= x <= config.SAFE_BOUNDARY_MAX
                and config.SAFE_BOUNDARY_MIN <= y <= config.SAFE_BOUNDARY_MAX
            )
            for x, y in route_endpoints
        ):
            raise ValueError(
                "The simulated route endpoints must be inside the safety "
                "boundaries."
            )
        if not 0 <= config.UAV_START_ALTITUDE <= config.UAV_MAX_ALTITUDE:
            raise ValueError(
                "The simulated starting altitude must be within operating "
                "limits."
            )
        min_x, min_y, max_x, max_y = config.PROTECTED_AREA_BOUNDS
        destination_is_protected = (
            min_x <= config.MISSION_DESTINATION_X <= max_x
            and min_y <= config.MISSION_DESTINATION_Y <= max_y
        )
        start_is_protected = (
            min_x <= config.UAV_START_X <= max_x
            and min_y <= config.UAV_START_Y <= max_y
        )
        if not destination_is_protected or start_is_protected:
            raise ValueError(
                "The simulated route must start outside and end inside "
                "the protected area."
            )

    @staticmethod
    def _apply_attack(attack, telemetry, advance=True):
        if isinstance(attack, STATEFUL_ATTACK_TYPES):
            return attack.apply(telemetry, advance=advance)
        return attack.apply(telemetry)

    def _run_trial(self, scenario, trial, baseline_deadline=None):
        engine = SimulationEngine()
        detector = AnomalyDetector()
        safety = SafetyMonitor()
        decision_engine = DecisionEngine()
        attack = ATTACK_SCENARIOS[scenario]() if scenario else None
        samples = []
        timeline = []
        metrics = MetricsCollector()
        metrics.start(0)
        samples = metrics.samples
        attack_started_at = None
        attack_ended_at = None
        first_detection_time = None
        first_decision_time = None
        completion_time = None
        violation_count = 0
        confusion = {
            "true_positives": 0,
            "false_negatives": 0,
            "false_positives": 0,
            "true_negatives": 0
        }
        attack_end_tick = self.pre_attack_ticks + self.attack_ticks
        max_seconds = (
            2 * self.nominal_duration
            + self.pre_attack_seconds
            + self.attack_duration_seconds
        )
        max_ticks = math.ceil(max_seconds / self.time_step)
        engine.start()
        deadline_logged = False
        if scenario is not None:
            timeline.append({
                "simulation_time": 0.0,
                "event": "threat_identified",
                "details": (
                    "Unauthorized simulated UAV approaching "
                    f"{config.PROTECTED_AREA_NAME}."
                )
            })
            timeline.append({
                "simulation_time": 0.0,
                "event": "authorization_safety_check",
                "details": (
                    "Offline scope, allowlisted effect, and safety bounds "
                    "verified."
                )
            })

        for tick in range(max_ticks):
            if not engine.running:
                break

            active = (
                scenario is not None
                and self.pre_attack_ticks <= tick < attack_end_tick
            )
            if active and not attack.active:
                attack.activate()
                attack_started_at = engine.elapsed_time
                timeline.append({
                    "simulation_time": attack_started_at,
                    "event": "attack_started",
                    "details": ATTACK_INTENDED_EFFECTS[scenario]
                })
            elif not active and attack is not None and attack.active:
                attack.deactivate()
                attack_ended_at = engine.elapsed_time
                timeline.append({
                    "simulation_time": attack_ended_at,
                    "event": "attack_ended",
                    "details": "Synthetic attack effects disabled."
                })

            control_source = engine.uav.get_telemetry()
            reported_for_control = control_source.copy()
            if attack is not None:
                reported_for_control = self._apply_attack(
                    attack, control_source, advance=active
                )

            if active:
                actual = engine.update(
                    control_telemetry=reported_for_control,
                    attack_name=scenario
                )
            else:
                actual = engine.update()

            if active and isinstance(attack, STATEFUL_ATTACK_TYPES):
                reported = reported_for_control
            elif active:
                reported = self._apply_attack(attack, actual)
            else:
                reported = actual.copy()

            alerts = detector.detect(reported, actual)
            violations = safety.check(actual)
            decision = decision_engine.make_decision(alerts, violations)[
                "decision"
            ]
            sample_time = engine.elapsed_time
            phase = (
                "during_attack" if active
                else "after_attack" if attack_started_at is not None
                else "before_attack"
            )
            metrics.record(
                actual_x=actual["x"],
                actual_y=actual["y"],
                reported_x=reported["x"],
                reported_y=reported["y"],
                progress=actual["progress"],
                attack_name=scenario if active else None,
                alerts=alerts,
                simulation_time=sample_time,
                attack_phase=phase,
                reported_progress=reported.get(
                    "progress", actual["progress"]
                ),
                actual_telemetry=actual,
                reported_telemetry=reported,
                decision=decision,
                violations=violations,
                attack_start_time=attack_started_at,
                intended_effect=ATTACK_INTENDED_EFFECTS.get(scenario, "")
            )
            sample = metrics.samples[-1]
            sample.update({
                "scenario": scenario or "Baseline",
                "trial": trial
            })

            if active:
                if alerts:
                    confusion["true_positives"] += 1
                else:
                    confusion["false_negatives"] += 1
            elif alerts:
                confusion["false_positives"] += 1
            else:
                confusion["true_negatives"] += 1

            if active and alerts and first_detection_time is None:
                first_detection_time = sample_time
                timeline.append({
                    "simulation_time": sample_time,
                    "event": "first_detection",
                    "details": "; ".join(alerts)
                })
            if active and decision != "SYSTEM NORMAL" \
                    and first_decision_time is None:
                first_decision_time = sample_time
                timeline.append({
                    "simulation_time": sample_time,
                    "event": "first_decision",
                    "details": decision
                })

            violation_count += len(violations)
            if violations and not any(
                event["event"] == "first_safety_violation"
                for event in timeline
            ):
                timeline.append({
                    "simulation_time": sample_time,
                    "event": "first_safety_violation",
                    "details": "; ".join(violations)
                })

            if actual["status"] == "Mission Completed":
                completion_time = sample_time
                timeline.append({
                    "simulation_time": completion_time,
                    "event": "mission_completed",
                    "details": "UAV reached the simulated destination."
                })
                break

            if baseline_deadline is not None \
                    and not deadline_logged \
                    and sample_time >= baseline_deadline:
                deadline_logged = True
                timeline.append({
                    "simulation_time": baseline_deadline,
                    "event": "mission_deadline",
                    "details": "Paired baseline completion-time cutoff."
                })

        if attack is not None and attack.active:
            attack.deactivate()
            attack_ended_at = engine.elapsed_time
            timeline.append({
                "simulation_time": attack_ended_at,
                "event": "attack_ended",
                "details": "Synthetic attack effects disabled at run horizon."
            })

        maximum_route_deviation = max(
            (sample["route_deviation"] for sample in samples), default=0
        )
        safe_hold_samples = sum(
            sample["control_status"].startswith("SAFE HOLD")
            for sample in samples
            if sample["attack"] != "None"
        )
        peak_position_error = max(
            (sample["deviation"] for sample in samples), default=0
        )
        if scenario is None:
            mission_outcome = (
                "COMPLETED" if completion_time is not None
                else "BASELINE_NOT_COMPLETED"
            )
            mission_success = completion_time is not None
            effect_assessment = "BASELINE"
        elif completion_time is None:
            mission_outcome = "NOT_COMPLETED"
            mission_success = False
            effect_assessment = (
                "INTERRUPTED: NOT COMPLETED IN RUN HORIZON"
                if safe_hold_samples else
                "DISRUPTED: NOT COMPLETED IN RUN HORIZON"
            )
        elif completion_time <= baseline_deadline:
            mission_outcome = "COMPLETED_ON_TIME"
            mission_success = True
            if maximum_route_deviation >= config.ROUTE_DEVIATION_THRESHOLD:
                effect_assessment = "DIVERTED, COMPLETED ON TIME"
            else:
                effect_assessment = "COMPLETED ON TIME"
        else:
            mission_outcome = "COMPLETED_LATE"
            mission_success = False
            effect_assessment = (
                "DELAYED AND DIVERTED"
                if maximum_route_deviation
                >= config.ROUTE_DEVIATION_THRESHOLD
                else (
                    "DELAYED AFTER SAFE HOLD"
                    if safe_hold_samples
                    else "DELAYED: COMPLETED AFTER BASELINE DEADLINE"
                )
            )

        if not any(event["event"] == "mission_outcome" for event in timeline):
            timeline.append({
                "simulation_time": engine.elapsed_time,
                "event": "mission_outcome",
                "details": mission_outcome
            })

        detection_delay = (
            first_detection_time - attack_started_at
            if first_detection_time is not None and attack_started_at is not None
            else None
        )
        decision_delay = (
            first_decision_time - attack_started_at
            if first_decision_time is not None and attack_started_at is not None
            else None
        )
        decision_latency = (
            first_decision_time - first_detection_time
            if first_decision_time is not None
            and first_detection_time is not None
            and first_decision_time >= first_detection_time
            else None
        )
        intended_effect = ATTACK_INTENDED_EFFECTS.get(scenario, "")
        record = {
            "scenario": scenario or "Baseline",
            "trial": trial,
            "intended_effect": intended_effect,
            "attack_start_time": attack_started_at,
            "attack_end_time": attack_ended_at,
            "baseline_deadline": (
                completion_time if scenario is None else baseline_deadline
            ),
            "first_detection_time": first_detection_time,
            "detection_delay": detection_delay,
            "first_decision_time": first_decision_time,
            "decision_delay": decision_delay,
            "decision_latency": decision_latency,
            "completion_time": completion_time,
            "mission_outcome": mission_outcome,
            "effect_assessment": effect_assessment,
            "mission_success": mission_success,
            "mission_disrupted": scenario is not None and not mission_success,
            "peak_position_error": peak_position_error,
            "maximum_route_deviation": maximum_route_deviation,
            **confusion,
            "safety_violation_count": violation_count,
            "safety_outcome": (
                "UNSAFE" if violation_count else "WITHIN SIMULATED LIMITS"
            )
        }
        for event in timeline:
            event.update({"scenario": scenario or "Baseline", "trial": trial})
        timeline.sort(key=lambda event: event["simulation_time"])

        return {"record": record, "samples": samples, "timeline": timeline}

    @staticmethod
    def _mean(values):
        values = [value for value in values if value is not None]
        return round(sum(values) / len(values), 3) if values else None

    def _summarize(self, trial_records):
        scenarios = defaultdict(list)
        for record in trial_records:
            scenarios[record["scenario"]].append(record)

        summaries = []
        for scenario, records in scenarios.items():
            trial_count = len(records)
            on_time = sum(record["mission_success"] for record in records)
            eventual = sum(
                record["completion_time"] is not None for record in records
            )
            false_positives = sum(
                record["false_positives"] for record in records
            )
            true_negatives = sum(
                record["true_negatives"] for record in records
            )
            false_negatives = sum(
                record["false_negatives"] for record in records
            )
            true_positives = sum(
                record["true_positives"] for record in records
            )
            fpr_denominator = false_positives + true_negatives
            fnr_denominator = false_negatives + true_positives
            sample_count = (
                true_positives + false_positives
                + true_negatives + false_negatives
            )
            precision = (
                true_positives / (true_positives + false_positives)
                if true_positives + false_positives else None
            )
            recall = (
                true_positives / (true_positives + false_negatives)
                if fnr_denominator else None
            )
            summaries.append({
                "scenario": scenario,
                "trials": trial_count,
                "mission_completion_rate_percent": round(
                    eventual / trial_count * 100, 2
                ),
                "on_time_mission_completion_rate_percent": round(
                    on_time / trial_count * 100, 2
                ),
                "mission_disruption_rate_percent": round(
                    (trial_count - on_time) / trial_count * 100, 2
                ),
                "eventual_completion_rate_percent": round(
                    eventual / trial_count * 100, 2
                ),
                "mean_completion_time_seconds": self._mean([
                    record["completion_time"] for record in records
                ]),
                "mean_detection_delay_seconds": self._mean([
                    record["detection_delay"] for record in records
                ]),
                "mean_decision_delay_seconds": self._mean([
                    record["decision_delay"] for record in records
                ]),
                "mean_decision_latency_seconds": self._mean([
                    record["decision_latency"] for record in records
                ]),
                "mean_peak_position_error": self._mean([
                    record["peak_position_error"] for record in records
                ]),
                "maximum_route_deviation": round(max(
                    record["maximum_route_deviation"] for record in records
                ), 3),
                "true_positives": true_positives,
                "false_positives": false_positives,
                "true_negatives": true_negatives,
                "false_negatives": false_negatives,
                "accuracy_percent": round(
                    (true_positives + true_negatives) / sample_count * 100,
                    2
                ) if sample_count else None,
                "precision_percent": round(
                    precision * 100, 2
                ) if precision is not None else None,
                "recall_percent": round(
                    recall * 100, 2
                ) if recall is not None else None,
                "f1_score_percent": round(
                    2 * precision * recall / (precision + recall) * 100, 2
                ) if precision is not None and recall is not None
                and precision + recall else None,
                "false_positive_rate_percent": round(
                    false_positives / fpr_denominator * 100, 2
                ) if fpr_denominator else None,
                "false_negative_rate_percent": round(
                    false_negatives / fnr_denominator * 100, 2
                ) if fnr_denominator else None,
                "trials_with_safety_violations": sum(
                    record["safety_violation_count"] > 0
                    for record in records
                ),
                "total_safety_violations": sum(
                    record["safety_violation_count"] for record in records
                ),
                "baseline_deadline_seconds": self._mean([
                    record["baseline_deadline"] for record in records
                ])
            })
        return summaries

    @staticmethod
    def _write_csv(path, fields, records):
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(records)

    def run(self, scenarios=None):
        if scenarios is None:
            scenarios = list(ATTACK_SCENARIOS)
        unknown = set(scenarios) - set(ATTACK_SCENARIOS)
        if unknown:
            raise ValueError(
                "Unapproved attack scenario(s): "
                + ", ".join(sorted(unknown))
            )

        trial_records = []
        sample_records = []
        timeline_records = []
        for trial in range(1, self.trials + 1):
            baseline = self._run_trial(None, trial)
            trial_records.append(baseline["record"])
            sample_records.extend(baseline["samples"])
            timeline_records.extend(baseline["timeline"])
            baseline_deadline = baseline["record"]["completion_time"]
            if baseline_deadline is None:
                raise RuntimeError(
                    "Baseline mission did not complete; cannot evaluate "
                    "paired attack trials."
                )
            if baseline["record"]["safety_violation_count"]:
                raise RuntimeError(
                    "Baseline mission violated simulated safety constraints; "
                    "cannot evaluate paired attack trials."
                )

            for scenario in scenarios:
                result = self._run_trial(
                    scenario, trial, baseline_deadline=baseline_deadline
                )
                trial_records.append(result["record"])
                sample_records.extend(result["samples"])
                timeline_records.extend(result["timeline"])

        summary_records = self._summarize(trial_records)
        self.output_directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        files = {
            "trials": self.output_directory / f"experiment_trials_{stamp}.csv",
            "samples": self.output_directory / f"experiment_samples_{stamp}.csv",
            "timeline": self.output_directory / f"experiment_timeline_{stamp}.csv",
            "summary": self.output_directory / f"experiment_summary_{stamp}.csv"
        }
        self._write_csv(files["trials"], TRIAL_FIELDS, trial_records)
        self._write_csv(files["samples"], SAMPLE_FIELDS, sample_records)
        self._write_csv(files["timeline"], TIMELINE_FIELDS, timeline_records)
        self._write_csv(files["summary"], SUMMARY_FIELDS, summary_records)
        return {
            "files": {key: str(path) for key, path in files.items()},
            "trials": trial_records,
            "summary": summary_records,
            "samples": sample_records,
            "timeline": timeline_records
        }

    @staticmethod
    def export_figures(sample_records, summary_records, figures_directory):
        import matplotlib
        matplotlib.use("Agg")
        from analytics.graphs import SimulationGraphs

        out_dir = Path(figures_directory)
        out_dir.mkdir(parents=True, exist_ok=True)
        generated = {}

        summary_path = out_dir / "experiment_summary_comparison.png"
        SimulationGraphs.plot_experiment_summary(
            summary_records, save_path=str(summary_path)
        )
        generated["summary"] = str(summary_path)

        trial1_samples = [s for s in sample_records if s.get("trial") == 1]
        baseline_samples = [
            s for s in trial1_samples if s.get("scenario") == "Baseline"
        ]
        scenarios_present = []
        for sample in trial1_samples:
            name = sample.get("scenario")
            if name and name != "Baseline" and name not in scenarios_present:
                scenarios_present.append(name)

        for name in scenarios_present:
            slug = name.lower().replace(" ", "_").replace("-", "_")
            attacked = [
                s for s in trial1_samples if s.get("scenario") == name
            ]
            if baseline_samples and attacked:
                comp_path = out_dir / f"comparison_{slug}.png"
                SimulationGraphs.plot_comparison(
                    baseline_samples, attacked, save_path=str(comp_path)
                )
                generated[f"comparison_{slug}"] = str(comp_path)
            if attacked:
                tl_path = out_dir / f"timeline_{slug}.png"
                SimulationGraphs.plot_detection_timeline(
                    attacked, save_path=str(tl_path)
                )
                generated[f"timeline_{slug}"] = str(tl_path)

        return generated


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run deterministic offline UAV baseline/attack trials."
    )
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--pre-attack-seconds", type=float, default=5.0)
    parser.add_argument("--attack-duration-seconds", type=float, default=15.0)
    parser.add_argument(
        "--scenarios",
        nargs="*",
        choices=list(ATTACK_SCENARIOS),
        default=list(ATTACK_SCENARIOS)
    )
    parser.add_argument(
        "--output-directory",
        default=str(Path(config.LOG_DIRECTORY) / "experiments")
    )
    parser.add_argument(
        "--figures-directory",
        default=None,
        help="Optional directory to save PNG comparison and timeline graphs."
    )
    args = parser.parse_args(argv)
    runner = ExperimentRunner(
        trials=args.trials,
        pre_attack_seconds=args.pre_attack_seconds,
        attack_duration_seconds=args.attack_duration_seconds,
        output_directory=args.output_directory
    )
    result = runner.run(scenarios=args.scenarios)
    print("Offline experiment results (simulated, not measured):")
    for row in result["summary"]:
        print(
            f"{row['scenario']}: mission completion "
            f"{row['mission_completion_rate_percent']}%, disruption "
            f"{row['mission_disruption_rate_percent']}% by baseline "
            f"deadline, on-time "
            f"{row['on_time_mission_completion_rate_percent']}%, "
            f"safety violations {row['total_safety_violations']}"
        )
    print("CSV outputs:")
    for path in result["files"].values():
        print(path)
    if args.figures_directory:
        figures = runner.export_figures(
            result["samples"], result["summary"], args.figures_directory
        )
        result["figures"] = figures
        print("Exported figures:")
        for path in figures.values():
            print(path)
    print(
        "Limitations & safety boundary: Offline deterministic kinematic "
        "simulation only; detector inspects synthetic telemetry/status flags; "
        "real counter-UAV actions risk instability, collision, or unintended "
        "diversion and require separate authorization and validation."
    )
    return result


if __name__ == "__main__":
    main()

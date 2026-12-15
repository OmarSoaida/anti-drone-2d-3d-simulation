import csv
import os
from datetime import datetime

import config


class CSVLogger:
    @staticmethod
    def _mission_outcome(actual_telemetry):
        if actual_telemetry.get("status") == "Mission Completed":
            return "COMPLETED"
        if actual_telemetry.get("status") == "Crashed":
            return "CRASHED"
        if actual_telemetry.get("status") == "Falling":
            return "FALLING"
        if actual_telemetry.get("status") == "Stopped":
            return "STOPPED"
        if actual_telemetry.get("status") == "Ready":
            return "NOT STARTED"
        if (actual_telemetry.get("control_status") or "").startswith(
            "SAFE HOLD"
        ):
            return "HELD"
        return "IN PROGRESS"

    def __init__(self, directory="logs"):

        self.directory = directory
        os.makedirs(self.directory, exist_ok=True)

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        self.filename = os.path.join(
            self.directory,
            f"simulation_{timestamp}.csv"
        )

        self.fields = [
            "timestamp",
            "scenario_name",
            "simulation_scope",
            "data_classification",
            "simulation_time",
            "actual_x",
            "actual_y",
            "reported_x",
            "reported_y",
            "deviation",
            "actual_altitude",
            "reported_altitude",
            "actual_speed",
            "reported_speed",
            "actual_progress",
            "reported_progress",
            "actual_status",
            "reported_status",
            "control_status",
            "mission_outcome",
            "route_deviation",
            "altitude",
            "speed",
            "mission_progress",
            "attack",
            "intended_effect",
            "attack_phase",
            "attack_start_time",
            "first_detection_time",
            "detection_delay",
            "first_decision_time",
            "decision_delay",
            "decision_latency",
            "false_positive",
            "false_negative",
            "gps_status",
            "communication_status",
            "communication_delay",
            "packet_loss",
            "replay_status",
            "jamming_status",
            "altitude_status",
            "mitm_status",
            "alerts",
            "violations",
            "decision"
        ]

        with open(
            self.filename,
            mode="w",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=self.fields
            )

            writer.writeheader()

    def log(self, telemetry, attack, alerts,
            violations, decision, simulation_time,
            actual_x, actual_y, deviation=None,
            route_deviation=None, attack_phase="before_attack",
            actual_telemetry=None, event_metrics=None):
        if deviation is None:
            deviation = ((actual_x - telemetry.get("x", actual_x)) ** 2
                         + (actual_y - telemetry.get("y", actual_y)) ** 2) ** 0.5
        actual_telemetry = actual_telemetry or telemetry
        event_metrics = event_metrics or {}

        record = {
            "timestamp": datetime.now().isoformat(
                timespec="seconds"
            ),
            "scenario_name": config.SCENARIO_NAME,
            "simulation_scope": config.SCENARIO_SCOPE,
            "data_classification": "SIMULATED, NOT MEASURED",
            "simulation_time": round(simulation_time, 2),
            "actual_x": actual_x,
            "actual_y": actual_y,
            "reported_x": telemetry.get("x"),
            "reported_y": telemetry.get("y"),
            "deviation": deviation,
            "actual_altitude": actual_telemetry.get("altitude"),
            "reported_altitude": telemetry.get("altitude"),
            "actual_speed": actual_telemetry.get("speed"),
            "reported_speed": telemetry.get("speed"),
            "actual_progress": actual_telemetry.get("progress"),
            "reported_progress": telemetry.get("progress"),
            "actual_status": actual_telemetry.get("status", "Unknown"),
            "reported_status": telemetry.get("status", "Unknown"),
            "control_status": actual_telemetry.get("control_status", "NOMINAL"),
            "mission_outcome": self._mission_outcome(actual_telemetry),
            "route_deviation": route_deviation,
            "altitude": telemetry.get("altitude"),
            "speed": telemetry.get("speed"),
            "mission_progress": telemetry.get("progress"),
            "attack": attack or "None",
            "intended_effect": event_metrics.get("intended_effect", ""),
            "attack_phase": attack_phase,
            "attack_start_time": event_metrics.get("attack_start_time"),
            "first_detection_time": event_metrics.get(
                "first_detection_time"
            ),
            "detection_delay": event_metrics.get("detection_delay"),
            "first_decision_time": event_metrics.get("first_decision_time"),
            "decision_delay": event_metrics.get("decision_delay"),
            "decision_latency": event_metrics.get("decision_latency"),
            "false_positive": event_metrics.get("false_positive", False),
            "false_negative": event_metrics.get("false_negative", False),
            "gps_status": telemetry.get("gps_status", "NORMAL"),
            "communication_status": telemetry.get(
                "communication_status", "NORMAL"
            ),
            "communication_delay": telemetry.get("communication_delay", 0),
            "packet_loss": telemetry.get("packet_loss", False),
            "replay_status": telemetry.get(
                "replay_status", "NORMAL"
            ),
            "jamming_status": telemetry.get(
                "jamming_status", "NORMAL"
            ),
            "altitude_status": telemetry.get(
                "altitude_status", "NORMAL"
            ),
            "mitm_status": telemetry.get(
                "mitm_status", "NORMAL"
            ),
            "alerts": "; ".join(alerts),
            "violations": "; ".join(violations),
            "decision": decision
        }

        with open(
            self.filename,
            mode="a",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=self.fields
            )

            writer.writerow(record)

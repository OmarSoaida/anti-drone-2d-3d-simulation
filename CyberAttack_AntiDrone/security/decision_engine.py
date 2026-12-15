
from datetime import datetime

import config
from attacks.scenario_catalog import (
    combine_intended_effects,
    format_attack_label,
    normalize_attack_names,
)


class DecisionEngine:

    def __init__(self):
        self.history = []
        self.authorizations = []

    @staticmethod
    def identify_threat(telemetry):
        x = telemetry.get("x", 0)
        y = telemetry.get("y", 0)
        min_x, min_y, max_x, max_y = config.PROTECTED_AREA_BOUNDS
        in_protected = min_x <= x <= max_x and min_y <= y <= max_y
        if in_protected:
            return {
                "threat_identified": True,
                "status": "RESTRICTED SITE BREACH",
                "details": (
                    f"Unauthorized simulated UAV inside "
                    f"{config.PROTECTED_AREA_NAME} at ({x:.2f}, {y:.2f})."
                )
            }
        return {
            "threat_identified": True,
            "status": "UNAUTHORIZED APPROACH",
            "details": (
                f"Unauthorized simulated UAV approaching "
                f"{config.PROTECTED_AREA_NAME} from ({x:.2f}, {y:.2f})."
            )
        }

    def authorize_action(self, scenario_name, telemetry):
        names = normalize_attack_names(scenario_name)
        if not names:
            raise ValueError(f"Unapproved attack scenario: {scenario_name}")
        x = telemetry.get("x", 0)
        y = telemetry.get("y", 0)
        altitude = telemetry.get("altitude", 0)
        within_bounds = (
            config.SAFE_BOUNDARY_MIN <= x <= config.SAFE_BOUNDARY_MAX
            and config.SAFE_BOUNDARY_MIN <= y <= config.SAFE_BOUNDARY_MAX
            and 0 <= altitude <= config.UAV_MAX_ALTITUDE
        )
        record = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "scenario": format_attack_label(names),
            "authorized": within_bounds,
            "intended_effect": combine_intended_effects(names),
            "scope": config.SCENARIO_SCOPE
        }
        self.authorizations.append(record)
        return record

    def make_decision(self, alerts, violations):

        if violations:
            decision = "SAFETY ALERT"

        elif alerts:
            decision = "THREAT DETECTED"

        else:
            decision = "SYSTEM NORMAL"

        record = {
            "time": datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "alerts": alerts.copy(),
            "violations": violations.copy(),
            "decision": decision
        }

        self.history.append(record)

        return record

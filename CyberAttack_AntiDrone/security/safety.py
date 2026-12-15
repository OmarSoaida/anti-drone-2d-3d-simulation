import math

import config


class SafetyMonitor:
    def __init__(self):
        self.min_boundary = config.SAFE_BOUNDARY_MIN
        self.max_boundary = config.SAFE_BOUNDARY_MAX
        self.max_altitude = config.UAV_MAX_ALTITUDE
        self.violations = []
        self.previous_position = None

    def reset(self):
        self.violations.clear()
        self.previous_position = None

    def check(self, telemetry, time_step=None):
        violations = []
        if time_step is None:
            time_step = (
                config.SIMULATION_INTERVAL / 1000
                * config.SIMULATION_SPEED
            )
        if time_step <= 0:
            raise ValueError("time_step must be positive")

        x = telemetry.get("x", 0)
        y = telemetry.get("y", 0)
        altitude = telemetry.get("altitude", 0)
        speed = telemetry.get("speed", 0)
        progress = telemetry.get("progress", 0)
        measured_values = {
            "x": x,
            "y": y,
            "altitude": altitude,
            "speed": speed,
            "progress": progress
        }
        invalid_values = [
            name for name, value in measured_values.items()
            if not isinstance(value, (int, float))
            or not math.isfinite(value)
        ]
        if invalid_values:
            violations.extend(
                f"INVALID {name.upper()}" for name in invalid_values
            )
            self.violations = violations
            self.previous_position = None
            return violations

        if not self.min_boundary <= x <= self.max_boundary:
            violations.append("X BOUNDARY VIOLATION")
        if not self.min_boundary <= y <= self.max_boundary:
            violations.append("Y BOUNDARY VIOLATION")
        if altitude > self.max_altitude or altitude < 0:
            violations.append("UNSAFE ALTITUDE")
        if speed < 0 or speed > config.UAV_SPEED:
            violations.append("UNSAFE SPEED")
        if progress < 0 or progress > 100:
            violations.append("INVALID MISSION PROGRESS")
        uav_status = telemetry.get("status")
        if uav_status == "Falling":
            violations.append("UAV PROPULSION FAILURE / FALLING")
        elif uav_status == "Crashed":
            violations.append("UAV CRASH / IMPACT")

        if self.previous_position is not None:
            displacement = math.hypot(
                x - self.previous_position[0],
                y - self.previous_position[1]
            )
            tolerance = config.SAFETY_POSITION_TOLERANCE
            maximum_displacement = config.UAV_SPEED * time_step + tolerance
            if displacement > maximum_displacement:
                violations.append("UNSTABLE POSITION STEP")
            if (
                (telemetry.get("control_status") or "").startswith("SAFE HOLD")
                and (displacement > tolerance or speed > tolerance)
            ):
                violations.append("MOTION DURING SAFE HOLD")

        self.previous_position = (x, y)
        self.violations = violations
        return violations

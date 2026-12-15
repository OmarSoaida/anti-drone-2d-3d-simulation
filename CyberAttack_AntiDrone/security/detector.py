import math

import config


class AnomalyDetector:

    def __init__(self):
        self.alerts = []

    def detect(self, telemetry, actual_telemetry=None):

        alerts = []

        position_deviation = 0
        if actual_telemetry is not None:
            position_deviation = math.hypot(
                actual_telemetry.get("x", 0) - telemetry.get("x", 0),
                actual_telemetry.get("y", 0) - telemetry.get("y", 0)
            )

        other_position_anomaly = (
            telemetry.get("mitm_status") == "COMPROMISED"
            or telemetry.get("replay_status") == "REPLAYED"
            or telemetry.get("communication_status") in ("DELAYED", "DEGRADED")
        )
        if (telemetry.get("gps_status") == "SPOOFED"
                or (position_deviation >= config.GPS_DEVIATION_THRESHOLD
                    and not other_position_anomaly)):
            alerts.append("GPS SPOOFING DETECTED")

        if telemetry.get("communication_status") == "DELAYED":
            alerts.append("COMMUNICATION DELAY DETECTED")

        if telemetry.get("packet_loss"):
            alerts.append("PACKET LOSS DETECTED")

        if telemetry.get("replay_status") == "REPLAYED":
            alerts.append("REPLAY ATTACK DETECTED")

        if telemetry.get("jamming_status") == "JAMMED":
            alerts.append("SIGNAL JAMMING DETECTED")

        if telemetry.get("altitude_status") == "SPOOFED":
            alerts.append("ALTITUDE SPOOFING DETECTED")

        if telemetry.get("mitm_status") == "COMPROMISED":
            alerts.append("MAN-IN-THE-MIDDLE DETECTED")

        self.alerts = alerts

        return alerts

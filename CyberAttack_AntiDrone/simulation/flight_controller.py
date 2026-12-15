import config
from attacks.scenario_catalog import normalize_attack_names


class FlightController:
    def __init__(self, uav):
        self.uav = uav

    def update(self, time_step=0.1, control_telemetry=None, attack_name=None):
        if self.uav.system_failed or self.uav.status in ("Falling", "Crashed"):
            self.uav.step_fall(time_step)
            return

        active_attacks = set(normalize_attack_names(attack_name))
        guidance_telemetry = None
        speed_multiplier = 1.0
        hold_reasons = []
        motion_modes = []

        if (
            "Communication Delay" in active_attacks
            and control_telemetry
            and control_telemetry.get("communication_delay", 0)
            >= config.COMMUNICATION_DELAY_THRESHOLD
        ):
            hold_reasons.append("DELAYED TELEMETRY")

        if "Replay Attack" in active_attacks:
            hold_reasons.append("REPLAYED STATE")

        if (
            "Signal Jamming" in active_attacks
            and control_telemetry
            and control_telemetry.get("packet_loss", False)
        ):
            hold_reasons.append("PACKET LOSS")

        if (
            "Altitude Spoofing" in active_attacks
            and control_telemetry
            and control_telemetry.get("altitude_status") == "SPOOFED"
            and control_telemetry.get("altitude", 0) > config.UAV_MAX_ALTITUDE
        ):
            hold_reasons.append("ALTITUDE CONFLICT")

        if hold_reasons:
            control_status = "SAFE HOLD: " + " + ".join(hold_reasons)
            self.uav.hold(control_status, time_step=time_step)
            return

        if "GPS Spoofing" in active_attacks:
            guidance_telemetry = control_telemetry
            motion_modes.append("FOLLOWING SPOOFED GPS")

        if "Man-in-the-Middle" in active_attacks:
            guidance_telemetry = control_telemetry
            speed_multiplier *= 0.5
            motion_modes.append("TAMPERED GUIDANCE: REDUCED SPEED")

        if not motion_modes:
            control_status = "NOMINAL"
        elif len(motion_modes) == 1:
            control_status = motion_modes[0]
        else:
            control_status = "SPOOFED GPS + TAMPERED GUIDANCE"

        self.uav.move(
            time_step,
            guidance_telemetry=guidance_telemetry,
            speed_multiplier=speed_multiplier,
            control_status=control_status,
        )

    def stop(self):
        if self.uav.status not in ("Ready", "Mission Completed", "Crashed"):
            self.uav.status = "Stopped"
        self.uav.current_speed = 0
        if not self.uav.system_failed:
            self.uav.control_status = "STOPPED"

    def reset(self):
        self.uav.reset()

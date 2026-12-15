class MITMAttack:
    def __init__(self):
        self.active = False

    def activate(self):
        self.active = True

    def deactivate(self):
        self.active = False

    def apply(self, telemetry):
        modified = telemetry.copy()
        if self.active:
            modified["x"] = telemetry.get("x", 0) + 8
            modified["y"] = telemetry.get("y", 0) - 8
            modified["speed"] = round(telemetry.get("speed", 0) * 0.5, 2)
            modified["progress"] = max(
                0, telemetry.get("progress", 0) - 15
            )
            modified["mitm_status"] = "COMPROMISED"
        else:
            modified["mitm_status"] = "NORMAL"
        return modified

class AltitudeSpoofAttack:
    def __init__(self):
        self.active = False

    def activate(self):
        self.active = True

    def deactivate(self):
        self.active = False

    def apply(self, telemetry):
        modified = telemetry.copy()
        if self.active:
            modified["altitude"] = 145.0
            modified["altitude_status"] = "SPOOFED"
        else:
            modified["altitude_status"] = "NORMAL"
        return modified


class GPSAttack:

    def __init__(self):
        self.active = False
        self.offset_x = 15
        self.offset_y = -12

    def activate(self):
        self.active = True

    def deactivate(self):
        self.active = False

    def apply(self, telemetry):

        modified = telemetry.copy()

        if self.active:
            modified["x"] += self.offset_x
            modified["y"] += self.offset_y
            modified["gps_status"] = "SPOOFED"
        else:
            modified["gps_status"] = "NORMAL"

        return modified

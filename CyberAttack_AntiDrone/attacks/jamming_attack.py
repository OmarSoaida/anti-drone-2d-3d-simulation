class JammingAttack:
    def __init__(self):
        self.active = False
        self.sample_count = 0
        self.last_delivered = None

    def activate(self):
        self.active = True
        self.sample_count = 0
        self.last_delivered = None

    def deactivate(self):
        self.active = False
        self.sample_count = 0
        self.last_delivered = None

    def apply(self, telemetry, advance=True):
        if not self.active:
            modified = telemetry.copy()
            modified["communication_status"] = "NORMAL"
            modified["communication_delay"] = 0
            modified["packet_loss"] = False
            modified["jamming_status"] = "NORMAL"
            return modified

        if advance:
            self.sample_count += 1

        packet_lost = self.sample_count > 0 and self.sample_count % 4 != 1
        if not packet_lost and advance:
            self.last_delivered = telemetry.copy()

        modified = (self.last_delivered or telemetry).copy()
        modified["communication_status"] = (
            "DEGRADED" if packet_lost else "NORMAL"
        )
        modified["communication_delay"] = 0
        modified["packet_loss"] = packet_lost
        modified["jamming_status"] = "JAMMED"
        return modified

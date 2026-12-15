
from collections import deque


class ReplayAttack:

    def __init__(self):
        self.active = False
        self.history = deque(maxlen=50)
        self.replay_index = 0

    def capture(self, telemetry):
        if not self.active:
            self.history.append(telemetry.copy())

    def activate(self):
        self.active = True
        self.replay_index = 0

    def deactivate(self):
        self.active = False
        self.replay_index = 0

    def apply(self, telemetry, advance=True):

        if not self.active:
            self.capture(telemetry)
            modified = telemetry.copy()
            modified["replay_status"] = "NORMAL"
            return modified

        if not self.history:
            if advance:
                self.history.append(telemetry.copy())
            modified = telemetry.copy()
            modified["replay_status"] = "REPLAYED"
            return modified

        frames = list(self.history)
        frame_index = self.replay_index % len(frames)
        modified = frames[frame_index].copy()
        modified["replay_status"] = "REPLAYED"
        if advance:
            self.replay_index += 1

        return modified

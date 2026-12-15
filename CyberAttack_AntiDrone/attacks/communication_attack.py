
from collections import deque
from math import ceil

import config


class CommunicationAttack:

    def __init__(self):
        self.active = False
        self.delay = 5
        self._buffer = deque()
        self._last_delivered = None
        self._last_delivered_time = None
        self._simulation_time = 0.0

    def activate(self):
        self.active = True
        self._buffer.clear()
        self._last_delivered = None
        self._last_delivered_time = None
        self._simulation_time = 0.0

    def deactivate(self):
        self.active = False
        self._buffer.clear()
        self._last_delivered = None
        self._last_delivered_time = None
        self._simulation_time = 0.0

    def apply(self, telemetry, advance=True):

        if not self.active:
            modified = telemetry.copy()
            modified["communication_status"] = "NORMAL"
            modified["communication_delay"] = 0
            modified["packet_loss"] = False
            return modified

        if advance:
            seconds_per_sample = (
                config.SIMULATION_INTERVAL / 1000 * config.SIMULATION_SPEED
            )
            self._simulation_time += seconds_per_sample
            self._buffer.append(
                (telemetry.copy(), self._simulation_time)
            )
            if self._last_delivered is None:
                self._last_delivered = telemetry.copy()
                self._last_delivered_time = self._simulation_time
            delay_samples = max(1, ceil(self.delay / seconds_per_sample))
            if len(self._buffer) > delay_samples:
                (
                    self._last_delivered,
                    self._last_delivered_time
                ) = self._buffer.popleft()

        source = self._last_delivered or telemetry
        modified = source.copy()
        delivered_time = (
            self._last_delivered_time
            if self._last_delivered_time is not None
            else self._simulation_time
        )
        modified["communication_status"] = "DELAYED"
        modified["communication_delay"] = round(
            max(0, self._simulation_time - delivered_time), 2
        )
        modified["packet_loss"] = False
        return modified

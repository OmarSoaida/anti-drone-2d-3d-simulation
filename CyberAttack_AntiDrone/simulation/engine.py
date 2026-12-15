import config
from simulation.uav import UAV
from simulation.flight_controller import FlightController


class SimulationEngine:

    def __init__(self):
        self.uav = UAV()
        self.controller = FlightController(self.uav)

        self.running = False
        self.elapsed_time = 0.0

    def start(self):
        if self.uav.status in ("Mission Completed", "Crashed"):
            return False
        self.running = True

        if self.uav.status in ("Ready", "Stopped"):
            self.uav.status = "Flying"

        return True

    def stop(self):
        self.running = False
        self.controller.stop()

    def reset(self):
        self.running = False
        self.controller.reset()
        self.elapsed_time = 0.0

    def set_cruise_altitude(self, altitude_m):
        self.uav.set_cruise_altitude(altitude_m)

    def trigger_failure(self, reason="PROPULSION FAILURE"):
        self.uav.trigger_failure(reason=reason)
        if self.uav.status == "Crashed":
            self.running = False
        return self.uav.get_telemetry()

    def update(self, control_telemetry=None, attack_name=None):

        if not self.running:
            return self.uav.get_telemetry()

        time_step = (
            config.SIMULATION_INTERVAL / 1000 * config.SIMULATION_SPEED
        )
        self.controller.update(
            time_step,
            control_telemetry=control_telemetry,
            attack_name=attack_name
        )
        self.elapsed_time += time_step

        if self.uav.status in ("Mission Completed", "Crashed"):
            self.running = False

        return self.uav.get_telemetry()

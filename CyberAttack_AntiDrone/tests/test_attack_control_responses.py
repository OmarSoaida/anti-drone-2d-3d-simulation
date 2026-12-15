import unittest

import config
from attacks.communication_attack import CommunicationAttack
from attacks.gps_attack import GPSAttack
from attacks.jamming_attack import JammingAttack
from attacks.mitm_attack import MITMAttack
from attacks.replay_attack import ReplayAttack
from analytics.metrics import MetricsCollector
from security.safety import SafetyMonitor
from simulation.engine import SimulationEngine


class AttackControlResponseTests(unittest.TestCase):
    def setUp(self):
        self.engine = SimulationEngine()
        self.engine.start()

    def advance_attack(self, name, attack, advance=True):
        telemetry = self.engine.uav.get_telemetry()
        if isinstance(
            attack, (CommunicationAttack, ReplayAttack, JammingAttack)
        ):
            control_telemetry = attack.apply(telemetry, advance=advance)
        else:
            control_telemetry = attack.apply(telemetry)
        return self.engine.update(
            control_telemetry=control_telemetry,
            attack_name=name
        )

    def test_baseline_movement_remains_nominal(self):
        start = self.engine.uav.get_telemetry()
        actual = self.engine.update()

        self.assertNotEqual((actual["x"], actual["y"]), (start["x"], start["y"]))
        self.assertEqual(actual["control_status"], "NOMINAL")
        self.assertEqual(actual["speed"], config.UAV_SPEED)

    def test_gps_spoofing_guides_the_physical_path_off_route(self):
        attack = GPSAttack()
        attack.activate()
        for _ in range(20):
            actual = self.advance_attack("GPS Spoofing", attack)

        metrics = MetricsCollector()
        metrics.record(
            actual_x=actual["x"],
            actual_y=actual["y"],
            reported_x=actual["x"],
            reported_y=actual["y"],
            progress=actual["progress"],
            attack_name="GPS Spoofing",
            alerts=[],
            simulation_time=self.engine.elapsed_time,
            actual_telemetry=actual
        )

        self.assertEqual(actual["control_status"], "FOLLOWING SPOOFED GPS")
        self.assertGreater(metrics.samples[0]["route_deviation"], 0)

    def test_delay_replay_and_excess_altitude_trigger_safe_hold(self):
        cases = (
            (
                "Communication Delay",
                {"communication_delay": config.COMMUNICATION_DELAY_THRESHOLD}
            ),
            ("Replay Attack", {"replay_status": "REPLAYED"}),
            (
                "Altitude Spoofing",
                {"altitude": config.UAV_MAX_ALTITUDE + 1,
                 "altitude_status": "SPOOFED"}
            )
        )
        for name, control_telemetry in cases:
            with self.subTest(attack=name):
                position = (self.engine.uav.x, self.engine.uav.y)
                self.engine.controller.update(
                    0.1, control_telemetry=control_telemetry,
                    attack_name=name
                )
                self.assertEqual(
                    (self.engine.uav.x, self.engine.uav.y), position
                )
                self.assertTrue(
                    self.engine.uav.control_status.startswith("SAFE HOLD")
                )
                self.assertEqual(self.engine.uav.current_speed, 0)

    def test_communication_delay_accumulates_before_safe_hold(self):
        attack = CommunicationAttack()
        attack.activate()
        start = (self.engine.uav.x, self.engine.uav.y)
        maximum_position_error = 0

        for _ in range(40):
            telemetry = self.engine.uav.get_telemetry()
            delayed = attack.apply(telemetry)
            actual = self.engine.update(
                control_telemetry=delayed,
                attack_name="Communication Delay"
            )
            maximum_position_error = max(
                maximum_position_error,
                ((actual["x"] - delayed["x"]) ** 2
                 + (actual["y"] - delayed["y"]) ** 2) ** 0.5
            )

        self.assertNotEqual(start, (actual["x"], actual["y"]))
        self.assertGreater(maximum_position_error, 0)
        self.assertTrue(actual["control_status"].startswith("SAFE HOLD"))

    def test_jamming_holds_only_during_packet_loss_and_then_resumes(self):
        attack = JammingAttack()
        attack.activate()
        start_position = (self.engine.uav.x, self.engine.uav.y)
        self.advance_attack("Signal Jamming", attack)
        moved_position = (self.engine.uav.x, self.engine.uav.y)

        for _ in range(3):
            self.advance_attack("Signal Jamming", attack)
        held_position = (self.engine.uav.x, self.engine.uav.y)
        self.assertNotEqual(start_position, moved_position)
        self.assertEqual(moved_position, held_position)
        self.assertEqual(
            self.engine.uav.control_status, "SAFE HOLD: PACKET LOSS"
        )

        actual = self.advance_attack("Signal Jamming", attack)
        self.assertNotEqual(
            (actual["x"], actual["y"]), held_position
        )
        self.assertEqual(actual["control_status"], "NOMINAL")

    def test_mitm_tampered_guidance_slows_and_diverts_flight(self):
        attack = MITMAttack()
        attack.activate()
        actual = self.advance_attack("Man-in-the-Middle", attack)

        self.assertEqual(actual["control_status"],
                         "TAMPERED GUIDANCE: REDUCED SPEED")
        self.assertEqual(actual["speed"], config.UAV_SPEED * 0.5)
        self.assertNotEqual(actual["x"] - config.UAV_START_X,
                            actual["y"] - config.UAV_START_Y)

    def test_attack_guidance_stays_inside_simulation_safety_bounds(self):
        attack = GPSAttack()
        attack.activate()
        for _ in range(20):
            actual = self.advance_attack("GPS Spoofing", attack)

        for coordinate in (actual["x"], actual["y"]):
            self.assertGreaterEqual(coordinate, config.SAFE_BOUNDARY_MIN)
            self.assertLessEqual(coordinate, config.SAFE_BOUNDARY_MAX)

    def test_safety_monitor_flags_unstable_and_invalid_states(self):
        safety = SafetyMonitor()
        unsafe = safety.check({
            "x": 10,
            "y": 10,
            "altitude": 50,
            "speed": config.UAV_SPEED + 1,
            "progress": 101
        })
        self.assertIn("UNSAFE SPEED", unsafe)
        self.assertIn("INVALID MISSION PROGRESS", unsafe)

        invalid = safety.check({
            "x": float("nan"),
            "y": 10,
            "altitude": 50,
            "speed": 0,
            "progress": 0
        })
        self.assertEqual(invalid, ["INVALID X"])

    def test_safety_monitor_detects_unstable_motion_and_safe_hold_motion(self):
        safety = SafetyMonitor()
        nominal = {
            "x": 10,
            "y": 10,
            "altitude": 50,
            "speed": config.UAV_SPEED,
            "progress": 0,
            "control_status": "NOMINAL"
        }
        self.assertEqual(safety.check(nominal), [])

        jumped = dict(nominal, x=10.5)
        self.assertIn("UNSTABLE POSITION STEP", safety.check(jumped))

        moving_during_hold = dict(
            nominal, x=10.6, speed=0,
            control_status="SAFE HOLD: PACKET LOSS"
        )
        self.assertIn(
            "MOTION DURING SAFE HOLD", safety.check(moving_during_hold)
        )

        safety.reset()
        self.assertEqual(safety.check(dict(nominal, x=50, y=50)), [])


if __name__ == "__main__":
    unittest.main()

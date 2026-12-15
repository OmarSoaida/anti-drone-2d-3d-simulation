import math
import unittest
from unittest.mock import patch

import config
from simulation.engine import SimulationEngine


class SimulationTimingTests(unittest.TestCase):
    def test_motion_and_elapsed_time_use_configured_simulation_step(self):
        with patch.object(config, "SIMULATION_INTERVAL", 200), \
                patch.object(config, "SIMULATION_SPEED", 2.0):
            engine = SimulationEngine()
            start_x = engine.uav.x
            start_y = engine.uav.y
            engine.start()
            engine.update()

        time_step = 0.4
        route_distance = math.hypot(
            config.MISSION_DESTINATION_X - config.UAV_START_X,
            config.MISSION_DESTINATION_Y - config.UAV_START_Y
        )
        expected_delta = config.UAV_SPEED * time_step / math.sqrt(2)
        self.assertAlmostEqual(engine.elapsed_time, time_step)
        self.assertAlmostEqual(engine.uav.x - start_x, expected_delta)
        self.assertAlmostEqual(engine.uav.y - start_y, expected_delta)
        self.assertAlmostEqual(
            engine.uav.mission_progress,
            time_step / route_distance * 100
        )

    def test_default_mission_duration_matches_reported_speed(self):
        engine = SimulationEngine()
        route_distance = math.hypot(
            config.MISSION_DESTINATION_X - config.UAV_START_X,
            config.MISSION_DESTINATION_Y - config.UAV_START_Y
        )
        engine.start()

        for _ in range(2000):
            engine.update()
            if engine.uav.status == "Mission Completed":
                break

        self.assertEqual(engine.uav.status, "Mission Completed")
        self.assertEqual(engine.uav.mission_progress, 100)
        self.assertAlmostEqual(
            engine.elapsed_time,
            route_distance / config.UAV_SPEED,
            delta=config.SIMULATION_INTERVAL / 1000
        )


if __name__ == "__main__":
    unittest.main()

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import config
from dashboard.modern_app import ModernAntiDroneApp


class DashboardPerformanceTests(unittest.TestCase):
    def test_live_graph_render_samples_are_bounded_and_keep_endpoints(self):
        samples = [{"time": index} for index in range(5000)]

        rendered = ModernAntiDroneApp._render_samples(samples)

        self.assertLessEqual(
            len(rendered), ModernAntiDroneApp.LIVE_GRAPH_MAX_POINTS + 1
        )
        self.assertIs(rendered[0], samples[0])
        self.assertIs(rendered[-1], samples[-1])

    def test_idle_simulation_tick_only_reschedules(self):
        app = ModernAntiDroneApp.__new__(ModernAntiDroneApp)
        app.engine = SimpleNamespace(running=False)
        app.root = Mock()

        app.update_simulation()

        app.root.after.assert_called_once_with(
            config.SIMULATION_INTERVAL, app.update_simulation
        )


if __name__ == "__main__":
    unittest.main()

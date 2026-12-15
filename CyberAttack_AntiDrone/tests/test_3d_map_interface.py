import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

import config
from attacks.scenario_catalog import ATTACK_SCENARIOS
from dashboard.app_3d import AntiDrone3DApp
from dashboard.map_3d_view import Camera3D, Map3DView, Z_SCALE
from dashboard.modern_app import ModernAntiDroneApp


class Camera3DTests(unittest.TestCase):
    def test_projection_orders_near_and_far_route_endpoints(self):
        cam = Camera3D()
        basis = cam.basis()
        start_proj = cam.project_point(
            Map3DView.to_world(config.UAV_START_X, config.UAV_START_Y, 50),
            1000,
            700,
            basis,
        )
        dest_proj = cam.project_point(
            Map3DView.to_world(
                config.MISSION_DESTINATION_X, config.MISSION_DESTINATION_Y, 50
            ),
            1000,
            700,
            basis,
        )
        self.assertIsNotNone(start_proj)
        self.assertIsNotNone(dest_proj)
        self.assertLess(start_proj[2], dest_proj[2])
        self.assertGreater(start_proj[1], dest_proj[1])

    def test_near_plane_clipping_handles_points_behind_camera(self):
        cam = Camera3D()
        cam.target = [10.0, 10.0, 22.5]
        cam.distance = 10.0
        basis = cam.basis()
        cam_pos = basis[0]
        forward = basis[3]
        behind = (
            cam_pos[0] - forward[0] * 5.0,
            cam_pos[1] - forward[1] * 5.0,
            cam_pos[2] - forward[2] * 5.0,
        )
        in_front = (
            cam_pos[0] + forward[0] * 12.0,
            cam_pos[1] + forward[1] * 12.0,
            cam_pos[2] + forward[2] * 12.0,
        )

        self.assertIsNone(cam.project_point(behind, 800, 600, basis))
        clipped_line = cam.clip_line_to_screen(behind, in_front, 800, 600, basis)
        self.assertIsNotNone(clipped_line)

        poly = [
            behind,
            (behind[0] + 2.0, behind[1], behind[2]),
            in_front,
        ]
        clipped_poly = cam.clip_polygon_to_screen(poly, 800, 600, basis)
        self.assertIsNotNone(clipped_poly)
        self.assertGreaterEqual(len(clipped_poly[0]), 6)

    def test_camera_presets_and_follow_mode(self):
        cam = Camera3D()
        drone_world = (35.0, 40.0, 50.0 * Z_SCALE)
        for preset in ("Orbit", "Facility", "Top", "Side", "Follow UAV"):
            cam.apply_preset(preset, drone_world=drone_world)
            self.assertEqual(cam.mode, preset)
        self.assertEqual(cam.target, list(drone_world))

    def test_city_buildings_respect_airspace_launch_and_facility_bounds(self):
        ax0, ay0, ax1, ay1 = config.PROTECTED_AREA_BOUNDS
        for cx, cy, w, d, height_m, *_ in Map3DView.CITY_BUILDINGS:
            x0, x1 = cx - w * 0.5, cx + w * 0.5
            y0, y1 = cy - d * 0.5, cy + d * 0.5
            self.assertGreaterEqual(x0, config.SAFE_BOUNDARY_MIN)
            self.assertLessEqual(x1, config.SAFE_BOUNDARY_MAX)
            self.assertGreaterEqual(y0, config.SAFE_BOUNDARY_MIN)
            self.assertLessEqual(y1, config.SAFE_BOUNDARY_MAX)
            self.assertLess(height_m, config.UAV_START_ALTITUDE)

            overlaps_facility = not (x1 <= ax0 or x0 >= ax1 or y1 <= ay0 or y0 >= ay1)
            self.assertFalse(
                overlaps_facility,
                f"City building at ({cx}, {cy}) overlaps restricted facility",
            )
            overlaps_launch = not (
                x1 <= config.UAV_START_X - 4
                or x0 >= config.UAV_START_X + 4
                or y1 <= config.UAV_START_Y - 4
                or y0 >= config.UAV_START_Y + 4
            )
            self.assertFalse(
                overlaps_launch,
                f"City building at ({cx}, {cy}) overlaps launch pad",
            )


class AntiDrone3DAppTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
            self.root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")

    def tearDown(self):
        if hasattr(self, "root"):
            try:
                if self.root.winfo_exists():
                    self.root.destroy()
            except tk.TclError:
                pass

    def test_3d_app_simulates_baseline_and_all_attacks_with_canvas_render(self):
        with tempfile.TemporaryDirectory() as tmpdir, patch.object(
            config, "LOG_DIRECTORY", tmpdir
        ):
            app = AntiDrone3DApp(self.root)
            self.root.geometry("1280x760")
            self.root.update()

            # Baseline run steps
            app.set_playback_speed(5)
            app.start_simulation()
            for _ in range(5):
                app.step_once()
            app.map_3d.step_animation(running=True)
            self.assertGreaterEqual(len(app.metrics.samples), 5)
            self.assertGreater(len(app.actual_trail), 1)
            self.assertGreater(len(app.map_3d.canvas.find_all()), 10)

            # Switch through all presets and layer toggles
            with_city_count = len(app.map_3d.canvas.find_all())
            app.map_3d.show_city.set(False)
            app.map_3d.render()
            without_city_count = len(app.map_3d.canvas.find_all())
            self.assertLess(without_city_count, with_city_count)
            app.map_3d.show_city.set(True)
            app.map_3d.render()

            for preset in ("Follow UAV", "Facility", "Top", "Side", "Orbit"):
                app.map_3d.set_camera_mode(preset)
            app.reset_simulation()
            self.assertIsNotNone(app.baseline_samples)

            # Verify each allowlisted attack renders and updates telemetry/detector
            for scenario in ATTACK_SCENARIOS:
                with self.subTest(scenario=scenario):
                    app.attack_selection.set(scenario)
                    app.preview_attack()
                    app.start_simulation()
                    for _ in range(4):
                        app.step_once()
                    app.map_3d.step_animation(running=True)

                    latest = app.metrics.samples[-1]
                    self.assertEqual(latest["attack"], scenario)
                    self.assertTrue(latest["detected"])
                    self.assertNotEqual(
                        app.threat_label.cget("text"), "● NORMAL"
                    )
                    app.reset_simulation()

            app.close()

    def test_3d_app_records_baseline_disruption_comparison(self):
        with tempfile.TemporaryDirectory() as tmpdir, patch.object(
            config, "LOG_DIRECTORY", tmpdir
        ):
            app = AntiDrone3DApp(self.root)
            self.root.update()

            # Fast completion for baseline via patched speed/step
            with patch.object(config, "UAV_SPEED", 25.0):
                app.engine.uav.speed = 25.0
                app.start_simulation()
                for _ in range(60):
                    if app.engine.uav.status == "Mission Completed":
                        break
                    app.step_once()

                self.assertEqual(app.engine.uav.status, "Mission Completed")
                app.reset_simulation()
                self.assertIsNotNone(app.baseline_samples)
                self.assertIn("Baseline:", app.baseline_badge.cget("text"))

                # Attacked run delayed by Replay Attack mid-flight
                app.attack_selection.set("Replay Attack")
                app.start_simulation()
                for _ in range(5):
                    app.step_once()
                app.toggle_attack()  # end attack after hold
                for _ in range(80):
                    if app.engine.uav.status == "Mission Completed":
                        break
                    app.step_once()

                self.assertEqual(app.engine.uav.status, "Mission Completed")
                self.assertIn("DISRUPTED", app.assessment_label.cget("text"))

            app.close()

    def test_modern_app_launches_and_focuses_3d_window(self):
        with tempfile.TemporaryDirectory() as tmpdir, patch.object(
            config, "LOG_DIRECTORY", tmpdir
        ):
            main_app = ModernAntiDroneApp(self.root)
            self.root.update()

            main_app.open_3d_simulator()
            self.root.update()
            self.assertIsNotNone(main_app.window_3d)
            self.assertTrue(main_app.window_3d.winfo_exists())
            self.assertIsNotNone(main_app.app_3d)

            # Calling again reuses existing window rather than spawning a duplicate
            first_window = main_app.window_3d
            main_app.open_3d_simulator()
            self.assertIs(main_app.window_3d, first_window)

            main_app.app_3d.close()
            self.root.update()
            self.assertIsNone(main_app.window_3d)
            self.assertIsNone(main_app.app_3d)
            main_app.close()


if __name__ == "__main__":
    unittest.main()

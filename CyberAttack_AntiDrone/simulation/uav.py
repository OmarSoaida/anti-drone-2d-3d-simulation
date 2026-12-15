import math

import config
from simulation.obstacles import check_obstacle_collision, ground_elevation_at


GRAVITY_MPS2 = 9.8
CLIMB_RATE_MPS = 6.0


class UAV:

    def __init__(self):
        self.cruise_altitude = float(config.UAV_START_ALTITUDE)
        self.x = config.UAV_START_X
        self.y = config.UAV_START_Y
        self.altitude = self.cruise_altitude
        self.speed = config.UAV_SPEED
        self.current_speed = self.speed
        self.vertical_speed = 0.0
        self.control_status = "NOMINAL"

        self.destination_x = config.MISSION_DESTINATION_X
        self.destination_y = config.MISSION_DESTINATION_Y

        self.mission_progress = 0.0
        self.status = "Ready"
        self.system_failed = False
        self.collision_target = None
        self.impact_altitude = 0.0
        self.include_city_obstacles = True

    def set_cruise_altitude(self, altitude_m):
        clamped = max(0.0, min(float(config.UAV_MAX_ALTITUDE), float(altitude_m)))
        self.cruise_altitude = clamped
        if self.status == "Ready":
            self.altitude = clamped

    def trigger_failure(
        self,
        reason="PROPULSION FAILURE",
        collision_target=None,
        impact_altitude=None,
    ):
        if self.status in ("Mission Completed", "Crashed"):
            return
        self.system_failed = True
        self.current_speed = 0.0
        if collision_target is not None:
            self.collision_target = collision_target

        if impact_altitude is None:
            impact_altitude = ground_elevation_at(
                self.x, self.y, include_city=self.include_city_obstacles
            )
        self.impact_altitude = max(0.0, float(impact_altitude))

        if self.altitude <= self.impact_altitude:
            self.altitude = round(self.impact_altitude, 2)
            self.vertical_speed = 0.0
            self.status = "Crashed"
            self.control_status = (
                f"CRASHED: {self.collision_target}"
                if self.collision_target
                else f"CRASHED: {reason}"
            )
        else:
            self.status = "Falling"
            self.control_status = reason

    def step_fall(self, time_step=0.1):
        if self.status == "Crashed":
            self.current_speed = 0.0
            self.vertical_speed = 0.0
            return

        if not self.system_failed:
            self.trigger_failure()
            if self.status == "Crashed":
                return

        self.current_speed = 0.0
        self.vertical_speed -= GRAVITY_MPS2 * time_step
        next_alt = self.altitude + self.vertical_speed * time_step

        # Check mid-air rooftop impact if falling over a building
        if self.collision_target is None:
            hit = check_obstacle_collision(
                self.x,
                self.y,
                max(0.0, next_alt),
                include_city=self.include_city_obstacles,
                margin=0.4,
            )
            if hit is not None:
                obs_name, obs_height = hit
                self.collision_target = obs_name
                self.impact_altitude = max(self.impact_altitude, obs_height)

        if next_alt <= self.impact_altitude:
            self.altitude = round(self.impact_altitude, 2)
            self.vertical_speed = 0.0
            self.status = "Crashed"
            self.control_status = (
                f"CRASHED: {self.collision_target}"
                if self.collision_target
                else "CRASHED: GROUND IMPACT"
            )
        else:
            self.altitude = max(0.0, next_alt)
            self.status = "Falling"

    def move(self, time_step=0.1, guidance_telemetry=None,
             speed_multiplier=1.0, control_status="NOMINAL"):
        if self.system_failed or self.status in ("Falling", "Crashed"):
            self.step_fall(time_step)
            return

        # Adjust altitude smoothly if cruise_altitude differs from current altitude
        alt_diff = self.cruise_altitude - self.altitude
        if abs(alt_diff) > 1e-6:
            max_step = CLIMB_RATE_MPS * time_step
            if abs(alt_diff) <= max_step:
                self.altitude = self.cruise_altitude
            else:
                self.altitude += math.copysign(max_step, alt_diff)

        actual_dx = self.destination_x - self.x
        actual_dy = self.destination_y - self.y
        actual_distance = math.hypot(actual_dx, actual_dy)
        self.current_speed = max(0, self.speed * speed_multiplier)
        self.control_status = control_status
        step_distance = self.current_speed * time_step

        if actual_distance <= step_distance:
            self.x = self.destination_x
            self.y = self.destination_y
            self.mission_progress = 100
            self.status = "Mission Completed"
            return

        guidance_x = (
            self.x if guidance_telemetry is None
            else guidance_telemetry.get("x", self.x)
        )
        guidance_y = (
            self.y if guidance_telemetry is None
            else guidance_telemetry.get("y", self.y)
        )
        dx = self.destination_x - guidance_x
        dy = self.destination_y - guidance_y
        guidance_distance = math.hypot(dx, dy)
        if guidance_distance == 0:
            dx = actual_dx
            dy = actual_dy
            guidance_distance = actual_distance

        self.x = min(
            config.SAFE_BOUNDARY_MAX,
            max(
                config.SAFE_BOUNDARY_MIN,
                self.x + (dx / guidance_distance) * step_distance
            )
        )
        self.y = min(
            config.SAFE_BOUNDARY_MAX,
            max(
                config.SAFE_BOUNDARY_MIN,
                self.y + (dy / guidance_distance) * step_distance
            )
        )

        total_distance = math.sqrt(
            (self.destination_x - config.UAV_START_X)**2 +
            (self.destination_y - config.UAV_START_Y)**2
        )

        remaining_distance = math.hypot(
            self.destination_x - self.x,
            self.destination_y - self.y
        )
        traveled = total_distance - remaining_distance

        if total_distance > 0:
            self.mission_progress = (
                traveled / total_distance
            ) * 100

        hit = check_obstacle_collision(
            self.x,
            self.y,
            self.altitude,
            include_city=self.include_city_obstacles,
        )
        if hit is not None:
            obs_name, _obs_height = hit
            self.trigger_failure(
                reason=f"COLLISION: {obs_name}",
                collision_target=obs_name,
                impact_altitude=0.0,
            )
            return

        self.status = "Flying"

    def reset(self):
        self.cruise_altitude = float(config.UAV_START_ALTITUDE)
        self.x = config.UAV_START_X
        self.y = config.UAV_START_Y
        self.altitude = self.cruise_altitude
        self.speed = config.UAV_SPEED
        self.current_speed = self.speed
        self.vertical_speed = 0.0
        self.control_status = "NOMINAL"
        self.destination_x = config.MISSION_DESTINATION_X
        self.destination_y = config.MISSION_DESTINATION_Y
        self.mission_progress = 0.0
        self.status = "Ready"
        self.system_failed = False
        self.collision_target = None
        self.impact_altitude = 0.0

    def hold(self, control_status, time_step=0.1):
        if self.system_failed or self.status in ("Falling", "Crashed"):
            self.step_fall(time_step)
            return
        self.current_speed = 0
        self.control_status = control_status

    def get_telemetry(self):

        return {
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "altitude": round(self.altitude, 2),
            "speed": round(self.current_speed, 2),
            "progress": round(self.mission_progress, 2),
            "status": self.status,
            "control_status": self.control_status
        }

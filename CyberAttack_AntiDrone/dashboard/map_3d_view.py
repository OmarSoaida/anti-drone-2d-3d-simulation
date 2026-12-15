import math
import time
import tkinter as tk

import config


Z_SCALE = 0.45
SUN_DIR = (-0.42, -0.34, 0.84)
_SUN_LEN = math.sqrt(sum(c * c for c in SUN_DIR))
SUN_UNIT = tuple(c / _SUN_LEN for c in SUN_DIR)


def _clamp(value, low, high):
    return max(low, min(high, value))


def _shade_color(rgb, normal, ambient=0.44, diffuse=0.56):
    dot = max(
        0.0,
        normal[0] * SUN_UNIT[0]
        + normal[1] * SUN_UNIT[1]
        + normal[2] * SUN_UNIT[2],
    )
    intensity = ambient + diffuse * dot
    r = int(_clamp(rgb[0] * intensity, 0, 255))
    g = int(_clamp(rgb[1] * intensity, 0, 255))
    b = int(_clamp(rgb[2] * intensity, 0, 255))
    return f"#{r:02x}{g:02x}{b:02x}"


def _lerp_point(p1, p2, t):
    return (
        p1[0] + (p2[0] - p1[0]) * t,
        p1[1] + (p2[1] - p1[1]) * t,
        p1[2] + (p2[2] - p1[2]) * t,
    )


def _rotate_rpy(x, y, z, roll, pitch, yaw):
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)

    # Roll around X
    y1 = y * cr - z * sr
    z1 = y * sr + z * cr
    x1 = x

    # Pitch around Y (positive pitch tilts nose down or up consistently)
    x2 = x1 * cp + z1 * sp
    z2 = -x1 * sp + z1 * cp
    y2 = y1

    # Yaw around Z
    x3 = x2 * cy - y2 * sy
    y3 = x2 * sy + y2 * cy
    return (x3, y3, z2)


def _make_box_faces(
    cx,
    cy,
    z_bottom,
    width,
    depth,
    height,
    wall_rgb,
    roof_rgb=None,
    outline="",
    yaw=0.0,
    pitch=0.0,
    roll=0.0,
    center_z=False,
):
    """Build outward-wound shaded quad faces for a 3D oriented box."""
    hx = width * 0.5
    hy = depth * 0.5
    z0 = -height * 0.5 if center_z else 0.0
    z1 = height * 0.5 if center_z else height
    cz_offset = z_bottom

    local_corners = (
        (-hx, -hy, z0),
        (hx, -hy, z0),
        (hx, hy, z0),
        (-hx, hy, z0),
        (-hx, -hy, z1),
        (hx, -hy, z1),
        (hx, hy, z1),
        (-hx, hy, z1),
    )
    world_corners = []
    for lx, ly, lz in local_corners:
        rx, ry, rz = _rotate_rpy(lx, ly, lz, roll, pitch, yaw)
        world_corners.append((cx + rx, cy + ry, cz_offset + rz))

    face_defs = (
        ((4, 5, 6, 7), (0.0, 0.0, 1.0), roof_rgb or wall_rgb),
        ((3, 2, 1, 0), (0.0, 0.0, -1.0), wall_rgb),
        ((0, 1, 5, 4), (0.0, -1.0, 0.0), wall_rgb),
        ((1, 2, 6, 5), (1.0, 0.0, 0.0), wall_rgb),
        ((2, 3, 7, 6), (0.0, 1.0, 0.0), wall_rgb),
        ((3, 0, 4, 7), (-1.0, 0.0, 0.0), wall_rgb),
    )

    faces = []
    for indices, local_norm, base_rgb in face_defs:
        pts = [world_corners[i] for i in indices]
        nx, ny, nz = _rotate_rpy(*local_norm, roll, pitch, yaw)
        faces.append(
            {
                "points": pts,
                "normal": (nx, ny, nz),
                "rgb": base_rgb,
                "outline": outline,
                "cull": True,
            }
        )
    return faces


def _make_prism_faces(
    cx,
    cy,
    z_bottom,
    radius,
    height,
    sides,
    wall_rgb,
    roof_rgb=None,
    outline="",
    yaw_offset=0.0,
):
    """Build outward-wound faces for a vertical N-sided prism or cylinder."""
    bottom_ring = []
    top_ring = []
    step = 2.0 * math.pi / sides
    for i in range(sides):
        angle = yaw_offset + i * step
        px = cx + radius * math.cos(angle)
        py = cy + radius * math.sin(angle)
        bottom_ring.append((px, py, z_bottom))
        top_ring.append((px, py, z_bottom + height))

    faces = [
        {
            "points": top_ring,
            "normal": (0.0, 0.0, 1.0),
            "rgb": roof_rgb or wall_rgb,
            "outline": outline,
            "cull": True,
        }
    ]
    for i in range(sides):
        nxt = (i + 1) % sides
        mid_angle = yaw_offset + (i + 0.5) * step
        normal = (math.cos(mid_angle), math.sin(mid_angle), 0.0)
        faces.append(
            {
                "points": [
                    bottom_ring[i],
                    bottom_ring[nxt],
                    top_ring[nxt],
                    top_ring[i],
                ],
                "normal": normal,
                "rgb": wall_rgb,
                "outline": outline,
                "cull": True,
            }
        )
    return faces


class Camera3D:
    """Orbital perspective camera with smooth projection and near clipping."""

    PRESETS = {
        "Orbit": {"yaw": -118.0, "pitch": 33.0, "distance": 144.0, "target": (50.0, 50.0, 11.0)},
        "Follow UAV": {"yaw": -130.0, "pitch": 24.0, "distance": 46.0, "target": None},
        "Facility": {"yaw": -125.0, "pitch": 26.0, "distance": 62.0, "target": (84.0, 84.0, 11.0)},
        "Top": {"yaw": -90.0, "pitch": 84.0, "distance": 138.0, "target": (50.0, 50.0, 8.0)},
        "Side": {"yaw": -45.0, "pitch": 10.0, "distance": 138.0, "target": (52.0, 52.0, 22.0)},
    }

    def __init__(self):
        self.mode = "Orbit"
        self.yaw_deg = -118.0
        self.pitch_deg = 33.0
        self.distance = 144.0
        self.target = [50.0, 50.0, 11.0]
        self.near_clip = 1.5

    def apply_preset(self, mode, drone_world=None):
        preset = self.PRESETS.get(mode, self.PRESETS["Orbit"])
        self.mode = mode
        self.yaw_deg = preset["yaw"]
        self.pitch_deg = preset["pitch"]
        self.distance = preset["distance"]
        if mode == "Follow UAV" and drone_world is not None:
            self.target = [drone_world[0], drone_world[1], drone_world[2]]
        elif preset["target"] is not None:
            self.target = list(preset["target"])

    def orbit(self, dx_px, dy_px):
        self.yaw_deg = (self.yaw_deg - dx_px * 0.42) % 360.0
        self.pitch_deg = _clamp(self.pitch_deg + dy_px * 0.35, 4.0, 88.5)

    def pan(self, dx_px, dy_px, width, height):
        if self.mode == "Follow UAV":
            self.mode = "Orbit"
        _, right, cam_up, _ = self.basis()
        scale = self.distance / max(min(width, height), 200) * 0.92
        self.target[0] = _clamp(
            self.target[0] - right[0] * dx_px * scale + cam_up[0] * dy_px * scale,
            -25.0,
            125.0,
        )
        self.target[1] = _clamp(
            self.target[1] - right[1] * dx_px * scale + cam_up[1] * dy_px * scale,
            -25.0,
            125.0,
        )
        self.target[2] = _clamp(
            self.target[2] + cam_up[2] * dy_px * scale,
            0.0,
            78.0,
        )

    def zoom(self, factor):
        self.distance = _clamp(self.distance * factor, 18.0, 260.0)

    def basis(self):
        yaw = math.radians(self.yaw_deg)
        pitch = math.radians(self.pitch_deg)
        cos_p = math.cos(pitch)
        cx = self.target[0] + self.distance * cos_p * math.cos(yaw)
        cy = self.target[1] + self.distance * cos_p * math.sin(yaw)
        cz = self.target[2] + self.distance * math.sin(pitch)
        cam_pos = (cx, cy, cz)

        fx = self.target[0] - cx
        fy = self.target[1] - cy
        fz = self.target[2] - cz
        f_len = math.sqrt(fx * fx + fy * fy + fz * fz) or 1.0
        forward = (fx / f_len, fy / f_len, fz / f_len)

        rx, ry = forward[1], -forward[0]
        r_len = math.hypot(rx, ry)
        if r_len < 1e-6:
            rx, ry = -math.sin(yaw), math.cos(yaw)
            r_len = 1.0
        right = (rx / r_len, ry / r_len, 0.0)

        ux = right[1] * forward[2] - right[2] * forward[1]
        uy = right[2] * forward[0] - right[0] * forward[2]
        uz = right[0] * forward[1] - right[1] * forward[0]
        cam_up = (ux, uy, uz)
        return cam_pos, right, cam_up, forward

    def to_view_space(self, point, cam_pos, right, cam_up, forward):
        dx = point[0] - cam_pos[0]
        dy = point[1] - cam_pos[1]
        dz = point[2] - cam_pos[2]
        vx = dx * right[0] + dy * right[1] + dz * right[2]
        vy = dx * cam_up[0] + dy * cam_up[1] + dz * cam_up[2]
        vz = dx * forward[0] + dy * forward[1] + dz * forward[2]
        return (vx, vy, vz)

    def project_view_point(self, view_pt, half_w, half_h, fov_scale):
        vx, vy, vz = view_pt
        sx = half_w + (vx / vz) * fov_scale
        sy = half_h - (vy / vz) * fov_scale
        return sx, sy

    def project_point(self, point, width, height, basis_cache=None):
        cam_pos, right, cam_up, forward = basis_cache or self.basis()
        vp = self.to_view_space(point, cam_pos, right, cam_up, forward)
        if vp[2] <= self.near_clip:
            return None
        half_w = width * 0.5
        half_h = height * 0.5
        fov_scale = min(width, height) * 0.96
        sx, sy = self.project_view_point(vp, half_w, half_h, fov_scale)
        return (sx, sy, vp[2])

    def clip_line_to_screen(self, p1, p2, width, height, basis_cache):
        cam_pos, right, cam_up, forward = basis_cache
        v1 = self.to_view_space(p1, cam_pos, right, cam_up, forward)
        v2 = self.to_view_space(p2, cam_pos, right, cam_up, forward)
        near = self.near_clip
        if v1[2] < near and v2[2] < near:
            return None
        if v1[2] < near:
            t = (near - v1[2]) / ((v2[2] - v1[2]) or 1e-9)
            v1 = _lerp_point(v1, v2, t)
        elif v2[2] < near:
            t = (near - v2[2]) / ((v1[2] - v2[2]) or 1e-9)
            v2 = _lerp_point(v2, v1, t)
        half_w = width * 0.5
        half_h = height * 0.5
        fov_scale = min(width, height) * 0.96
        s1 = self.project_view_point(v1, half_w, half_h, fov_scale)
        s2 = self.project_view_point(v2, half_w, half_h, fov_scale)
        depth = 0.5 * (v1[2] + v2[2])
        return (s1[0], s1[1], s2[0], s2[1], depth)

    def clip_polygon_to_screen(self, points, width, height, basis_cache):
        cam_pos, right, cam_up, forward = basis_cache
        view_pts = [
            self.to_view_space(pt, cam_pos, right, cam_up, forward)
            for pt in points
        ]
        near = self.near_clip
        clipped = []
        count = len(view_pts)
        for i in range(count):
            curr = view_pts[i]
            prev = view_pts[i - 1]
            curr_in = curr[2] >= near
            prev_in = prev[2] >= near
            if curr_in != prev_in:
                t = (near - prev[2]) / ((curr[2] - prev[2]) or 1e-9)
                clipped.append(_lerp_point(prev, curr, t))
            if curr_in:
                clipped.append(curr)
        if len(clipped) < 3:
            return None
        half_w = width * 0.5
        half_h = height * 0.5
        fov_scale = min(width, height) * 0.96
        coords = []
        depth_sum = 0.0
        for vp in clipped:
            sx, sy = self.project_view_point(vp, half_w, half_h, fov_scale)
            coords.extend((sx, sy))
            depth_sum += vp[2]
        return coords, depth_sum / len(clipped)


class Map3DView:
    """Interactive 3D tactical map rendering UAV, city, facility, and cyberattack FX."""

    # (cx, cy, width, depth, height_m, style, wall_rgb, roof_rgb)
    CITY_BUILDINGS = (
        # Launch outskirts
        (4.0, 19.0, 3.2, 3.2, 9.0, "box", (30, 48, 70), (48, 76, 108)),
        (19.0, 4.0, 3.2, 3.2, 9.0, "box", (30, 48, 70), (48, 76, 108)),
        # West Downtown / Financial Skyline
        (9.0, 32.0, 5.5, 5.0, 22.0, "stepped", (34, 52, 76), (52, 82, 118)),
        (17.5, 34.0, 5.0, 5.5, 18.0, "box", (30, 46, 68), (46, 72, 104)),
        (9.5, 41.0, 5.0, 4.5, 15.0, "box", (36, 54, 78), (54, 82, 116)),
        (9.5, 54.0, 6.2, 6.2, 36.0, "tower", (38, 60, 88), (64, 106, 150)),
        (18.0, 53.0, 4.8, 5.2, 27.0, "stepped", (34, 54, 80), (56, 90, 128)),
        (13.0, 62.5, 5.6, 4.4, 31.0, "tower", (40, 64, 92), (66, 108, 152)),
        (9.5, 76.0, 5.5, 5.5, 25.0, "cylinder", (42, 66, 94), (70, 112, 156)),
        (18.0, 79.0, 5.0, 6.0, 20.0, "stepped", (32, 50, 72), (50, 78, 112)),
        (11.5, 90.0, 7.0, 5.5, 29.0, "tower", (36, 58, 86), (62, 100, 142)),
        # Central Urban Corridor (lower mid-rise so flight path remains clear above)
        (31.0, 32.0, 5.0, 4.8, 13.0, "box", (30, 48, 70), (46, 74, 106)),
        (40.5, 31.5, 4.8, 5.2, 16.0, "stepped", (34, 52, 74), (52, 82, 114)),
        (32.0, 41.0, 5.2, 4.6, 14.0, "box", (32, 50, 72), (48, 76, 108)),
        (41.0, 41.0, 4.4, 4.4, 11.5, "cylinder", (38, 58, 84), (60, 94, 132)),
        (31.5, 53.5, 5.6, 5.4, 24.0, "stepped", (36, 56, 82), (58, 92, 130)),
        (40.5, 55.0, 5.0, 6.0, 19.0, "box", (32, 50, 74), (50, 78, 112)),
        (35.5, 62.5, 6.0, 4.2, 16.0, "box", (34, 52, 76), (52, 82, 116)),
        (53.0, 31.5, 5.4, 5.0, 21.0, "stepped", (34, 54, 78), (54, 86, 122)),
        (61.5, 33.0, 4.8, 5.6, 17.0, "box", (30, 48, 70), (48, 76, 108)),
        (53.5, 41.0, 5.2, 4.6, 15.0, "box", (32, 52, 74), (50, 80, 114)),
        (53.0, 53.0, 5.8, 5.8, 22.0, "stepped", (36, 58, 84), (58, 94, 134)),
        (61.5, 55.5, 4.8, 6.2, 18.0, "box", (32, 50, 74), (50, 78, 112)),
        (54.0, 62.5, 6.4, 4.2, 14.0, "box", (34, 52, 76), (52, 82, 116)),
        # North-Central Civic & Residential District
        (31.5, 74.0, 5.2, 4.6, 16.0, "box", (32, 50, 72), (50, 78, 110)),
        (41.0, 74.5, 4.6, 4.8, 20.0, "stepped", (36, 56, 82), (56, 90, 128)),
        (32.0, 91.0, 6.2, 5.0, 23.0, "stepped", (34, 54, 78), (54, 86, 122)),
        (42.0, 91.5, 5.0, 4.6, 17.0, "box", (30, 48, 70), (48, 76, 108)),
        (53.5, 75.5, 5.4, 5.4, 28.0, "tower", (38, 60, 88), (62, 102, 144)),
        (62.0, 76.0, 4.6, 5.2, 19.0, "box", (32, 50, 74), (50, 80, 114)),
        (55.0, 89.0, 6.0, 5.6, 22.0, "stepped", (34, 54, 80), (56, 88, 126)),
        (62.5, 92.0, 4.4, 4.8, 15.0, "cylinder", (38, 58, 84), (60, 94, 132)),
        # South & East Commercial / Harbor District
        (31.5, 10.0, 5.4, 5.0, 17.0, "box", (32, 50, 72), (50, 78, 112)),
        (41.0, 12.0, 5.0, 5.6, 23.0, "stepped", (36, 56, 82), (56, 90, 128)),
        (53.0, 10.5, 6.0, 5.6, 33.0, "tower", (40, 62, 92), (66, 108, 150)),
        (62.0, 14.0, 5.0, 5.4, 24.0, "stepped", (34, 54, 78), (54, 86, 122)),
        (75.5, 11.5, 5.6, 5.2, 26.0, "stepped", (36, 56, 82), (58, 92, 130)),
        (85.0, 10.0, 6.2, 5.0, 20.0, "box", (32, 50, 72), (50, 78, 112)),
        (93.5, 13.5, 4.8, 5.8, 29.0, "tower", (38, 60, 88), (62, 102, 144)),
        (75.5, 32.0, 5.4, 5.2, 22.0, "stepped", (34, 54, 78), (54, 86, 122)),
        (85.0, 33.5, 5.8, 5.0, 18.0, "box", (30, 48, 70), (48, 76, 108)),
        (93.5, 31.5, 4.6, 4.6, 24.0, "cylinder", (40, 62, 88), (64, 98, 138)),
        (75.5, 42.0, 5.0, 4.4, 15.0, "box", (32, 50, 74), (50, 80, 114)),
        (86.0, 42.5, 5.6, 4.8, 17.0, "box", (34, 52, 76), (52, 82, 116)),
        (75.5, 54.0, 5.8, 5.6, 27.0, "stepped", (36, 58, 84), (60, 96, 136)),
        (86.5, 55.0, 5.4, 5.8, 21.0, "box", (32, 50, 72), (50, 78, 112)),
        (94.0, 57.0, 4.8, 5.2, 31.0, "tower", (38, 60, 88), (64, 104, 146)),
    )

    CITY_AVENUES = (
        ("v", 24.0, 2.0, 98.0, 2.8),
        ("v", 46.0, 2.0, 98.0, 2.8),
        ("v", 67.5, 2.0, 98.0, 2.8),
        ("h", 24.0, 2.0, 98.0, 2.8),
        ("h", 46.0, 2.0, 98.0, 2.8),
        ("h", 67.5, 2.0, 98.0, 2.8),
    )

    CITY_PARKS = (
        (28.0, 79.0, 44.0, 87.0),
        (27.0, 16.0, 39.0, 21.5),
    )

    def __init__(self, parent, on_camera_change=None):
        self.parent = parent
        self.on_camera_change = on_camera_change
        self.camera = Camera3D()

        self.show_city = tk.BooleanVar(value=True)
        self.show_ghost = tk.BooleanVar(value=True)
        self.show_trails = tk.BooleanVar(value=True)
        self.show_ceiling = tk.BooleanVar(value=True)
        self.show_labels = tk.BooleanVar(value=True)

        self.canvas = tk.Canvas(
            parent, bg="#07111f", highlightthickness=0, cursor="fleur"
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.actual_state = {
            "x": float(config.UAV_START_X),
            "y": float(config.UAV_START_Y),
            "altitude": float(config.UAV_START_ALTITUDE),
            "speed": 0.0,
            "status": "Ready",
            "control_status": "NOMINAL",
        }
        self.reported_state = dict(self.actual_state)
        self.active_attack = None
        self.security_status = "SYSTEM NORMAL"
        self.actual_trail = []
        self.reported_trail = []
        self.replay_frames = []

        self.drone_heading = math.pi * 0.25
        self.drone_pitch = 0.0
        self.drone_roll = 0.0
        self.rotor_angle = 0.0
        self.radar_angle = 0.0
        self.last_anim_time = time.monotonic()

        self._drag_mode = None
        self._drag_last = (0, 0)
        self._static_city_faces, self._city_beacons = self._build_city_geometry()
        self._static_facility_faces = self._build_facility_geometry()

        self._build_overlays()
        self._bind_events()

    @staticmethod
    def to_world(x, y, altitude_m):
        return (float(x), float(y), float(altitude_m) * Z_SCALE)

    @staticmethod
    def _build_city_geometry():
        """Pre-build 3D urban blocks, stepped towers, and aviation beacons."""
        faces = []
        beacons = []
        for cx, cy, w, d, height_m, style, wall_rgb, roof_rgb in Map3DView.CITY_BUILDINGS:
            if style == "cylinder":
                faces.extend(
                    _make_prism_faces(
                        cx, cy, 0.0, min(w, d) * 0.48, height_m * Z_SCALE, 8,
                        wall_rgb=wall_rgb, roof_rgb=roof_rgb, outline="#16283c",
                    )
                )
            elif style == "stepped":
                lower_h = height_m * 0.72 * Z_SCALE
                upper_h = height_m * 0.28 * Z_SCALE
                faces.extend(
                    _make_box_faces(
                        cx, cy, 0.0, w, d, lower_h,
                        wall_rgb=wall_rgb, roof_rgb=roof_rgb, outline="#152538",
                    )
                )
                faces.extend(
                    _make_box_faces(
                        cx, cy, lower_h, w * 0.64, d * 0.64, upper_h,
                        wall_rgb=roof_rgb,
                        roof_rgb=tuple(min(255, c + 24) for c in roof_rgb),
                        outline="#1c324a",
                    )
                )
            elif style == "tower":
                lower_h = height_m * 0.68 * Z_SCALE
                mid_h = height_m * 0.24 * Z_SCALE
                crown_h = height_m * 0.08 * Z_SCALE
                faces.extend(
                    _make_box_faces(
                        cx, cy, 0.0, w, d, lower_h,
                        wall_rgb=wall_rgb, roof_rgb=roof_rgb, outline="#152538",
                    )
                )
                faces.extend(
                    _make_box_faces(
                        cx, cy, lower_h, w * 0.70, d * 0.70, mid_h,
                        wall_rgb=roof_rgb,
                        roof_rgb=tuple(min(255, c + 18) for c in roof_rgb),
                        outline="#1b3048",
                    )
                )
                faces.extend(
                    _make_box_faces(
                        cx, cy, lower_h + mid_h, w * 0.34, d * 0.34, crown_h,
                        wall_rgb=tuple(min(255, c + 24) for c in roof_rgb),
                        roof_rgb=(105, 168, 214),
                        outline="#24425e",
                    )
                )
                spire_top = (height_m + 3.0) * Z_SCALE
                beacons.append(((cx, cy, height_m * Z_SCALE), (cx, cy, spire_top)))
            else:
                faces.extend(
                    _make_box_faces(
                        cx, cy, 0.0, w, d, height_m * Z_SCALE,
                        wall_rgb=wall_rgb, roof_rgb=roof_rgb, outline="#152538",
                    )
                )
        return faces, beacons

    def _build_facility_geometry(self):
        """Pre-build static 3D geometry inside the protected industrial site."""
        faces = []
        # Main Operations & Control Center (78.5, 78.5)
        faces.extend(
            _make_box_faces(
                78.5, 78.5, 0.0, 8.0, 8.0, 22.0 * Z_SCALE,
                wall_rgb=(42, 68, 98), roof_rgb=(58, 92, 128), outline="#1b3048",
            )
        )
        faces.extend(
            _make_box_faces(
                78.5, 78.5, 22.0 * Z_SCALE, 4.6, 4.6, 7.0 * Z_SCALE,
                wall_rgb=(55, 96, 136), roof_rgb=(82, 134, 178), outline="#294868",
            )
        )
        # Industrial Processing Warehouse (79.5, 91.5)
        faces.extend(
            _make_box_faces(
                79.5, 91.5, 0.0, 9.5, 7.0, 15.0 * Z_SCALE,
                wall_rgb=(36, 58, 84), roof_rgb=(52, 80, 112), outline="#182b42",
            )
        )
        faces.extend(
            _make_box_faces(
                79.5, 91.5, 15.0 * Z_SCALE, 3.8, 3.0, 3.0 * Z_SCALE,
                wall_rgb=(66, 94, 126), roof_rgb=(90, 124, 158), outline="#263f5b",
            )
        )
        # Twin Cylindrical Silos / Containment Tanks
        faces.extend(
            _make_prism_faces(
                94.5, 76.0, 0.0, 2.7, 19.0 * Z_SCALE, 10,
                wall_rgb=(68, 88, 114), roof_rgb=(104, 132, 166), outline="#2c4460",
            )
        )
        faces.extend(
            _make_prism_faces(
                94.5, 83.0, 0.0, 2.5, 16.0 * Z_SCALE, 10,
                wall_rgb=(62, 82, 108), roof_rgb=(96, 122, 154), outline="#283d56",
            )
        )
        # Radar Surveillance Tower Base (73.5, 95.5)
        faces.extend(
            _make_box_faces(
                73.5, 95.5, 0.0, 2.8, 2.8, 25.0 * Z_SCALE,
                wall_rgb=(52, 74, 102), roof_rgb=(74, 104, 140), outline="#223750",
            )
        )
        faces.extend(
            _make_prism_faces(
                73.5, 95.5, 25.0 * Z_SCALE, 0.6, 7.0 * Z_SCALE, 6,
                wall_rgb=(92, 128, 164), roof_rgb=(135, 178, 218), outline="#385b80",
            )
        )
        # Start Launch Pad (10, 10) and Target Helipad (90, 90)
        faces.extend(
            _make_prism_faces(
                config.UAV_START_X, config.UAV_START_Y, 0.0, 3.6, 0.6 * Z_SCALE, 8,
                wall_rgb=(28, 84, 108), roof_rgb=(42, 148, 175), outline="#41d4f5",
            )
        )
        faces.extend(
            _make_prism_faces(
                config.MISSION_DESTINATION_X, config.MISSION_DESTINATION_Y,
                0.0, 4.2, 0.8 * Z_SCALE, 8,
                wall_rgb=(120, 88, 36), roof_rgb=(205, 154, 62), outline="#f5bd62",
            )
        )
        return faces

    def _build_overlays(self):
        # Top-left camera controls
        cam_bar = tk.Frame(self.parent, bg="#0d1b2d", bd=1, relief="solid",
                           highlightbackground="#20324a", highlightthickness=1)
        cam_bar.place(x=12, y=10)

        self.preset_buttons = {}
        for mode in ("Orbit", "Follow UAV", "Facility", "Top", "Side"):
            btn = tk.Button(
                cam_bar, text=mode, bd=0, padx=8, pady=4, cursor="hand2",
                font=("Segoe UI", 8, "bold"),
                bg="#17324d" if mode == self.camera.mode else "#0d1b2d",
                fg="#87c9ff" if mode == self.camera.mode else "#9eb3c9",
                activebackground="#1f4468", activeforeground="white",
                command=lambda m=mode: self.set_camera_mode(m),
            )
            btn.pack(side=tk.LEFT, padx=1, pady=2)
            self.preset_buttons[mode] = btn

        tk.Frame(cam_bar, bg="#20324a", width=1).pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=3)
        for label, cmd in (("−", lambda: self.zoom_camera(1.18)),
                           ("+", lambda: self.zoom_camera(0.84)),
                           ("Reset", lambda: self.set_camera_mode("Orbit"))):
            tk.Button(
                cam_bar, text=label, bd=0, padx=7, pady=4, cursor="hand2",
                font=("Segoe UI", 8, "bold"), bg="#111f33", fg="#edf5ff",
                activebackground="#1d3b5c", activeforeground="white", command=cmd,
            ).pack(side=tk.LEFT, padx=1, pady=2)

        # Top-right layer toggles
        layer_bar = tk.Frame(self.parent, bg="#0d1b2d", bd=0,
                             highlightbackground="#20324a", highlightthickness=1)
        layer_bar.place(relx=1.0, x=-12, y=10, anchor="ne")
        for text, var in (("City", self.show_city),
                          ("Ghost", self.show_ghost),
                          ("Trails", self.show_trails),
                          ("Ceiling", self.show_ceiling),
                          ("Labels", self.show_labels)):
            tk.Checkbutton(
                layer_bar, text=text, variable=var, command=self.render,
                bg="#0d1b2d", fg="#c7d8ea", selectcolor="#17324d",
                activebackground="#0d1b2d", activeforeground="white",
                bd=0, padx=6, pady=3, font=("Segoe UI", 8, "bold"),
                cursor="hand2",
            ).pack(side=tk.LEFT)

    def _bind_events(self):
        self.canvas.bind("<Configure>", lambda e: self.render())
        self.canvas.bind("<ButtonPress-1>", self._on_left_down)
        self.canvas.bind("<B1-Motion>", self._on_left_drag)
        self.canvas.bind("<ButtonPress-3>", self._on_right_down)
        self.canvas.bind("<B3-Motion>", self._on_right_drag)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self.zoom_camera(0.88))
        self.canvas.bind("<Button-5>", lambda e: self.zoom_camera(1.14))

    def _on_left_down(self, event):
        self._drag_mode = "pan" if (event.state & 0x0001) else "orbit"
        self._drag_last = (event.x, event.y)

    def _on_left_drag(self, event):
        dx = event.x - self._drag_last[0]
        dy = event.y - self._drag_last[1]
        self._drag_last = (event.x, event.y)
        if self._drag_mode == "pan":
            w = max(self.canvas.winfo_width(), 400)
            h = max(self.canvas.winfo_height(), 300)
            self.camera.pan(dx, dy, w, h)
        else:
            self.camera.orbit(dx, dy)
        self._refresh_preset_buttons()
        self.render()

    def _on_right_down(self, event):
        self._drag_mode = "pan"
        self._drag_last = (event.x, event.y)

    def _on_right_drag(self, event):
        dx = event.x - self._drag_last[0]
        dy = event.y - self._drag_last[1]
        self._drag_last = (event.x, event.y)
        w = max(self.canvas.winfo_width(), 400)
        h = max(self.canvas.winfo_height(), 300)
        self.camera.pan(dx, dy, w, h)
        self._refresh_preset_buttons()
        self.render()

    def _on_wheel(self, event):
        factor = 0.88 if event.delta > 0 else 1.14
        self.zoom_camera(factor)

    def zoom_camera(self, factor):
        self.camera.zoom(factor)
        self.render()

    def set_camera_mode(self, mode):
        drone_world = self.to_world(
            self.actual_state["x"],
            self.actual_state["y"],
            self.actual_state["altitude"],
        )
        self.camera.apply_preset(mode, drone_world=drone_world)
        self._refresh_preset_buttons()
        self.render()
        if self.on_camera_change:
            self.on_camera_change(mode)

    def _refresh_preset_buttons(self):
        for mode, btn in self.preset_buttons.items():
            active = mode == self.camera.mode
            btn.config(
                bg="#17324d" if active else "#0d1b2d",
                fg="#87c9ff" if active else "#9eb3c9",
            )

    def set_state(
        self,
        actual,
        reported=None,
        active_attack=None,
        security_status="SYSTEM NORMAL",
        actual_trail=None,
        reported_trail=None,
        replay_frames=None,
    ):
        prev_x = self.actual_state.get("x", actual["x"])
        prev_y = self.actual_state.get("y", actual["y"])
        dx = actual["x"] - prev_x
        dy = actual["y"] - prev_y
        move_dist = math.hypot(dx, dy)

        if move_dist > 1e-4:
            self.drone_heading = math.atan2(dy, dx)
            self.drone_pitch = 0.14
            # Slight bank when diverted from nominal diagonal
            nominal_angle = math.atan2(
                config.MISSION_DESTINATION_Y - config.UAV_START_Y,
                config.MISSION_DESTINATION_X - config.UAV_START_X,
            )
            heading_err = math.atan2(
                math.sin(self.drone_heading - nominal_angle),
                math.cos(self.drone_heading - nominal_angle),
            )
            self.drone_roll = _clamp(heading_err * 0.45, -0.25, 0.25)
        else:
            self.drone_pitch *= 0.8
            self.drone_roll *= 0.8

        self.actual_state = dict(actual)
        self.reported_state = dict(reported or actual)
        self.active_attack = active_attack
        self.security_status = security_status
        if actual_trail is not None:
            self.actual_trail = actual_trail
        if reported_trail is not None:
            self.reported_trail = reported_trail
        if replay_frames is not None:
            self.replay_frames = replay_frames

        if self.camera.mode == "Follow UAV":
            self.camera.target = list(
                self.to_world(
                    actual["x"], actual["y"], actual["altitude"]
                )
            )

    def step_animation(self, running=False):
        now = time.monotonic()
        dt = min(0.1, max(0.005, now - self.last_anim_time))
        self.last_anim_time = now
        self.radar_angle = (self.radar_angle + dt * 1.45) % (2.0 * math.pi)
        status = self.actual_state.get("status", "Ready")
        if running or status == "Flying":
            rotor_speed = 18.0 if self.actual_state.get("speed", 0) > 0 else 8.0
            self.rotor_angle = (self.rotor_angle + dt * rotor_speed) % (2.0 * math.pi)
        self.render()

    def reset(self):
        self.actual_state = {
            "x": float(config.UAV_START_X),
            "y": float(config.UAV_START_Y),
            "altitude": float(config.UAV_START_ALTITUDE),
            "speed": 0.0,
            "status": "Ready",
            "control_status": "NOMINAL",
        }
        self.reported_state = dict(self.actual_state)
        self.active_attack = None
        self.security_status = "SYSTEM NORMAL"
        self.actual_trail = []
        self.reported_trail = []
        self.replay_frames = []
        self.drone_heading = math.atan2(
            config.MISSION_DESTINATION_Y - config.UAV_START_Y,
            config.MISSION_DESTINATION_X - config.UAV_START_X,
        )
        self.drone_pitch = 0.0
        self.drone_roll = 0.0
        if self.camera.mode == "Follow UAV":
            self.camera.target = list(
                self.to_world(
                    self.actual_state["x"],
                    self.actual_state["y"],
                    self.actual_state["altitude"],
                )
            )
        self.render()

    def render(self):
        c = self.canvas
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 50:
            w = max(c.winfo_reqwidth(), 860)
        if h < 50:
            h = max(c.winfo_reqheight(), 640)
        c.delete("all")

        basis_cache = self.camera.basis()
        cam_pos = basis_cache[0]

        # 1. Ground sector plate & coordinate grid
        self._draw_ground(c, w, h, basis_cache)

        # 2. Ground shadows & projected floor tracks
        self._draw_ground_tracks(c, w, h, basis_cache)

        # 3. Collect all depth-sorted 3D items (faces, lines, markers)
        draw_queue = []
        self._queue_facility_and_airspace(draw_queue, basis_cache, cam_pos)
        self._queue_flight_paths(draw_queue)
        self._queue_uavs_and_fx(draw_queue, basis_cache, cam_pos)

        # Project and sort furthest-to-nearest
        rendered_items = []
        for item in draw_queue:
            kind = item["kind"]
            if kind == "poly":
                pts = item["points"]
                if item.get("cull", False):
                    # Centroid-to-camera backface check
                    n = item["normal"]
                    cx = sum(p[0] for p in pts) / len(pts)
                    cy = sum(p[1] for p in pts) / len(pts)
                    cz = sum(p[2] for p in pts) / len(pts)
                    if (
                        n[0] * (cam_pos[0] - cx)
                        + n[1] * (cam_pos[1] - cy)
                        + n[2] * (cam_pos[2] - cz)
                    ) <= 0.0:
                        continue
                projected = self.camera.clip_polygon_to_screen(
                    pts, w, h, basis_cache
                )
                if projected is None:
                    continue
                coords, depth = projected
                fill = item.get("fill") or _shade_color(
                    item["rgb"], item["normal"]
                )
                rendered_items.append(
                    (
                        depth + item.get("bias", 0.0),
                        "poly",
                        coords,
                        fill,
                        item.get("outline", ""),
                        item.get("width", 1),
                    )
                )
            elif kind == "line":
                clipped = self.camera.clip_line_to_screen(
                    item["p1"], item["p2"], w, h, basis_cache
                )
                if clipped is None:
                    continue
                x1, y1, x2, y2, depth = clipped
                rendered_items.append(
                    (
                        depth + item.get("bias", 0.0),
                        "line",
                        (x1, y1, x2, y2),
                        item["color"],
                        item.get("width", 1.5),
                        item.get("dash"),
                    )
                )
            elif kind == "point":
                proj = self.camera.project_point(
                    item["pos"], w, h, basis_cache
                )
                if proj is None:
                    continue
                sx, sy, depth = proj
                rendered_items.append(
                    (
                        depth + item.get("bias", 0.0),
                        "point",
                        (sx, sy),
                        item["radius"],
                        item["fill"],
                        item.get("outline", ""),
                        item.get("width", 1),
                    )
                )

        rendered_items.sort(key=lambda entry: entry[0], reverse=True)
        for entry in rendered_items:
            kind = entry[1]
            if kind == "poly":
                _, _, coords, fill, outline, width = entry
                c.create_polygon(
                    *coords, fill=fill, outline=outline, width=width
                )
            elif kind == "line":
                _, _, coords, color, width, dash = entry
                kwargs = {"fill": color, "width": width}
                if dash:
                    kwargs["dash"] = dash
                c.create_line(*coords, **kwargs)
            elif kind == "point":
                _, _, (sx, sy), rad, fill, outline, width = entry
                c.create_oval(
                    sx - rad, sy - rad, sx + rad, sy + rad,
                    fill=fill, outline=outline, width=width,
                )

        # 4. Crisp 2D HUD labels & bottom telemetry overlays
        if self.show_labels.get():
            self._draw_3d_labels(c, w, h, basis_cache)
        self._draw_hud_footer(c, w, h)

    def _draw_ground(self, c, w, h, basis_cache):
        min_b = config.SAFE_BOUNDARY_MIN
        max_b = config.SAFE_BOUNDARY_MAX
        ground_poly = self.camera.clip_polygon_to_screen(
            [
                (min_b, min_b, 0.0),
                (max_b, min_b, 0.0),
                (max_b, max_b, 0.0),
                (min_b, max_b, 0.0),
            ],
            w,
            h,
            basis_cache,
        )
        if ground_poly:
            c.create_polygon(
                *ground_poly[0], fill="#0a1626", outline="#2d4c70", width=2
            )

        # Restricted industrial site floor pad (70..100, 70..100)
        ax0, ay0, ax1, ay1 = config.PROTECTED_AREA_BOUNDS
        in_protected = self._is_in_protected_area(
            self.actual_state["x"], self.actual_state["y"]
        )
        zone_poly = self.camera.clip_polygon_to_screen(
            [(ax0, ay0, 0.03), (ax1, ay0, 0.03), (ax1, ay1, 0.03), (ax0, ay1, 0.03)],
            w,
            h,
            basis_cache,
        )
        if zone_poly:
            zone_fill = "#2d1620" if in_protected else "#1c1a28"
            zone_edge = "#ff6b78" if in_protected else "#f5bd62"
            c.create_polygon(
                *zone_poly[0], fill=zone_fill, outline=zone_edge, width=2
            )

        # Tactical coordinate grid lines
        for step in range(min_b + 10, max_b, 10):
            major = step % 20 == 0
            color = "#183352" if major else "#11243a"
            seg_x = self.camera.clip_line_to_screen(
                (step, min_b, 0.02), (step, max_b, 0.02), w, h, basis_cache
            )
            if seg_x:
                c.create_line(*seg_x[:4], fill=color, width=1)
            seg_y = self.camera.clip_line_to_screen(
                (min_b, step, 0.02), (max_b, step, 0.02), w, h, basis_cache
            )
            if seg_y:
                c.create_line(*seg_y[:4], fill=color, width=1)

        if self.show_city.get():
            self._draw_city_ground(c, w, h, basis_cache)

        # Radar ground sweep sector inside facility
        rx, ry = 73.5, 95.5
        sweep_r = 18.0
        for offset, col in ((0.0, "#41d4f5"), (-0.18, "#226888")):
            ang = self.radar_angle + offset
            sx = _clamp(rx + sweep_r * math.cos(ang), ax0, ax1)
            sy = _clamp(ry + sweep_r * math.sin(ang), ay0, ay1)
            seg = self.camera.clip_line_to_screen(
                (rx, ry, 0.06), (sx, sy, 0.06), w, h, basis_cache
            )
            if seg:
                c.create_line(*seg[:4], fill=col, width=1.6)

    def _draw_city_ground(self, c, w, h, basis_cache):
        """Render city parks, paved avenues, and dashed lane markings."""
        for x0, y0, x1, y1 in self.CITY_PARKS:
            park_poly = self.camera.clip_polygon_to_screen(
                [(x0, y0, 0.025), (x1, y0, 0.025), (x1, y1, 0.025), (x0, y1, 0.025)],
                w, h, basis_cache,
            )
            if park_poly:
                c.create_polygon(
                    *park_poly[0], fill="#0e2628", outline="#1b4d47", width=1
                )

        for axis, center, start, end, width_u in self.CITY_AVENUES:
            half = width_u * 0.5
            if axis == "v":
                pts = [
                    (center - half, start, 0.02),
                    (center + half, start, 0.02),
                    (center + half, end, 0.02),
                    (center - half, end, 0.02),
                ]
                lane = ((center, start, 0.025), (center, end, 0.025))
            else:
                pts = [
                    (start, center - half, 0.02),
                    (end, center - half, 0.02),
                    (end, center + half, 0.02),
                    (start, center + half, 0.02),
                ]
                lane = ((start, center, 0.025), (end, center, 0.025))

            road_poly = self.camera.clip_polygon_to_screen(pts, w, h, basis_cache)
            if road_poly:
                c.create_polygon(
                    *road_poly[0], fill="#0f1d2e", outline="#1d324a", width=1
                )
            lane_seg = self.camera.clip_line_to_screen(
                lane[0], lane[1], w, h, basis_cache
            )
            if lane_seg:
                c.create_line(*lane_seg[:4], fill="#24405e", width=1, dash=(6, 6))

    def _draw_ground_tracks(self, c, w, h, basis_cache):
        # Nominal route shadow on ground
        nom = self.camera.clip_line_to_screen(
            (config.UAV_START_X, config.UAV_START_Y, 0.08),
            (config.MISSION_DESTINATION_X, config.MISSION_DESTINATION_Y, 0.08),
            w,
            h,
            basis_cache,
        )
        if nom:
            c.create_line(*nom[:4], fill="#384c63", width=1.5, dash=(4, 4))

        if self.show_trails.get() and len(self.actual_trail) > 1:
            stride = max(1, len(self.actual_trail) // 180)
            pts = self.actual_trail[::stride]
            if pts[-1] != self.actual_trail[-1]:
                pts.append(self.actual_trail[-1])
            for i in range(len(pts) - 1):
                seg = self.camera.clip_line_to_screen(
                    (pts[i][0], pts[i][1], 0.09),
                    (pts[i + 1][0], pts[i + 1][1], 0.09),
                    w,
                    h,
                    basis_cache,
                )
                if seg:
                    c.create_line(*seg[:4], fill="#1b6d82", width=1.6)

        # Ground shadows directly beneath actual & reported drones
        ax, ay = self.actual_state["x"], self.actual_state["y"]
        shadow = self.camera.project_point((ax, ay, 0.12), w, h, basis_cache)
        if shadow:
            sx, sy, _ = shadow
            c.create_oval(
                sx - 6, sy - 4, sx + 6, sy + 4,
                fill="#072b38", outline="#41d4f5", width=1.4,
            )

        if self.show_ghost.get() and self._has_discrepancy():
            rx, ry = self.reported_state["x"], self.reported_state["y"]
            gshadow = self.camera.project_point((rx, ry, 0.12), w, h, basis_cache)
            if gshadow:
                gx, gy, _ = gshadow
                c.create_oval(
                    gx - 5, gy - 3, gx + 5, gy + 3,
                    fill="", outline="#ff6b78", width=1.3, dash=(3, 2),
                )

    def _queue_facility_and_airspace(self, draw_queue, basis_cache, cam_pos):
        if self.show_city.get():
            for face in self._static_city_faces:
                draw_queue.append({"kind": "poly", **face})
            for base_pt, top_pt in self._city_beacons:
                draw_queue.append(
                    {
                        "kind": "line",
                        "p1": base_pt,
                        "p2": top_pt,
                        "color": "#6495c2",
                        "width": 1.4,
                    }
                )
                draw_queue.append(
                    {
                        "kind": "point",
                        "pos": top_pt,
                        "radius": 2.2,
                        "fill": "#f5bd62",
                        "outline": "",
                    }
                )

        for face in self._static_facility_faces:
            draw_queue.append({"kind": "poly", **face})

        # Rotating 3D radar dish atop tower (73.5, 95.5, 32m)
        dish_z = 32.0 * Z_SCALE
        draw_queue.extend(
            {
                "kind": "poly",
                **face,
            }
            for face in _make_box_faces(
                73.5, 95.5, dish_z, 3.8, 0.7, 1.5 * Z_SCALE,
                wall_rgb=(88, 198, 232), roof_rgb=(135, 228, 250),
                outline="#1c4f68", yaw=self.radar_angle,
            )
        )

        # Protected airspace 3D wireframe volume (70..100, 70..100, 0..120m)
        ax0, ay0, ax1, ay1 = config.PROTECTED_AREA_BOUNDS
        in_protected = self._is_in_protected_area(
            self.actual_state["x"], self.actual_state["y"]
        )
        fence_color = "#ff6b78" if in_protected else "#d99b43"
        ceil_z = config.UAV_MAX_ALTITUDE * Z_SCALE
        corners_xy = ((ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1))
        for i in range(4):
            p_curr = corners_xy[i]
            p_next = corners_xy[(i + 1) % 4]
            # Vertical corner pillars
            draw_queue.append(
                {
                    "kind": "line",
                    "p1": (p_curr[0], p_curr[1], 0.0),
                    "p2": (p_curr[0], p_curr[1], ceil_z),
                    "color": fence_color,
                    "width": 1.6 if in_protected else 1.2,
                    "dash": (5, 4),
                }
            )
            # Top ceiling perimeter of protected airspace
            draw_queue.append(
                {
                    "kind": "line",
                    "p1": (p_curr[0], p_curr[1], ceil_z),
                    "p2": (p_next[0], p_next[1], ceil_z),
                    "color": fence_color,
                    "width": 1.6 if in_protected else 1.2,
                    "dash": (5, 4),
                }
            )
            # Mid-height geofence rail at 50m
            mid_z = config.UAV_START_ALTITUDE * Z_SCALE
            draw_queue.append(
                {
                    "kind": "line",
                    "p1": (p_curr[0], p_curr[1], mid_z),
                    "p2": (p_next[0], p_next[1], mid_z),
                    "color": fence_color,
                    "width": 1.0,
                    "dash": (2, 5),
                }
            )

        # Max operating altitude ceiling reference frame over full map
        if self.show_ceiling.get():
            alt_breach = (
                self.reported_state.get("altitude", 0) > config.UAV_MAX_ALTITUDE
                or self.actual_state.get("altitude", 0) > config.UAV_MAX_ALTITUDE
            )
            c_col = "#ff4d6d" if alt_breach else "#253e59"
            c_width = 1.6 if alt_breach else 1.0
            for t in (0, 50, 100):
                draw_queue.append(
                    {
                        "kind": "line",
                        "p1": (t, 0, ceil_z),
                        "p2": (t, 100, ceil_z),
                        "color": c_col,
                        "width": c_width,
                        "dash": (4, 6),
                    }
                )
                draw_queue.append(
                    {
                        "kind": "line",
                        "p1": (0, t, ceil_z),
                        "p2": (100, t, ceil_z),
                        "color": c_col,
                        "width": c_width,
                        "dash": (4, 6),
                    }
                )

    def _queue_flight_paths(self, draw_queue):
        # Nominal 3D flight corridor
        nom_z = config.UAV_START_ALTITUDE * Z_SCALE
        start_w = (config.UAV_START_X, config.UAV_START_Y, nom_z)
        dest_w = (config.MISSION_DESTINATION_X, config.MISSION_DESTINATION_Y, nom_z)
        segments = 8
        for i in range(segments):
            draw_queue.append(
                {
                    "kind": "line",
                    "p1": _lerp_point(start_w, dest_w, i / segments),
                    "p2": _lerp_point(start_w, dest_w, (i + 1) / segments),
                    "color": "#64748b",
                    "width": 1.6,
                    "dash": (5, 5),
                }
            )

        if not self.show_trails.get():
            return

        if len(self.actual_trail) > 1:
            stride = max(1, len(self.actual_trail) // 180)
            pts = self.actual_trail[::stride]
            if pts[-1] != self.actual_trail[-1]:
                pts.append(self.actual_trail[-1])
            for i in range(len(pts) - 1):
                p1 = self.to_world(pts[i][0], pts[i][1], pts[i][2])
                p2 = self.to_world(pts[i + 1][0], pts[i + 1][1], pts[i + 1][2])
                is_atk = pts[i + 1][3]
                draw_queue.append(
                    {
                        "kind": "line",
                        "p1": p1,
                        "p2": p2,
                        "color": "#f5bd62" if is_atk else "#41d4f5",
                        "width": 2.6,
                    }
                )

        if self.show_ghost.get() and len(self.reported_trail) > 1:
            stride = max(1, len(self.reported_trail) // 160)
            rpts = self.reported_trail[::stride]
            if rpts[-1] != self.reported_trail[-1]:
                rpts.append(self.reported_trail[-1])
            for i in range(len(rpts) - 1):
                p1 = self.to_world(rpts[i][0], rpts[i][1], rpts[i][2])
                p2 = self.to_world(rpts[i + 1][0], rpts[i + 1][1], rpts[i + 1][2])
                draw_queue.append(
                    {
                        "kind": "line",
                        "p1": p1,
                        "p2": p2,
                        "color": "#ff6b78",
                        "width": 1.8,
                        "dash": (4, 3),
                    }
                )

    def _queue_uavs_and_fx(self, draw_queue, basis_cache, cam_pos):
        ax, ay, a_alt = (
            self.actual_state["x"],
            self.actual_state["y"],
            self.actual_state["altitude"],
        )
        uav_w = self.to_world(ax, ay, a_alt)

        # Altitude drop tether from UAV to ground shadow
        draw_queue.append(
            {
                "kind": "line",
                "p1": uav_w,
                "p2": (ax, ay, 0.15),
                "color": "#2892b0",
                "width": 1.4,
                "dash": (3, 3),
            }
        )

        # Physical 3D quadcopter
        self._queue_solid_drone(draw_queue, uav_w)

        # Attack-specific 3D visual indicators
        ctrl = self.actual_state.get("control_status", "NOMINAL")
        if ctrl.startswith("SAFE HOLD"):
            self._queue_ring(draw_queue, uav_w, radius=3.6, color="#ff6b78", width=2.0)

        if self.active_attack == "Signal Jamming":
            pulse = (time.monotonic() * 2.2) % 1.0
            for ring_idx in range(2):
                phase = (pulse + ring_idx * 0.5) % 1.0
                rad = 3.0 + phase * 8.5
                col = "#ff6b78" if self.reported_state.get("packet_loss") else "#f5bd62"
                self._queue_ring(draw_queue, uav_w, radius=rad, color=col, width=1.6)

        if self.active_attack == "Replay Attack" and self.replay_frames:
            for rf in self.replay_frames[::4]:
                draw_queue.append(
                    {
                        "kind": "point",
                        "pos": self.to_world(rf["x"], rf["y"], rf["altitude"]),
                        "radius": 2.5,
                        "fill": "#a78bfa",
                        "outline": "",
                    }
                )

        if self.active_attack == "Man-in-the-Middle":
            draw_queue.append(
                {
                    "kind": "line",
                    "p1": uav_w,
                    "p2": (73.5, 95.5, 32.0 * Z_SCALE),
                    "color": "#a78bfa",
                    "width": 1.4,
                    "dash": (3, 4),
                }
            )

        # Reported / Ghost UAV & Discrepancy Tether
        if self.show_ghost.get() and (self._has_discrepancy() or self.active_attack):
            rx, ry, r_alt = (
                self.reported_state["x"],
                self.reported_state["y"],
                self.reported_state["altitude"],
            )
            ghost_w = self.to_world(rx, ry, r_alt)
            if self._has_discrepancy():
                draw_queue.append(
                    {
                        "kind": "line",
                        "p1": ghost_w,
                        "p2": (rx, ry, 0.15),
                        "color": "#a83d4a",
                        "width": 1.2,
                        "dash": (2, 3),
                    }
                )
                draw_queue.append(
                    {
                        "kind": "line",
                        "p1": uav_w,
                        "p2": ghost_w,
                        "color": "#ff6b78",
                        "width": 2.2,
                        "dash": (5, 3),
                    }
                )
            self._queue_ghost_drone(draw_queue, ghost_w)

    def _queue_solid_drone(self, draw_queue, center):
        cx, cy, cz = center
        yaw = self.drone_heading
        pitch = self.drone_pitch
        roll = self.drone_roll

        ctrl = self.actual_state.get("control_status", "NOMINAL")
        if ctrl.startswith("SAFE HOLD"):
            accent_rgb = (255, 107, 120)
            beacon_hex = "#ff6b78"
        elif ctrl != "NOMINAL" or self.security_status != "SYSTEM NORMAL":
            accent_rgb = (245, 189, 98)
            beacon_hex = "#f5bd62"
        else:
            accent_rgb = (65, 212, 245)
            beacon_hex = "#42d392"

        # Central body + canopy + gimbal
        draw_queue.extend(
            {"kind": "poly", **f}
            for f in _make_box_faces(
                cx, cy, cz, 2.3, 1.35, 0.72,
                wall_rgb=(42, 56, 74), roof_rgb=(64, 84, 110),
                outline="#111a26", yaw=yaw, pitch=pitch, roll=roll, center_z=True,
            )
        )
        canopy_off = _rotate_rpy(0.15, 0.0, 0.45, roll, pitch, yaw)
        draw_queue.extend(
            {"kind": "poly", **f}
            for f in _make_box_faces(
                cx + canopy_off[0], cy + canopy_off[1], cz + canopy_off[2],
                1.35, 0.9, 0.42, wall_rgb=accent_rgb, roof_rgb=accent_rgb,
                outline="#0d1b2d", yaw=yaw, pitch=pitch, roll=roll, center_z=True,
            )
        )
        # Forward nose beacon
        nose_off = _rotate_rpy(1.35, 0.0, 0.0, roll, pitch, yaw)
        draw_queue.append(
            {
                "kind": "point",
                "pos": (cx + nose_off[0], cy + nose_off[1], cz + nose_off[2]),
                "radius": 3.5,
                "fill": beacon_hex,
                "outline": "#ffffff",
                "width": 1,
                "bias": -0.3,
            }
        )

        # Landing skids & gimbal pod
        gimbal_off = _rotate_rpy(0.5, 0.0, -0.55, roll, pitch, yaw)
        draw_queue.append(
            {
                "kind": "point",
                "pos": (cx + gimbal_off[0], cy + gimbal_off[1], cz + gimbal_off[2]),
                "radius": 2.8,
                "fill": "#1e293b",
                "outline": "#64748b",
                "width": 1,
            }
        )

        # 4 X-frame arms, motors, spinning rotor blades, rotor rings
        arm_span = 2.45
        for idx, arm_ang in enumerate(
            (math.pi * 0.25, math.pi * 0.75, -math.pi * 0.75, -math.pi * 0.25)
        ):
            tip_local = (
                arm_span * math.cos(arm_ang),
                arm_span * math.sin(arm_ang),
                0.15,
            )
            tip_rot = _rotate_rpy(*tip_local, roll, pitch, yaw)
            tip = (cx + tip_rot[0], cy + tip_rot[1], cz + tip_rot[2])

            draw_queue.append(
                {
                    "kind": "line",
                    "p1": center,
                    "p2": tip,
                    "color": "#94a3b8",
                    "width": 3.2,
                }
            )
            draw_queue.append(
                {
                    "kind": "point",
                    "pos": tip,
                    "radius": 3.8,
                    "fill": "#334155",
                    "outline": "#41d4f5",
                    "width": 1.2,
                    "bias": -0.2,
                }
            )

            # Spinning propeller blades + rotor disc outline
            spin = self.rotor_angle if idx % 2 == 0 else -self.rotor_angle
            blade_r = 1.25
            b_a = _rotate_rpy(
                tip_local[0] + blade_r * math.cos(spin),
                tip_local[1] + blade_r * math.sin(spin),
                0.35,
                roll,
                pitch,
                yaw,
            )
            b_b = _rotate_rpy(
                tip_local[0] - blade_r * math.cos(spin),
                tip_local[1] - blade_r * math.sin(spin),
                0.35,
                roll,
                pitch,
                yaw,
            )
            draw_queue.append(
                {
                    "kind": "line",
                    "p1": (cx + b_a[0], cy + b_a[1], cz + b_a[2]),
                    "p2": (cx + b_b[0], cy + b_b[1], cz + b_b[2]),
                    "color": "#e2f3ff",
                    "width": 2.2,
                    "bias": -0.25,
                }
            )

            ring_pts = []
            for k in range(8):
                ra = k * math.pi * 0.25
                rp = _rotate_rpy(
                    tip_local[0] + blade_r * math.cos(ra),
                    tip_local[1] + blade_r * math.sin(ra),
                    0.35,
                    roll,
                    pitch,
                    yaw,
                )
                ring_pts.append((cx + rp[0], cy + rp[1], cz + rp[2]))
            for k in range(8):
                draw_queue.append(
                    {
                        "kind": "line",
                        "p1": ring_pts[k],
                        "p2": ring_pts[(k + 1) % 8],
                        "color": "#38bdf8",
                        "width": 1.0,
                        "bias": -0.2,
                    }
                )

    def _queue_ghost_drone(self, draw_queue, center):
        cx, cy, cz = center
        yaw = self.drone_heading
        arm_span = 2.4
        for arm_ang in (
            math.pi * 0.25,
            math.pi * 0.75,
            -math.pi * 0.75,
            -math.pi * 0.25,
        ):
            tip_rot = _rotate_rpy(
                arm_span * math.cos(arm_ang),
                arm_span * math.sin(arm_ang),
                0.0,
                0.0,
                0.0,
                yaw,
            )
            tip = (cx + tip_rot[0], cy + tip_rot[1], cz + tip_rot[2])
            draw_queue.append(
                {
                    "kind": "line",
                    "p1": center,
                    "p2": tip,
                    "color": "#ff6b78",
                    "width": 2.0,
                    "dash": (3, 2),
                }
            )
            draw_queue.append(
                {
                    "kind": "point",
                    "pos": tip,
                    "radius": 2.8,
                    "fill": "",
                    "outline": "#ff6b78",
                    "width": 1.3,
                }
            )
        draw_queue.append(
            {
                "kind": "point",
                "pos": center,
                "radius": 4.8,
                "fill": "#3a1520",
                "outline": "#ff6b78",
                "width": 1.8,
                "bias": -0.25,
            }
        )

    @staticmethod
    def _queue_ring(draw_queue, center, radius, color, width=1.5, segments=16):
        cx, cy, cz = center
        pts = [
            (
                cx + radius * math.cos(2 * math.pi * i / segments),
                cy + radius * math.sin(2 * math.pi * i / segments),
                cz,
            )
            for i in range(segments)
        ]
        for i in range(segments):
            draw_queue.append(
                {
                    "kind": "line",
                    "p1": pts[i],
                    "p2": pts[(i + 1) % segments],
                    "color": color,
                    "width": width,
                }
            )

    def _draw_3d_labels(self, c, w, h, basis_cache):
        labels = [
            (
                (config.UAV_START_X, config.UAV_START_Y, 2.2),
                f"START ({config.UAV_START_X},{config.UAV_START_Y})",
                "#41d4f5",
            ),
            (
                (config.MISSION_DESTINATION_X, config.MISSION_DESTINATION_Y, 2.5),
                f"TARGET ({config.MISSION_DESTINATION_X},{config.MISSION_DESTINATION_Y})",
                "#f5bd62",
            ),
            (
                (85.0, 85.0, config.UAV_MAX_ALTITUDE * Z_SCALE + 6.0),
                "RESTRICTED FACILITY (70-100)",
                "#ff6b78"
                if self._is_in_protected_area(
                    self.actual_state["x"], self.actual_state["y"]
                )
                else "#f5bd62",
            ),
        ]

        ax, ay, a_alt = (
            self.actual_state["x"],
            self.actual_state["y"],
            self.actual_state["altitude"],
        )
        labels.append(
            (
                self.to_world(ax, ay, a_alt + 6.5),
                f"UAV-01 • {a_alt:.0f}m",
                "#edf5ff",
            )
        )

        if self.show_ghost.get() and self._has_discrepancy():
            rx, ry, r_alt = (
                self.reported_state["x"],
                self.reported_state["y"],
                self.reported_state["altitude"],
            )
            gap = math.hypot(rx - ax, ry - ay)
            alt_gap = r_alt - a_alt
            tag = (
                f"GHOST • {r_alt:.0f}m (ΔAlt {alt_gap:+.0f}m)"
                if abs(alt_gap) > 1.0
                else f"REPORTED • Δ{gap:.1f}u"
            )
            labels.append((self.to_world(rx, ry, r_alt + 6.5), tag, "#ff6b78"))

        if self.show_ceiling.get():
            labels.append(
                (
                    (5.0, 95.0, config.UAV_MAX_ALTITUDE * Z_SCALE + 1.5),
                    f"MAX ALT {config.UAV_MAX_ALTITUDE}m",
                    "#ff6b78"
                    if self.reported_state.get("altitude", 0) > config.UAV_MAX_ALTITUDE
                    else "#7c94b0",
                )
            )

        for world_pt, text, color in labels:
            proj = self.camera.project_point(world_pt, w, h, basis_cache)
            if not proj:
                continue
            sx, sy, _ = proj
            if -40 <= sx <= w + 40 and -20 <= sy <= h + 20:
                c.create_text(
                    sx + 1, sy + 1, text=text, fill="#050b14",
                    font=("Segoe UI", 8, "bold"),
                )
                c.create_text(
                    sx, sy, text=text, fill=color,
                    font=("Segoe UI", 8, "bold"),
                )

    def _draw_hud_footer(self, c, w, h):
        # Bottom-left legend & controls hint
        c.create_rectangle(
            12, h - 54, 470, h - 10, fill="#091525", outline="#1d324a", width=1
        )
        c.create_text(
            24,
            h - 40,
            anchor="w",
            text="● UAV-01 (Actual)   ○ Ghost (Reported)   -- Nominal   □ Restricted Site",
            fill="#c7d8ea",
            font=("Segoe UI", 8, "bold"),
        )
        c.create_text(
            24,
            h - 22,
            anchor="w",
            text="Left-Drag: Orbit  •  Right-Drag / Shift-Drag: Pan  •  Scroll: Zoom",
            fill="#7b93ad",
            font=("Segoe UI", 8),
        )

        # Bottom-right live 3D status chip
        ax, ay, a_alt = (
            self.actual_state["x"],
            self.actual_state["y"],
            self.actual_state["altitude"],
        )
        rx, ry, r_alt = (
            self.reported_state["x"],
            self.reported_state["y"],
            self.reported_state["altitude"],
        )
        gap = math.hypot(rx - ax, ry - ay)
        chip_text = (
            f"CAM {self.camera.mode.upper()} | "
            f"POS ({ax:.1f},{ay:.1f}) | ALT {a_alt:.0f}/{r_alt:.0f}m | "
            f"GAP {gap:.2f}u"
        )
        box_w = min(w - 490, 440)
        if box_w >= 210:
            c.create_rectangle(
                w - box_w - 12,
                h - 40,
                w - 12,
                h - 10,
                fill="#091525",
                outline="#1d324a",
                width=1,
            )
            c.create_text(
                w - 22,
                h - 25,
                anchor="e",
                text=chip_text,
                fill="#87c9ff",
                font=("Consolas", 8, "bold"),
            )

    def _has_discrepancy(self):
        return (
            math.hypot(
                self.reported_state.get("x", 0) - self.actual_state.get("x", 0),
                self.reported_state.get("y", 0) - self.actual_state.get("y", 0),
            )
            > 0.05
            or abs(
                self.reported_state.get("altitude", 0)
                - self.actual_state.get("altitude", 0)
            )
            > 0.5
        )

    @staticmethod
    def _is_in_protected_area(x, y):
        min_x, min_y, max_x, max_y = config.PROTECTED_AREA_BOUNDS
        return min_x <= x <= max_x and min_y <= y <= max_y

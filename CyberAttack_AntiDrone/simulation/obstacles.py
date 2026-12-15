import math

import config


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
    # Central Urban Corridor (lower mid-rise so 50m flight path stays clear)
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

# (name, cx, cy, width, depth, height_m, shape)
FACILITY_STRUCTURES = (
    ("Operations Center", 78.5, 78.5, 8.0, 8.0, 29.0, "box"),
    ("Processing Hall", 79.5, 91.5, 9.5, 7.0, 18.0, "box"),
    ("Containment Silo A", 94.5, 76.0, 5.4, 5.4, 19.0, "cylinder"),
    ("Containment Silo B", 94.5, 83.0, 5.0, 5.0, 16.0, "cylinder"),
    ("Radar Tower", 73.5, 95.5, 2.8, 2.8, 33.5, "box"),
)


def _iter_obstacles(include_city=True):
    for name, cx, cy, width, depth, height_m, shape in FACILITY_STRUCTURES:
        yield name, cx, cy, width, depth, height_m, shape, True
    if include_city:
        for idx, (cx, cy, width, depth, height_m, style, *_rest) in enumerate(
            CITY_BUILDINGS, start=1
        ):
            shape = "cylinder" if style == "cylinder" else "box"
            yield f"City Building #{idx}", cx, cy, width, depth, height_m, shape, False


def _point_inside_footprint(x, y, cx, cy, width, depth, shape, margin):
    if shape == "cylinder":
        radius = min(width, depth) * 0.5 + margin
        return math.hypot(x - cx, y - cy) <= radius
    return (
        abs(x - cx) <= width * 0.5 + margin
        and abs(y - cy) <= depth * 0.5 + margin
    )


def check_obstacle_collision(x, y, altitude_m, include_city=True, margin=0.8):
    """Return (obstacle_name, obstacle_height_m) if UAV intersects a 3D structure."""
    for name, cx, cy, width, depth, height_m, shape, _is_fac in _iter_obstacles(
        include_city=include_city
    ):
        if altitude_m <= height_m and _point_inside_footprint(
            x, y, cx, cy, width, depth, shape, margin
        ):
            return name, height_m
    return None


def ground_elevation_at(x, y, include_city=True, margin=0.5):
    """Return the highest rooftop elevation directly beneath (x, y), or 0.0."""
    max_height = 0.0
    for _name, cx, cy, width, depth, height_m, shape, _is_fac in _iter_obstacles(
        include_city=include_city
    ):
        if _point_inside_footprint(x, y, cx, cy, width, depth, shape, margin):
            max_height = max(max_height, height_m)
    return max_height


def obstacle_footprints(include_city=True):
    """Return 2D bounding boxes (name, x0, y0, x1, y1, height_m, is_facility)."""
    footprints = []
    for name, cx, cy, width, depth, height_m, _shape, is_fac in _iter_obstacles(
        include_city=include_city
    ):
        footprints.append(
            (
                name,
                max(config.SAFE_BOUNDARY_MIN, cx - width * 0.5),
                max(config.SAFE_BOUNDARY_MIN, cy - depth * 0.5),
                min(config.SAFE_BOUNDARY_MAX, cx + width * 0.5),
                min(config.SAFE_BOUNDARY_MAX, cy + depth * 0.5),
                height_m,
                is_fac,
            )
        )
    return footprints

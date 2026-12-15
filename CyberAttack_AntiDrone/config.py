# ==================================
# CYBERATTACK ANTI-DRONE CONFIGURATION
# ==================================

APP_TITLE = "Offline Cyberattack-Based Anti-Drone Simulation"

SCENARIO_NAME = "Restricted Industrial Facility Approach"
SCENARIO_SCOPE = "Offline synthetic simulation only"
PROTECTED_AREA_NAME = "Simulated Restricted Industrial Facility"
PROTECTED_AREA_BOUNDS = (70, 70, 100, 100)
MISSION_SUCCESS_CRITERION = "Reach the destination by the paired baseline completion time."
MISSION_DISRUPTION_CRITERION = "Fail to reach the destination by the paired baseline completion time."
ROUTE_DEVIATION_THRESHOLD = 1.0

WINDOW_WIDTH = 1400
WINDOW_HEIGHT = 860

SIMULATION_INTERVAL = 100
SIMULATION_SPEED = 1.0

# Map boundaries
MAP_WIDTH = 100
MAP_HEIGHT = 100

# UAV initial position
UAV_START_X = 10
UAV_START_Y = 10
UAV_START_ALTITUDE = 50

# UAV flight settings
UAV_SPEED = 1.0
UAV_MAX_ALTITUDE = 120
SAFETY_POSITION_TOLERANCE = 0.02

# Mission destination
MISSION_DESTINATION_X = 90
MISSION_DESTINATION_Y = 90

# Safety boundaries
SAFE_BOUNDARY_MIN = 0
SAFE_BOUNDARY_MAX = 100

# Security detection thresholds
GPS_DEVIATION_THRESHOLD = 8
COMMUNICATION_DELAY_THRESHOLD = 3

# Logging
LOG_DIRECTORY = "logs"
LOG_FILENAME = "simulation_log.csv"

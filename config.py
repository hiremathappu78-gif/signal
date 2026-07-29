"""
Configuration & tunable constants for the Real-Time Cloud-Based
Dynamic Traffic Management System.

All thresholds below map directly to the business rules supplied by
the traffic engineering requirements. Keeping them centralized means
the signal-timing policy can be changed (e.g. during a city-wide
review) without touching any controller logic.
"""

from typing import List

# ----------------------------------------------------------------------
# Intersection topology
# ----------------------------------------------------------------------
LANES: List[str] = ["NORTH", "EAST", "SOUTH", "WEST"]
INTERSECTION_ID: str = "INTXN-MG-ROAD-001"

# ----------------------------------------------------------------------
# Signal timing policy
# ----------------------------------------------------------------------
# Safety fallback only - used when a lane's camera/AI pipeline is
# unavailable and no vehicle count can be obtained for that cycle.
DEFAULT_GREEN_TIME_SEC: int = 30

# Dynamic, density-based scaling tiers (the contract from the
# requirements doc - keep in sync with any traffic-engineering sign-off).
LOW_DENSITY_MAX: int = 9            # vehicle_count < 10
MEDIUM_DENSITY_MAX: int = 30        # 10 <= vehicle_count <= 30 ; > 30 is HIGH

GREEN_TIME_LOW_SEC: int = 20
GREEN_TIME_MEDIUM_SEC: int = 45
GREEN_TIME_HIGH_SEC: int = 75

YELLOW_TIME_SEC: int = 3
ALL_RED_CLEARANCE_SEC: int = 2

# ----------------------------------------------------------------------
# Fairness / anti-starvation
# ----------------------------------------------------------------------
MAX_WAIT_TIME_SEC: int = 180          # hard cap mandated by requirements (3 min)
STARVATION_SOFT_LIMIT_SEC: int = 150  # proactively bump priority before the hard cap

# ----------------------------------------------------------------------
# Emergency vehicle override
# ----------------------------------------------------------------------
EMERGENCY_CLASSES = {"ambulance", "fire_truck", "police"}
EMERGENCY_GREEN_TIME_SEC: int = 60

VEHICLE_CLASSES = ["motorbike", "car", "bus", "truck"]

# ----------------------------------------------------------------------
# Simulation controls
# ----------------------------------------------------------------------
# Real intersections run on wall-clock seconds (scale = 1.0). For demos
# we compress time so a multi-cycle run finishes in a few seconds.
# Logic/fairness math is independent of this - it only affects how
# long the process actually sleeps for visualization pacing.
SIMULATION_TIME_SCALE: float = 0.05
SHOW_GUI: bool = False               # set True only on a machine with a display
FRAME_WIDTH: int = 480
FRAME_HEIGHT: int = 320

# ----------------------------------------------------------------------
# Cloud analytics backend: "local" | "dynamodb" | "firestore"
# ----------------------------------------------------------------------
ANALYTICS_BACKEND: str = "local"
AWS_REGION: str = "ap-south-1"
DYNAMODB_TABLE_NAME: str = "TrafficIntersectionAnalytics"
FIRESTORE_COLLECTION: str = "traffic_analytics"

# ----------------------------------------------------------------------
# AI inference backend: "mock" | "sagemaker" | "vertex_ai"
# ----------------------------------------------------------------------
AI_BACKEND: str = "mock"
SAGEMAKER_ENDPOINT_NAME: str = "yolov8-vehicle-detector-endpoint"
VERTEX_AI_ENDPOINT_ID: str = "projects/PROJECT_ID/locations/REGION/endpoints/ENDPOINT_ID"

# ----------------------------------------------------------------------
# Traffic Violation Detection (Red-Light Running & ANPR/ALPR)
# ----------------------------------------------------------------------
VIOLATION_PROBABILITY: float = 0.03   # 3% chance of a red-light runner in a RED lane per cycle
VIOLATIONS_LOG_PATH: str = "logs/traffic_violations.jsonl"
VIOLATION_IMAGES_DIR: str = "logs/violations"
HELMET_VIOLATION_PROBABILITY: float = 0.55  # 55% chance a motorbike runner has NO helmet

# ----------------------------------------------------------------------
# Helmet Violation Detection (standalone motorbike scan)
# ----------------------------------------------------------------------
# Master switch — set False to disable the dedicated helmet scan entirely.
HELMET_DETECTION_ENABLED: bool = True

# When True, helmet scans run on all lanes every cycle (including GREEN
# lanes with flowing traffic). When False, only motorbikes that also run
# a red light are inspected for helmets.
HELMET_SCAN_ALL_LANES: bool = True

# Probability that any randomly sampled moving motorbike is helmetless.
# Independent of the red-light runner probability above.
STANDALONE_HELMET_VIOLATION_PROBABILITY: float = 0.35

# Minimum mock-model confidence to record a no-helmet violation.
HELMET_CONFIDENCE_THRESHOLD: float = 0.70

# Separate storage so helmet evidence doesn't mix with red-light records.
HELMET_VIOLATIONS_LOG_PATH: str = "logs/helmet_violations.jsonl"
HELMET_VIOLATION_IMAGES_DIR: str = "logs/helmet_violations"

# Production: SageMaker endpoint for a dedicated helmet-detection model.
SAGEMAKER_HELMET_ENDPOINT_NAME: str = "yolov8-helmet-detector-endpoint"

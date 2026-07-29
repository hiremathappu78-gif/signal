"""
Synthetic camera feed generator + intersection dashboard renderer.

Stands in for 4 RTSP/IP camera streams so the whole pipeline can be
exercised without real hardware. To point this at real cameras in
production, replace `CameraFeedSimulator.get_frame()` with a class
that wraps `cv2.VideoCapture(rtsp_url)` and returns `cap.read()[1]` -
every other module is agnostic to where frames come from.
"""

from __future__ import annotations

import random
import time
from typing import Dict

import cv2
import numpy as np

import config

ROAD_COLOR = (45, 45, 45)
LANE_MARKING_COLOR = (200, 200, 200)

# Plausible vehicle body colors (BGR) - deliberately distinct from the road.
VEHICLE_COLORS = [
    (180, 130, 70),    # steel blue
    (210, 210, 210),   # white / silver
    (30, 30, 30),      # black
    (60, 150, 60),     # green
    (140, 140, 200),   # light maroon
]
EMERGENCY_COLOR = (20, 20, 230)  # saturated red - see vehicle_detection._is_red_dominant


class CameraFeedSimulator:
    """
    Generates one synthetic frame per lane per call, with a randomized
    vehicle count so the detector has something real to find.

    Swap this class for an RTSP/`cv2.VideoCapture` reader to point at
    genuine camera hardware - the rest of the system never changes.
    """

    def __init__(self, width: int = config.FRAME_WIDTH, height: int = config.FRAME_HEIGHT,
                 max_vehicles: int = 45, emergency_probability: float = 0.06):
        self.width = width
        self.height = height
        self.max_vehicles = max_vehicles
        self.emergency_probability = emergency_probability

    def get_frame(self, lane_id: str) -> np.ndarray:
        frame = np.full((self.height, self.width, 3), ROAD_COLOR, dtype=np.uint8)
        self._draw_lane_markings(frame)

        vehicle_count = random.randint(0, self.max_vehicles)
        for _ in range(vehicle_count):
            self._draw_vehicle(frame, emergency=False)

        if random.random() < self.emergency_probability:
            self._draw_vehicle(frame, emergency=True)

        return frame

    def _draw_lane_markings(self, frame: np.ndarray) -> None:
        for x in range(0, self.width, 40):
            cv2.line(frame, (x, self.height // 2), (x + 20, self.height // 2),
                      LANE_MARKING_COLOR, 1)

    def _draw_vehicle(self, frame: np.ndarray, emergency: bool) -> None:
        if emergency:
            w, h = random.randint(28, 34), random.randint(16, 20)
            color = EMERGENCY_COLOR
        else:
            size_class = random.choices(
                ["motorbike", "car", "bus", "truck"], weights=[0.25, 0.5, 0.15, 0.10]
            )[0]
            dims = {
                "motorbike": (10, 8),
                "car": (22, 14),
                "bus": (34, 16),
                "truck": (40, 18),
            }[size_class]
            w = random.randint(dims[0] - 2, dims[0] + 2)
            h = random.randint(dims[1] - 2, dims[1] + 2)
            color = random.choice(VEHICLE_COLORS)

        x = random.randint(0, max(0, self.width - w))
        y = random.randint(0, max(0, self.height - h))
        cv2.rectangle(frame, (x, y), (x + w, y + h), color, thickness=-1)


# ---------------------------------------------------------------------------
# Dashboard rendering: widescreen top-down view with dynamic sidebar metrics
# ---------------------------------------------------------------------------
SIGNAL_COLORS = {
    "RED": (30, 30, 220),      # Vivid Red (BGR)
    "YELLOW": (20, 190, 240),  # Amber/Yellow
    "GREEN": (50, 200, 50),    # Emerald Green
}

VEHICLE_CLASS_DIMS = {
    "car": (16, 26),
    "motorbike": (10, 14),
    "bus": (18, 40),
    "truck": (20, 45)
}


def draw_glowing_circle(canvas: np.ndarray, center: tuple, radius: int, color: tuple, active: bool) -> None:
    if active:
        # Glow ring
        cv2.circle(canvas, center, radius + 4, color, 2, cv2.LINE_AA)
        # Main filled light
        cv2.circle(canvas, center, radius, color, -1, cv2.LINE_AA)
        # Inner white intensity core
        cv2.circle(canvas, center, radius // 2 - 1, (255, 255, 255), -1, cv2.LINE_AA)
    else:
        # Dim/dark state
        dim_color = (int(color[0] * 0.2), int(color[1] * 0.2), int(color[2] * 0.2))
        cv2.circle(canvas, center, radius, dim_color, -1, cv2.LINE_AA)
        cv2.circle(canvas, center, radius, (40, 40, 40), 1, cv2.LINE_AA)


def render_dashboard(lane_states: Dict[str, dict], current_phase: Dict[str, str] = None,
                     canvas_size: int = 760) -> np.ndarray:
    """
    Renders a widescreen 1200x800 dashboard with a modern dark gradient theme,
    clear three-panel layout, visual vehicle queuing, and anti-starvation timers.

    lane_states: { "NORTH": {"signal": "GREEN", "count": 12, "time_left": 18,
                              "emergency": False, "counts_by_class": {...}, "wait_time": 45}, ... }
    current_phase: {"lane": "NORTH", "reason": "DENSITY_BASED",
                    "intersection_id": "INTXN-MG-ROAD-001", "green_time": 45, "sim_clock": 120.0}
    """
    # 1. Initialize Canvas and Draw Premium Dark Background Gradient
    width, height = 1200, 800
    canvas = np.zeros((height, width, 3), dtype=np.uint8)
    
    # Smooth vertical gradient (Slate Dark Blue to Charcoal Black)
    color_top = np.array((35, 28, 22), dtype=np.uint8)     # BGR
    color_bottom = np.array((18, 14, 10), dtype=np.uint8)   # BGR
    for y in range(height):
        r = y / (height - 1)
        canvas[y, :, :] = (color_top * (1 - r) + color_bottom * r).astype(np.uint8)

    # 2. Draw Side Panel Backdrops (Glassmorphism Effect with rounded/clean borders)
    # Left Control Panel Card
    cv2.rectangle(canvas, (15, 20), (305, 780), (45, 36, 28), -1)
    cv2.rectangle(canvas, (15, 20), (305, 780), (75, 60, 48), 1, cv2.LINE_AA)

    # Right Lane Stats Panel Card
    cv2.rectangle(canvas, (895, 20), (1185, 780), (45, 36, 28), -1)
    cv2.rectangle(canvas, (895, 20), (1185, 780), (75, 60, 48), 1, cv2.LINE_AA)

    # 3. Draw Center Intersection Visualization
    center_x = 600
    center_y = 400
    road_w = 200
    half_w = road_w // 2

    # Asphalt Roads (Fill vertical and horizontal lanes)
    asphalt_color = (38, 33, 30)  # BGR
    cv2.rectangle(canvas, (center_x - half_w, 0), (center_x + half_w, height), asphalt_color, -1)
    cv2.rectangle(canvas, (320, center_y - half_w), (880, center_y + half_w), asphalt_color, -1)

    # Intersection Box (Center Area)
    cv2.rectangle(canvas, (center_x - half_w, center_y - half_w), (center_x + half_w, center_y + half_w), (44, 38, 34), -1)

    # Shoulder line markings (Solid Light Gray)
    shoulder_color = (130, 130, 130)
    # Vertical road shoulders
    cv2.line(canvas, (center_x - half_w, 0), (center_x - half_w, center_y - half_w), shoulder_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x + half_w, 0), (center_x + half_w, center_y - half_w), shoulder_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x - half_w, center_y + half_w), (center_x - half_w, height), shoulder_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x + half_w, center_y + half_w), (center_x + half_w, height), shoulder_color, 2, cv2.LINE_AA)
    # Horizontal road shoulders
    cv2.line(canvas, (320, center_y - half_w), (center_x - half_w, center_y - half_w), shoulder_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (320, center_y + half_w), (center_x - half_w, center_y + half_w), shoulder_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x + half_w, center_y - half_w), (880, center_y - half_w), shoulder_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x + half_w, center_y + half_w), (880, center_y + half_w), shoulder_color, 2, cv2.LINE_AA)

    # Double Yellow Center Lines (Separating directions)
    yellow_color = (0, 190, 245)
    # Vertical center lines
    cv2.line(canvas, (center_x - 3, 0), (center_x - 3, center_y - half_w), yellow_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x + 3, 0), (center_x + 3, center_y - half_w), yellow_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x - 3, center_y + half_w), (center_x - 3, height), yellow_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x + 3, center_y + half_w), (center_x + 3, height), yellow_color, 2, cv2.LINE_AA)
    # Horizontal center lines
    cv2.line(canvas, (320, center_y - 3), (center_x - half_w, center_y - 3), yellow_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (320, center_y + 3), (center_x - half_w, center_y + 3), yellow_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x + half_w, center_y - 3), (880, center_y - 3), yellow_color, 2, cv2.LINE_AA)
    cv2.line(canvas, (center_x + half_w, center_y + 3), (880, center_y + 3), yellow_color, 2, cv2.LINE_AA)

    # Stop lines (Solid White)
    stop_color = (220, 220, 220)
    cv2.line(canvas, (center_x - half_w, center_y - half_w), (center_x, center_y - half_w), stop_color, 3, cv2.LINE_AA)  # North incoming stop line
    cv2.line(canvas, (center_x, center_y + half_w), (center_x + half_w, center_y + half_w), stop_color, 3, cv2.LINE_AA)  # South incoming stop line
    cv2.line(canvas, (center_x - half_w, center_y), (center_x - half_w, center_y + half_w), stop_color, 3, cv2.LINE_AA)  # West incoming stop line
    cv2.line(canvas, (center_x + half_w, center_y - half_w), (center_x + half_w, center_y), stop_color, 3, cv2.LINE_AA)  # East incoming stop line

    # Pedestrian Crosswalks (Zebra Stripes)
    def draw_crosswalk(x1, y1, x2, y2, vertical=True):
        crosswalk_stripes = 6
        step = (x2 - x1) // crosswalk_stripes if not vertical else (y2 - y1) // crosswalk_stripes
        for i in range(crosswalk_stripes):
            if i % 2 == 0:
                continue
            if vertical:
                cv2.rectangle(canvas, (x1, y1 + i * step), (x2, y1 + (i + 1) * step), (180, 180, 180), -1)
            else:
                cv2.rectangle(canvas, (x1 + i * step, y1), (x1 + (i + 1) * step, y2), (180, 180, 180), -1)

    # Crosswalks outside the stop lines
    draw_crosswalk(center_x - half_w, center_y - half_w - 25, center_x + half_w, center_y - half_w - 10, vertical=False) # North
    draw_crosswalk(center_x - half_w, center_y + half_w + 10, center_x + half_w, center_y + half_w + 25, vertical=False) # South
    draw_crosswalk(center_x - half_w - 25, center_y - half_w, center_x - half_w - 10, center_y + half_w, vertical=True)  # West
    draw_crosswalk(center_x + half_w + 10, center_y - half_w, center_x + half_w + 25, center_y + half_w, vertical=True)  # East

    # Road Direction Labels
    cv2.putText(canvas, "NORTH", (center_x - 32, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 190), 1, cv2.LINE_AA)
    cv2.putText(canvas, "SOUTH", (center_x - 32, height - 30), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 190), 1, cv2.LINE_AA)
    cv2.putText(canvas, "WEST", (340, center_y - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 190), 1, cv2.LINE_AA)
    cv2.putText(canvas, "EAST", (820, center_y - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 190), 1, cv2.LINE_AA)

    # 4. Render Sidebar panels text and metrics
    # --- LEFT PANEL: CONTROL CENTER ---
    header_color = (255, 255, 255)
    accent_gold = (20, 190, 240)
    text_gray = (180, 180, 190)

    # Title Banner with gear-like graphic
    cv2.circle(canvas, (45, 50), 12, accent_gold, 2, cv2.LINE_AA)
    cv2.circle(canvas, (45, 50), 6, (255, 255, 255), -1)
    cv2.putText(canvas, "AI TRAFFIC MANAGER", (70, 48), cv2.FONT_HERSHEY_DUPLEX, 0.70, header_color, 2, cv2.LINE_AA)
    cv2.putText(canvas, "DYNAMIC CONTROLLER SIM", (70, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.45, text_gray, 1, cv2.LINE_AA)
    cv2.line(canvas, (30, 85), (290, 85), (75, 60, 48), 1)

    # System Status Stats
    status_y = 120
    cv2.putText(canvas, "SYSTEM METRICS", (30, status_y), cv2.FONT_HERSHEY_DUPLEX, 0.50, text_gray, 1, cv2.LINE_AA)
    cv2.putText(canvas, f"Intersection: {current_phase.get('intersection_id', 'INTXN-001') if current_phase else 'INTXN-001'}", (30, status_y + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 235), 1, cv2.LINE_AA)
    
    sim_clock_val = current_phase.get("sim_clock", 0.0) if current_phase else 0.0
    cv2.putText(canvas, f"Logical Clock: {int(sim_clock_val)}s", (30, status_y + 55), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 235), 1, cv2.LINE_AA)
    cv2.putText(canvas, f"Speed Factor: {config.SIMULATION_TIME_SCALE}x", (30, status_y + 80), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 235), 1, cv2.LINE_AA)
    cv2.line(canvas, (30, status_y + 105), (290, status_y + 105), (75, 60, 48), 1)

    # Active Decision Reason Log
    decision_y = status_y + 130
    cv2.putText(canvas, "CONTROLLER DECISION", (30, decision_y), cv2.FONT_HERSHEY_DUPLEX, 0.50, text_gray, 1, cv2.LINE_AA)
    
    if current_phase:
        active_lane = current_phase.get("lane", "NORTH")
        reason = current_phase.get("reason", "DENSITY_BASED")
        green_time = current_phase.get("green_time", 30)
        time_left = lane_states.get(active_lane, {}).get("time_left", 0)

        cv2.putText(canvas, f"Active Lane: {active_lane}", (30, decision_y + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.60, SIGNAL_COLORS.get("GREEN"), 2, cv2.LINE_AA)
        cv2.putText(canvas, f"Trigger: {reason}", (30, decision_y + 55), cv2.FONT_HERSHEY_SIMPLEX, 0.55, accent_gold, 1, cv2.LINE_AA)
        cv2.putText(canvas, f"Allocated Green: {green_time}s", (30, decision_y + 80), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 235), 1, cv2.LINE_AA)

        # Multi-line wrapped description explanation
        desc_lines = []
        if reason == "EMERGENCY_OVERRIDE":
            desc_lines = [
                "EMERGENCY INTRUSION! Priority safety",
                "override triggered. Signal forced to green",
                "to clear lane queue instantly."
            ]
        elif reason == "FAIRNESS_GUARD":
            desc_lines = [
                "ANTI-STARVATION PROTOCOL! A lane",
                "approached the starvation limit. Normal",
                "density rotation bypassed for fairness."
            ]
        else: # DENSITY_BASED
            desc_lines = [
                "DYNAMIC DENSITY SCALE: Served next",
                "lane in round robin. Green duration",
                "scaled proportionally to queue size."
            ]

        for idx, line in enumerate(desc_lines):
            cv2.putText(canvas, line, (30, decision_y + 115 + idx * 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (200, 200, 205), 1, cv2.LINE_AA)
    
    cv2.line(canvas, (30, decision_y + 200), (290, decision_y + 200), (75, 60, 48), 1)

    # Backend Integration Info
    backend_y = decision_y + 225
    cv2.putText(canvas, "INFRASTRUCTURE STATUS", (30, backend_y), cv2.FONT_HERSHEY_DUPLEX, 0.50, text_gray, 1, cv2.LINE_AA)
    
    ai_status = f"AI Engine: {config.AI_BACKEND.upper()}"
    db_status = f"Database: {config.ANALYTICS_BACKEND.upper()}"
    cv2.putText(canvas, ai_status, (30, backend_y + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (230, 230, 235), 1, cv2.LINE_AA)
    cv2.putText(canvas, db_status, (30, backend_y + 52), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (230, 230, 235), 1, cv2.LINE_AA)

    # Glowing Uplink indicator
    cv2.circle(canvas, (42, backend_y + 80), 6, (50, 220, 50), -1, cv2.LINE_AA)
    cv2.circle(canvas, (42, backend_y + 80), 9, (50, 220, 50), 1, cv2.LINE_AA)
    cv2.putText(canvas, "Analytics Link: ONLINE", (60, backend_y + 85), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (220, 220, 225), 1, cv2.LINE_AA)

    # Recent violations log inside left sidebar (space from y=590 to 735)
    violations_y = backend_y + 128
    cv2.line(canvas, (30, violations_y - 20), (290, violations_y - 20), (75, 60, 48), 1)
    cv2.putText(canvas, "RECENT VIOLATIONS LOG", (30, violations_y), cv2.FONT_HERSHEY_DUPLEX, 0.50, text_gray, 1, cv2.LINE_AA)
    
    recent_violations = current_phase.get("recent_violations", []) if current_phase else []
    active_violation = current_phase.get("active_violation", None) if current_phase else None

    if recent_violations:
        for idx, viol in enumerate(recent_violations[:3]):
            v_lane = viol.get("lane_id", "")
            v_plate = viol.get("license_plate", "")
            v_class = viol.get("vehicle_class", "").upper()
            v_time = viol.get("timestamp", "").split("T")[-1][:5]  # Get HH:MM
            # Display: Index. Time | LanePrefix | Plate (ClassPrefix)
            cv2.putText(canvas, f"{idx+1}. {v_time} | {v_lane[:3]} | {v_plate} ({v_class[:4]})",
                        (30, violations_y + 28 + idx * 22), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (100, 100, 245), 1, cv2.LINE_AA)
    else:
        cv2.putText(canvas, "No violations recorded.", (30, violations_y + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (140, 140, 140), 1, cv2.LINE_AA)

    # ------ HELMET SCAN LOG (below recent violations, left panel) --------
    helmet_log_y = violations_y + 98
    cv2.line(canvas, (30, helmet_log_y - 8), (290, helmet_log_y - 8), (75, 60, 48), 1)
    # Section header with orange accent
    cv2.putText(canvas, "HELMET SCAN LOG", (30, helmet_log_y + 8),
                cv2.FONT_HERSHEY_DUPLEX, 0.50, (20, 140, 255), 1, cv2.LINE_AA)

    recent_helmet_violations = current_phase.get("recent_helmet_violations", []) if current_phase else []
    if recent_helmet_violations:
        for idx, hv in enumerate(recent_helmet_violations[:2]):
            hv_lane = hv.get("lane_id", "")
            hv_plate = hv.get("license_plate", "")
            hv_time = hv.get("timestamp", "").split("T")[-1][:5]
            hv_conf = int(hv.get("confidence", 0) * 100)
            cv2.putText(
                canvas,
                f"{idx+1}. {hv_time} {hv_lane[:3]} {hv_plate} ({hv_conf}%)",
                (30, helmet_log_y + 28 + idx * 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.40, (30, 140, 255), 1, cv2.LINE_AA,
            )
    else:
        cv2.putText(canvas, "No helmet violations.", (30, helmet_log_y + 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (140, 140, 140), 1, cv2.LINE_AA)

    # Bottom helper status instructions
    cv2.putText(canvas, "Green=Go, Yellow=Prepare, Red=Stop", (30, 745), cv2.FONT_HERSHEY_SIMPLEX, 0.45, text_gray, 1, cv2.LINE_AA)
    cv2.putText(canvas, "Simulation run saved to project directory.", (30, 762), cv2.FONT_HERSHEY_SIMPLEX, 0.40, text_gray, 1, cv2.LINE_AA)

    # --- RIGHT PANEL: LANE METRICS & CARDS ---
    lane_order = ["NORTH", "EAST", "SOUTH", "WEST"]
    card_spacing = 175
    start_card_y = 40

    for idx, lane in enumerate(lane_order):
        state = lane_states.get(lane, {})
        signal = state.get("signal", "RED")
        count = state.get("count", 0)
        time_left = state.get("time_left", 0)
        has_emergency = state.get("emergency", False)
        wait_time = state.get("wait_time", 0.0)

        card_x = 910
        card_y = start_card_y + idx * card_spacing
        card_w, card_h = 260, 155

        # Render Card Background (light highlight if active)
        active_lane_bool = (current_phase and current_phase.get("lane") == lane)
        card_fill = (48, 54, 40) if active_lane_bool else (36, 28, 22)
        cv2.rectangle(canvas, (card_x, card_y), (card_x + card_w, card_y + card_h), card_fill, -1)
        
        # Border matching signal state
        border_color = SIGNAL_COLORS.get(signal, (50, 50, 220))
        cv2.rectangle(canvas, (card_x, card_y), (card_x + card_w, card_y + card_h), border_color, 2 if active_lane_bool else 1, cv2.LINE_AA)

        # Header: Lane ID and Signal Badge
        cv2.putText(canvas, f"{lane} LANE", (card_x + 15, card_y + 30), cv2.FONT_HERSHEY_DUPLEX, 0.65, (255, 255, 255), 1, cv2.LINE_AA)
        
        # Draw Mini traffic light state indicator
        circle_x = card_x + card_w - 25
        circle_y = card_y + 24
        draw_glowing_circle(canvas, (circle_x, circle_y), 8, border_color, True)
        
        # Vehicle count stats
        cv2.putText(canvas, f"Queue Count: {count}", (card_x + 15, card_y + 58), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (230, 230, 235), 1, cv2.LINE_AA)

        # Vehicle Breakdown Subtitle
        counts_by_class = state.get("counts_by_class", {})
        if counts_by_class:
            breakdown_str = f"C:{counts_by_class.get('car', 0)} M:{counts_by_class.get('motorbike', 0)} T:{counts_by_class.get('truck', 0)} B:{counts_by_class.get('bus', 0)}"
        else:
            # Estimate breakdown based on total count
            breakdown_str = f"Cars: {int(count * 0.6)} | Others: {count - int(count * 0.6)}"
        cv2.putText(canvas, breakdown_str, (card_x + 15, card_y + 78), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (180, 180, 190), 1, cv2.LINE_AA)

        # Starvation Wait Time Bar
        cv2.putText(canvas, f"Wait Time: {int(wait_time)}s", (card_x + 15, card_y + 104), cv2.FONT_HERSHEY_SIMPLEX, 0.45, text_gray, 1, cv2.LINE_AA)
        bar_x = card_x + 15
        bar_y = card_y + 114
        bar_w, bar_h = 230, 8
        
        # Outer gray frame
        cv2.rectangle(canvas, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (50, 50, 50), -1)
        
        # Determine bar fill width (capped at soft limit = 150s)
        fill_ratio = min(wait_time / 150.0, 1.0)
        fill_w = int(bar_w * fill_ratio)
        
        # Bar color turns yellow/red when wait time is critical
        if wait_time >= 130:
            bar_color = (30, 30, 220)       # Red
        elif wait_time >= 90:
            bar_color = (20, 190, 240)      # Amber/Yellow
        else:
            bar_color = (220, 180, 50)      # Blue/Cyan

        if fill_w > 0:
            cv2.rectangle(canvas, (bar_x, bar_y), (bar_x + fill_w, bar_y + bar_h), bar_color, -1)

        # Alert Badge for emergencies or high starvation wait
        if has_emergency:
            cv2.rectangle(canvas, (card_x + 15, card_y + 130), (card_x + card_w - 15, card_y + 148), (30, 30, 220), -1)
            cv2.putText(canvas, "🚨 EMERGENCY VEHICLE", (card_x + 38, card_y + 144), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (255, 255, 255), 1, cv2.LINE_AA)
        elif wait_time >= 150:
            cv2.rectangle(canvas, (card_x + 15, card_y + 130), (card_x + card_w - 15, card_y + 148), (20, 190, 240), -1)
            cv2.putText(canvas, "⚠️ CRITICAL STARVATION", (card_x + 38, card_y + 144), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (0, 0, 0), 1, cv2.LINE_AA)
        else:
            # Helmet stats row — motorbike helmet breakdown
            helmet_stats = state.get("helmet_stats", {"ok": 0, "no_helmet": 0})
            h_ok = helmet_stats.get("ok", 0)
            h_bad = helmet_stats.get("no_helmet", 0)
            m_count = counts_by_class.get("motorbike", 0) if counts_by_class else 0
            if m_count > 0:
                helmet_str = f"Bikes:{m_count}  Helmet:{h_ok}\u2713 / {h_bad}\u2717"
                badge_color = (0, 60, 200) if h_bad > 0 else (0, 100, 30)
                cv2.rectangle(canvas, (card_x + 15, card_y + 130), (card_x + card_w - 15, card_y + 148), badge_color, -1)
                cv2.putText(canvas, helmet_str, (card_x + 18, card_y + 144),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)

    # 5. Render Active Traffic Signals and Vehicles at the Intersection
    # Signal configurations: (vertical layout vs horizontal box)
    # North signal (vertical light box on left side of incoming road at stop line y=300)
    ns_active = current_phase.get("lane") == "NORTH" if current_phase else False
    ns_signal = lane_states.get("NORTH", {}).get("signal", "RED")
    ns_box_x, ns_box_y = center_x - half_w - 35, center_y - half_w - 75
    cv2.rectangle(canvas, (ns_box_x, ns_box_y), (ns_box_x + 24, ns_box_y + 65), (20, 20, 20), -1)
    cv2.rectangle(canvas, (ns_box_x, ns_box_y), (ns_box_x + 24, ns_box_y + 65), (70, 70, 70), 1, cv2.LINE_AA)
    draw_glowing_circle(canvas, (ns_box_x + 12, ns_box_y + 13), 6, SIGNAL_COLORS.get("RED"), ns_signal == "RED")
    draw_glowing_circle(canvas, (ns_box_x + 12, ns_box_y + 32), 6, SIGNAL_COLORS.get("YELLOW"), ns_signal == "YELLOW")
    draw_glowing_circle(canvas, (ns_box_x + 12, ns_box_y + 51), 6, SIGNAL_COLORS.get("GREEN"), ns_signal == "GREEN")
    if ns_active:
        cv2.putText(canvas, f"{time_left}s", (ns_box_x - 30, ns_box_y + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.50, SIGNAL_COLORS.get("GREEN"), 1, cv2.LINE_AA)

    # South signal (vertical light box on right side of incoming road at stop line y=500)
    ss_active = current_phase.get("lane") == "SOUTH" if current_phase else False
    ss_signal = lane_states.get("SOUTH", {}).get("signal", "RED")
    ss_box_x, ss_box_y = center_x + half_w + 11, center_y + half_w + 10
    cv2.rectangle(canvas, (ss_box_x, ss_box_y), (ss_box_x + 24, ss_box_y + 65), (20, 20, 20), -1)
    cv2.rectangle(canvas, (ss_box_x, ss_box_y), (ss_box_x + 24, ss_box_y + 65), (70, 70, 70), 1, cv2.LINE_AA)
    draw_glowing_circle(canvas, (ss_box_x + 12, ss_box_y + 13), 6, SIGNAL_COLORS.get("RED"), ss_signal == "RED")
    draw_glowing_circle(canvas, (ss_box_x + 12, ss_box_y + 32), 6, SIGNAL_COLORS.get("YELLOW"), ss_signal == "YELLOW")
    draw_glowing_circle(canvas, (ss_box_x + 12, ss_box_y + 51), 6, SIGNAL_COLORS.get("GREEN"), ss_signal == "GREEN")
    if ss_active:
        cv2.putText(canvas, f"{time_left}s", (ss_box_x + 32, ss_box_y + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.50, SIGNAL_COLORS.get("GREEN"), 1, cv2.LINE_AA)

    # West signal (horizontal box on bottom side of incoming road at stop line x=500)
    ws_active = current_phase.get("lane") == "WEST" if current_phase else False
    ws_signal = lane_states.get("WEST", {}).get("signal", "RED")
    ws_box_x, ws_box_y = center_x - half_w - 75, center_y + half_w + 11
    cv2.rectangle(canvas, (ws_box_x, ws_box_y), (ws_box_x + 65, ws_box_y + 24), (20, 20, 20), -1)
    cv2.rectangle(canvas, (ws_box_x, ws_box_y), (ws_box_x + 65, ws_box_y + 24), (70, 70, 70), 1, cv2.LINE_AA)
    draw_glowing_circle(canvas, (ws_box_x + 13, ws_box_y + 12), 6, SIGNAL_COLORS.get("RED"), ws_signal == "RED")
    draw_glowing_circle(canvas, (ws_box_x + 32, ws_box_y + 12), 6, SIGNAL_COLORS.get("YELLOW"), ws_signal == "YELLOW")
    draw_glowing_circle(canvas, (ws_box_x + 51, ws_box_y + 12), 6, SIGNAL_COLORS.get("GREEN"), ws_signal == "GREEN")
    if ws_active:
        cv2.putText(canvas, f"{time_left}s", (ws_box_x + 18, ws_box_y + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.50, SIGNAL_COLORS.get("GREEN"), 1, cv2.LINE_AA)

    # East signal (horizontal box on top side of incoming road at stop line x=700)
    es_active = current_phase.get("lane") == "EAST" if current_phase else False
    es_signal = lane_states.get("EAST", {}).get("signal", "RED")
    es_box_x, es_box_y = center_x + half_w + 10, center_y - half_w - 35
    cv2.rectangle(canvas, (es_box_x, es_box_y), (es_box_x + 65, es_box_y + 24), (20, 20, 20), -1)
    cv2.rectangle(canvas, (es_box_x, es_box_y), (es_box_x + 65, es_box_y + 24), (70, 70, 70), 1, cv2.LINE_AA)
    draw_glowing_circle(canvas, (es_box_x + 13, es_box_y + 12), 6, SIGNAL_COLORS.get("RED"), es_signal == "RED")
    draw_glowing_circle(canvas, (es_box_x + 32, es_box_y + 12), 6, SIGNAL_COLORS.get("YELLOW"), es_signal == "YELLOW")
    draw_glowing_circle(canvas, (es_box_x + 51, es_box_y + 12), 6, SIGNAL_COLORS.get("GREEN"), es_signal == "GREEN")
    if es_active:
        cv2.putText(canvas, f"{time_left}s", (es_box_x + 18, es_box_y - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.50, SIGNAL_COLORS.get("GREEN"), 1, cv2.LINE_AA)

    # 6. Draw Vehicles dynamically in queues approaching the stop lines
    vehicle_palettes = [
        (180, 130, 70),    # Steel blue
        (220, 220, 220),   # White/Silver
        (55, 55, 55),      # Charcoal/Black
        (60, 150, 60),     # Emerald green
        (45, 115, 210),    # Sunset Orange
    ]

    def get_vehicles(state: dict) -> list:
        veh_list = []
        has_em = state.get("emergency", False)
        classes = state.get("counts_by_class", {})
        
        if classes:
            for c_name, count_val in classes.items():
                for _ in range(count_val):
                    veh_list.append({"class": c_name, "emergency": False})
        else:
            # Fallback if class counts aren't supplied
            cnt = state.get("count", 0)
            weights = [0.55, 0.20, 0.15, 0.10]
            for _ in range(cnt):
                c_name = random.choices(["car", "motorbike", "bus", "truck"], weights=weights)[0]
                veh_list.append({"class": c_name, "emergency": False})
        
        # Shuffle normal vehicles to interleave sizes
        random.shuffle(veh_list)
        # If emergency detected, make sure one emergency vehicle sits right at the front of the queue
        if has_em:
            veh_list.insert(0, {"class": "car", "emergency": True})
            
        return veh_list

    # --- Draw North Queue (heading South, x in [500, 600], stop line at y=300) ---
    north_veh = get_vehicles(lane_states.get("NORTH", {}))
    ny_curr = 270 # Start behind the stop line and crosswalk
    n_lane_x = center_x - 50 # Middle of Southbound lane

    for veh in north_veh:
        cls = veh["class"]
        w, l = VEHICLE_CLASS_DIMS.get(cls, (16, 26))
        
        # Ensure we stay on canvas
        if ny_curr - l < 10:
            break
            
        color = (30, 30, 220) if veh["emergency"] else random.choice(vehicle_palettes)
        # Draw vehicle body rectangle
        cv2.rectangle(canvas, (n_lane_x - w // 2, ny_curr - l), (n_lane_x + w // 2, ny_curr), color, -1)
        cv2.rectangle(canvas, (n_lane_x - w // 2, ny_curr - l), (n_lane_x + w // 2, ny_curr), (200, 200, 200) if veh["emergency"] else (10, 10, 10), 1, cv2.LINE_AA)
        
        # Siren flashing light bar for emergency vehicles
        if veh["emergency"]:
            # Alternate flashing colors using system time
            flash = int(time.time() * 8) % 2
            siren_color = (255, 50, 50) if flash == 0 else (50, 50, 255)
            cv2.circle(canvas, (n_lane_x, ny_curr - l // 2), 3, siren_color, -1, cv2.LINE_AA)
            cv2.circle(canvas, (n_lane_x, ny_curr - l // 2), 5, siren_color, 1, cv2.LINE_AA)

        ny_curr -= (l + 6) # Move up for next vehicle

    # --- Draw South Queue (heading North, x in [600, 700], stop line at y=500) ---
    south_veh = get_vehicles(lane_states.get("SOUTH", {}))
    sy_curr = 530 # Start behind stop line and crosswalk
    s_lane_x = center_x + 50 # Middle of Northbound lane

    for veh in south_veh:
        cls = veh["class"]
        w, l = VEHICLE_CLASS_DIMS.get(cls, (16, 26))
        
        if sy_curr + l > height - 10:
            break
            
        color = (30, 30, 220) if veh["emergency"] else random.choice(vehicle_palettes)
        cv2.rectangle(canvas, (s_lane_x - w // 2, sy_curr), (s_lane_x + w // 2, sy_curr + l), color, -1)
        cv2.rectangle(canvas, (s_lane_x - w // 2, sy_curr), (s_lane_x + w // 2, sy_curr + l), (200, 200, 200) if veh["emergency"] else (10, 10, 10), 1, cv2.LINE_AA)
        
        if veh["emergency"]:
            flash = int(time.time() * 8) % 2
            siren_color = (255, 50, 50) if flash == 1 else (50, 50, 255)
            cv2.circle(canvas, (s_lane_x, sy_curr + l // 2), 3, siren_color, -1, cv2.LINE_AA)
            cv2.circle(canvas, (s_lane_x, sy_curr + l // 2), 5, siren_color, 1, cv2.LINE_AA)

        sy_curr += (l + 6) # Move down for next vehicle

    # --- Draw West Queue (heading East, y in [400, 500], stop line at x=500) ---
    west_veh = get_vehicles(lane_states.get("WEST", {}))
    wx_curr = 470 # Start behind stop line and crosswalk
    w_lane_y = center_y + 50 # Middle of Eastbound lane

    for veh in west_veh:
        cls = veh["class"]
        # Note: Swap width and length dimensions because vehicles are horizontal
        w, l = VEHICLE_CLASS_DIMS.get(cls, (16, 26))
        
        if wx_curr - l < 330:
            break
            
        color = (30, 30, 220) if veh["emergency"] else random.choice(vehicle_palettes)
        cv2.rectangle(canvas, (wx_curr - l, w_lane_y - w // 2), (wx_curr, w_lane_y + w // 2), color, -1)
        cv2.rectangle(canvas, (wx_curr - l, w_lane_y - w // 2), (wx_curr, w_lane_y + w // 2), (200, 200, 200) if veh["emergency"] else (10, 10, 10), 1, cv2.LINE_AA)
        
        if veh["emergency"]:
            flash = int(time.time() * 8) % 2
            siren_color = (255, 50, 50) if flash == 0 else (50, 50, 255)
            cv2.circle(canvas, (wx_curr - l // 2, w_lane_y), 3, siren_color, -1, cv2.LINE_AA)
            cv2.circle(canvas, (wx_curr - l // 2, w_lane_y), 5, siren_color, 1, cv2.LINE_AA)

        wx_curr -= (l + 6) # Move left for next vehicle

    # --- Draw East Queue (heading West, y in [300, 400], stop line at x=700) ---
    east_veh = get_vehicles(lane_states.get("EAST", {}))
    ex_curr = 730 # Start behind stop line and crosswalk
    e_lane_y = center_y - 50 # Middle of Westbound lane

    for veh in east_veh:
        cls = veh["class"]
        w, l = VEHICLE_CLASS_DIMS.get(cls, (16, 26))
        
        if ex_curr + l > 870:
            break
            
        color = (30, 30, 220) if veh["emergency"] else random.choice(vehicle_palettes)
        cv2.rectangle(canvas, (ex_curr, e_lane_y - w // 2), (ex_curr + l, e_lane_y + w // 2), color, -1)
        cv2.rectangle(canvas, (ex_curr, e_lane_y - w // 2), (ex_curr + l, e_lane_y + w // 2), (200, 200, 200) if veh["emergency"] else (10, 10, 10), 1, cv2.LINE_AA)
        
        if veh["emergency"]:
            flash = int(time.time() * 8) % 2
            siren_color = (255, 50, 50) if flash == 1 else (50, 50, 255)
            cv2.circle(canvas, (ex_curr + l // 2, e_lane_y), 3, siren_color, -1, cv2.LINE_AA)
            cv2.circle(canvas, (ex_curr + l // 2, e_lane_y), 5, siren_color, 1, cv2.LINE_AA)

        ex_curr += (l + 6) # Move right for next vehicle

    # --- Draw Red Light Runner in the intersection if active ---
    if active_violation:
        v_lane = active_violation.get("lane_id")
        v_plate = active_violation.get("license_plate")
        v_class = active_violation.get("vehicle_class", "car")
        w, l = VEHICLE_CLASS_DIMS.get(v_class, (16, 26))
        
        # Position vehicle past the stop line in the center intersection
        if v_lane == "NORTH":
            rx, ry = center_x - 50, center_y - 70
            pt1, pt2 = (rx - w // 2, ry - l), (rx + w // 2, ry)
            txt_pt = (rx - 45, ry - l - 8)
        elif v_lane == "SOUTH":
            rx, ry = center_x + 50, center_y + 70
            pt1, pt2 = (rx - w // 2, ry), (rx + w // 2, ry + l)
            txt_pt = (rx - 45, ry + l + 18)
        elif v_lane == "WEST":
            rx, ry = center_x - 70, center_y + 50
            pt1, pt2 = (rx - l, ry - w // 2), (rx, ry + w // 2)
            txt_pt = (rx - l - 5, ry - w // 2 - 8)
        else: # EAST
            rx, ry = center_x + 70, center_y - 50
            pt1, pt2 = (rx, ry - w // 2), (rx + l, ry + w // 2)
            txt_pt = (rx - 5, ry - w // 2 - 8)

        # Draw vehicle body (Vivid Red)
        cv2.rectangle(canvas, pt1, pt2, (30, 30, 220), -1)
        # Bounding box border with flashing yellow/red highlight
        border_flash = int(time.time() * 6) % 2
        box_color = (0, 0, 255) if border_flash == 0 else (0, 255, 255)
        cv2.rectangle(canvas, pt1, pt2, box_color, 2, cv2.LINE_AA)
        
        # ANPR capture bounding box corners
        cv2.circle(canvas, pt1, 3, (0, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(canvas, pt2, 3, (0, 255, 255), -1, cv2.LINE_AA)

        # License Plate tag overlay
        cv2.putText(canvas, f"ANPR: {v_plate}", txt_pt, cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 255), 1, cv2.LINE_AA)

        # Flashing red alert banner under the intersection box (row 1)
        banner_flash = int(time.time() * 5) % 2
        banner_color = (25, 25, 180) if banner_flash == 0 else (25, 25, 240)
        cv2.rectangle(canvas, (325, 735), (875, 758), banner_color, -1)
        cv2.rectangle(canvas, (325, 735), (875, 758), (0, 0, 255), 2, cv2.LINE_AA)
        
        banner_text = f"RED-LIGHT RUNNER: {v_lane} LANE | PLATE: {v_plate} | CAPTURED"
        cv2.putText(canvas, banner_text, (342, 751), cv2.FONT_HERSHEY_DUPLEX, 0.46, (255, 255, 255), 1, cv2.LINE_AA)

    # --- Helmet Violation amber banner (row 2, below red-light banner) ---
    active_helmet_violation = current_phase.get("active_helmet_violation") if current_phase else None
    if active_helmet_violation:
        hv_lane = active_helmet_violation.get("lane_id", "")
        hv_plate = active_helmet_violation.get("license_plate", "")
        hv_rider = active_helmet_violation.get("rider_id", "")
        hv_conf = int(active_helmet_violation.get("confidence", 0) * 100)

        helmet_flash = int(time.time() * 5) % 2
        # Amber / orange: BGR (0, 140, 255) <-> (0, 165, 255)
        hbanner_color = (0, 130, 240) if helmet_flash == 0 else (0, 155, 255)
        banner_y1 = 759 if active_violation else 735
        banner_y2 = banner_y1 + 24
        cv2.rectangle(canvas, (325, banner_y1), (875, banner_y2), hbanner_color, -1)
        cv2.rectangle(canvas, (325, banner_y1), (875, banner_y2), (0, 140, 255), 2, cv2.LINE_AA)
        hbanner_text = (
            f"NO HELMET: {hv_lane} LANE | RIDER: {hv_rider} | PLATE: {hv_plate} | CONF: {hv_conf}%"
        )
        cv2.putText(canvas, hbanner_text, (342, banner_y1 + 16),
                    cv2.FONT_HERSHEY_DUPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)

    return canvas


def show_or_save_frame(frame: np.ndarray, window_name: str = "Intersection Dashboard",
                        save_path: str = None) -> None:
    if config.SHOW_GUI:
        try:
            cv2.imshow(window_name, frame)
            cv2.waitKey(1)
        except cv2.error:
            # GUI not available in this OpenCV build; fall back to saving the frame only.
            print("WARNING: OpenCV GUI is not available. Set SHOW_GUI=False or install opencv-python.")
    if save_path:
        cv2.imwrite(save_path, frame)

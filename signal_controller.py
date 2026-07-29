"""
Core scheduling algorithm: decides which lane goes green next, for how
long, and folds in emergency pre-emption + starvation prevention.

Priority each cycle, evaluated fresh (never "remembered" across
cycles, so a resolved emergency doesn't keep hijacking the schedule):

    1. EMERGENCY_OVERRIDE  - an ambulance/fire truck is waiting anywhere
    2. FAIRNESS_GUARD      - a lane has been waiting too close to the cap
    3. DENSITY_BASED       - normal round-robin, duration scaled by count
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from typing import Dict, Optional

import config
from camera_simulator import CameraFeedSimulator, render_dashboard, show_or_save_frame
from cloud_storage import CloudAnalyticsLogger
from helmet_detector import get_helmet_detector, save_helmet_evidence
from vehicle_detection import BaseVehicleDetector, DetectionResult

logger = logging.getLogger("traffic_system.signal_controller")


def compute_green_time(vehicle_count: int) -> int:
    """
    Pure function implementing the density-to-duration policy:
        count < 10        -> 20s
        10 <= count <= 30  -> 45s
        count > 30          -> 75s

    Kept as a standalone pure function so it is trivially unit
    testable and swappable if traffic engineering revises the tiers.
    """
    if vehicle_count <= config.LOW_DENSITY_MAX:
        return config.GREEN_TIME_LOW_SEC
    if vehicle_count <= config.MEDIUM_DENSITY_MAX:
        return config.GREEN_TIME_MEDIUM_SEC
    return config.GREEN_TIME_HIGH_SEC


@dataclass
class LaneState:
    lane_id: str
    last_served_sim_time: float = 0.0   # logical clock, NOT wall-clock - see note below
    current_signal: str = "RED"
    last_count: int = 0
    last_green_duration: int = 0


class TrafficSignalController:
    """
    Note on timing: fairness math (`MAX_WAIT_TIME_SEC`, etc.) is
    evaluated against a logical `sim_clock` that advances by each
    phase's real duration (green + yellow + all-red), not by
    `time.time()`. This makes the 3-minute starvation guarantee exact
    regardless of `config.SIMULATION_TIME_SCALE` - the scale factor
    only controls how long `time.sleep()` pauses for human-watchable
    demos; it never changes the scheduling decisions themselves.
    """

    def __init__(self, detector: BaseVehicleDetector, cloud_logger: CloudAnalyticsLogger,
                 camera: Optional[CameraFeedSimulator] = None,
                 helmet_backend: str = "mock"):
        self.detector = detector
        self.cloud_logger = cloud_logger
        self.camera = camera or CameraFeedSimulator()
        self.helmet_detector = get_helmet_detector(helmet_backend)

        self.sim_clock: float = 0.0
        self.lane_states: Dict[str, LaneState] = {
            lane: LaneState(lane_id=lane) for lane in config.LANES
        }
        self._round_robin_idx = 0
        self.last_dashboard_frame = None
        self.recent_violations = []
        self.active_violation = None
        # Helmet-specific state — separate from red-light violations
        self.recent_helmet_violations: list = []
        self.active_helmet_violation: Optional[dict] = None
        # Per-lane helmet stats for the dashboard (reset each cycle)
        self.helmet_stats: Dict[str, dict] = {
            lane: {"ok": 0, "no_helmet": 0} for lane in config.LANES
        }

    # ------------------------------------------------------------------
    # Priority resolution
    # ------------------------------------------------------------------
    def _check_emergency(self, detections: Dict[str, DetectionResult]) -> Optional[str]:
        for lane, result in detections.items():
            if result.emergency_detected:
                logger.warning(
                    "EMERGENCY VEHICLE detected on %s lane (%s) - pre-empting cycle.",
                    lane, result.emergency_class,
                )
                return lane
        return None

    def _check_starvation(self) -> Optional[str]:
        starved = [
            lane for lane, state in self.lane_states.items()
            if self.sim_clock - state.last_served_sim_time >= config.STARVATION_SOFT_LIMIT_SEC
        ]
        if not starved:
            return None
        starved.sort(key=lambda l: self.lane_states[l].last_served_sim_time)
        lane = starved[0]
        waited = self.sim_clock - self.lane_states[lane].last_served_sim_time
        logger.warning(
            "FAIRNESS GUARD: %s lane has waited %.0fs (hard cap=%ds) - forcing green.",
            lane, waited, config.MAX_WAIT_TIME_SEC,
        )
        return lane

    def _next_round_robin_lane(self) -> str:
        lane = config.LANES[self._round_robin_idx % len(config.LANES)]
        self._round_robin_idx += 1
        return lane

    def _capture_all_lanes(self) -> Dict[str, DetectionResult]:
        detections = {}
        for lane in config.LANES:
            frame = self.camera.get_frame(lane)
            detections[lane] = self.detector.detect(frame, lane)
        return detections

    # ------------------------------------------------------------------
    # One full signal phase
    # ------------------------------------------------------------------
    def run_cycle(self) -> dict:
        detections = self._capture_all_lanes()

        emergency_lane = self._check_emergency(detections)
        starved_lane = None if emergency_lane else self._check_starvation()

        if emergency_lane:
            lane, reason = emergency_lane, "EMERGENCY_OVERRIDE"
            green_time = config.EMERGENCY_GREEN_TIME_SEC
        elif starved_lane:
            lane, reason = starved_lane, "FAIRNESS_GUARD"
            green_time = compute_green_time(detections[lane].total_count)
        else:
            lane, reason = self._next_round_robin_lane(), "DENSITY_BASED"
            result = detections.get(lane)
            green_time = (
                compute_green_time(result.total_count)
                if result is not None
                else config.DEFAULT_GREEN_TIME_SEC
            )

        result = detections[lane]
        
        # Check for red-light runner violations on RED lanes
        self._check_violations(active_lane=lane, detections=detections)

        # Standalone helmet scan — runs on all lanes every cycle
        if config.HELMET_DETECTION_ENABLED:
            self._scan_helmet_violations(active_lane=lane, detections=detections)
        
        self._apply_phase(lane, green_time, result, reason)
        self._log_cycle_to_cloud(lane, result, green_time, reason)
        self._render(lane, detections, green_time, reason)

        return {
            "lane": lane,
            "reason": reason,
            "vehicle_count": result.total_count,
            "green_time_sec": green_time,
            "emergency": result.emergency_detected,
        }

    def _apply_phase(self, active_lane: str, green_time: int, result: DetectionResult,
                      reason: str) -> None:
        scale = config.SIMULATION_TIME_SCALE
        phase_total = green_time + config.YELLOW_TIME_SEC + config.ALL_RED_CLEARANCE_SEC

        for lane, state in self.lane_states.items():
            state.current_signal = "GREEN" if lane == active_lane else "RED"

        logger.info(
            "[%s] GREEN -> %-5s for %2ds (vehicles=%2d, reason=%-18s%s)",
            config.INTERSECTION_ID, active_lane, green_time, result.total_count, reason,
            f", emergency={result.emergency_class}" if result.emergency_detected else "",
        )

        if scale > 0:
            time.sleep(phase_total * scale)

        self.sim_clock += phase_total
        state = self.lane_states[active_lane]
        state.last_served_sim_time = self.sim_clock
        state.last_count = result.total_count
        state.last_green_duration = green_time

    def _log_cycle_to_cloud(self, lane: str, result: DetectionResult, green_time: int,
                             reason: str) -> None:
        record = {
            "intersection_id": config.INTERSECTION_ID,
            "lane_id": lane,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "vehicle_count": result.total_count,
            "counts_by_class": result.counts_by_class,
            "green_time_sec": green_time,
            "decision_reason": reason,
            "emergency_detected": result.emergency_detected,
            "emergency_class": result.emergency_class,
        }
        self.cloud_logger.write_record(record)

    def _render(self, active_lane: str, detections: Dict[str, DetectionResult],
                green_time: int, reason: str) -> None:
        dashboard_state = {
            lane: {
                "signal": "GREEN" if lane == active_lane else "RED",
                "count": detections[lane].total_count,
                "counts_by_class": detections[lane].counts_by_class,
                "time_left": green_time if lane == active_lane else 0,
                "emergency": detections[lane].emergency_detected,
                "emergency_class": detections[lane].emergency_class,
                "wait_time": self.sim_clock - self.lane_states[lane].last_served_sim_time,
                "helmet_stats": self.helmet_stats.get(lane, {"ok": 0, "no_helmet": 0}),
            }
            for lane in config.LANES
        }
        current_phase = {
            "lane": active_lane,
            "reason": reason,
            "intersection_id": config.INTERSECTION_ID,
            "green_time": green_time,
            "sim_clock": self.sim_clock,
            "recent_violations": self.recent_violations,
            "active_violation": self.active_violation,
            "recent_helmet_violations": self.recent_helmet_violations,
            "active_helmet_violation": self.active_helmet_violation,
        }
        self.last_dashboard_frame = render_dashboard(dashboard_state, current_phase)
        show_or_save_frame(self.last_dashboard_frame, save_path="sample_dashboard.png")

    def _check_violations(self, active_lane: str, detections: Dict[str, DetectionResult]) -> None:
        import random
        
        for lane in config.LANES:
            if lane == active_lane:
                continue
            
            # Check violation probability (3% chance per cycle in a RED lane)
            if random.random() < config.VIOLATION_PROBABILITY:
                vehicle_class = random.choices(config.VEHICLE_CLASSES, weights=[0.60, 0.20, 0.10, 0.10])[0]
                plate = self._generate_license_plate()
                speed = round(random.uniform(32.0, 52.0), 1)

                # Helmet check — only applicable to motorbikes
                helmet_worn = True
                no_helmet = False
                if vehicle_class == "motorbike":
                    helmet_worn = random.random() >= config.HELMET_VIOLATION_PROBABILITY
                    no_helmet = not helmet_worn

                # Determine combined violation type
                if no_helmet:
                    violation_type = "RED_LIGHT_RUNNING + NO_HELMET"
                else:
                    violation_type = "RED_LIGHT_RUNNING"

                violation_record = {
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "lane_id": lane,
                    "violation_type": violation_type,
                    "license_plate": plate,
                    "vehicle_class": vehicle_class,
                    "speed_mph": speed,
                    "helmet_worn": helmet_worn,
                    "driver_face_crop_saved": True
                }
                
                # Log violation to jsonl file
                os.makedirs(os.path.dirname(config.VIOLATIONS_LOG_PATH), exist_ok=True)
                with open(config.VIOLATIONS_LOG_PATH, "a") as f:
                    f.write(json.dumps(violation_record) + "\n")
                
                # Capture and save evidence snapshot with helmet annotation if applicable
                self._capture_violation_image(lane, plate, vehicle_class, helmet_worn)

                if no_helmet:
                    logger.warning(
                        "🚨 RED LIGHT + NO HELMET: Motorbike on %s lane! Plate: %s, Speed: %.1f mph — HELMETLESS RIDER",
                        lane, plate, speed
                    )
                else:
                    logger.warning(
                        "🚨 RED LIGHT VIOLATION: Vehicle (%s) ran RED light on %s lane! Plate: %s, Speed: %.1f mph",
                        vehicle_class, lane, plate, speed
                    )
                
                self.active_violation = violation_record
                self.recent_violations.insert(0, violation_record)
                if len(self.recent_violations) > 3:
                    self.recent_violations.pop()
                
                # Highlight only one violation per cycle to keep UI clean
                break

    def _scan_helmet_violations(
        self, active_lane: str, detections: Dict[str, DetectionResult]
    ) -> None:
        """Standalone helmet scan — inspects motorbikes in every lane every cycle.

        This is independent of red-light running; helmetless riding is illegal
        regardless of signal state.  Findings are written to a separate JSONL
        file and image directory so they can be analysed independently of the
        combined red-light-runner log.
        """
        # Reset per-cycle helmet stats
        self.helmet_stats = {lane: {"ok": 0, "no_helmet": 0} for lane in config.LANES}
        self.active_helmet_violation = None

        for lane in config.LANES:
            result = detections[lane]

            # Skip lanes with no motorbikes
            if result.counts_by_class.get("motorbike", 0) == 0:
                continue

            # Respect HELMET_SCAN_ALL_LANES setting
            if not config.HELMET_SCAN_ALL_LANES and lane == active_lane:
                continue  # Skip the GREEN lane if configured to only scan RED lanes

            frame = self.camera.get_frame(lane)
            scan_results = self.helmet_detector.scan(
                frame=frame,
                lane_id=lane,
                motorbike_positions=result.motorbike_positions,
            )

            for hr in scan_results:
                if hr.helmet_worn:
                    self.helmet_stats[lane]["ok"] += 1
                else:
                    self.helmet_stats[lane]["no_helmet"] += 1

                if hr.is_violation():
                    # Persist evidence image
                    img_path = save_helmet_evidence(frame, hr)

                    # Build violation record
                    violation_record = {
                        **hr.to_log_dict(),
                        "violation_type": "NO_HELMET",
                        "evidence_image": img_path,
                    }

                    # Write to dedicated helmet violations log
                    os.makedirs(
                        os.path.dirname(config.HELMET_VIOLATIONS_LOG_PATH),
                        exist_ok=True,
                    )
                    with open(config.HELMET_VIOLATIONS_LOG_PATH, "a") as f:
                        f.write(json.dumps(violation_record) + "\n")

                    logger.warning(
                        "🪖 HELMET VIOLATION: Helmetless rider on %s lane! "
                        "Plate: %s, Speed: %.1f km/h, Confidence: %.0f%%",
                        lane, hr.license_plate, hr.speed_kmh, hr.confidence * 100,
                    )

                    self.active_helmet_violation = violation_record
                    self.recent_helmet_violations.insert(0, violation_record)
                    if len(self.recent_helmet_violations) > 3:
                        self.recent_helmet_violations.pop()

                    # One helmet violation per lane per cycle keeps logs readable
                    break

    def _generate_license_plate(self) -> str:
        import random
        states = ["CA", "NY", "TX", "FL", "IL", "PA", "OH", "GA", "NC"]
        state = random.choice(states)
        num1 = random.randint(1, 9)
        chars = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=3))
        num2 = random.randint(100, 999)
        return f"{state}-{num1}{chars}{num2}"

    def _capture_violation_image(self, lane: str, plate: str,
                                  vehicle_class: str = "car", helmet_worn: bool = True) -> None:
        import cv2
        os.makedirs(config.VIOLATION_IMAGES_DIR, exist_ok=True)

        # Get frame of the lane camera
        frame = self.camera.get_frame(lane)
        h, w, _ = frame.shape

        # Use a taller crop for motorbikes to capture rider's head
        crop_h = 200 if vehicle_class == "motorbike" else 160
        crop_w = 160
        cx, cy = w // 2, h // 2
        y1 = max(0, cy - crop_h // 2)
        y2 = min(h, cy + crop_h // 2)
        x1 = max(0, cx - crop_w // 2)
        x2 = min(w, cx + crop_w // 2)
        crop = frame[y1:y2, x1:x2].copy()
        ch, cw = crop.shape[:2]

        # === ANPR vehicle bounding box (full body) ===
        body_y1, body_y2 = ch // 2, ch - 15
        cv2.rectangle(crop, (15, body_y1), (cw - 15, body_y2), (0, 0, 255), 2, cv2.LINE_AA)

        # === Helmet check — draw head box on motorbikes ===
        if vehicle_class == "motorbike":
            # Head region is top 35% of crop
            head_y1, head_y2 = 10, int(ch * 0.38)
            head_x1, head_x2 = cw // 2 - 18, cw // 2 + 18

            if not helmet_worn:
                # Bright red box + NO HELMET stamp
                cv2.rectangle(crop, (head_x1, head_y1), (head_x2, head_y2), (0, 0, 255), 2, cv2.LINE_AA)
                # Filled warning label background
                cv2.rectangle(crop, (5, head_y2 + 2), (cw - 5, head_y2 + 18), (0, 0, 200), -1)
                cv2.putText(crop, "NO HELMET", (10, head_y2 + 14),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)
                # Flashing X in the head box to signal absence
                cv2.line(crop, (head_x1 + 2, head_y1 + 2), (head_x2 - 2, head_y2 - 2), (0, 0, 255), 1, cv2.LINE_AA)
                cv2.line(crop, (head_x2 - 2, head_y1 + 2), (head_x1 + 2, head_y2 - 2), (0, 0, 255), 1, cv2.LINE_AA)
            else:
                # Thin green box = helmet confirmed
                cv2.rectangle(crop, (head_x1, head_y1), (head_x2, head_y2), (0, 200, 0), 1, cv2.LINE_AA)
                cv2.rectangle(crop, (5, head_y2 + 2), (cw - 5, head_y2 + 18), (0, 120, 0), -1)
                cv2.putText(crop, "HELMET OK", (12, head_y2 + 14),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)

        # === ANPR license plate strip at bottom ===
        cv2.rectangle(crop, (5, ch - 30), (cw - 5, ch - 2), (15, 15, 15), -1)
        cv2.putText(crop, plate, (12, ch - 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 255), 1, cv2.LINE_AA)
        label = "NO-HELMET CAPTURE" if (vehicle_class == "motorbike" and not helmet_worn) else "ANPR CAPTURE"
        cv2.putText(crop, label, (12, ch - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.30, (180, 180, 180), 1, cv2.LINE_AA)

        # === Save evidence file ===
        timestamp_str = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
        prefix = "violation_no_helmet" if (vehicle_class == "motorbike" and not helmet_worn) else "violation"
        img_name = f"{prefix}_{timestamp_str}_{plate.replace('-', '_')}.png"
        img_path = os.path.join(config.VIOLATION_IMAGES_DIR, img_name)
        cv2.imwrite(img_path, crop)

    # ------------------------------------------------------------------
    def run(self, num_cycles: Optional[int] = None) -> None:
        completed = 0
        try:
            while num_cycles is None or completed < num_cycles:
                self.run_cycle()
                completed += 1
        except KeyboardInterrupt:
            logger.info("Shutdown requested - stopping after %d completed cycles.", completed)

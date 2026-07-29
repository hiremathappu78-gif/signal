"""
Helmet Violation Detection module.

Provides a dedicated, standalone scan for helmetless motorbike riders —
independent of red-light running. The same backend-swap pattern used in
vehicle_detection.py applies here:

  • MockHelmetDetector  — simulation / demo (default, no cloud dependency)
  • SageMakerHelmetDetector — production YOLOv8 helmet model on AWS

Changing ``config.AI_BACKEND`` (or the new ``--helmet-backend`` CLI flag)
is the only edit needed to move from demo to production; no changes are
required in signal_controller.py or camera_simulator.py.
"""

from __future__ import annotations

import io
import json
import logging
import os
import random
import time
from dataclasses import dataclass
from typing import List, Tuple

import cv2
import numpy as np

import config

logger = logging.getLogger("traffic_system.helmet_detector")

# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class HelmetDetectionResult:
    """One row of evidence per rider inspected in a single frame."""
    rider_id: str                          # e.g. "NORTH-RIDER-003"
    lane_id: str
    helmet_worn: bool
    confidence: float                      # model or heuristic score [0-1]
    head_bbox: Tuple[int, int, int, int]   # (x, y, w, h) in the camera frame
    timestamp: str
    license_plate: str
    speed_kmh: float

    def is_violation(self) -> bool:
        return (
            not self.helmet_worn
            and self.confidence >= config.HELMET_CONFIDENCE_THRESHOLD
        )

    def to_log_dict(self) -> dict:
        return {
            "rider_id": self.rider_id,
            "lane_id": self.lane_id,
            "helmet_worn": self.helmet_worn,
            "confidence": round(self.confidence, 3),
            "head_bbox": list(self.head_bbox),
            "timestamp": self.timestamp,
            "license_plate": self.license_plate,
            "speed_kmh": round(self.speed_kmh, 1),
        }


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------

class BaseHelmetDetector:
    """Common interface every helmet-detector backend must implement."""

    def scan(
        self,
        frame: np.ndarray,
        lane_id: str,
        motorbike_positions: List[Tuple[int, int, int, int]],
    ) -> List[HelmetDetectionResult]:
        """
        Inspect *frame* for helmetless riders.

        Parameters
        ----------
        frame              : BGR camera frame (from CameraFeedSimulator or RTSP)
        lane_id            : which intersection lane the frame comes from
        motorbike_positions: list of (x, y, w, h) bounding boxes already
                             located by VehicleDetector, so we avoid
                             duplicate contour detection on the same pixels.

        Returns
        -------
        List of HelmetDetectionResult — one entry per motorbike inspected.
        Empty list when no motorbikes are present or detection is disabled.
        """
        raise NotImplementedError


# ---------------------------------------------------------------------------
# 1. MOCK / SIMULATION BACKEND
# ---------------------------------------------------------------------------

# HSV ranges for bare-skin tones (the "no helmet" proxy in simulation)
_SKIN_LOWER1 = np.array([0, 30, 60], dtype=np.uint8)
_SKIN_UPPER1 = np.array([20, 150, 255], dtype=np.uint8)
_SKIN_LOWER2 = np.array([160, 30, 60], dtype=np.uint8)
_SKIN_UPPER2 = np.array([180, 150, 255], dtype=np.uint8)

# Reasonable color range for a helmet (dark, saturated, or metallic)
_HELMET_SAT_MIN = 40    # helmets tend to be more saturated than asphalt
_HELMET_VAL_MIN = 50


class MockHelmetDetector(BaseHelmetDetector):
    """
    Simulation backend — no cloud dependency.

    For each motorbike bounding box supplied by the vehicle detector, this
    class:
      1. Crops the top-30 % of the box as the 'head region'.
      2. Runs an HSV heuristic: if skin-tone pixels dominate the head crop
         → high probability of no helmet; if a dark/coloured blob dominates
         → likely helmeted.
      3. Blends the pixel-level signal with
         ``config.STANDALONE_HELMET_VIOLATION_PROBABILITY`` so the overall
         no-helmet rate matches the configured prior even on purely flat
         synthetic frames where the head region may be one solid colour.
      4. Adds Gaussian noise to the confidence score to mimic real model
         variance.
    """

    def scan(
        self,
        frame: np.ndarray,
        lane_id: str,
        motorbike_positions: List[Tuple[int, int, int, int]],
    ) -> List[HelmetDetectionResult]:
        if not config.HELMET_DETECTION_ENABLED:
            return []

        results: List[HelmetDetectionResult] = []
        h_frame, w_frame = frame.shape[:2]
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        for idx, (bx, by, bw, bh) in enumerate(motorbike_positions):
            rider_id = f"{lane_id}-RIDER-{idx + 1:03d}"

            # ── Head region: top 30 % of the motorbike bounding box ──────────
            head_h = max(1, int(bh * 0.30))
            hx1 = max(0, bx)
            hy1 = max(0, by)
            hx2 = min(w_frame, bx + bw)
            hy2 = min(h_frame, by + head_h)
            head_bbox = (hx1, hy1, hx2 - hx1, hy2 - hy1)

            head_crop = hsv[hy1:hy2, hx1:hx2]

            # ── Pixel-level signal ────────────────────────────────────────────
            if head_crop.size > 0:
                skin_mask = (
                    cv2.inRange(head_crop, _SKIN_LOWER1, _SKIN_UPPER1)
                    | cv2.inRange(head_crop, _SKIN_LOWER2, _SKIN_UPPER2)
                )
                skin_ratio = float(skin_mask.mean()) / 255.0  # [0, 1]

                # A helmet-shaped blob: low saturation or a vivid non-skin hue
                sat = head_crop[:, :, 1].mean()
                val = head_crop[:, :, 2].mean()
                helmet_pixel_signal = (
                    1.0 - skin_ratio
                    if (sat >= _HELMET_SAT_MIN and val >= _HELMET_VAL_MIN)
                    else 0.5
                )
            else:
                skin_ratio = 0.0
                helmet_pixel_signal = 0.5

            # ── Blend with configured prior ───────────────────────────────────
            # pixel_signal = probability of "helmeted" from pixels alone
            # prior_no_helmet = probability from city-wide empirical rate
            prior_no_helmet = config.STANDALONE_HELMET_VIOLATION_PROBABILITY
            blended_no_helmet = 0.6 * prior_no_helmet + 0.4 * (1.0 - helmet_pixel_signal)

            # Stochastic decision — determine if this rider has no helmet
            raw_no_helmet = random.random() < blended_no_helmet

            if raw_no_helmet:
                # No-helmet: confidence drawn from [0.70, 0.97] so violations
                # reliably breach the HELMET_CONFIDENCE_THRESHOLD of 0.70.
                base_conf = random.uniform(0.70, 0.97)
            else:
                # Helmeted: confidence that the rider IS wearing a helmet,
                # centered around the blended prior for the helmeted case.
                base_conf = max(0.50, 1.0 - blended_no_helmet)

            # Add Gaussian jitter to mimic real model variance
            confidence = float(np.clip(
                base_conf + random.gauss(0, 0.04), 0.30, 0.99
            ))

            helmet_worn = not raw_no_helmet
            plate = self._generate_plate()
            speed_kmh = round(random.uniform(18.0, 55.0), 1)

            result = HelmetDetectionResult(
                rider_id=rider_id,
                lane_id=lane_id,
                helmet_worn=helmet_worn,
                confidence=confidence,
                head_bbox=head_bbox,
                timestamp=ts,
                license_plate=plate,
                speed_kmh=speed_kmh,
            )
            results.append(result)

        return results

    @staticmethod
    def _generate_plate() -> str:
        states = ["KA", "MH", "DL", "TN", "AP", "GJ", "RJ", "UP", "WB"]
        state = random.choice(states)
        num1 = random.randint(10, 99)
        chars = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=2))
        num2 = random.randint(1000, 9999)
        return f"{state}-{num1}-{chars}-{num2}"


# ---------------------------------------------------------------------------
# 2. AWS SAGEMAKER BACKEND (production reference)
# ---------------------------------------------------------------------------

class SageMakerHelmetDetector(BaseHelmetDetector):
    """
    Calls a YOLOv8 helmet-detection model deployed on SageMaker.

    Expected endpoint response shape:
        {"detections": [
            {"class": "helmet",    "confidence": 0.91, "box": [x1,y1,x2,y2]},
            {"class": "no_helmet", "confidence": 0.87, "box": [x1,y1,x2,y2]},
        ]}

    Each detection maps directly to one rider.  The ``box`` coordinates are
    in pixel space relative to the frame that was sent.
    """

    def __init__(
        self,
        endpoint_name: str = config.SAGEMAKER_HELMET_ENDPOINT_NAME,
        region: str = config.AWS_REGION,
    ):
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is required for SageMakerHelmetDetector. "
                "Install with: pip install boto3"
            ) from exc

        self._client = boto3.client("sagemaker-runtime", region_name=region)
        self.endpoint_name = endpoint_name

    def scan(
        self,
        frame: np.ndarray,
        lane_id: str,
        motorbike_positions: List[Tuple[int, int, int, int]],
    ) -> List[HelmetDetectionResult]:
        if not config.HELMET_DETECTION_ENABLED:
            return []

        success, jpeg_bytes = cv2.imencode(".jpg", frame)
        if not success:
            raise RuntimeError("Frame encoding failed before SageMaker call.")

        response = self._client.invoke_endpoint(
            EndpointName=self.endpoint_name,
            ContentType="application/x-image",
            Body=io.BytesIO(jpeg_bytes.tobytes()).getvalue(),
        )
        payload = json.loads(response["Body"].read())
        return self._parse_detections(payload.get("detections", []), lane_id)

    @staticmethod
    def _parse_detections(detections: list, lane_id: str) -> List[HelmetDetectionResult]:
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        results = []
        for idx, det in enumerate(detections):
            cls = det.get("class", "").lower()
            if cls not in ("helmet", "no_helmet"):
                continue
            box = det.get("box", [0, 0, 0, 0])
            x1, y1, x2, y2 = box
            bx, by, bw, bh = x1, y1, max(1, x2 - x1), max(1, y2 - y1)
            results.append(
                HelmetDetectionResult(
                    rider_id=f"{lane_id}-RIDER-{idx + 1:03d}",
                    lane_id=lane_id,
                    helmet_worn=(cls == "helmet"),
                    confidence=float(det.get("confidence", 0.0)),
                    head_bbox=(bx, by, bw, bh),
                    timestamp=ts,
                    license_plate=MockHelmetDetector._generate_plate(),
                    speed_kmh=round(random.uniform(18.0, 55.0), 1),
                )
            )
        return results


# ---------------------------------------------------------------------------
# Evidence image writer
# ---------------------------------------------------------------------------

def save_helmet_evidence(
    frame: np.ndarray,
    result: HelmetDetectionResult,
) -> str:
    """
    Draws an annotated head crop and saves it to
    ``config.HELMET_VIOLATION_IMAGES_DIR``.  Returns the saved file path.

    Annotation layers (bottom to top):
      • Amber bounding box around the head region (for no-helmet violations)
      • Confidence badge:  "NO HELMET: 87%"
      • Rider-ID tag
      • Timestamp watermark at bottom-left of crop
      • Plate strip at very bottom
    """
    os.makedirs(config.HELMET_VIOLATION_IMAGES_DIR, exist_ok=True)

    bx, by, bw, bh = result.head_bbox
    fh, fw = frame.shape[:2]

    # Expand crop to show some context around the head
    pad = 20
    cx1 = max(0, bx - pad)
    cy1 = max(0, by - pad)
    cx2 = min(fw, bx + bw + pad)
    cy2 = min(fh, by + bh + pad * 3)
    crop = frame[cy1:cy2, cx1:cx2].copy()

    # Upscale tiny crop so text is legible
    scale = max(1.0, 100.0 / max(1, crop.shape[0]))
    if scale > 1.0:
        crop = cv2.resize(
            crop,
            (int(crop.shape[1] * scale), int(crop.shape[0] * scale)),
            interpolation=cv2.INTER_LINEAR,
        )

    ch, cw = crop.shape[:2]

    # Head bounding box (re-mapped to crop coordinates)
    hbx = int((bx - cx1) * scale)
    hby = int((by - cy1) * scale)
    hbw = int(bw * scale)
    hbh = int(bh * scale)

    if not result.helmet_worn:
        # ── No-helmet: amber box + filled red warning badge ──────────────────
        cv2.rectangle(crop, (hbx, hby), (hbx + hbw, hby + hbh), (0, 140, 255), 2, cv2.LINE_AA)

        # Diagonal cross over head region to signal absence
        cv2.line(crop, (hbx + 2, hby + 2), (hbx + hbw - 2, hby + hbh - 2), (0, 60, 255), 1, cv2.LINE_AA)
        cv2.line(crop, (hbx + hbw - 2, hby + 2), (hbx + 2, hby + hbh - 2), (0, 60, 255), 1, cv2.LINE_AA)

        badge_y = hby + hbh + 2
        badge_h = 16
        cv2.rectangle(crop, (4, badge_y), (cw - 4, badge_y + badge_h), (0, 60, 200), -1)
        conf_pct = int(result.confidence * 100)
        cv2.putText(
            crop, f"NO HELMET: {conf_pct}%",
            (8, badge_y + 12),
            cv2.FONT_HERSHEY_SIMPLEX, 0.40, (255, 255, 255), 1, cv2.LINE_AA,
        )
    else:
        # ── Helmeted: thin green box ──────────────────────────────────────────
        cv2.rectangle(crop, (hbx, hby), (hbx + hbw, hby + hbh), (0, 200, 60), 1, cv2.LINE_AA)
        badge_y = hby + hbh + 2
        badge_h = 16
        cv2.rectangle(crop, (4, badge_y), (cw - 4, badge_y + badge_h), (0, 100, 30), -1)
        cv2.putText(
            crop, "HELMET OK",
            (8, badge_y + 12),
            cv2.FONT_HERSHEY_SIMPLEX, 0.40, (255, 255, 255), 1, cv2.LINE_AA,
        )

    # Rider ID
    cv2.putText(
        crop, result.rider_id,
        (4, 14),
        cv2.FONT_HERSHEY_SIMPLEX, 0.38, (200, 230, 255), 1, cv2.LINE_AA,
    )

    # Plate strip at very bottom
    strip_y = ch - 22
    cv2.rectangle(crop, (4, strip_y), (cw - 4, ch - 2), (15, 15, 15), -1)
    cv2.putText(
        crop, result.license_plate,
        (8, ch - 10),
        cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 255), 1, cv2.LINE_AA,
    )
    cv2.putText(
        crop, result.timestamp[-8:],  # HH:MM:SS
        (8, ch - 2),
        cv2.FONT_HERSHEY_SIMPLEX, 0.28, (140, 140, 140), 1, cv2.LINE_AA,
    )

    ts_str = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
    safe_plate = result.license_plate.replace("-", "_")
    prefix = "helmet_violation" if not result.helmet_worn else "helmet_ok"
    filename = f"{prefix}_{ts_str}_{safe_plate}.png"
    filepath = os.path.join(config.HELMET_VIOLATION_IMAGES_DIR, filename)
    cv2.imwrite(filepath, crop)
    return filepath


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def get_helmet_detector(backend: str = "mock") -> BaseHelmetDetector:
    backend = backend.lower()
    if backend == "mock":
        return MockHelmetDetector()
    if backend == "sagemaker":
        return SageMakerHelmetDetector()
    raise ValueError(
        f"Unknown helmet detector backend '{backend}'. Use 'mock' or 'sagemaker'."
    )

"""
Vehicle detection layer.

This module exposes a single interface (`BaseVehicleDetector.detect`)
so the rest of the system never needs to know whether vehicle counts
came from a local mock, an AWS SageMaker YOLOv8 endpoint, or a GCP
Vertex AI endpoint. Changing `config.AI_BACKEND` is the only edit
needed to go from "demo" to "production".
"""

from __future__ import annotations

import io
import json
import logging
import random
import time
from dataclasses import dataclass, field
from typing import Dict, Optional

import cv2
import numpy as np

import config

logger = logging.getLogger("traffic_system.vehicle_detection")


@dataclass
class DetectionResult:
    lane_id: str
    counts_by_class: Dict[str, int] = field(default_factory=dict)
    total_count: int = 0
    emergency_detected: bool = False
    emergency_class: Optional[str] = None
    inference_latency_ms: float = 0.0
    # (x, y, w, h) bounding boxes for every motorbike blob found in the frame.
    # Populated by MockCloudVisionDetector; empty for real cloud backends where
    # per-pixel positions come from the model's box outputs instead.
    motorbike_positions: list = field(default_factory=list)

    def to_log_dict(self) -> dict:
        return {
            "lane_id": self.lane_id,
            "total_count": self.total_count,
            "counts_by_class": self.counts_by_class,
            "emergency_detected": self.emergency_detected,
            "emergency_class": self.emergency_class,
            "inference_latency_ms": round(self.inference_latency_ms, 1),
        }


class BaseVehicleDetector:
    """Common interface every detector backend must implement."""

    def detect(self, frame: np.ndarray, lane_id: str) -> DetectionResult:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# 1. MOCK / SIMULATION BACKEND
# ---------------------------------------------------------------------------
class MockCloudVisionDetector(BaseVehicleDetector):
    """
    Stand-in for a real Cloud Vision API / YOLOv8 endpoint.

    Rather than returning pure random numbers, this runs a lightweight
    OpenCV pipeline (threshold -> contours -> blob classification)
    against the synthetic camera frame from `camera_simulator.py`. What
    the dashboard draws is what gets "detected" - the same relationship
    a real model has to real pixels.

    In production this class is swapped for `SageMakerYOLOv8Detector`
    or `VertexAIYOLOv8Detector` below. The call signature is identical,
    so `signal_controller.py` requires zero changes.
    """

    def detect(self, frame: np.ndarray, lane_id: str) -> DetectionResult:
        start = time.perf_counter()

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # The road background is a flat dark gray, so a simple binary
        # threshold isolates any vehicle-colored blob sitting on it.
        _, thresh = cv2.threshold(gray, 70, 255, cv2.THRESH_BINARY)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        counts = {c: 0 for c in config.VEHICLE_CLASSES}
        emergency_detected = False
        emergency_class = None
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        motorbike_positions: list = []

        for c in contours:
            area = cv2.contourArea(c)
            if area < 60:
                continue  # noise

            x, y, w, h = cv2.boundingRect(c)
            vehicle_class = self._classify_by_area(area)
            counts[vehicle_class] += 1

            # Collect motorbike bounding boxes so the helmet detector can
            # inspect the head region of each rider without re-running
            # contour detection on the same frame a second time.
            if vehicle_class == "motorbike":
                motorbike_positions.append((x, y, w, h))

            # Emergency vehicles are rendered with a strong red body in
            # the simulator. Sampling the patch's hue to flag them
            # mirrors how a real model would key off a learned visual
            # signature (paint scheme + light bar) instead.
            patch = hsv[y:y + h, x:x + w]
            if patch.size and self._is_red_dominant(patch):
                emergency_detected = True
                emergency_class = random.choice(["ambulance", "fire_truck"])

        latency_ms = (time.perf_counter() - start) * 1000
        return DetectionResult(
            lane_id=lane_id,
            counts_by_class=counts,
            total_count=sum(counts.values()),
            emergency_detected=emergency_detected,
            emergency_class=emergency_class,
            inference_latency_ms=latency_ms,
            motorbike_positions=motorbike_positions,
        )

    @staticmethod
    def _classify_by_area(area: float) -> str:
        if area < 250:
            return "motorbike"
        if area < 900:
            return "car"
        if area < 1600:
            return "bus"
        return "truck"

    @staticmethod
    def _is_red_dominant(hsv_patch: np.ndarray) -> bool:
        # Red wraps around hue 0/180 in OpenCV's HSV space.
        lower1, upper1 = np.array([0, 120, 80]), np.array([8, 255, 255])
        lower2, upper2 = np.array([170, 120, 80]), np.array([180, 255, 255])
        mask = cv2.inRange(hsv_patch, lower1, upper1) | cv2.inRange(hsv_patch, lower2, upper2)
        return mask.mean() > 40  # heuristic coverage threshold


# ---------------------------------------------------------------------------
# 2. AWS SAGEMAKER / YOLOv8 BACKEND  (production reference implementation)
# ---------------------------------------------------------------------------
class SageMakerYOLOv8Detector(BaseVehicleDetector):
    """
    Calls a YOLOv8 model deployed behind a SageMaker real-time
    endpoint. The endpoint is expected to return JSON shaped like:

        {"predictions": [{"class": "car", "confidence": 0.94, "box": [...]}, ...]}

    Deploying the endpoint itself (outside the scope of this file)
    typically looks like:

        from sagemaker.pytorch import PyTorchModel
        model = PyTorchModel(model_data="s3://bucket/yolov8.tar.gz",
                              role=sagemaker_role,
                              entry_point="inference.py",
                              framework_version="2.1")
        predictor = model.deploy(initial_instance_count=1,
                                  instance_type="ml.g4dn.xlarge",
                                  endpoint_name=config.SAGEMAKER_ENDPOINT_NAME)
    """

    def __init__(self, endpoint_name: str = config.SAGEMAKER_ENDPOINT_NAME,
                 region: str = config.AWS_REGION):
        try:
            import boto3  # local import: keeps boto3 optional for demo users
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is required for SageMakerYOLOv8Detector. "
                "Install with: pip install boto3"
            ) from exc

        self._client = boto3.client("sagemaker-runtime", region_name=region)
        self.endpoint_name = endpoint_name

    def detect(self, frame: np.ndarray, lane_id: str) -> DetectionResult:
        start = time.perf_counter()

        success, jpeg_bytes = cv2.imencode(".jpg", frame)
        if not success:
            raise RuntimeError("Failed to encode frame as JPEG before sending to SageMaker.")

        response = self._client.invoke_endpoint(
            EndpointName=self.endpoint_name,
            ContentType="application/x-image",
            Body=io.BytesIO(jpeg_bytes.tobytes()).getvalue(),
        )
        payload = json.loads(response["Body"].read())
        latency_ms = (time.perf_counter() - start) * 1000
        return self._parse_predictions(payload.get("predictions", []), lane_id, latency_ms)

    @staticmethod
    def _parse_predictions(predictions: list, lane_id: str, latency_ms: float) -> DetectionResult:
        counts = {c: 0 for c in config.VEHICLE_CLASSES}
        emergency_detected = False
        emergency_class = None

        for pred in predictions:
            cls = pred.get("class", "").lower()
            if cls in config.EMERGENCY_CLASSES:
                emergency_detected = True
                emergency_class = cls
            elif cls in counts:
                counts[cls] += 1

        return DetectionResult(
            lane_id=lane_id,
            counts_by_class=counts,
            total_count=sum(counts.values()),
            emergency_detected=emergency_detected,
            emergency_class=emergency_class,
            inference_latency_ms=latency_ms,
        )


# ---------------------------------------------------------------------------
# 3. GCP VERTEX AI BACKEND (production reference implementation)
# ---------------------------------------------------------------------------
class VertexAIYOLOv8Detector(BaseVehicleDetector):
    """
    Calls a YOLOv8 model deployed to a Vertex AI endpoint. Reuses
    SageMakerYOLOv8Detector's parsing logic so both cloud backends stay
    drop-in compatible with signal_controller.py.
    """

    def __init__(self, endpoint_resource_name: str = config.VERTEX_AI_ENDPOINT_ID):
        try:
            from google.cloud import aiplatform  # optional dependency
        except ImportError as exc:
            raise RuntimeError(
                "google-cloud-aiplatform is required for VertexAIYOLOv8Detector. "
                "Install with: pip install google-cloud-aiplatform"
            ) from exc

        self._endpoint = aiplatform.Endpoint(endpoint_resource_name)

    def detect(self, frame: np.ndarray, lane_id: str) -> DetectionResult:
        start = time.perf_counter()

        success, jpeg_bytes = cv2.imencode(".jpg", frame)
        if not success:
            raise RuntimeError("Failed to encode frame as JPEG before sending to Vertex AI.")

        import base64
        instance = {"image_bytes": {"b64": base64.b64encode(jpeg_bytes.tobytes()).decode("utf-8")}}
        prediction = self._endpoint.predict(instances=[instance])
        latency_ms = (time.perf_counter() - start) * 1000

        predictions = prediction.predictions[0].get("detections", [])
        return SageMakerYOLOv8Detector._parse_predictions(predictions, lane_id, latency_ms)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------
def get_detector(backend: str = config.AI_BACKEND) -> BaseVehicleDetector:
    backend = backend.lower()
    if backend == "mock":
        return MockCloudVisionDetector()
    if backend == "sagemaker":
        return SageMakerYOLOv8Detector()
    if backend == "vertex_ai":
        return VertexAIYOLOv8Detector()
    raise ValueError(f"Unknown AI_BACKEND '{backend}'. Use 'mock', 'sagemaker', or 'vertex_ai'.")

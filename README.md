# Real-Time Cloud-Based Dynamic Traffic Management System

A production-ready reference implementation of an AI-driven traffic signal
controller for a 4-way intersection (North / East / South / West). The
system replaces fixed-timer signals with density-based dynamic timing,
emergency-vehicle preemption, and starvation-proof fairness logic, and
streams every decision to a cloud analytics store.

This package is a **runnable simulation** of the full pipeline: synthetic
camera frames stand in for live RTSP/IP camera feeds, and a mock detector
stands in for a deployed YOLOv8 endpoint. Swapping either piece for the
real cloud service is a one-line config change (see "Going to Production"
below) because every component is written against an abstract interface.

## 1. Architecture Overview

The diagram shown above maps directly onto the code:

| Diagram block | Code module |
|---|---|
| 4 cameras (N/E/S/W) | `camera_simulator.py` |
| Video ingestion | `signal_controller.py::_capture_all_lanes` |
| Vehicle detection AI | `vehicle_detection.py` |
| Signal controller (density/fairness/emergency) | `signal_controller.py` |
| Physical signal heads / IoT | `signal_controller.py::_apply_phase` (logs the phase that would be pushed to an IoT Core / edge gateway topic) |
| Cloud analytics store | `cloud_storage.py` |

The design deliberately separates **perception** (what's in the
intersection right now), **policy** (what the signal should do about it),
and **persistence** (what gets remembered for later analysis) into three
independently swappable layers. None of the three knows how the others
are implemented — `signal_controller.py` only ever talks to the
`BaseVehicleDetector` and `CloudAnalyticsLogger` interfaces, never to a
specific cloud SDK. That's what lets the same controller code run
unmodified against a mock detector today and a real SageMaker endpoint
tomorrow.

## 2. Step-by-Step Implementation Guide

### Step 1 — Environment setup
```bash
cd traffic_management_system
pip install -r requirements.txt --break-system-packages   # or use a venv
```
Core dependencies (`opencv-python-headless`, `numpy`) are required.
`boto3`, `google-cloud-aiplatform`, and `firebase-admin` are optional and
only needed if you switch to a real cloud backend (Step 6).

### Step 2 — Understand the configuration contract
Open `config.py`. Every tunable in the spec lives here as a named
constant — lane list, timing tiers, fairness thresholds, emergency
classes, and backend selectors. Nothing downstream hardcodes a number;
this is the single file a traffic engineer would review and sign off on.

### Step 3 — Run the simulation
```bash
python3 main.py --cycles 20
```
Each cycle: all 4 lanes are "photographed" simultaneously, the detector
counts vehicles per lane and flags emergencies, the controller picks the
next lane to serve, the chosen lane runs through green → yellow →
all-red clearance, and the cycle is logged. Console output narrates the
decision reason for every cycle (`DENSITY_BASED`, `EMERGENCY_OVERRIDE`,
or `FAIRNESS_GUARD`).

### Step 4 — Inspect the dashboard frames
Two sample snapshots are bundled with this package —
`sample_camera_frame.png` (one lane's raw synthetic camera feed) and
`sample_dashboard.png` (the rendered top-down intersection view with
signal states, counts, and timers) — so you can see the visuals without
a display attached. With `SHOW_GUI=False` (the default, since headless
environments have no display), `main.py` does not open a `cv2.imshow`
window; set `SHOW_GUI=True` in `config.py` to view the dashboard live on
a desktop machine. `show_or_save_frame()` also accepts an optional
`save_path` if you want to persist a PNG per cycle during a run.

### Step 5 — Inspect the analytics log
```bash
cat logs/traffic_analytics.jsonl
```
Every record contains `intersection_id`, `lane_id`, an ISO-8601
`timestamp`, `vehicle_count`, the per-class breakdown, `green_time_sec`,
`decision_reason`, and emergency fields. This is the exact schema that
gets written to DynamoDB/Firestore in production mode — local mode is a
drop-in stand-in for development without cloud credentials.

### Step 6 — Going to production (swap mock for real cloud services)
Three config flags in `config.py` control everything:

```python
AI_BACKEND = "mock"            # -> "sagemaker" or "vertex_ai"
ANALYTICS_BACKEND = "local"    # -> "dynamodb" or "firestore"
```

**AWS path:** set `AI_BACKEND = "sagemaker"`, deploy a YOLOv8 model to a
SageMaker real-time endpoint (a deployment snippet using
`sagemaker.pytorch.PyTorchModel` is included as a comment in
`vehicle_detection.py`), and set `SAGEMAKER_ENDPOINT_NAME` plus
`AWS_REGION`. Set `ANALYTICS_BACKEND = "dynamodb"` and create a table
(partition key `intersection_id`, sort key `timestamp`, on-demand
billing) matching `DYNAMODB_TABLE_NAME`.

**GCP path:** set `AI_BACKEND = "vertex_ai"`, deploy the model to a
Vertex AI endpoint, set `VERTEX_AI_ENDPOINT_ID`. Set
`ANALYTICS_BACKEND = "firestore"` and a `FIRESTORE_COLLECTION` name.

No other file needs to change — `get_detector()` and
`CloudAnalyticsLogger` both read these flags and instantiate the right
class. `cloud_storage.py` also falls back to local logging if a cloud
write fails, so a transient network issue never drops a record silently
or crashes the controller mid-cycle.

### Step 7 — Replace simulated frames with real cameras
`camera_simulator.py`'s `CameraFeedSimulator.get_frame(lane_id)` is the
only place that manufactures synthetic frames. Replace its body with an
RTSP/`cv2.VideoCapture` read (or a frame pulled from Kinesis Video
Streams / Pub-Sub) and every downstream module is unaffected, since they
only consume the returned `numpy.ndarray`.

## 3. Algorithm Summary

Each cycle, the controller picks the next lane to serve using a strict
priority order, evaluated fresh every cycle so an emergency can
preempt mid-sequence:

1. **Emergency override** — if any lane's detector flags an ambulance,
   fire truck, or police vehicle, that lane gets an immediate 60-second
   green, regardless of whose turn it was.
2. **Fairness guard** — if no emergency is pending, any lane that has
   gone unserved for ≥150 simulated seconds (a 30-second safety margin
   before the 180-second/3-minute hard cap from the spec) is served
   next, picking the longest-waiting lane if more than one qualifies.
3. **Density-based round robin** — otherwise, the next lane in
   N → E → S → W rotation is served, with green time set by the
   detected count: <10 vehicles → 20s, 10–30 → 45s, >30 → 75s. The
   30-second `DEFAULT_GREEN_TIME_SEC` is reserved purely as a fallback
   for the rare case a lane's detector returns no reading at all (e.g.
   a camera/AI outage) — it is never used when a vehicle count is
   available, since the dynamic tiers always take precedence per the
   spec.

Fairness math runs on a **logical `sim_clock`** that advances by each
phase's real duration (green + yellow + all-red), not wall-clock time.
This keeps the 180-second starvation cap accurate regardless of
`SIMULATION_TIME_SCALE` (a config knob that compresses real seconds into
fractions of a second purely so a demo run finishes quickly) — slowing
down or speeding up the demo never changes when a lane is judged to be
starved.

## 4. File Reference

| File | Responsibility |
|---|---|
| `config.py` | All tunable constants and backend selectors |
| `camera_simulator.py` | Synthetic per-lane camera frames + dashboard rendering |
| `vehicle_detection.py` | `BaseVehicleDetector` interface; mock OpenCV detector; SageMaker/Vertex AI production stubs |
| `cloud_storage.py` | `CloudAnalyticsLogger`; local/DynamoDB/Firestore backends with local fallback |
| `signal_controller.py` | Core decision algorithm (emergency → fairness → density) and cycle execution |
| `main.py` | CLI entry point (`--cycles`, `--ai-backend`, `--analytics-backend`) |
| `requirements.txt` | Dependencies (core + optional cloud SDKs) |

## 5. Deployment Notes

For a real deployment, each module maps cleanly onto managed cloud
infrastructure: the controller (`main.py` + `signal_controller.py`) runs
as a small long-lived process — a single Docker container on AWS
Fargate/ECS or GCP Cloud Run with `min instances = 1`, since it must keep
a continuous `sim_clock`/wait-time state per lane rather than being
purely stateless and request-driven. Camera ingestion in production
would run as a separate lightweight per-camera process (or an
RTSP-to-Kinesis-Video-Streams / RTSP-to-Pub/Sub bridge) so a single
camera dropping out doesn't block the controller's cycle. The detector
endpoint (SageMaker/Vertex AI) and analytics store (DynamoDB/Firestore)
are both already fully managed and autoscaling. The final hop from
"controller decided NORTH gets 45s green" to an actual physical signal
head is a small message published to an IoT topic (AWS IoT Core / GCP
IoT Core or a hardware vendor's local controller API) — this repo logs
that decision but stops short of wiring real intersection hardware, both
because that interface is highly vendor-specific and because that wiring
should go through a city's existing safety-certified signal hardware
rather than a custom integration.

## 6. Assumptions

- Vehicle classification (`motorbike`/`car`/`bus`/`truck`) is by
  detected blob size in the mock detector; a real YOLOv8 model would
  return these classes natively.
- "Vehicle count" for tier selection is the **total** count across all
  classes in a lane, matching the spec's plain "vehicle count" language.
- Emergency detection in the mock detector flags a frame as an
  emergency vehicle when a dominant high-saturation red region is
  present, standing in for a real model's `ambulance`/`fire_truck`/
  `police` class output.
- Yellow (3s) and all-red clearance (2s) phases are added around every
  green phase as a baseline safety practice; they weren't in the
  original spec's timing numbers but are required before any lane can
  safely receive a green.

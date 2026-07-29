"""
Entry point: wires together the AI detector, cloud analytics logger,
and signal controller, then runs the live control loop.

Usage:
    python main.py                              # run until Ctrl+C
    python main.py --cycles 12                   # run 12 phases then exit
    python main.py --ai-backend sagemaker         # use a real cloud endpoint
    python main.py --analytics-backend dynamodb   # write to real DynamoDB
"""

from __future__ import annotations

import argparse
import logging

import config
import cv2
from cloud_storage import CloudAnalyticsLogger
from signal_controller import TrafficSignalController
from vehicle_detection import get_detector


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Real-Time Cloud-Based Dynamic Traffic Management System")
    parser.add_argument("--cycles", type=int, default=None,
                         help="Number of signal phases to run before exiting "
                              "(omit to run indefinitely until Ctrl+C).")
    parser.add_argument("--ai-backend", default=config.AI_BACKEND,
                         choices=["mock", "sagemaker", "vertex_ai"])
    parser.add_argument("--analytics-backend", default=config.ANALYTICS_BACKEND,
                         choices=["local", "dynamodb", "firestore"])
    parser.add_argument("--show-gui", action="store_true",
                         help="Open the OpenCV dashboard window during the run.")
    parser.add_argument("--helmet-backend", default="mock",
                         choices=["mock", "sagemaker"],
                         help="Helmet detection backend (default: mock).")
    return parser.parse_args()


def main() -> None:
    configure_logging()
    args = parse_args()
    logger = logging.getLogger("traffic_system.main")

    logger.info("Starting Dynamic Traffic Management System | intersection=%s | "
                "ai_backend=%s | analytics_backend=%s",
                config.INTERSECTION_ID, args.ai_backend, args.analytics_backend)

    if args.show_gui:
        config.SHOW_GUI = True
        logger.info("OpenCV dashboard enabled.")

    detector = get_detector(args.ai_backend)
    cloud_logger = CloudAnalyticsLogger(args.analytics_backend)
    controller = TrafficSignalController(
        detector=detector,
        cloud_logger=cloud_logger,
        helmet_backend=args.helmet_backend,
    )

    controller.run(num_cycles=args.cycles)

    if config.SHOW_GUI:
        logger.info("Run complete. Press any key in the dashboard window to close it.")
        cv2.waitKey(0)
        cv2.destroyAllWindows()

    logger.info("Controller stopped.")


if __name__ == "__main__":
    main()

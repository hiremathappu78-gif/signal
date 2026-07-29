"""
Cloud analytics persistence layer.

Every completed signal phase is written here so traffic engineers can
later mine historical density/timing patterns (peak-hour profiles,
recurring congestion lanes, frequency of emergency overrides, etc).
Backend is selected via `config.ANALYTICS_BACKEND`, so moving from a
laptop demo to a real AWS/GCP account is a one-line change.
"""

from __future__ import annotations

import json
import logging
import os

import config

logger = logging.getLogger("traffic_system.cloud_storage")

LOCAL_LOG_DIR = "logs"
LOCAL_LOG_FILE = os.path.join(LOCAL_LOG_DIR, "traffic_analytics.jsonl")


class CloudAnalyticsLogger:
    def __init__(self, backend: str = config.ANALYTICS_BACKEND):
        self.backend = backend.lower()
        self._dynamodb_table = None
        self._firestore_client = None

        if self.backend == "local":
            os.makedirs(LOCAL_LOG_DIR, exist_ok=True)
        elif self.backend == "dynamodb":
            self._init_dynamodb()
        elif self.backend == "firestore":
            self._init_firestore()
        else:
            raise ValueError(f"Unknown ANALYTICS_BACKEND '{backend}'")

    # ------------------------------------------------------------------
    def write_record(self, record: dict) -> bool:
        try:
            if self.backend == "local":
                return self._write_local(record)
            if self.backend == "dynamodb":
                return self._write_dynamodb(record)
            if self.backend == "firestore":
                return self._write_firestore(record)
        except Exception:
            logger.exception("Failed to persist analytics record - falling back to local log.")
            return self._write_local(record)
        return False

    # ------------------------------------------------------------------
    # Local (offline / demo) backend
    # ------------------------------------------------------------------
    def _write_local(self, record: dict) -> bool:
        os.makedirs(LOCAL_LOG_DIR, exist_ok=True)
        with open(LOCAL_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        return True

    # ------------------------------------------------------------------
    # AWS DynamoDB backend (production)
    # ------------------------------------------------------------------
    def _init_dynamodb(self) -> None:
        import boto3  # optional dependency, only needed for this backend
        dynamodb = boto3.resource("dynamodb", region_name=config.AWS_REGION)
        self._dynamodb_table = dynamodb.Table(config.DYNAMODB_TABLE_NAME)

    def _write_dynamodb(self, record: dict) -> bool:
        # Table schema (create once via Console/Terraform/CDK):
        #   partition key: intersection_id (String)
        #   sort key:       timestamp       (String, ISO-8601)
        #   billing mode:   PAY_PER_REQUEST  (handles bursty traffic data well)
        item = dict(record)
        item["counts_by_class"] = json.dumps(item.get("counts_by_class", {}))
        self._dynamodb_table.put_item(Item=item)
        return True

    # ------------------------------------------------------------------
    # GCP Firestore backend (production)
    # ------------------------------------------------------------------
    def _init_firestore(self) -> None:
        import firebase_admin
        from firebase_admin import credentials, firestore

        if not firebase_admin._apps:
            cred = credentials.ApplicationDefault()
            firebase_admin.initialize_app(cred)
        self._firestore_client = firestore.client()

    def _write_firestore(self, record: dict) -> bool:
        self._firestore_client.collection(config.FIRESTORE_COLLECTION).add(record)
        return True

import os
import secrets
from datetime import UTC, datetime
from pathlib import Path


def database_uri():
    path = os.getenv("DATAGUARD_DATABASE_PATH")
    return "sqlite:///" + (Path(path).resolve().as_posix() if path else "dataguard.sqlite")


class DevelopmentConfig:
    SECRET_KEY = os.getenv("DATAGUARD_SECRET_KEY") or secrets.token_hex(32)
    SQLALCHEMY_DATABASE_URI = database_uri()
    FRONTEND_ORIGIN = "http://localhost:5173"
    FACILITY_TIMEZONE = os.getenv("DATAGUARD_TIMEZONE", "Asia/Kolkata")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    CLOCK = staticmethod(lambda: datetime.now(UTC))
    DENIAL_THRESHOLD = 3
    DENIAL_WINDOW_SECONDS = 300
    INCIDENT_WINDOW_SECONDS = 300
    YOLO_MODEL_PATH = os.getenv("DATAGUARD_YOLO_MODEL", "instance/yolov8n.pt")
    EVIDENCE_DIRECTORY = os.getenv("DATAGUARD_EVIDENCE_DIRECTORY")
    HELD_OPEN_SECONDS = 30
    ALARM_POLL_SECONDS = 1
    MAX_CONTENT_LENGTH = 32768


class TestingConfig(DevelopmentConfig):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = None
    ALARM_POLL_SECONDS = 0

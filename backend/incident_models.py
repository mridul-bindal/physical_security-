from sqlalchemy import CheckConstraint, UniqueConstraint

from .models import choices, db, reference

STATUSES = ("OPEN", "ACKNOWLEDGED", "INVESTIGATING", "RESOLVED", "CLOSED")
SEVERITIES = ("WARNING", "HIGH", "CRITICAL")


class Incident(db.Model):
    __table_args__ = (choices("status", *STATUSES), choices("severity", *SEVERITIES))
    id = db.Column(db.Integer, primary_key=True)
    zone_id = reference("security_zone")
    door_id = reference("door")
    title = db.Column(db.String(150), nullable=False)
    severity = db.Column(db.String(10), nullable=False)
    status = db.Column(db.String(20), nullable=False, index=True)
    correlation_key = db.Column(db.String(150), nullable=False, index=True)
    assigned_to = reference("operator", nullable=True)
    root_cause = db.Column(db.Text)
    corrective_actions = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False, index=True)
    last_signal_at = db.Column(db.DateTime, nullable=False)


class TimelineEntry(db.Model):
    __table_args__ = (
        UniqueConstraint("incident_id", "access_event_id"),
        UniqueConstraint("alarm_id"),
        CheckConstraint("access_event_id IS NULL OR alarm_id IS NULL"),
    )
    id = db.Column(db.Integer, primary_key=True)
    incident_id = reference("incident")
    access_event_id = reference("access_event", nullable=True)
    alarm_id = reference("alarm", nullable=True)
    operator_id = reference("operator", nullable=True)
    kind = db.Column(db.String(30), nullable=False)
    source = db.Column(db.String(16))
    message = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, nullable=False)


class Evidence(db.Model):
    __table_args__ = (choices("source", "SIMULATED", "SURVEILLANCE", "MIXED"),)
    id = db.Column(db.Integer, primary_key=True)
    incident_id = reference("incident")
    operator_id = reference("operator", nullable=True)
    source = db.Column(db.String(16), nullable=False)
    media_type = db.Column(db.String(32), nullable=False)
    filename = db.Column(db.String(48), nullable=False, unique=True)
    sha256 = db.Column(db.String(64), nullable=False)
    byte_count = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)

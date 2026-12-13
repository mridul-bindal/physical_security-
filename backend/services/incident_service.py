from datetime import timedelta

from flask import current_app
from sqlalchemy import func

from ..incident_models import Incident, SEVERITIES, TimelineEntry
from ..models import AccessEvent, db

RULES = {
    "DOOR_FORCED_OPEN": ("door", "CRITICAL", "Forced door opening"),
    "DOOR_HELD_OPEN": ("door", "HIGH", "Door held open"),
    "REVOKED_CREDENTIAL": ("credential", "HIGH", "Unauthorized credential activity"),
    "REPEATED_ACCESS_DENIAL": ("credential", "HIGH", "Unauthorized credential activity"),
    "POTENTIAL_TAILGATING": ("tailgating", "HIGH", "Potential tailgating"),
    "RESTRICTED_OCCUPANCY": ("occupancy", "HIGH", "Restricted zone occupancy"),
}
ACTIVE_STATUSES = ("OPEN", "ACKNOWLEDGED", "INVESTIGATING")


def timeline(incident, kind, message, timestamp, **references):
    entry = TimelineEntry(incident_id=incident.id, kind=kind, message=message,
                          timestamp=timestamp, **references)
    db.session.add(entry)
    return entry


def active_incident(key, timestamp):
    cutoff = timestamp - timedelta(seconds=current_app.config["INCIDENT_WINDOW_SECONDS"])
    return Incident.query.filter_by(correlation_key=key).filter(
        Incident.status.in_(ACTIVE_STATUSES), Incident.last_signal_at.between(cutoff, timestamp),
    ).order_by(Incident.last_signal_at.desc(), Incident.id.desc()).first()


def add_access(incident, event):
    if TimelineEntry.query.filter_by(incident_id=incident.id, access_event_id=event.id).first():
        return
    timeline(incident, "ACCESS_EVENT", f"{event.decision}: {event.reason}", event.timestamp,
             access_event_id=event.id)


def credential_key(zone_id, door_id, subject):
    return f"credential:{zone_id}:{door_id}:{subject}"


def correlate_alarm(alarm, subject="", related_events=(), source="SIMULATED"):
    rule = RULES.get(alarm.alarm_type)
    if not rule:
        return None
    db.session.flush()
    existing = TimelineEntry.query.filter_by(alarm_id=alarm.id).first()
    if existing:
        return db.session.get(Incident, existing.incident_id)
    family, severity, title = rule
    key = f"{family}:{alarm.zone_id}:{alarm.door_id}:{subject}"
    timestamp = alarm.created_at
    incident = active_incident(key, timestamp)
    if incident is None:
        incident = Incident(zone_id=alarm.zone_id, door_id=alarm.door_id, title=title,
                            severity=severity, status="OPEN", correlation_key=key,
                            created_at=timestamp, updated_at=timestamp, last_signal_at=timestamp)
        db.session.add(incident)
        db.session.flush()
    elif SEVERITIES.index(severity) > SEVERITIES.index(incident.severity):
        incident.severity = severity
        incident.title = title
    incident.last_signal_at = timestamp
    incident.updated_at = timestamp
    if family == "credential":
        window = timedelta(seconds=current_app.config["DENIAL_WINDOW_SECONDS"])
        related_events = AccessEvent.query.filter_by(
            zone_id=alarm.zone_id, door_id=alarm.door_id, decision="DENIED",
            credential_fingerprint=subject,
        ).filter(AccessEvent.timestamp.between(timestamp - window, timestamp)).all()
    for access in related_events:
        if access.zone_id == incident.zone_id and access.door_id == incident.door_id:
            add_access(incident, access)
    timeline(incident, "ALARM", alarm.description, timestamp, alarm_id=alarm.id, source=source)
    return incident


def correlate_access(event):
    if event.decision != "DENIED":
        return
    key = credential_key(event.zone_id, event.door_id, event.credential_fingerprint)
    incident = active_incident(key, event.timestamp)
    if incident:
        add_access(incident, event)
        incident.updated_at = incident.last_signal_at = event.timestamp


def counts():
    rows = db.session.query(Incident.status, func.count(Incident.id)).group_by(Incident.status)
    return dict(rows.all())

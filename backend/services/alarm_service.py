from datetime import timedelta

from flask import current_app

from ..models import AccessEvent, Alarm, Door, db
from .incident_service import correlate_access, correlate_alarm

DOOR_ALARMS = {
    "FORCED_OPEN": ("DOOR_FORCED_OPEN", "CRITICAL", "The simulated door was forced open."),
    "OFFLINE": ("DOOR_OFFLINE", "WARNING", "The simulated door reported offline."),
    "OPEN": ("DOOR_HELD_OPEN", "HIGH", "The simulated door exceeded its open time limit."),
}


def emit(door, alarm_type, severity, description, timestamp, subject="", related_events=(), source="SIMULATED"):
    key = f"{alarm_type}:{door.id}:{subject}"
    if Alarm.query.filter_by(active_key=key).first() is None:
        alarm = Alarm(
            alarm_type=alarm_type, severity=severity, door_id=door.id, zone_id=door.zone_id,
            description=description, status="ACTIVE", created_at=timestamp, active_key=key,
        )
        db.session.add(alarm)
        incident = correlate_alarm(alarm, subject, related_events, source)
        return alarm, incident
    return None


def evaluate_access(event, door, credential):
    if credential and credential.status == "REVOKED":
        emit(door, "REVOKED_CREDENTIAL", "HIGH", "A revoked credential was presented.",
             event.timestamp, event.credential_fingerprint)
    if event.decision == "DENIED":
        window = timedelta(seconds=current_app.config["DENIAL_WINDOW_SECONDS"])
        denials = AccessEvent.query.filter_by(
            door_id=door.id, decision="DENIED", credential_fingerprint=event.credential_fingerprint
        ).filter(AccessEvent.timestamp.between(event.timestamp - window, event.timestamp))
        key = f"REPEATED_ACCESS_DENIAL:{door.id}:{event.credential_fingerprint}"
        previous = Alarm.query.filter_by(active_key=key).first()
        if previous and previous.acknowledged_at:
            denials = denials.filter(AccessEvent.timestamp > previous.acknowledged_at)
        if denials.count() >= current_app.config["DENIAL_THRESHOLD"]:
            if previous and previous.acknowledged_at:
                previous.active_key = None
                db.session.flush()
            emit(door, "REPEATED_ACCESS_DENIAL", "HIGH",
                 "The same credential was denied repeatedly at this door.",
                 event.timestamp, event.credential_fingerprint)
    correlate_access(event)


def evaluate_door(door, timestamp):
    rule = DOOR_ALARMS.get(door.status)
    if rule is None:
        return False
    if door.status == "OPEN":
        threshold = timedelta(seconds=current_app.config["HELD_OPEN_SECONDS"])
        if timestamp - door.last_updated <= threshold:
            return False
    return bool(emit(door, *rule, timestamp))


def simulate_door(door, status, timestamp):
    if door.status != status:
        evaluate_door(door, timestamp)
        old_rule = DOOR_ALARMS.get(door.status)
        if old_rule:
            alarm = Alarm.query.filter_by(active_key=f"{old_rule[0]}:{door.id}:").first()
            if alarm:
                alarm.active_key = None
                if alarm.status == "ACTIVE":
                    alarm.status = "RESOLVED"
        door.status = status
        door.last_updated = timestamp
    evaluate_door(door, timestamp)


def evaluate_open_doors(timestamp):
    cutoff = timestamp - timedelta(seconds=current_app.config["HELD_OPEN_SECONDS"])
    changed = False
    for door in Door.query.filter_by(status="OPEN").filter(Door.last_updated < cutoff):
        if evaluate_door(door, timestamp):
            changed = True
    return changed

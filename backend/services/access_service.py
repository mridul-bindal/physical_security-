import hashlib
from datetime import UTC
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import current_app

from ..models import AccessEvent, AccessPermission, Credential, Door, db
from .alarm_service import evaluate_access


def now_utc():
    instant = current_app.config["CLOCK"]()
    if instant.utcoffset() is None:
        raise ValueError("The configured clock must return an aware datetime")
    return instant.astimezone(UTC).replace(tzinfo=None)


def in_window(local_time, start, end):
    if start == end:
        return True
    if start < end:
        return start <= local_time < end
    return local_time >= start or local_time < end


def evaluate(door, credential, timestamp):
    if door.status == "OFFLINE":
        return "DOOR_OFFLINE"
    if door.status == "FORCED_OPEN":
        return "DOOR_FORCED_OPEN"
    if credential is None:
        return "UNKNOWN_CREDENTIAL"
    if credential.status != "ACTIVE":
        return f"{credential.status}_CREDENTIAL"
    if timestamp < credential.valid_from:
        return "CREDENTIAL_NOT_YET_VALID"
    if timestamp >= credential.valid_until:
        return "EXPIRED_CREDENTIAL"
    if not credential.employee.is_active:
        return "INACTIVE_EMPLOYEE"

    permissions = AccessPermission.query.filter_by(
        employee_id=credential.employee_id, zone_id=door.zone_id, is_active=True
    ).all()
    if not permissions:
        return "NO_ZONE_PERMISSION"
    valid = [p for p in permissions if p.valid_from <= timestamp < p.valid_until]
    if not valid:
        return "ZONE_PERMISSION_NOT_VALID"

    zone = ZoneInfo(current_app.config["FACILITY_TIMEZONE"])
    local_time = timestamp.replace(tzinfo=UTC).astimezone(zone).time()
    if any(in_window(local_time, p.allowed_start_time, p.allowed_end_time) for p in valid):
        return "ACCESS_GRANTED"
    return "OUTSIDE_ALLOWED_HOURS"


def simulate_access(code, door_id, timestamp):
    door = db.session.get(Door, door_id)
    if door is None:
        return None
    credential = Credential.query.filter_by(credential_code=code).first()
    reason = evaluate(door, credential, timestamp)
    event = AccessEvent(
        employee_id=credential.employee_id if credential else None,
        credential_id=credential.id if credential else None,
        door_id=door.id, zone_id=door.zone_id, timestamp=timestamp,
        decision="GRANTED" if reason == "ACCESS_GRANTED" else "DENIED",
        reason=reason, source="SIMULATED_READER", correlation_id=str(uuid4()),
        credential_fingerprint=hashlib.sha256(code.encode("utf-8")).hexdigest(),
    )
    db.session.add(event)
    db.session.flush()
    evaluate_access(event, door, credential)
    return event

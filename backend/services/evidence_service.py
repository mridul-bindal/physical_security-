import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

from flask import current_app

from ..incident_models import Evidence, TimelineEntry
from ..models import AccessEvent, Alarm, db
from .incident_service import timeline

FILE_PATTERN = re.compile(r"[0-9a-f]{32}\.(json|jpg)")


def evidence_path(filename):
    if not FILE_PATTERN.fullmatch(filename):
        raise ValueError("Invalid evidence filename")
    configured = current_app.config.get("EVIDENCE_DIRECTORY")
    root = Path(configured or (Path(current_app.instance_path) / "evidence"))
    if root.is_symlink():
        raise ValueError("Evidence directory is a symbolic link")
    root = root.resolve()
    path = root / filename
    if path.is_symlink() or not path.resolve().is_relative_to(root):
        raise ValueError("Invalid evidence path")
    return path


def collect(incident, content, timestamp, *, source, media_type, operator_id=None):
    suffix = "json" if media_type == "application/json" else "jpg"
    filename = f"{uuid4().hex}.{suffix}"
    path = evidence_path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(content)
    record = Evidence(incident_id=incident.id, operator_id=operator_id, source=source,
                      media_type=media_type, filename=filename, byte_count=len(content),
                      sha256=hashlib.sha256(content).hexdigest(), created_at=timestamp)
    db.session.add(record)
    timeline(incident, "EVIDENCE", f"Collected {source.lower()} {suffix.upper()} evidence",
             timestamp, operator_id=operator_id)
    return record, path


def snapshot(incident, operator_id, timestamp, serialize):
    entries = TimelineEntry.query.filter_by(incident_id=incident.id).order_by(
        TimelineEntry.timestamp, TimelineEntry.id,
    )
    access, alarms = [], []
    for entry in entries:
        if entry.access_event_id:
            access.append(serialize(db.session.get(AccessEvent, entry.access_event_id)))
        if entry.alarm_id:
            alarms.append({**serialize(db.session.get(Alarm, entry.alarm_id)), "source": entry.source})
    sources = {alarm["source"] for alarm in alarms}
    if access:
        sources.add("SIMULATED")
    source = "MIXED" if len(sources) > 1 else next(iter(sources), "SIMULATED")
    payload = {
        "schema_version": 1, "incident_id": incident.id, "zone_id": incident.zone_id,
        "source": source, "access_events": access, "alarms": alarms,
    }
    content = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return collect(incident, content, timestamp, source=source,
                   media_type="application/json", operator_id=operator_id)


def read_verified(record):
    try:
        path = evidence_path(record.filename)
        with path.open("rb") as stream:
            content = stream.read(record.byte_count + 1)
    except (OSError, ValueError):
        return {"status": "UNAVAILABLE", "actual_sha256": None}, None
    digest = hashlib.sha256(content).hexdigest()
    match = len(content) == record.byte_count and digest == record.sha256
    return {"status": "VERIFIED" if match else "MODIFIED", "actual_sha256": digest}, content if match else None

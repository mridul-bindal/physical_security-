from io import BytesIO

from flask import abort, g, send_file
from sqlalchemy import text

from .incident_models import Evidence, Incident, SEVERITIES, STATUSES, TimelineEntry
from .live import publish_update
from .models import Operator, db
from .routes import ADMIN, SECURITY, api, audit, choice, integer, lookup, paginate, payload, positive_query, protected, serialize, string
from .services.access_service import now_utc
from .services.evidence_service import read_verified, snapshot
from .services.incident_service import timeline

TRANSITIONS = dict(zip(STATUSES, STATUSES[1:]))


def incident_json(record):
    return {key: value for key, value in serialize(record).items()
            if key not in {"correlation_key", "last_signal_at"}}


def evidence_json(record):
    return {key: value for key, value in serialize(record).items() if key != "filename"}


@api.get("/incidents")
@protected()
def incidents():
    result = paginate(Incident, Incident.updated_at, {
        "status": choice(*STATUSES), "severity": choice(*SEVERITIES), "zone_id": positive_query,
        "assigned_to": positive_query,
    })
    for item in result["items"]:
        item.pop("correlation_key")
        item.pop("last_signal_at")
    return result


@api.get("/incidents/assignees")
@protected()
def assignees():
    operators = Operator.query.filter(Operator.is_active.is_(True), Operator.role.in_((ADMIN, SECURITY)))
    return {"items": [{"id": operator.id, "username": operator.username}
                      for operator in operators.order_by(Operator.username)]}


@api.get("/incidents/<int:record_id>")
@protected()
def read_incident(record_id):
    incident = lookup(Incident, record_id)
    history = TimelineEntry.query.filter_by(incident_id=incident.id).order_by(
        TimelineEntry.timestamp, TimelineEntry.id,
    )
    exhibits = Evidence.query.filter_by(incident_id=incident.id).order_by(Evidence.id)
    return {"incident": incident_json(incident), "timeline": [serialize(entry) for entry in history],
            "evidence": [evidence_json(record) for record in exhibits]}


@api.patch("/incidents/<int:record_id>")
@protected(ADMIN, SECURITY)
def update_incident(record_id):
    data = payload({"status": choice(*STATUSES), "assigned_to": integer,
                    "root_cause": string(2000), "corrective_actions": string(2000)}, partial=True)
    db.session.execute(text("BEGIN IMMEDIATE"))
    incident = lookup(Incident, record_id)
    if incident.status == "CLOSED":
        abort(409, "Closed incidents are read-only")
    if "status" in data and data["status"] != TRANSITIONS.get(incident.status):
        abort(409, f"Invalid transition from {incident.status}")
    if "assigned_to" in data:
        operator = lookup(Operator, data["assigned_to"])
        if not operator.is_active or operator.role not in (ADMIN, SECURITY):
            abort(400, "Assignee must be an active security officer or administrator")
    timestamp = now_utc()
    previous_status = incident.status
    for field, value in data.items():
        previous = getattr(incident, field)
        if value != previous:
            setattr(incident, field, value)
            timeline(incident, field.upper(), f"{field.replace('_', ' ').capitalize()}: {value}",
                     timestamp, operator_id=g.operator.id)
    if incident.status in ("RESOLVED", "CLOSED") and not (incident.root_cause and incident.corrective_actions):
        abort(409, "Resolution requires a root cause and corrective actions")
    incident.updated_at = timestamp
    audit_details = {"fields": sorted(data)}
    if incident.status != previous_status:
        audit_details.update(previous_status=previous_status, status=incident.status)
    audit("INCIDENT_UPDATE", incident, audit_details)
    db.session.commit()
    publish_update()
    return incident_json(incident)


@api.post("/incidents/<int:record_id>/notes")
@protected(ADMIN, SECURITY)
def add_note(record_id):
    data = payload({"text": string(4000)}, ("text",))
    db.session.execute(text("BEGIN IMMEDIATE"))
    incident = lookup(Incident, record_id)
    if incident.status == "CLOSED":
        abort(409, "Closed incidents are read-only")
    timestamp = now_utc()
    entry = timeline(incident, "NOTE", data["text"], timestamp, operator_id=g.operator.id)
    incident.updated_at = timestamp
    db.session.flush()
    audit("INCIDENT_NOTE", incident, {"timeline_entry_id": entry.id})
    db.session.commit()
    publish_update()
    return serialize(entry), 201


@api.post("/incidents/<int:record_id>/evidence")
@protected(ADMIN, SECURITY)
def create_evidence(record_id):
    db.session.execute(text("BEGIN IMMEDIATE"))
    incident = lookup(Incident, record_id)
    if incident.status == "CLOSED":
        abort(409, "Closed incidents are read-only")
    timestamp = now_utc()
    record, path = snapshot(incident, g.operator.id, timestamp, serialize)
    try:
        db.session.flush()
        audit("EVIDENCE_COLLECT", incident, {"evidence_id": record.id})
        incident.updated_at = timestamp
        db.session.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    publish_update()
    return evidence_json(record), 201


def incident_evidence(incident_id, evidence_id):
    record = lookup(Evidence, evidence_id)
    if record.incident_id != incident_id:
        abort(404)
    return record


@api.get("/incidents/<int:record_id>/evidence/<int:evidence_id>/verify")
@protected()
def verify_evidence(record_id, evidence_id):
    record = incident_evidence(record_id, evidence_id)
    result, _ = read_verified(record)
    return {**result, "expected_sha256": record.sha256}


@api.get("/incidents/<int:record_id>/evidence/<int:evidence_id>/download")
@protected()
def download_evidence(record_id, evidence_id):
    record = incident_evidence(record_id, evidence_id)
    result, content = read_verified(record)
    if result["status"] != "VERIFIED":
        abort(409, "Evidence could not be verified")
    suffix = "json" if record.media_type == "application/json" else "jpg"
    response = send_file(BytesIO(content), mimetype=record.media_type, as_attachment=True,
                         download_name=f"evidence-{record.id}.{suffix}", max_age=0)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

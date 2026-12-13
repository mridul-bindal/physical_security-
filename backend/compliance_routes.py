from datetime import date

from flask import abort
from sqlalchemy import text

from .compliance_models import (
    CATEGORIES, FINDING_STATES, PRIORITIES, TICKET_STATES, TICKET_TYPES, InspectionFinding, MaintenanceTicket,
)
from .live import publish_update
from .models import Door, SecurityZone, db
from .routes import ADMIN, SECURITY, api, audit, choice, integer, lookup, paginate, payload, positive_query, protected, serialize, string
from .services.access_service import now_utc


def due_date(value):
    if not isinstance(value, str):
        raise ValueError
    parsed = date.fromisoformat(value)
    if value != parsed.isoformat():
        raise ValueError
    return parsed


def risk_value(value):
    if not 1 <= integer(value) <= 5:
        raise ValueError
    return value


FINDING_FIELDS = {
    "zone_id": integer, "category": choice(*CATEGORIES), "description": string(3000),
    "likelihood": risk_value, "impact": risk_value, "responsible_person": string(120),
    "corrective_action": string(3000), "due_date": due_date,
}
TICKET_FIELDS = {
    "equipment_type": choice(*TICKET_TYPES), "zone_id": integer, "door_id": integer,
    "finding_id": integer, "vendor_name": string(120), "assigned_contact": string(120),
    "priority": choice(*PRIORITIES), "description": string(3000), "due_date": due_date,
}
TICKET_UPDATE = {field: TICKET_FIELDS[field] for field in (
    "vendor_name", "assigned_contact", "priority", "description", "due_date",
)}


def finding_json(record):
    return {**serialize(record), "risk_score": record.risk_score, "severity": record.severity}


def persist(record, action, fields, dump=serialize):
    db.session.add(record)
    db.session.flush()
    audit(action, record, {"fields": sorted(fields)})
    db.session.commit()
    publish_update()
    return dump(record)


@api.get("/inspections")
@protected()
def findings():
    return paginate(InspectionFinding, InspectionFinding.updated_at, {
        "zone_id": positive_query, "category": choice(*CATEGORIES), "status": choice(*FINDING_STATES),
    }, dump=finding_json)


@api.post("/inspections")
@protected(ADMIN, SECURITY)
def create_finding():
    data = payload(FINDING_FIELDS, FINDING_FIELDS)
    lookup(SecurityZone, data["zone_id"])
    timestamp = now_utc()
    db.session.execute(text("BEGIN IMMEDIATE"))
    record = InspectionFinding(**data, created_at=timestamp, updated_at=timestamp)
    return persist(record, "INSPECTION_CREATE", data, finding_json), 201


@api.patch("/inspections/<int:record_id>")
@protected(ADMIN, SECURITY)
def update_finding(record_id):
    fields = {**FINDING_FIELDS, "status": choice(*FINDING_STATES)}
    data = payload(fields, partial=True)
    db.session.execute(text("BEGIN IMMEDIATE"))
    record = lookup(InspectionFinding, record_id)
    if record.status == "COMPLETED":
        abort(409, "Completed findings are read-only")
    if "status" in data and FINDING_STATES.index(data["status"]) <= FINDING_STATES.index(record.status):
        abort(409, "Finding status must move forward")
    if "zone_id" in data:
        lookup(SecurityZone, data["zone_id"])
    for key, value in data.items():
        setattr(record, key, value)
    record.updated_at = now_utc()
    if record.status == "COMPLETED":
        record.completed_at = record.updated_at
    return persist(record, "INSPECTION_UPDATE", data, finding_json)


@api.get("/maintenance")
@protected()
def tickets():
    return paginate(MaintenanceTicket, MaintenanceTicket.updated_at, {
        "status": choice(*TICKET_STATES), "priority": choice(*PRIORITIES),
        "zone_id": positive_query, "equipment_type": choice(*TICKET_TYPES),
    })


def ticket_zone(data):
    identifier_fields = {"zone_id", "door_id", "finding_id"}
    kind = data["equipment_type"]
    model, identifier = {
        "INSPECTION_FINDING": (InspectionFinding, "finding_id"),
        "DAMAGED_PHYSICAL_BARRIER": (SecurityZone, "zone_id"),
        "OFFLINE_CAMERA": (Door, "door_id"),
        "FAULTY_DOOR_SENSOR": (Door, "door_id"),
    }[kind]
    if data.keys() & identifier_fields != {identifier}:
        abort(400, f"{kind} requires exactly one association: {identifier}")
    record = lookup(model, data[identifier])
    return record.id if model is SecurityZone else record.zone_id


@api.post("/maintenance")
@protected(ADMIN, SECURITY)
def create_ticket():
    required = TICKET_FIELDS.keys() - {"zone_id", "door_id", "finding_id"}
    data = payload(TICKET_FIELDS, required)
    db.session.execute(text("BEGIN IMMEDIATE"))
    data["zone_id"] = ticket_zone(data)
    timestamp = now_utc()
    record = MaintenanceTicket(**data, created_at=timestamp, updated_at=timestamp)
    return persist(record, "MAINTENANCE_CREATE", data), 201


@api.patch("/maintenance/<int:record_id>")
@protected(ADMIN, SECURITY)
def update_ticket(record_id):
    fields = {**TICKET_UPDATE, "status": choice(*TICKET_STATES), "resolution_notes": string(3000)}
    data = payload(fields, partial=True)
    db.session.execute(text("BEGIN IMMEDIATE"))
    record = lookup(MaintenanceTicket, record_id)
    if record.status == "RESOLVED":
        abort(409, "Resolved tickets are read-only")
    if "status" in data and TICKET_STATES.index(data["status"]) != TICKET_STATES.index(record.status) + 1:
        abort(409, "Ticket status must advance to the next step")
    for key, value in data.items():
        setattr(record, key, value)
    if record.status == "RESOLVED" and not record.resolution_notes:
        abort(409, "Resolving a ticket requires resolution notes")
    record.updated_at = now_utc()
    return persist(record, "MAINTENANCE_UPDATE", data)

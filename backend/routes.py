import hmac
import secrets
from datetime import UTC, date, datetime, time
from functools import wraps

from flask import Blueprint, abort, g, request, session
from sqlalchemy import inspect, text
from werkzeug.security import check_password_hash, generate_password_hash

from .dashboard import overview
from .live import disconnect_session, publish_update
from .models import (
    AccessEvent, AccessPermission, Alarm, AuditLog, Credential, Door, Employee,
    Operator, SecurityZone, db,
)
from .services.access_service import now_utc, simulate_access
from .services.alarm_service import simulate_door

api = Blueprint("api", __name__, url_prefix="/api")
ADMIN = "ADMIN"
SECURITY = "SECURITY_OFFICER"
AUDITOR = "AUDITOR"
DUMMY_HASH = generate_password_hash(secrets.token_hex(24))
PRIVATE_FIELDS = {"password_hash", "credential_fingerprint", "active_key"}


def serialize(record):
    values = {}
    for column in inspect(type(record)).columns:
        if column.key in PRIVATE_FIELDS:
            continue
        value = getattr(record, column.key)
        if isinstance(value, datetime):
            value = value.replace(tzinfo=UTC).isoformat()
        elif isinstance(value, (date, time)):
            value = value.isoformat()
        values[column.key] = value
    return values


def protected(*roles):
    def decorate(handler):
        @wraps(handler)
        def wrapped(*args, **kwargs):
            operator_id = session.get("operator_id")
            operator = db.session.get(Operator, operator_id) if operator_id else None
            if operator is None or not operator.is_active:
                abort(401, "Authentication required")
            if roles and operator.role not in roles:
                abort(403, "Your role cannot perform this operation")
            g.operator = operator
            check_csrf()
            return handler(*args, **kwargs)
        return wrapped
    return decorate


def csrf():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def check_csrf():
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    supplied = request.headers.get("X-CSRF-Token", "")
    expected = session.get("csrf_token")
    if not expected or not supplied.isascii() or not hmac.compare_digest(expected, supplied):
        abort(403, "Invalid or missing CSRF token")


def string(limit, allow_empty=False):
    def parse(value):
        if not isinstance(value, str):
            raise ValueError
        value = value.strip()
        if len(value) > limit or (not value and not allow_empty):
            raise ValueError
        value.encode("utf-8")
        return value
    return parse


def integer(value):
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValueError
    return value


def positive_query(value):
    return integer(int(value))


def boolean(value):
    if type(value) is not bool:
        raise ValueError
    return value


def security_level(value):
    return choice(1, 2, 3, 4)(integer(value))


def choice(*values):
    def parse(value):
        if value not in values:
            raise ValueError
        return value
    return parse


def utc_datetime(value):
    if not isinstance(value, str):
        raise ValueError
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError
    return parsed.astimezone(UTC).replace(tzinfo=None)


def local_time(value):
    if not isinstance(value, str):
        raise ValueError
    parsed = time.fromisoformat(value)
    if parsed.tzinfo is not None:
        raise ValueError
    return parsed


def payload(schema, required=(), partial=False):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data or data.keys() - schema.keys():
        abort(400, "Expected a JSON object with supported fields")
    if not partial and set(required) - data.keys():
        abort(400, f"Missing fields: {', '.join(sorted(set(required) - data.keys()))}")
    parsed = {}
    for field, value in data.items():
        try:
            parsed[field] = schema[field](value)
        except (TypeError, ValueError, OverflowError):
            abort(400, f"Invalid value for {field}")
    return parsed


def lookup(model, record_id):
    if not 1 <= record_id <= 2**63 - 1:
        abort(404)
    record = db.session.get(model, record_id)
    if record is None:
        abort(404, f"{model.__name__} does not exist")
    return record


def audit(action, record, details=None):
    db.session.add(AuditLog(
        operator_id=g.operator.id, action=action, entity_type=type(record).__name__,
        entity_id=record.id, details=details or {}, timestamp=now_utc(),
    ))


@api.get("/health")
def health():
    db.session.execute(text("SELECT 1"))
    return {"status": "ok"}


@api.get("/auth/csrf")
def csrf_endpoint():
    return {"csrf_token": csrf()}


@api.post("/auth/login")
def login():
    check_csrf()
    data = payload({"username": string(100), "password": str_password}, ("username", "password"))
    operator = Operator.query.filter_by(username=data["username"]).first()
    valid = check_password_hash(operator.password_hash if operator else DUMMY_HASH, data["password"])
    if not valid or operator is None or not operator.is_active:
        abort(401, "Invalid username or password")
    session.clear()
    session["operator_id"] = operator.id
    session["socket_session"] = secrets.token_urlsafe(24)
    g.operator = operator
    audit("LOGIN", operator)
    db.session.commit()
    return {"operator": serialize(operator), "csrf_token": csrf()}


def str_password(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 512:
        raise ValueError
    value.encode("utf-8")
    return value


@api.post("/auth/logout")
@protected()
def logout():
    audit("LOGOUT", g.operator)
    db.session.commit()
    disconnect_session(session.get("socket_session"))
    session.clear()
    return "", 204


@api.get("/auth/me")
@protected()
def me():
    return {"operator": serialize(g.operator), "csrf_token": csrf()}


@api.get("/dashboard/overview")
@protected()
def dashboard_overview():
    return overview()


EMPLOYEE_FIELDS = {
    "employee_code": string(80), "full_name": string(120), "department": string(120),
    "designation": string(120), "employment_type": string(80), "is_active": boolean,
}
CREDENTIAL_FIELDS = {
    "employee_id": integer, "credential_code": string(80),
    "status": choice("ACTIVE", "REVOKED", "SUSPENDED"),
    "valid_from": utc_datetime, "valid_until": utc_datetime,
}
PERMISSION_FIELDS = {
    "employee_id": integer, "zone_id": integer, "is_active": boolean,
    "allowed_start_time": local_time, "allowed_end_time": local_time,
    "valid_from": utc_datetime, "valid_until": utc_datetime,
}
ZONE_FIELDS = {
    "zone_code": string(80), "name": string(120), "security_level": security_level,
    "description": string(500, allow_empty=True),
}
REFERENCES = {"employee_id": Employee, "zone_id": SecurityZone}


def save_record(model, schema, record_id=None):
    data = payload(schema, schema.keys() - {"is_active", "description"}, partial=record_id is not None)
    db.session.execute(text("BEGIN IMMEDIATE"))
    record = lookup(model, record_id) if record_id is not None else model()
    for field, value in data.items():
        if field in REFERENCES:
            lookup(REFERENCES[field], value)
        setattr(record, field, value)
    if model in (Credential, AccessPermission) and record.valid_from >= record.valid_until:
        abort(400, "valid_until must be after valid_from")
    if record_id is None and model is Employee:
        record.created_at = now_utc()
    db.session.add(record)
    db.session.flush()
    audit("UPDATE" if record_id is not None else "CREATE", record, {"fields": sorted(data)})
    db.session.commit()
    publish_update()
    return serialize(record), 200 if record_id is not None else 201


def register_resource(path, model, schema=None, readers=()):
    @api.get(path, endpoint=f"list_{model.__name__}")
    @protected(*readers)
    def list_records():
        return {"items": [serialize(row) for row in model.query.order_by(model.id)]}

    if schema is not None:
        @api.post(path, endpoint=f"create_{model.__name__}")
        @protected(ADMIN)
        def create():
            return save_record(model, schema)

        @api.patch(f"{path}/<int:record_id>", endpoint=f"update_{model.__name__}")
        @protected(ADMIN)
        def update(record_id):
            return save_record(model, schema, record_id)


register_resource("/employees", Employee, EMPLOYEE_FIELDS)
register_resource("/credentials", Credential, CREDENTIAL_FIELDS, (ADMIN,))
register_resource("/zones", SecurityZone, ZONE_FIELDS)
register_resource("/doors", Door)
register_resource("/permissions", AccessPermission, PERMISSION_FIELDS)


@api.post("/access/simulate")
@protected(ADMIN, SECURITY)
def access_simulation():
    data = payload({"credential_code": string(80), "door_id": integer}, ("credential_code", "door_id"))
    db.session.execute(text("BEGIN IMMEDIATE"))
    event = simulate_access(data["credential_code"], data["door_id"], now_utc())
    if event is None:
        abort(404, "Door does not exist")
    audit("SIMULATE_ACCESS", event)
    db.session.commit()
    publish_update()
    return serialize(event)


@api.post("/doors/<int:record_id>/simulate")
@protected(ADMIN, SECURITY)
def door_simulation(record_id):
    states = choice("OPEN", "CLOSED", "FORCED_OPEN", "OFFLINE")
    data = payload({"status": states}, ("status",))
    db.session.execute(text("BEGIN IMMEDIATE"))
    door = lookup(Door, record_id)
    simulate_door(door, data["status"], now_utc())
    audit("SIMULATE_DOOR", door, data)
    db.session.commit()
    publish_update()
    return serialize(door)


def paginate(model, timestamp, filters, *, dump=serialize):
    parsers = {"page": positive_query, "per_page": positive_query,
               "from": utc_datetime, "until": utc_datetime, **filters}
    values = {}
    for key, args in request.args.lists():
        if key not in parsers or len(args) != 1:
            abort(400, f"Invalid query parameter: {key}")
        try:
            values[key] = parsers[key](args[0])
        except (TypeError, ValueError, OverflowError):
            abort(400, f"Invalid value for {key}")

    page = values.pop("page", 1)
    size = values.pop("per_page", 25)
    if size > 100 or page > 1_000_000:
        abort(400, "Pagination is out of range")
    start, end = values.pop("from", None), values.pop("until", None)
    if start and end and start >= end:
        abort(400, "until must be after from")
    query = model.query.filter_by(**values)
    if start:
        query = query.filter(timestamp >= start)
    if end:
        query = query.filter(timestamp < end)
    result = query.order_by(timestamp.desc(), model.id.desc()).paginate(
        page=page, per_page=size, error_out=False
    )
    return {"items": [dump(row) for row in result.items], "page": page,
            "per_page": size, "total": result.total, "pages": result.pages}


@api.get("/access/events")
@protected()
def events():
    return paginate(AccessEvent, AccessEvent.timestamp, {
        "door_id": positive_query, "zone_id": positive_query, "employee_id": positive_query,
        "decision": choice("GRANTED", "DENIED"), "reason": string(50),
    })


@api.get("/alarms")
@protected()
def alarms():
    return paginate(Alarm, Alarm.created_at, {
        "door_id": positive_query, "zone_id": positive_query,
        "status": choice("ACTIVE", "ACKNOWLEDGED", "RESOLVED"),
        "severity": choice("WARNING", "HIGH", "CRITICAL"), "alarm_type": string(40),
    })


@api.post("/alarms/<int:record_id>/acknowledge")
@protected(ADMIN, SECURITY)
def acknowledge(record_id):
    db.session.execute(text("BEGIN IMMEDIATE"))
    alarm = lookup(Alarm, record_id)
    if alarm.status == "RESOLVED":
        abort(409, "Alarm is resolved")
    if alarm.status == "ACTIVE":
        alarm.status = "ACKNOWLEDGED"
        alarm.acknowledged_at = now_utc()
        alarm.acknowledged_by = g.operator.id
        if alarm.alarm_type == "REVOKED_CREDENTIAL":
            alarm.active_key = None
        audit("ACKNOWLEDGE", alarm)
    db.session.commit()
    publish_update()
    return serialize(alarm)


@api.get("/audit-logs")
@protected(ADMIN, AUDITOR)
def audit_logs():
    return paginate(AuditLog, AuditLog.timestamp, {
        "operator_id": positive_query, "action": string(60),
    })

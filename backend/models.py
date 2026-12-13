from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import relationship

db = SQLAlchemy()


def reference(table, nullable=False, indexed=True):
    return db.Column(
        db.Integer, ForeignKey(f"{table}.id"), nullable=nullable, index=indexed
    )


def choices(field, *values):
    return CheckConstraint(f"{field} IN {values}")


class Operator(db.Model):
    __table_args__ = (choices("role", "ADMIN", "SECURITY_OFFICER", "AUDITOR"),)
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False)


class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_code = db.Column(db.String(80), nullable=False, unique=True)
    full_name = db.Column(db.String(120), nullable=False)
    department = db.Column(db.String(120), nullable=False)
    designation = db.Column(db.String(120), nullable=False)
    employment_type = db.Column(db.String(80), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False)


class Credential(db.Model):
    __table_args__ = (choices("status", "ACTIVE", "REVOKED", "SUSPENDED"),
                      CheckConstraint("valid_from < valid_until"))
    id = db.Column(db.Integer, primary_key=True)
    employee_id = reference("employee")
    employee = relationship(Employee, backref="credentials")
    credential_code = db.Column(db.String(80), nullable=False, unique=True)
    status = db.Column(db.String(20), nullable=False)
    valid_from = db.Column(db.DateTime, nullable=False)
    valid_until = db.Column(db.DateTime, nullable=False)


class SecurityZone(db.Model):
    __table_args__ = (CheckConstraint("security_level BETWEEN 1 AND 4"),)
    id = db.Column(db.Integer, primary_key=True)
    zone_code = db.Column(db.String(80), nullable=False, unique=True)
    name = db.Column(db.String(120), nullable=False)
    security_level = db.Column(db.Integer, nullable=False)
    description = db.Column(db.String(500), nullable=False, default="")


class Door(db.Model):
    __table_args__ = (choices("status", "CLOSED", "OPEN", "FORCED_OPEN", "OFFLINE"),)
    id = db.Column(db.Integer, primary_key=True)
    door_code = db.Column(db.String(80), nullable=False, unique=True)
    zone_id = reference("security_zone")
    zone = relationship(SecurityZone, backref="doors")
    name = db.Column(db.String(120), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    last_updated = db.Column(db.DateTime, nullable=False)


class AccessPermission(db.Model):
    __table_args__ = (CheckConstraint("valid_from < valid_until"),
                      Index("ix_permission_employee_zone", "employee_id", "zone_id"))
    id = db.Column(db.Integer, primary_key=True)
    employee_id = reference("employee")
    employee = relationship(Employee, backref="permissions")
    zone_id = reference("security_zone")
    zone = relationship(SecurityZone, backref="permissions")
    allowed_start_time = db.Column(db.Time, nullable=False)
    allowed_end_time = db.Column(db.Time, nullable=False)
    valid_from = db.Column(db.DateTime, nullable=False)
    valid_until = db.Column(db.DateTime, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class AccessEvent(db.Model):
    __table_args__ = (
        choices("decision", "GRANTED", "DENIED"),
        Index("ix_event_denials", "door_id", "credential_fingerprint", "decision", "timestamp"),
    )
    id = db.Column(db.Integer, primary_key=True)
    employee_id = reference("employee", nullable=True)
    credential_id = reference("credential", nullable=True)
    door_id = reference("door")
    zone_id = reference("security_zone")
    employee = relationship(Employee)
    credential = relationship(Credential)
    door = relationship(Door)
    zone = relationship(SecurityZone)
    timestamp = db.Column(db.DateTime, nullable=False, index=True)
    decision = db.Column(db.String(10), nullable=False)
    reason = db.Column(db.String(50), nullable=False)
    source = db.Column(db.String(30), nullable=False)
    correlation_id = db.Column(db.String(36), nullable=False, unique=True)
    credential_fingerprint = db.Column(db.String(64), nullable=False)


class Alarm(db.Model):
    __table_args__ = (
        choices("status", "ACTIVE", "ACKNOWLEDGED", "RESOLVED"),
        choices("severity", "WARNING", "HIGH", "CRITICAL"),
        UniqueConstraint("active_key"),
    )
    id = db.Column(db.Integer, primary_key=True)
    alarm_type = db.Column(db.String(40), nullable=False)
    severity = db.Column(db.String(10), nullable=False)
    door_id = reference("door")
    zone_id = reference("security_zone")
    door = relationship(Door)
    zone = relationship(SecurityZone)
    description = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(15), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, index=True)
    acknowledged_at = db.Column(db.DateTime)
    acknowledged_by = reference("operator", nullable=True)
    operator = relationship(Operator)
    active_key = db.Column(db.String(150))


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    operator_id = reference("operator")
    operator = relationship(Operator)
    action = db.Column(db.String(60), nullable=False)
    entity_type = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    details = db.Column(db.JSON, nullable=False)
    timestamp = db.Column(db.DateTime, nullable=False, index=True)

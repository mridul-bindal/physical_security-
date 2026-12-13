import os
from datetime import time, timedelta

import click
from flask.cli import with_appcontext
from sqlalchemy import text
from werkzeug.security import generate_password_hash

from .models import AccessPermission, Credential, Door, Employee, Operator, SecurityZone, db
from .services.access_service import now_utc

ZONES = [
    ("REC", "Reception", 1),
    ("SOC", "Security Operations Center", 2),
    ("HALL-A", "Server Hall A", 3),
    ("HALL-B", "Server Hall B", 3),
    ("POWER", "Electrical and Power Room", 4),
    ("LOAD", "Loading Bay", 2),
]
EMPLOYEES = [
    ("Avery Stone", "Security", "Security Officer", "EMPLOYEE", ("REC", "SOC", "LOAD")),
    ("Morgan Vale", "Engineering", "Data Center Engineer", "EMPLOYEE", ("HALL-A", "HALL-B")),
    ("Robin Ellis", "Facilities", "Electrical Engineer", "EMPLOYEE", ("POWER",)),
    ("Casey Reed", "Facilities", "Maintenance Contractor", "CONTRACTOR", ("HALL-B",)),
    ("Jordan Park", "Logistics", "Vendor Representative", "VENDOR", ("LOAD",)),
    ("Taylor Quinn", "Administration", "Receptionist", "EMPLOYEE", ("REC",)),
    ("Riley Lane", "Engineering", "Support Technician", "EMPLOYEE", ("HALL-A",)),
    ("Jamie Wells", "Facilities", "Facilities Technician", "EMPLOYEE", ("POWER",)),
]
OPERATORS = [
    ("ADMIN", "admin", "DataGuard-Admin-Local!"),
    ("SECURITY_OFFICER", "security", "DataGuard-Security-Local!"),
    ("AUDITOR", "auditor", "DataGuard-Auditor-Local!"),
]


def ensure(model, identity, **defaults):
    record = model.query.filter_by(**identity).first()
    if record is None:
        record = model(**identity, **defaults)
        db.session.add(record)
        db.session.flush()
    return record


def seed():
    db.session.execute(text("BEGIN IMMEDIATE"))
    now = now_utc()
    start, end = now - timedelta(days=30), now + timedelta(days=365)
    zones = {}
    for code, name, level in ZONES:
        zone = ensure(SecurityZone, {"zone_code": code}, name=name, security_level=level,
                      description=f"Demonstration access zone for {name}.")
        zones[code] = zone.id
        ensure(Door, {"door_code": f"{code}-01"}, name=f"{name} entrance", zone_id=zone.id,
               status="CLOSED", last_updated=now)

    for index, (name, department, job, kind, allowed_zones) in enumerate(EMPLOYEES, 1):
        employee = ensure(Employee, {"employee_code": f"EMP-{index:03}"}, full_name=name,
                          department=department, designation=job, employment_type=kind,
                          created_at=now)
        ensure(Credential, {"credential_code": f"CARD-{index:03}"}, employee_id=employee.id,
               status="REVOKED" if index == 8 else "ACTIVE", valid_from=start,
               valid_until=now - timedelta(days=1) if index == 7 else end)
        start_time, end_time = {
            4: (time(22), time(6)), 5: (time(9), time(17)),
        }.get(index, (time(0), time(0)))
        for code in allowed_zones:
            ensure(AccessPermission, {"employee_id": employee.id, "zone_id": zones[code]},
                   allowed_start_time=start_time, allowed_end_time=end_time,
                   valid_from=start, valid_until=end)

    for role, default_username, default_password in OPERATORS:
        username = os.getenv(f"DATAGUARD_{role}_USERNAME", default_username)
        password = os.getenv(f"DATAGUARD_{role}_PASSWORD", default_password)
        if not username or not password:
            raise click.ClickException(f"Username and password must be supplied for {role}")
        operator = Operator.query.filter_by(username=username).first()
        if operator and operator.role != role:
            raise click.ClickException(f"The demo username {username} belongs to a different role")
        if operator is None:
            db.session.add(Operator(username=username, password_hash=generate_password_hash(password),
                                    role=role, created_at=now))
    db.session.commit()


@click.command("seed")
@with_appcontext
def seed_command():
    seed()
    click.echo("DataGuard demo records are ready.")

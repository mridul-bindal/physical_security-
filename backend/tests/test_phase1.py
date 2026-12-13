from datetime import UTC, datetime, time, timedelta

import pytest

from backend.app import create_app
from backend.models import (
    AccessEvent, AccessPermission, Alarm, Credential, Door, Employee, Operator, SecurityZone, db,
)
from backend.services.alarm_service import evaluate_open_doors
from backend.services.access_service import now_utc
from werkzeug.security import generate_password_hash


class Clock:
    value = datetime(2026, 1, 15, 5, 30, tzinfo=UTC)

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += timedelta(seconds=seconds)


@pytest.fixture
def environment(tmp_path):
    clock = Clock()
    uri = "sqlite:///" + (tmp_path / "phase1.sqlite").as_posix()
    settings = {
        "TESTING": True, "SQLALCHEMY_DATABASE_URI": uri, "CLOCK": clock,
        "FACILITY_TIMEZONE": "Asia/Kolkata", "ALARM_POLL_SECONDS": 0,
        "SECRET_KEY": "test-session-key",
    }
    app = create_app(settings)
    with app.app_context():
        now = now_utc()
        for role in ("ADMIN", "SECURITY_OFFICER", "AUDITOR"):
            db.session.add(Operator(username=role, role=role, created_at=now,
                                    password_hash=generate_password_hash("test-password")))
        employee = Employee(employee_code="T01", full_name="Test Employee", department="Lab",
                            designation="Tester", employment_type="TEST", created_at=now)
        zones = [SecurityZone(zone_code=f"T{i}", name=f"Test zone {i}", security_level=i)
                 for i in (1, 2)]
        db.session.add_all([employee, *zones])
        db.session.flush()
        doors = [Door(door_code=f"TD{i}", zone_id=zone.id, name=f"Test door {i}",
                      status="CLOSED", last_updated=now) for i, zone in enumerate(zones, 1)]
        start, end = now - timedelta(days=1), now + timedelta(days=1)
        for code, status, expiry in (("VALID", "ACTIVE", end), ("REVOKED", "REVOKED", end),
                                     ("EXPIRED", "ACTIVE", now - timedelta(hours=1))):
            db.session.add(Credential(employee_id=employee.id, credential_code=code, status=status,
                                      valid_from=start, valid_until=expiry))
        db.session.add(AccessPermission(employee_id=employee.id, zone_id=zones[0].id,
                                        allowed_start_time=time(9), allowed_end_time=time(17),
                                        valid_from=start, valid_until=end))
        db.session.add_all(doors)
        db.session.commit()
    return app, clock, settings


def signin(client, username="SECURITY_OFFICER", password="test-password"):
    token = client.get("/api/auth/csrf").json["csrf_token"]
    return client.post("/api/auth/login", json={"username": username, "password": password},
                       headers={"X-CSRF-Token": token})


@pytest.fixture
def operator(environment):
    client = environment[0].test_client()
    token = signin(client).json["csrf_token"]
    return client, {"X-CSRF-Token": token}


def attempt(operator, code="VALID", door=1):
    client, headers = operator
    response = client.post("/api/access/simulate", json={"credential_code": code, "door_id": door},
                           headers=headers)
    assert response.status_code == 200, response.json
    return response.json


def door_status(operator, status):
    client, headers = operator
    response = client.post("/api/doors/1/simulate", json={"status": status}, headers=headers)
    assert response.status_code == 200, response.json


def alarms(operator, kind):
    response = operator[0].get("/api/alarms", query_string={"alarm_type": kind})
    assert response.status_code == 200
    return response.json["items"]


def test_p1_t01_health(environment):
    assert environment[0].test_client().get("/api/health").status_code == 200


def test_p1_t02_login(environment):
    client = environment[0].test_client()
    assert signin(client).status_code == 200
    assert client.get("/api/auth/me").json["operator"]["role"] == "SECURITY_OFFICER"


def test_p1_t03_bad_password(environment):
    client = environment[0].test_client()
    assert signin(client, password="wrong").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_p1_t04_unauthenticated(environment):
    assert environment[0].test_client().get("/api/employees").status_code == 401


def test_p1_t05_auditor_cannot_create_employee(environment):
    client = environment[0].test_client()
    token = signin(client, "AUDITOR").json["csrf_token"]
    response = client.post("/api/employees", json={"full_name": "Blocked"},
                           headers={"X-CSRF-Token": token})
    assert response.status_code == 403


def test_p1_t06_granted(operator):
    assert attempt(operator)["decision"] == "GRANTED"


def test_p1_t07_no_zone_permission(operator):
    event = attempt(operator, door=2)
    assert (event["decision"], event["reason"]) == ("DENIED", "NO_ZONE_PERMISSION")


def test_p1_t08_unknown_credential_persists(environment, operator):
    event = attempt(operator, "UNKNOWN")
    assert (event["decision"], event["reason"]) == ("DENIED", "UNKNOWN_CREDENTIAL")
    with environment[0].app_context():
        stored = db.session.get(AccessEvent, event["id"])
        assert stored and stored.employee_id is None and stored.credential_id is None


def test_p1_t09_revoked_credential(operator):
    event = attempt(operator, "REVOKED")
    assert (event["decision"], event["reason"]) == ("DENIED", "REVOKED_CREDENTIAL")
    assert [alarm["severity"] for alarm in alarms(operator, "REVOKED_CREDENTIAL")] == ["HIGH"]


def test_p1_t10_expired_credential(operator):
    assert attempt(operator, "EXPIRED")["reason"] == "EXPIRED_CREDENTIAL"


def test_p1_t11_inactive_employee(environment, operator):
    with environment[0].app_context():
        db.session.get(Employee, 1).is_active = False
        db.session.commit()
    assert attempt(operator)["reason"] == "INACTIVE_EMPLOYEE"


def test_p1_t12_outside_hours(environment, operator):
    environment[1].advance(7 * 3600)
    assert attempt(operator)["reason"] == "OUTSIDE_ALLOWED_HOURS"


def test_p1_t13_overnight(environment, operator):
    with environment[0].app_context():
        permission = db.session.get(AccessPermission, 1)
        permission.allowed_start_time = time(22)
        permission.allowed_end_time = time(6)
        db.session.commit()
    environment[1].advance(12 * 3600)
    assert attempt(operator)["decision"] == "GRANTED"
    environment[1].advance(4 * 3600)
    assert attempt(operator)["decision"] == "GRANTED"


def test_p1_t14_offline(operator):
    door_status(operator, "OFFLINE")
    assert attempt(operator)["reason"] == "DOOR_OFFLINE"
    assert [alarm["severity"] for alarm in alarms(operator, "DOOR_OFFLINE")] == ["WARNING"]


def test_p1_t15_two_denials(operator):
    for _ in range(2):
        attempt(operator, "UNKNOWN")
    assert alarms(operator, "REPEATED_ACCESS_DENIAL") == []


def test_p1_t16_three_denials(environment, operator):
    attempt(operator, "UNKNOWN")
    environment[1].advance(150)
    attempt(operator, "UNKNOWN")
    environment[1].advance(150)
    attempt(operator, "UNKNOWN")
    assert len(alarms(operator, "REPEATED_ACCESS_DENIAL")) == 1


def test_p1_t17_outside_rolling_window(environment, operator):
    attempt(operator, "UNKNOWN")
    environment[1].advance(301)
    for _ in range(2):
        attempt(operator, "UNKNOWN")
    assert alarms(operator, "REPEATED_ACCESS_DENIAL") == []


def test_p1_t18_duplicate_alarm(operator):
    for _ in range(4):
        attempt(operator, "UNKNOWN")
    assert len(alarms(operator, "REPEATED_ACCESS_DENIAL")) == 1


def test_p1_t19_forced_open(operator):
    door_status(operator, "FORCED_OPEN")
    assert [alarm["severity"] for alarm in alarms(operator, "DOOR_FORCED_OPEN")] == ["CRITICAL"]


def test_p1_t20_held_open(environment, operator):
    door_status(operator, "OPEN")
    environment[1].advance(30)
    with environment[0].app_context():
        evaluate_open_doors(now_utc())
        db.session.commit()
    assert alarms(operator, "DOOR_HELD_OPEN") == []
    environment[1].advance(1)
    with environment[0].app_context():
        evaluate_open_doors(now_utc())
        db.session.commit()
    assert len(alarms(operator, "DOOR_HELD_OPEN")) == 1


def test_p1_t21_acknowledgment(environment, operator):
    door_status(operator, "FORCED_OPEN")
    alarm_id = alarms(operator, "DOOR_FORCED_OPEN")[0]["id"]
    client, headers = operator
    response = client.post(f"/api/alarms/{alarm_id}/acknowledge", headers=headers)
    assert response.json["status"] == "ACKNOWLEDGED"
    assert response.json["acknowledged_at"]
    audit_client = environment[0].test_client()
    signin(audit_client, "AUDITOR")
    rows = audit_client.get("/api/audit-logs?action=ACKNOWLEDGE").json["items"]
    assert [(row["entity_id"], row["operator_id"]) for row in rows] == [
        (alarm_id, response.json["acknowledged_by"])
    ]


def test_p1_t22_invalid_payload(operator):
    client, headers = operator
    response = client.post("/api/access/simulate",
                           json={"door_id": "bad", "credential_code": "VALID"}, headers=headers)
    assert response.status_code == 400
    assert response.json["error"] == "Invalid value for door_id"
    assert client.get("/api/health").status_code == 200


def test_p1_t23_seed_is_idempotent(tmp_path, monkeypatch):
    for role in ("ADMIN", "SECURITY_OFFICER", "AUDITOR"):
        monkeypatch.delenv(f"DATAGUARD_{role}_USERNAME", raising=False)
        monkeypatch.delenv(f"DATAGUARD_{role}_PASSWORD", raising=False)
    config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///" + (tmp_path / "seed.sqlite").as_posix(),
    }
    app = create_app(config)
    runner = app.test_cli_runner()
    models = (Operator, Employee, Credential, SecurityZone, Door, AccessPermission)
    for _ in range(2):
        result = runner.invoke(args=["seed"])
        assert result.exit_code == 0, result.output
        with app.app_context():
            assert [model.query.count() for model in models] == [3, 8, 8, 6, 6, 11]


def test_p1_t24_password_hash(environment):
    with environment[0].app_context():
        operator = Operator.query.filter_by(username="ADMIN").one()
        assert "test-password" not in operator.password_hash


def test_p1_t25_restart(environment, operator):
    event = attempt(operator)
    door_status(operator, "FORCED_OPEN")
    restarted = create_app(environment[2])
    with restarted.app_context():
        assert db.session.get(AccessEvent, event["id"]).decision == "GRANTED"
        assert Alarm.query.filter_by(alarm_type="DOOR_FORCED_OPEN").count() == 1


def test_csrf_and_cors(environment, operator):
    client, headers = operator
    assert client.post("/api/auth/logout").status_code == 403
    allowed = client.options("/api/access/simulate", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type, X-CSRF-Token",
    })
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert allowed.headers["Access-Control-Allow-Credentials"] == "true"
    blocked = client.get("/api/health", headers={"Origin": "https://external.example"})
    assert "Access-Control-Allow-Origin" not in blocked.headers
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_admin_management_and_event_pagination(environment, operator):
    client = environment[0].test_client()
    headers = {"X-CSRF-Token": signin(client, "ADMIN").json["csrf_token"]}
    response = client.post("/api/zones", headers=headers, json={
        "zone_code": "QA", "name": "QA", "security_level": 2,
    })
    assert response.status_code == 201
    assert client.patch(f"/api/zones/{response.json['id']}", headers=headers,
                        json={"description": "QA zone"}).status_code == 200
    for code in ("INVALID-A", "VALID", "INVALID-B"):
        attempt(operator, code)
    page = client.get("/api/access/events?decision=DENIED&per_page=1&page=2").json
    assert page["total"] == 2 and len(page["items"]) == 1 and page["items"][0]["id"] == 1


def test_phase2_dashboard_counts_and_zone_state(environment, operator):
    app, clock, _ = environment
    route = "/api/dashboard/overview"
    assert app.test_client().get(route).status_code == 401
    assert attempt(operator)["decision"] == "GRANTED"
    for _ in range(3):
        attempt(operator, "UNKNOWN")
    result = operator[0].get(route).json
    assert result["events_24h"] == {"granted": 1, "denied": 3}
    assert result["doors"] == {"CLOSED": 2}
    assert result["active_alarms"] == 1
    assert result["zone_activity"]["1"] == {
        "recent_denials": 3, "active_alarms": 1, "critical_alarms": 0,
    }
    assert "2" not in result["zone_activity"]
    clock.advance(result["recent_denial_seconds"] + 1)
    refreshed = operator[0].get(route).json
    assert refreshed["zone_activity"]["1"]["recent_denials"] == 0
    assert refreshed["events_24h"]["denied"] == 3
    clock.advance(86400)
    assert operator[0].get(route).json["events_24h"] == {"granted": 0, "denied": 0}


def test_phase2_live_updates_require_session_and_follow_commit(environment, operator):
    from backend.live import socketio

    app = environment[0]
    assert not socketio.test_client(app).is_connected()
    auditor = app.test_client()
    token = signin(auditor, "AUDITOR").json["csrf_token"]
    receiver = socketio.test_client(app, flask_test_client=auditor)
    assert receiver.is_connected()
    event = attempt(operator, "REVOKED")
    assert [entry["name"] for entry in receiver.get_received()] == ["operations:updated"]
    assert auditor.get("/api/access/events").json["items"][0]["id"] == event["id"]
    assert auditor.get("/api/alarms").json["items"][0]["alarm_type"] == "REVOKED_CREDENTIAL"
    assert auditor.post("/api/access/simulate", headers={"X-CSRF-Token": token}, json={
        "credential_code": "VALID", "door_id": 1,
    }).status_code == 403
    assert receiver.get_received() == []
    assert auditor.post("/api/auth/logout", headers={"X-CSRF-Token": token}).status_code == 204
    assert not receiver.is_connected()

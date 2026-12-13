from datetime import timedelta

import pytest
from sqlalchemy import text

from backend.incident_models import Evidence, Incident, TimelineEntry
from backend.live import socketio
from backend.models import Alarm, AuditLog, SecurityZone, db
from backend.services.evidence_service import evidence_path
from backend.services.incident_service import correlate_alarm
from test_phase1 import attempt, door_status, environment, operator, signin


@pytest.fixture(autouse=True)
def isolate_evidence(environment, tmp_path):
    environment[0].config["EVIDENCE_DIRECTORY"] = tmp_path / "evidence"


def items(operator, query=""):
    return operator[0].get("/api/incidents" + query).json["items"]


def incident(operator, credential="REVOKED", door=1):
    attempt(operator, credential, door)
    return items(operator)[0]["id"]


def data(operator, incident_id):
    return operator[0].get(f"/api/incidents/{incident_id}").json


def write(operator, path, data=None, method="POST"):
    return operator[0].open("/api" + path, method=method, json=data, headers=operator[1])


def patch(operator, incident_id, **fields):
    return write(operator, f"/incidents/{incident_id}", fields, "PATCH")


def snapshot(operator, incident_id):
    response = write(operator, f"/incidents/{incident_id}/evidence")
    assert response.status_code == 201
    return response.json


def evidence_url(incident_id, evidence):
    return f"/api/incidents/{incident_id}/evidence/{evidence['id']}"


def test_p3_01_access_alarm_creates_incident(operator):
    row = data(operator, incident(operator))
    assert row["incident"]["status"] == "OPEN"
    assert {entry["kind"] for entry in row["timeline"]} == {"ACCESS_EVENT", "ALARM"}


def test_p3_02_repeat_denial_threshold(operator):
    for _ in range(2):
        attempt(operator, "UNKNOWN")
    assert not items(operator)
    attempt(operator, "UNKNOWN")
    entry = data(operator, items(operator)[0]["id"])
    assert len(entry["timeline"]) == 4


def test_p3_03_same_alarm_is_idempotent(environment, operator):
    key = incident(operator)
    with environment[0].app_context():
        alarm = Alarm.query.one()
        assert correlate_alarm(alarm, "ignored").id == key
        db.session.commit()
        assert Incident.query.count() == 1
        assert TimelineEntry.query.filter_by(alarm_id=alarm.id).count() == 1


def test_p3_04_same_credential_links_related_alarm(operator):
    key = incident(operator)
    for _ in range(3):
        attempt(operator, "REVOKED")
    assert len(items(operator)) == 1
    assert sum(entry["kind"] == "ALARM" for entry in data(operator, key)["timeline"]) == 2


def test_p3_05_other_zone_and_credential_excluded(operator):
    wrong_zone = attempt(operator, "UNKNOWN", 2)
    another = attempt(operator, "DIFFERENT")
    for _ in range(3):
        relevant = attempt(operator, "UNKNOWN")
    entries = data(operator, items(operator)[0]["id"])["timeline"]
    links = {entry["access_event_id"] for entry in entries}
    assert relevant["id"] in links
    assert wrong_zone["id"] not in links and another["id"] not in links


def test_p3_06_chronological_timeline(environment, operator):
    for offset in (0, 1, 20):
        environment[1].advance(offset)
        attempt(operator, "UNKNOWN")
    entries = data(operator, items(operator)[0]["id"])["timeline"]
    assert entries == sorted(entries, key=lambda entry: (entry["timestamp"], entry["id"]))


def test_p3_07_severity_classification(operator):
    incident(operator)
    door_status(operator, "FORCED_OPEN")
    assert {item["severity"] for item in items(operator)} == {"HIGH", "CRITICAL"}


def test_p3_08_equipment_only_warning_excluded(operator):
    door_status(operator, "OFFLINE")
    assert not items(operator)


def test_p3_09_window_prevents_stale_links(environment, operator):
    stale = attempt(operator, "UNKNOWN")
    environment[1].advance(301)
    for _ in range(3):
        attempt(operator, "UNKNOWN")
    assert stale["id"] not in {entry["access_event_id"] for entry in
                                data(operator, items(operator)[0]["id"])["timeline"]}


def test_p3_10_filters(operator):
    incident(operator, door=2)
    door_status(operator, "FORCED_OPEN")
    assert len(items(operator, "?status=OPEN&severity=CRITICAL&zone_id=1")) == 1
    assert not items(operator, "?status=CLOSED")


def test_p3_11_complete_lifecycle(operator):
    key = incident(operator)
    for state in ("ACKNOWLEDGED", "INVESTIGATING"):
        assert patch(operator, key, status=state).json["status"] == state
    resolved = patch(operator, key, status="RESOLVED", root_cause="Revoked badge",
                     corrective_actions="Confirmed badge deactivation")
    assert resolved.json["status"] == "RESOLVED"
    assert patch(operator, key, status="CLOSED").json["status"] == "CLOSED"


def test_p3_12_invalid_transitions_rejected(operator):
    key = incident(operator)
    assert patch(operator, key, status="INVESTIGATING").status_code == 409
    assert data(operator, key)["incident"]["status"] == "OPEN"


def test_p3_13_resolution_requires_findings(operator):
    key = incident(operator)
    patch(operator, key, status="ACKNOWLEDGED")
    patch(operator, key, status="INVESTIGATING")
    assert patch(operator, key, status="RESOLVED").status_code == 409


def test_p3_14_assignment_restricted(operator):
    key = incident(operator)
    choices = operator[0].get("/api/incidents/assignees").json["items"]
    assert len(choices) == 2
    assert patch(operator, key, assigned_to=choices[0]["id"]).json["assigned_to"] == choices[0]["id"]
    assert patch(operator, key, assigned_to=3).status_code == 400


def test_p3_15_auditor_read_only(environment, operator):
    key = incident(operator)
    client = environment[0].test_client()
    token = signin(client, "AUDITOR").json["csrf_token"]
    auditor = client, {"X-CSRF-Token": token}
    assert client.get(f"/api/incidents/{key}").status_code == 200
    assert patch(auditor, key, status="ACKNOWLEDGED").status_code == 403
    assert write(auditor, f"/incidents/{key}/notes", {"text": "Denied"}).status_code == 403


def test_p3_16_notes_and_changes_audited(environment, operator):
    key = incident(operator)
    patch(operator, key, root_cause="Test cause")
    assert write(operator, f"/incidents/{key}/notes", {"text": "Reviewed badge activity"}).status_code == 201
    assert any(entry["message"] == "Reviewed badge activity" for entry in data(operator, key)["timeline"])
    with environment[0].app_context():
        assert AuditLog.query.filter_by(action="INCIDENT_NOTE", entity_id=key).count() == 1
        assert AuditLog.query.filter_by(action="INCIDENT_UPDATE", entity_id=key).count() == 1


def test_p3_17_incident_live_update_and_summary(environment, operator):
    connection = socketio.test_client(environment[0], flask_test_client=operator[0])
    incident(operator)
    assert [entry["name"] for entry in connection.get_received()] == ["operations:updated"]
    assert operator[0].get("/api/dashboard/overview").json["incident_counts"] == {"OPEN": 1}
    connection.disconnect()


def test_p3_18_evidence_snapshot_and_hash(operator):
    key = incident(operator)
    evidence = snapshot(operator, key)
    assert evidence["source"] == "SIMULATED" and len(evidence["sha256"]) == 64
    client = operator[0]
    path = evidence_url(key, evidence)
    assert client.get(path + "/verify").json["status"] == "VERIFIED"
    content = client.get(path + "/download").json
    assert len(content["access_events"]) == len(content["alarms"]) == 1


def test_p3_19_evidence_detects_modified_file(environment, operator):
    key = incident(operator)
    evidence = snapshot(operator, key)
    with environment[0].app_context():
        record = db.session.get(Evidence, evidence["id"])
        evidence_path(record.filename).write_bytes(b"modified")
    path = evidence_url(key, evidence)
    assert operator[0].get(path + "/verify").json["status"] == "MODIFIED"
    assert operator[0].get(path + "/download").status_code == 409


def test_p3_20_evidence_requires_session_and_link(environment, operator):
    key = incident(operator)
    evidence = snapshot(operator, key)
    path = evidence_url(key, evidence)
    guest = environment[0].test_client()
    assert guest.get(path + "/download").status_code == 401
    assert operator[0].get(evidence_url(key + 1, evidence) + "/download").status_code == 404


def test_p3_21_evidence_path_traversal_rejected(environment, operator):
    key = incident(operator)
    evidence = snapshot(operator, key)
    with environment[0].app_context():
        record = db.session.get(Evidence, evidence["id"])
        record.filename = "../private.json"
        db.session.commit()
    assert operator[0].get(evidence_url(key, evidence) + "/verify").json["status"] == "UNAVAILABLE"


def test_p3_22_distinct_simulated_crossings_correlate_with_grant(environment, operator):
    grant = attempt(operator)
    environment[1].advance(1)
    response = write(operator, "/surveillance/simulate", {"door_id": 1, "scenario": "CROSSINGS"})
    assert response.status_code == 200
    assert response.json["crossings"] == 2 and response.json["mode"] == "SIMULATED"
    assert response.json["latency_ms"] is None and response.json["alarm_ids"]
    row = data(operator, items(operator)[0]["id"])
    assert grant["id"] in {entry["access_event_id"] for entry in row["timeline"]}


def test_p3_23_two_grants_cover_two_crossings(environment, operator):
    attempt(operator)
    attempt(operator)
    environment[1].advance(1)
    response = write(operator, "/surveillance/simulate", {"door_id": 1, "scenario": "CROSSINGS"})
    assert response.json["crossings"] == 2 and not response.json["alarm_ids"]
    assert not items(operator)


def test_p3_24_restricted_zone_simulated_occupancy(environment, operator):
    with environment[0].app_context():
        db.session.get(SecurityZone, 2).security_level = 3
        db.session.commit()
    for door, expected in ((1, False), (2, True)):
        response = write(operator, "/surveillance/simulate", {"door_id": door, "scenario": "OCCUPANCY"})
        assert bool(response.json["alarm_ids"]) is expected
    assert items(operator)[0]["zone_id"] == 2


def test_p3_25_camera_unavailable_leaves_core_working(environment, operator, tmp_path):
    app = environment[0]
    app.config["YOLO_MODEL_PATH"] = tmp_path / "missing.pt"
    assert write(operator, "/surveillance/start", {"door_id": 1}).status_code == 202
    camera = app.extensions["camera"]
    camera.thread.join(timeout=5)
    assert not camera.thread.is_alive()
    assert operator[0].get("/api/surveillance/status").json["status"] == "UNAVAILABLE"
    assert operator[0].get("/api/alarms?alarm_type=CAMERA_UNAVAILABLE").json["total"] == 1
    assert attempt(operator)["decision"] == "GRANTED"
    with app.app_context():
        assert db.session.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_one_grant_and_one_distinct_crossing_are_permitted(environment, operator):
    from backend.services.surveillance_service import CrossingMonitor, box, evaluate

    attempt(operator)
    with environment[0].app_context():
        now = environment[1].value.replace(tzinfo=None)
        monitor = CrossingMonitor()
        samples = [(now, [box(.37, .5)]), (now + timedelta(seconds=1), [box(.60, .5)])]
        assert evaluate(monitor, 1, samples, "SIMULATED") == []
        assert len(monitor.crossings) == 1


def test_repeated_frames_of_same_track_count_one_crossing(environment):
    from backend.services.surveillance_service import CrossingMonitor, box

    now = environment[1].value.replace(tzinfo=None)
    monitor = CrossingMonitor()
    for index, position in enumerate((.37, .60, .61, .38, .60, .62)):
        monitor.observe(now + timedelta(milliseconds=250 * index), [box(position, .5)])
    assert monitor.next_id == 1
    assert len(monitor.crossings) == 1


def test_brief_restricted_occupancy_does_not_alert(environment):
    from backend.services.surveillance_service import CrossingMonitor, box, evaluate

    with environment[0].app_context():
        db.session.get(SecurityZone, 2).security_level = 3
        db.session.commit()
        now = environment[1].value.replace(tzinfo=None)
        samples = [(now, [box(.65, .5)]), (now + timedelta(seconds=2), [box(.65, .5)]),
                   (now + timedelta(seconds=3), [])]
        assert evaluate(CrossingMonitor(), 2, samples, "SIMULATED") == []


def test_camera_read_failure_warns_and_releases_device(environment, operator, tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    app = environment[0]
    placeholder = tmp_path / "injected-camera-test.pt"
    placeholder.touch()
    app.config["YOLO_MODEL_PATH"] = placeholder
    events = []

    def read():
        events.append("read")
        return False, None

    device = SimpleNamespace(isOpened=lambda: True, read=read, release=lambda: events.append("release"))
    monkeypatch.setitem(sys.modules, "cv2", SimpleNamespace(VideoCapture=lambda index: device))
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda *_args, **_kwargs: None))
    assert write(operator, "/surveillance/start", {"door_id": 1}).status_code == 202
    camera = app.extensions["camera"]
    camera.thread.join(timeout=5)
    assert not camera.thread.is_alive()
    assert events == ["read", "read", "read", "release"]
    assert "stopped delivering" in camera.status()["message"]
    assert operator[0].get("/api/alarms?alarm_type=CAMERA_UNAVAILABLE").json["total"] == 1

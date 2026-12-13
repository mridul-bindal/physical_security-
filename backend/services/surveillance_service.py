from base64 import b64encode
from collections import deque
from datetime import timedelta
from math import hypot
from pathlib import Path
from threading import Event, Lock, Thread
from time import perf_counter

from sqlalchemy import text

from ..live import publish_update
from ..models import AccessEvent, Alarm, Door, db
from .access_service import now_utc
from .alarm_service import emit
from .evidence_service import collect

WINDOW = timedelta(seconds=10)
OCCUPANCY_HOLD = timedelta(seconds=5)


class CrossingMonitor:
    def __init__(self):
        self.tracks = {}
        self.next_id = 0
        self.crossings = deque()
        self.occupied_since = None

    def observe(self, timestamp, detections):
        centers = [((x + right) / 2, (y + bottom) / 2) for x, y, right, bottom, _ in detections]
        self.tracks = {key: track for key, track in self.tracks.items()
                       if timestamp - track[2] <= timedelta(seconds=2)}
        remaining = set(self.tracks)
        matches = {}
        distances = sorted((hypot(x - track[0], y - track[1]), index, key)
                           for index, (x, y) in enumerate(centers) for key, track in self.tracks.items())
        for distance, index, key in distances:
            if distance <= .30 and key in remaining and index not in matches:
                matches[index] = key
                remaining.remove(key)
        for index, (x, y) in enumerate(centers):
            key = matches.get(index)
            if key is None:
                key = self.next_id
                self.next_id += 1
            _, _, _, armed, crossed = self.tracks.get(key, (x, y, timestamp, False, False))
            if x <= .44:
                armed = True
            if x >= .56 and armed and not crossed:
                self.crossings.append(timestamp)
                crossed = True
            self.tracks[key] = (x, y, timestamp, armed, crossed)
        while self.crossings and self.crossings[0] < timestamp - WINDOW:
            self.crossings.popleft()
        if detections:
            self.occupied_since = self.occupied_since or timestamp
        else:
            self.occupied_since = None

    def findings(self, door, timestamp):
        grants = AccessEvent.query.filter_by(
            door_id=door.id, zone_id=door.zone_id, decision="GRANTED",
        ).filter(AccessEvent.timestamp.between(timestamp - WINDOW, timestamp)).order_by(
            AccessEvent.timestamp, AccessEvent.id,
        ).all()
        remaining = list(grants)
        unmatched = 0
        for crossing in self.crossings:
            eligible = next((event for event in remaining if event.timestamp <= crossing), None)
            if eligible:
                remaining.remove(eligible)
            else:
                unmatched += 1
        if grants and len(self.crossings) >= 2 and unmatched:
            yield "POTENTIAL_TAILGATING", "Distinct crossings exceeded granted access events.", grants
        if door.zone.security_level >= 3 and self.occupied_since is not None and not grants:
            if timestamp - self.occupied_since >= OCCUPANCY_HOLD:
                yield "RESTRICTED_OCCUPANCY", "Persons remained in a restricted zone without a recent grant.", ()


def evaluate(monitor, door_id, samples, source, frame=None):
    files = []
    db.session.execute(text("BEGIN IMMEDIATE"))
    door = db.session.get(Door, door_id)
    try:
        alarms = []
        for timestamp, detections in samples:
            monitor.observe(timestamp, detections)
            for kind, description, related in monitor.findings(door, timestamp):
                result = emit(door, kind, "HIGH", description, timestamp, source,
                              related_events=related, source=source)
                if result:
                    alarm, incident = result
                    alarms.append(alarm.id)
                    if frame and incident:
                        _, path = collect(incident, frame, timestamp, source=source, media_type="image/jpeg")
                        files.append(path)
        db.session.commit()
    except Exception:
        db.session.rollback()
        for path in files:
            path.unlink(missing_ok=True)
        raise
    if alarms:
        publish_update()
    return alarms


def box(x, y):
    return (x - .07, y - .13, x + .07, y + .13, None)


def simulation(door_id, scenario, timestamp):
    monitor = CrossingMonitor()
    if scenario == "CROSSINGS":
        poses = [[box(.37, .30), box(.36, .69)], [box(.60, .30), box(.59, .69)]]
    else:
        poses = [[box(.66, .50)]] * 6
    samples = [(timestamp - timedelta(seconds=len(poses) - 1 - index), detections)
               for index, detections in enumerate(poses)]
    alarms = evaluate(monitor, door_id, samples, "SIMULATED")
    return {"mode": "SIMULATED", "person_count": len(poses[-1]), "crossings": len(monitor.crossings),
            "detections": poses[-1], "latency_ms": None, "alarm_ids": alarms}


class Camera:
    def __init__(self, app):
        self.app = app
        self.lock = Lock()
        self.stop_event = Event()
        self.thread = None
        self.frame = None
        self.data = {"mode": "WEBCAM", "status": "STOPPED", "person_count": 0, "detections": []}

    def status(self, include_frame=False):
        with self.lock:
            result = dict(self.data)
            frame = self.frame
        if include_frame and frame:
            result["frame_jpeg"] = b64encode(frame).decode("ascii")
        return result

    def start(self, door_id):
        with self.lock:
            if self.thread and self.thread.is_alive():
                return False
            self.stop_event.clear()
            self.frame = None
            self.data = {"mode": "WEBCAM", "status": "STARTING", "door_id": door_id,
                         "person_count": 0, "detections": []}
            self.thread = Thread(target=self.run, args=(door_id,), daemon=True)
            self.thread.start()
            return True

    def stop(self):
        self.stop_event.set()
        with self.lock:
            self.frame = None
            self.data.update(status="STOPPED", person_count=0, detections=[])

    def run(self, door_id):
        try:
            with self.app.app_context():
                self.capture(door_id)
        except Exception as failure:
            if self.stop_event.is_set():
                return
            with self.lock:
                self.frame = None
                self.data.update(status="UNAVAILABLE", message=str(failure), person_count=0, detections=[])
            try:
                with self.app.app_context():
                    db.session.execute(text("BEGIN IMMEDIATE"))
                    door = db.session.get(Door, door_id)
                    result = emit(door, "CAMERA_UNAVAILABLE", "WARNING",
                                  "Webcam or person-detection model unavailable.", now_utc(), "webcam")
                    db.session.commit()
                    if result:
                        publish_update()
            except Exception:
                self.app.logger.exception("Could not record camera availability warning")
    def capture(self, door_id):
        model_path = Path(self.app.config["YOLO_MODEL_PATH"])
        if not model_path.is_file():
            raise RuntimeError("Place pretrained yolov8n.pt at the configured model path.")
        import cv2
        from ultralytics import YOLO

        capture = cv2.VideoCapture(0)
        try:
            if not capture.isOpened():
                raise RuntimeError("The default webcam could not be opened.")
            model = YOLO(str(model_path), task="detect")
            monitor = CrossingMonitor()
            failures = 0
            first_frame = True
            while not self.stop_event.is_set():
                ok, frame = capture.read()
                if not ok:
                    failures += 1
                    if failures >= 3:
                        raise RuntimeError("The default webcam stopped delivering frames.")
                    self.stop_event.wait(.2)
                    continue
                failures = 0
                height, width = frame.shape[:2]
                started = perf_counter()
                result = model.predict(frame, device="cpu", classes=[0], imgsz=640, conf=.4, verbose=False)[0]
                latency = round((perf_counter() - started) * 1000, 1)
                detections = [(x / width, y / height, right / width, bottom / height, confidence)
                              for (x, y, right, bottom), confidence
                              in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist())]
                encoded, jpeg = cv2.imencode(".jpg", frame)
                if self.stop_event.is_set():
                    break
                if not encoded:
                    continue
                content = jpeg.tobytes()
                timestamp = now_utc()
                if first_frame:
                    warning = Alarm.query.filter_by(active_key=f"CAMERA_UNAVAILABLE:{door_id}:webcam").first()
                    if warning:
                        warning.active_key = None
                        if warning.status == "ACTIVE":
                            warning.status = "RESOLVED"
                        db.session.commit()
                        publish_update()
                    db.session.remove()
                    first_frame = False
                evaluate(monitor, door_id, [(timestamp, detections)], "SURVEILLANCE", content)
                db.session.remove()
                with self.lock:
                    if not self.stop_event.is_set():
                        self.frame = content
                        self.data.update(status="MONITORING", message=None, person_count=len(detections),
                                         detections=detections, latency_ms=latency, crossings=len(monitor.crossings))
                self.stop_event.wait(.15)
        finally:
            capture.release()

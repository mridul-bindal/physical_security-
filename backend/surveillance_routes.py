from flask import abort, current_app, g, jsonify, request

from .models import Door, db
from .routes import ADMIN, SECURITY, api, audit, choice, integer, lookup, payload, protected
from .services.access_service import now_utc
from .services.surveillance_service import simulation


def camera():
    return current_app.extensions["camera"]


@api.get("/surveillance/status")
@protected(ADMIN, SECURITY)
def surveillance_status():
    response = jsonify(camera().status(include_frame=request.args.get("frame") == "1"))
    response.headers["Cache-Control"] = "no-store"
    return response


@api.post("/surveillance/start")
@protected(ADMIN, SECURITY)
def surveillance_start():
    data = payload({"door_id": integer}, ("door_id",))
    door = lookup(Door, data["door_id"])
    if not camera().start(door.id):
        abort(409, "A webcam session is already running or stopping")
    audit("WEBCAM_START", door)
    db.session.commit()
    return camera().status(), 202


@api.post("/surveillance/stop")
@protected(ADMIN, SECURITY)
def surveillance_stop():
    state = camera().status()
    camera().stop()
    if state.get("door_id"):
        door = db.session.get(Door, state["door_id"])
        if door:
            audit("WEBCAM_STOP", door)
            db.session.commit()
    return camera().status()


@api.post("/surveillance/simulate")
@protected(ADMIN, SECURITY)
def surveillance_simulate():
    data = payload({"door_id": integer, "scenario": choice("CROSSINGS", "OCCUPANCY")},
                   ("door_id", "scenario"))
    door = lookup(Door, data["door_id"])
    result = simulation(door.id, data["scenario"], now_utc())
    audit("SURVEILLANCE_SIMULATION", door, {"scenario": data["scenario"], "operator_id": g.operator.id})
    db.session.commit()
    return result

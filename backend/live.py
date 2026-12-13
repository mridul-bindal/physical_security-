from flask import current_app, session
from flask_socketio import SocketIO, join_room

from .models import Operator, db

socketio = SocketIO(async_mode="threading")
OPERATIONS_ROOM = "security-operations"


@socketio.on("connect")
def authenticate(_auth):
    operator_id = session.get("operator_id")
    token = session.get("socket_session")
    operator = db.session.get(Operator, operator_id) if operator_id else None
    if not token or not operator or not operator.is_active:
        return False
    join_room(OPERATIONS_ROOM)
    join_room(token)


def publish_update():
    # The authenticated REST APIs supply the data after a committed change.
    socketio.emit("operations:updated", to=OPERATIONS_ROOM, namespace="/")


def disconnect_session(token):
    if not token:
        return
    server = current_app.extensions["socketio"].server
    for sid, _ in list(server.manager.get_participants("/", token)):
        server.disconnect(sid, namespace="/")

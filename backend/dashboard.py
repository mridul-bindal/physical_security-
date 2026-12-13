from datetime import UTC, timedelta

from flask import current_app
from sqlalchemy import func

from .models import AccessEvent, Alarm, Door, db
from .services.access_service import now_utc
from .services.incident_service import counts as incident_counts


def grouped(model, *columns, where=()):
    return db.session.query(*columns, func.count(model.id)).filter(*where).group_by(*columns).all()


def overview():
    now = now_utc()
    window = timedelta(seconds=current_app.config["DENIAL_WINDOW_SECONDS"])
    counts = dict(grouped(AccessEvent, AccessEvent.decision, where=(
        AccessEvent.timestamp >= now - timedelta(hours=24), AccessEvent.timestamp <= now,
    )))
    doors = dict(grouped(Door, Door.status))
    alarm_counts = grouped(Alarm, Alarm.zone_id, Alarm.severity, where=(Alarm.status == "ACTIVE",))
    denial_counts = grouped(AccessEvent, AccessEvent.zone_id, where=(
        AccessEvent.decision == "DENIED", AccessEvent.timestamp >= now - window,
        AccessEvent.timestamp <= now,
    ))

    zones = {}
    for zone_id, count in denial_counts:
        zones[zone_id] = {"recent_denials": count, "active_alarms": 0, "critical_alarms": 0}
    for zone_id, severity, count in alarm_counts:
        details = zones.setdefault(zone_id, {"recent_denials": 0, "active_alarms": 0, "critical_alarms": 0})
        details["active_alarms"] += count
        if severity == "CRITICAL":
            details["critical_alarms"] += count

    return {
        "as_of": now.replace(tzinfo=UTC).isoformat(),
        "facility_timezone": current_app.config["FACILITY_TIMEZONE"],
        "recent_denial_seconds": int(window.total_seconds()),
        "events_24h": {"granted": counts.get("GRANTED", 0), "denied": counts.get("DENIED", 0)},
        "doors": doors,
        "active_alarms": sum(count for _, _, count in alarm_counts),
        "incident_counts": incident_counts(),
        "zone_activity": zones,
    }

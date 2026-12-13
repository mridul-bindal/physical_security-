from datetime import UTC, timedelta

from flask import current_app
from sqlalchemy import func

from .models import AccessEvent, Alarm, Door, db
from .compliance_models import InspectionFinding, MaintenanceTicket
from .incident_models import Incident
from .services.access_service import now_utc
from .services.incident_service import counts as incident_counts
from .services.report_service import ACTIVE_INCIDENTS, average, equipment, local_time, transitions


def grouped(model, *columns, where=()):
    return db.session.query(*columns, func.count(model.id)).filter(*where).group_by(*columns).all()


def management_metrics(now, statuses):
    acknowledged, resolved = [], []
    for entry, case in transitions():
        elapsed = (entry.timestamp - case.created_at).total_seconds()
        if entry.message == "Status: ACKNOWLEDGED":
            acknowledged.append(elapsed)
        elif entry.message == "Status: RESOLVED":
            resolved.append(elapsed)
    today = local_time(now).date()
    return {
        "active_incidents": sum(statuses.get(status, 0) for status in ACTIVE_INCIDENTS),
        "critical_incidents": Incident.query.filter(Incident.status.in_(ACTIVE_INCIDENTS),
                                                     Incident.severity == "CRITICAL").count(),
        "mean_ack_seconds": average(acknowledged),
        "mean_resolution_seconds": average(resolved),
        "equipment": equipment(),
        "outstanding_findings": InspectionFinding.query.filter(InspectionFinding.status != "COMPLETED").count(),
        "overdue_tickets": MaintenanceTicket.query.filter(
            MaintenanceTicket.status != "RESOLVED", MaintenanceTicket.due_date < today).count(),
    }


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

    statuses = incident_counts()
    return {
        "as_of": now.replace(tzinfo=UTC).isoformat(),
        "facility_timezone": current_app.config["FACILITY_TIMEZONE"],
        "recent_denial_seconds": int(window.total_seconds()),
        "events_24h": {"granted": counts.get("GRANTED", 0), "denied": counts.get("DENIED", 0)},
        "doors": doors,
        "active_alarms": sum(count for _, _, count in alarm_counts),
        "incident_counts": statuses,
        "facility_date": local_time(now).date().isoformat(),
        "management": management_metrics(now, statuses),
        "zone_activity": zones,
    }

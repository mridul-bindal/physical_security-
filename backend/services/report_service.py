from datetime import UTC, datetime, time, timedelta
from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from flask import current_app
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import func, or_

from ..incident_models import Evidence, Incident, TimelineEntry
from ..models import AccessEvent, Alarm, Door, Operator, SecurityZone, db
from .evidence_service import read_verified

ACTIVE_INCIDENTS = ("OPEN", "ACKNOWLEDGED", "INVESTIGATING")


def local_time(timestamp):
    zone = ZoneInfo(current_app.config["FACILITY_TIMEZONE"])
    return timestamp.replace(tzinfo=UTC).astimezone(zone)


def show_time(timestamp):
    return local_time(timestamp).strftime("%Y-%m-%d %H:%M:%S %Z")


def day_bounds(day):
    zone = ZoneInfo(current_app.config["FACILITY_TIMEZONE"])
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day + timedelta(days=1), time.min, zone)
    return tuple(value.astimezone(UTC).replace(tzinfo=None) for value in (start, end))


def transitions():
    return db.session.query(TimelineEntry, Incident).join(
        Incident, Incident.id == TimelineEntry.incident_id
    ).filter(TimelineEntry.kind == "STATUS")


def average(values):
    return sum(values) / len(values) if values else None


def duration(seconds):
    if seconds is None:
        return "Not recorded"
    return f"{seconds / 60:.1f} min"


def incident_durations(entries, created):
    times = {}
    for entry in entries:
        if entry.kind == "STATUS":
            times.setdefault(entry.message, (entry.timestamp - created).total_seconds())
    return times.get("Status: ACKNOWLEDGED"), times.get("Status: RESOLVED")


def operator_name(operator_id):
    operator = db.session.get(Operator, operator_id) if operator_id else None
    return operator.username if operator else "Unassigned"


def incident_report(incident):
    zone = db.session.get(SecurityZone, incident.zone_id)
    entries = TimelineEntry.query.filter_by(incident_id=incident.id).order_by(
        TimelineEntry.timestamp, TimelineEntry.id,
    ).all()
    evidence = Evidence.query.filter_by(incident_id=incident.id).order_by(Evidence.id).all()
    response, resolution = incident_durations(entries, incident.created_at)
    timeline, related, surveillance, notes = [], [], [], []
    for entry in entries:
        timeline.append(f"{show_time(entry.timestamp)} | {entry.kind.replace('_', ' ')} | {entry.message}")
        if entry.access_event_id:
            access = db.session.get(AccessEvent, entry.access_event_id)
            related.append(f"Access event #{access.id} | {show_time(access.timestamp)} | {access.decision} | {access.reason} | {access.source}")
        if entry.alarm_id:
            alarm = db.session.get(Alarm, entry.alarm_id)
            observed = {"SURVEILLANCE": "Actual surveillance", "SIMULATED": "Simulated"}.get(
                entry.source, "Source not recorded")
            line = f"Alarm #{alarm.id} | {show_time(alarm.created_at)} | {alarm.alarm_type} | {alarm.severity} | {observed}"
            related.append(line)
            if alarm.alarm_type in {"POTENTIAL_TAILGATING", "RESTRICTED_OCCUPANCY"}:
                surveillance.append(f"{line}. {alarm.description}")
        if entry.kind == "NOTE":
            notes.append(f"{show_time(entry.timestamp)} | {operator_name(entry.operator_id)} | {entry.message}")
    exhibits = []
    for record in evidence:
        result, _ = read_verified(record)
        source = {"SIMULATED": "Simulated", "SURVEILLANCE": "Actual surveillance", "MIXED": "Mixed sources"}[record.source]
        exhibits.append(f"Evidence #{record.id} | {source} | {record.media_type} | Integrity: {result['status']} | SHA-256 {record.sha256}")
    finalized = incident.status in ("RESOLVED", "CLOSED")
    summary = (f"{incident.title} affected {zone.name}. The case is {incident.status.lower()}."
               f" The investigation links {len(related)} security records and {len(evidence)} evidence items.")
    return [
        ("Incident details", [
            f"Incident ID: {incident.id}", f"Title: {incident.title}",
            f"Severity: {incident.severity} | Status: {incident.status}",
            f"Affected security zone: {zone.name} ({zone.zone_code})",
            f"Assigned security officer: {operator_name(incident.assigned_to)}",
            f"Opened: {show_time(incident.created_at)}",
            f"Time to acknowledge: {duration(response)} | Time to resolve: {duration(resolution)}",
        ]),
        ("Executive summary", [summary]),
        ("Chronological incident timeline", timeline),
        ("Related access events and alarms", related),
        ("Surveillance observations", surveillance),
        ("Collected evidence and integrity", exhibits),
        ("Investigation notes", notes),
        ("Root cause", [incident.root_cause] if incident.root_cause else []),
        ("Corrective actions", [incident.corrective_actions] if incident.corrective_actions else []),
        ("Resolution summary", [
            f"Resolution recorded for case #{incident.id}. {incident.corrective_actions}"
            if finalized and incident.corrective_actions else "Resolution is pending."
            if not finalized else "Resolution is recorded. No corrective action text is available."
        ]),
    ]


def equipment():
    total = Door.query.count()
    offline = Door.query.filter_by(status="OFFLINE").count()
    camera = current_app.extensions["camera"].status()["status"]
    return {"doors_total": total, "doors_online": total - offline, "camera_status": camera}


def daily_statistics(day, now):
    from ..compliance_models import InspectionFinding, MaintenanceTicket

    start, end = day_bounds(day)

    def within(column):
        return (column >= start, column < end)

    events = dict(db.session.query(AccessEvent.decision, func.count(AccessEvent.id)).filter(
        *within(AccessEvent.timestamp)).group_by(AccessEvent.decision).all())
    alarms = dict(db.session.query(Alarm.severity, func.count(Alarm.id)).filter(
        *within(Alarm.created_at)).group_by(Alarm.severity).all())
    responses, resolutions = [], []
    for entry, case in transitions().filter(*within(TimelineEntry.timestamp)):
        elapsed = (entry.timestamp - case.created_at).total_seconds()
        if entry.message == "Status: ACKNOWLEDGED":
            responses.append(elapsed)
        if entry.message == "Status: RESOLVED":
            resolutions.append(elapsed)
    findings = InspectionFinding.query.filter(*within(InspectionFinding.created_at)).order_by(
        InspectionFinding.created_at, InspectionFinding.id).all()
    cutoff = min(end, now + timedelta(microseconds=1))
    outstanding = InspectionFinding.query.filter(
        InspectionFinding.created_at < cutoff,
        or_(InspectionFinding.completed_at.is_(None), InspectionFinding.completed_at >= cutoff),
    ).order_by(InspectionFinding.due_date, InspectionFinding.id).all()
    open_tickets = MaintenanceTicket.query.filter(
        MaintenanceTicket.created_at < cutoff,
        or_(MaintenanceTicket.status != "RESOLVED", MaintenanceTicket.updated_at >= cutoff),
    ).order_by(MaintenanceTicket.due_date, MaintenanceTicket.id).all()
    granted = events.get("GRANTED", 0)
    denied = events.get("DENIED", 0)
    return {
        "total": granted + denied, "granted": granted, "denied": denied,
        "denial_percent": 100 * denied / (granted + denied) if granted + denied else None,
        "alarms": alarms,
        "incidents_opened": Incident.query.filter(*within(Incident.created_at)).count(),
        "incidents_resolved": len(resolutions),
        "mean_ack_seconds": average(responses), "mean_resolution_seconds": average(resolutions),
        "equipment": equipment() if day == local_time(now).date() else None,
        "findings": findings, "outstanding": outstanding, "open_tickets": open_tickets,
    }


def equipment_text(snapshot):
    if snapshot is None:
        return "Historical equipment availability was not measured."
    total = snapshot["doors_total"]
    online = snapshot["doors_online"]
    status = snapshot["camera_status"]
    label = {"MONITORING": "Monitoring", "UNAVAILABLE": "Unavailable", "STARTING": "Starting",
             "STOPPED": "Availability not measured; monitoring stopped"}.get(status, status)
    return f"Current snapshot | Doors online: {online} / {total} | Webcam: {label}"


def daily_report(day, stats):
    percentage = stats["denial_percent"]
    denial = f"{percentage:.1f}%" if percentage is not None else "Not applicable (no attempts)"
    summary = (f"On {day.isoformat()} the facility recorded {stats['total']} access attempts, "
               f"{sum(stats['alarms'].values())} alarms and {stats['incidents_opened']} new incidents. "
               f"{stats['incidents_resolved']} incidents were resolved during the reporting day.")
    findings = [
        f"Finding #{item.id} | {item.category} | {item.severity} | {item.status} | {item.description}"
        for item in stats["findings"]
    ]
    actions = [
        f"Finding #{item.id} | Due {item.due_date.isoformat()} | {item.responsible_person} | {item.corrective_action}"
        for item in stats["outstanding"]
    ]
    actions.extend(
        f"Maintenance ticket #{item.id} | Due {item.due_date.isoformat()} | {item.assigned_contact} | {item.description}"
        for item in stats["open_tickets"]
    )
    return [
        ("Management summary", [summary]),
        ("Access control", [f"Total access attempts: {stats['total']}", f"Granted access: {stats['granted']}",
                            f"Denied access: {stats['denied']}", f"Access-denial percentage: {denial}"]),
        ("Alarms by severity", [f"{severity}: {stats['alarms'].get(severity, 0)}"
                                for severity in ("CRITICAL", "HIGH", "WARNING")]),
        ("Incident response", [
            f"Incidents opened: {stats['incidents_opened']}", f"Incidents resolved: {stats['incidents_resolved']}",
            f"Average acknowledgment time: {duration(stats['mean_ack_seconds'])}",
            f"Average resolution time: {duration(stats['mean_resolution_seconds'])}",
        ]),
        ("Equipment availability", [equipment_text(stats["equipment"])]),
        ("Outstanding corrective actions", actions),
        ("Security inspection findings recorded on this date", findings),
    ]


def pdf_document(title, report_id, now, operator, sections, subtitle):
    stream = BytesIO()
    document = SimpleDocTemplate(stream, title=title, author="DataGuard", topMargin=53, bottomMargin=51)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportBody", parent=styles["BodyText"], fontSize=9.5, leading=14,
                              alignment=TA_LEFT, spaceAfter=5, splitLongWords=True))
    styles["Title"].textColor = colors.HexColor("#132c53")
    styles["Heading2"].textColor = colors.HexColor("#234a75")

    def paragraph(value, style="ReportBody"):
        return Paragraph(escape(value).replace("\n", "<br/>"), styles[style])

    story = [paragraph(title, "Title"), paragraph(subtitle),
             paragraph(f"Report ID: {report_id}"), paragraph(f"Generated: {show_time(now)}"),
             paragraph(f"Report generated by: {operator}"), Spacer(1, 9)]
    for heading, lines in sections:
        story.append(paragraph(heading, "Heading2"))
        story.extend(paragraph(line) for line in (lines or ["None recorded."]))

    def page(canvas, doc):
        width, height = doc.pagesize
        canvas.setFillColor(colors.HexColor("#132c53"))
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(doc.leftMargin, height - 30, "DataGuard | Security Operations")
        canvas.setFont("Helvetica", 8)
        canvas.drawString(doc.leftMargin, 29, report_id)
        canvas.drawRightString(width - doc.rightMargin, 29, f"Page {doc.page}")

    document.build(story, onFirstPage=page, onLaterPages=page)
    stream.seek(0)
    return stream

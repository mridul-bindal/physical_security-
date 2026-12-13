from datetime import date
from uuid import uuid4

from flask import abort, g, request, send_file

from .incident_models import Incident
from .routes import api, lookup, protected
from .services.access_service import now_utc
from .services.report_service import daily_report, daily_statistics, incident_report, local_time, pdf_document


def download(title, prefix, subtitle, sections, now):
    report_id = f"{prefix}-{uuid4().hex[:16].upper()}"
    report = pdf_document(title, report_id, now, g.operator.username, sections, subtitle)
    response = send_file(report, mimetype="application/pdf", as_attachment=True,
                         download_name=report_id + ".pdf", max_age=0)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@api.get("/incidents/<int:record_id>/report")
@protected()
def download_incident(record_id):
    incident = lookup(Incident, record_id)
    preliminary = incident.status not in ("RESOLVED", "CLOSED")
    subtitle = "PRELIMINARY INCIDENT REPORT" if preliminary else "FINAL INVESTIGATION REPORT"
    return download("Incident investigation report", f"DG-INC-{record_id}", subtitle,
                    incident_report(incident), now_utc())


@api.get("/reports/daily")
@protected()
def download_daily():
    now = now_utc()
    supplied = request.args.get("date")
    try:
        day = date.fromisoformat(supplied) if supplied else local_time(now).date()
        if supplied and day.isoformat() != supplied:
            raise ValueError
        if day.year < 1900 or day.year > 9998:
            raise ValueError
    except ValueError:
        abort(400, "Report date must use YYYY-MM-DD")
    if day > local_time(now).date():
        abort(400, "Report date cannot be in the future")
    return download("Daily security operations report", f"DG-DAY-{day:%Y%m%d}",
                    f"Reporting date: {day.isoformat()} | Facility local time", daily_report(day, daily_statistics(day, now)), now)

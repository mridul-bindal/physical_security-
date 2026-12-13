from sqlalchemy import CheckConstraint

from .models import choices, db, reference

CATEGORIES = (
    "PHYSICAL_BARRIERS", "DOOR_AND_LOCK_CONDITION", "CCTV_AVAILABILITY", "ALARM_FUNCTIONALITY",
    "SECURITY_OFFICER_PROCEDURES", "VISITOR_MANAGEMENT", "EMERGENCY_EXIT_ACCESSIBILITY", "EQUIPMENT_MAINTENANCE",
)
FINDING_STATES = ("OPEN", "IN_PROGRESS", "COMPLETED")
TICKET_STATES = ("OPEN", "ASSIGNED", "IN_PROGRESS", "RESOLVED")
TICKET_TYPES = ("OFFLINE_CAMERA", "FAULTY_DOOR_SENSOR", "DAMAGED_PHYSICAL_BARRIER", "INSPECTION_FINDING")
PRIORITIES = ("LOW", "MODERATE", "HIGH", "CRITICAL")


class InspectionFinding(db.Model):
    __table_args__ = (
        choices("category", *CATEGORIES), choices("status", *FINDING_STATES),
        CheckConstraint("likelihood BETWEEN 1 AND 5"),
        CheckConstraint("impact BETWEEN 1 AND 5"),
    )
    id = db.Column(db.Integer, primary_key=True)
    zone_id = reference("security_zone")
    category = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text, nullable=False)
    likelihood = db.Column(db.Integer, nullable=False)
    impact = db.Column(db.Integer, nullable=False)
    responsible_person = db.Column(db.String(120), nullable=False)
    corrective_action = db.Column(db.Text, nullable=False)
    due_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(15), nullable=False, default="OPEN", index=True)
    created_at = db.Column(db.DateTime, nullable=False, index=True)
    updated_at = db.Column(db.DateTime, nullable=False)
    completed_at = db.Column(db.DateTime)

    @property
    def risk_score(self):
        return self.likelihood * self.impact

    @property
    def severity(self):
        score = self.risk_score
        if score >= 15:
            return "CRITICAL"
        if score >= 10:
            return "HIGH"
        if score >= 5:
            return "MODERATE"
        return "LOW"


class MaintenanceTicket(db.Model):
    __table_args__ = (
        choices("equipment_type", *TICKET_TYPES), choices("priority", *PRIORITIES),
        choices("status", *TICKET_STATES),
        CheckConstraint("""
            (equipment_type = 'INSPECTION_FINDING' AND finding_id IS NOT NULL AND door_id IS NULL)
            OR (equipment_type = 'DAMAGED_PHYSICAL_BARRIER' AND finding_id IS NULL AND door_id IS NULL)
            OR (equipment_type IN ('OFFLINE_CAMERA', 'FAULTY_DOOR_SENSOR')
                AND door_id IS NOT NULL AND finding_id IS NULL)
        """),
    )
    id = db.Column(db.Integer, primary_key=True)
    equipment_type = db.Column(db.String(25), nullable=False)
    door_id = reference("door", nullable=True)
    finding_id = reference("inspection_finding", nullable=True)
    zone_id = reference("security_zone")
    vendor_name = db.Column(db.String(120), nullable=False)
    assigned_contact = db.Column(db.String(120), nullable=False)
    priority = db.Column(db.String(10), nullable=False)
    description = db.Column(db.Text, nullable=False)
    due_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(15), nullable=False, default="OPEN", index=True)
    resolution_notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False)

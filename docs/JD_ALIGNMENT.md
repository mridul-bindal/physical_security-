# DataGuard capability alignment

DataGuard is an independent educational prototype for demonstrating operational security workflows.

| Capability | Demonstrated in DataGuard | Status |
| --- | --- | --- |
| Physical access control | Role-aware operator access, credential and schedule checks, zone permissions, denied-event history and alarm generation | Decision logic implemented, physical readers and doors simulated |
| Video surveillance | Camera-to-zone context, person detection, deterministic crossing and occupancy scenarios, protected evidence | Live CPU YOLOv8n detection, occupancy and JPEG evidence verified on one HP webcam. Live tailgating remains unverified. |
| Incident investigation | Correlated alarms and access events, chronological timeline, assignments, notes, evidence hashing and integrity validation | Implemented and browser verified |
| Facility security gap identification | Zone inspections, eight illustrative categories, likelihood/impact scoring, action owners and due dates | Implemented and browser verified |
| Operational reporting | Incident PDFs and facility-local daily totals with duration calculations and explicit missing measurements | Implemented and parsed in acceptance tests |
| Management communication | Downloadable briefings and a dashboard for open cases, equipment state, findings and overdue tickets | Implemented, distribution is manual |
| Incident response | Automatic case creation, severity, acknowledgment, investigation, findings, resolution and closure | Implemented and browser verified |
| Vendor coordination | Linked maintenance tickets, vendor contacts, due dates, lifecycle and resolution audit history | Implemented, external communication deferred by design |
| Safety and compliance support | Illustrative inspection matrix, corrective-action tracking and audit trail | Implemented as operational support, official certification is outside scope |

## Resume bullets

- Built a local Flask and React physical-security console that evaluates simulated badge access against persisted credential, zone, and schedule rules and streams updates through authenticated Socket.IO.
- Implemented zone-scoped incident correlation, an audited investigation lifecycle, and evidence downloads with SHA-256 verification, then verified tamper detection in Chromium.
- Developed PDF incident and daily operations reports, an inspection risk matrix, and linked vendor maintenance tickets. Verified the Phase 4 upgrade against a populated Phase 3 database.

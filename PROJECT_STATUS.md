# DataGuard project status

## Phase 1 — Backend foundation and physical access control

Complete. All 25 mandatory acceptance tests and two supplemental tests passed. The live server used the seeded SQLite database and returned HTTP 200 from the health endpoint.

- Established the Flask application, SQLite schema, and SQLAlchemy models.
- Added idempotent local demo data across six zones, six doors, eight employees, and three operator roles.
- Implemented session authentication, operator permissions, CSRF protection, and restricted credentialed CORS.
- Implemented access decisions using credential, employee, zone, door, validity, and facility-local schedule checks.
- Added persisted events, alarm evaluation, alarm acknowledgment, and audit records.
- Added filtered and paginated event, alarm, and audit APIs.
- Documented setup, startup, and demo credentials in [README.md](README.md).

Verification is recorded in [TEST_REPORT.md](TEST_REPORT.md).

## Phase 2 — Enterprise security operations dashboard

Complete. The local React dashboard includes an interactive facility floor plan, backend-derived metrics, access-event and alarm views, an audit log, and role-aware simulation and acknowledgment controls. The simulator uses the Phase 1 permission engine.

Authenticated Socket.IO notifications refresh live data across operator sessions. REST polling every three seconds maintains updates when the socket is unavailable. The Windows launcher supports development, production preview, and backend-only startup.

The 27 Phase 1 checks, two Phase 2 backend tests, three frontend tests, and Chromium browser workflow passed. The production build succeeded. See [TEST_REPORT.md](TEST_REPORT.md) for verification and [README.md](README.md) for startup.

## Phase 3 — Surveillance, evidence, and investigation

- Qualifying alarms create or update a zone- and door-scoped investigation with deterministic severity and a chronological timeline.
- The investigation console supports filtering, assignment, notes, root cause, corrective actions, and the full lifecycle. Live incident totals use the existing Socket.IO and polling paths.
- JSON evidence uses protected downloads and SHA-256 status checks. The webcam pipeline can capture JPEG evidence for new surveillance alarms.
- Deterministic surveillance and the unavailable-model workflow passed. Live CPU inference remains unverified because the optional PyTorch wheel download stalled.

All 32 prior automated tests and 25 new Phase 3 scenarios passed. Both Chromium workflows and the production build passed. The provided material did not include the referenced original Phase 3 test list. See [TEST_REPORT.md](TEST_REPORT.md) for coverage and [README.md](README.md) for the optional webcam setup.

## Phase 4 — Reporting, compliance support, and final delivery

- ReportLab exports preliminary and final incident reports and facility-local daily operations PDFs. pypdf acceptance tests read their actual content.
- Operators can record zone inspections, calculate risk, track corrective actions, and manage linked vendor maintenance tickets. The dashboard shows response durations, current equipment availability, critical incidents, and outstanding work.
- Verification includes 75 backend tests, three frontend tests, the delivery workflow plus both prior Chromium regressions, and the production build. The migration check preserved 12 populated Phase 3 tables and an evidence file.
- The [architecture](docs/ARCHITECTURE.md), [capability alignment](docs/JD_ALIGNMENT.md), [two-minute walkthrough](docs/DEMO_SCRIPT.md), and [screenshots](docs/screenshots/) are ready for review.

This completes the four-phase local prototype. Live YOLO inference and real webcam evidence capture remain unverified. See the [test report](TEST_REPORT.md) for acceptance results and the Phase 3 coverage audit.

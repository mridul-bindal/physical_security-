# DataGuard architecture

```mermaid
flowchart LR
    UI["React operations console"] -->|"REST and session cookie"| API["Flask API"]
    UI <-->|"Socket.IO invalidations"| Live["Authenticated Socket.IO"]
    UI -->|"Periodic REST reconciliation"| API
    API --> Access["Access and alarm rules"]
    Access --> Inc["Incident correlation and timeline"]
    API --> Ops["Reports, inspections and maintenance"]
    API --> CV["Optional CPU OpenCV and YOLO"]
    CV --> Access
    Access --> DB[("SQLite")]
    Inc --> DB
    Ops --> DB
    Inc --> Evidence["Private evidence directory"]
    Ops --> Evidence
    API --> Live
```

## Execution and data

- Vite serves the dashboard on `localhost:5173` and proxies API and Socket.IO traffic to Flask at `127.0.0.1:5000`.
- Flask checks credentials, active employee status, zone permission, validity, and facility-local access hours. It stores UTC event instants. SQLite transactions cover related mutations and alarm correlation.
- An alarm can link to a case by rule family, zone, door, and relevant credential or detection source. SQLite keys guard duplicate active alarms and repeat processing of the same alarm. Incident timelines retain both system observations and operator actions.
- Flask-SocketIO emits invalidations after commits. The client reloads authenticated REST data, polls every three seconds after a connection failure, and reconciles every 15 seconds while connected.
- Evidence metadata and hashes live in SQLite. Files have generated names under a configured private directory. Verification compares file bytes to the stored SHA-256, and downloads require a matching incident, authorized session, and intact file. Reports reference evidence and verification state without requiring image decoding.
- Reporting uses ReportLab and the facility-local calendar for date boundaries. Response intervals come from recorded incident transitions. The dashboard and daily report distinguish measured or current equipment states from unavailable historical measurements.
- Inspections store likelihood, impact, assigned responsibility, actions, and completion dates. Risk classification is computed from the stored inputs. Maintenance tickets link to a door, zone, or finding and enforce ordered status transitions.

## Access and privacy

Operator passwords use Werkzeug hashing. The backend verifies role permissions and CSRF tokens for write requests. Session cookies are HTTP-only, and credentialed cross-origin traffic is limited to the local dashboard origin. SQLAlchemy queries bind user values. All application services bind to loopback.

Administrators and security officers can investigate cases, collect evidence, and manage inspections and maintenance tickets. Auditors can read records and download reports and verified evidence. Webcam activation is an authorized operator action. Camera frames are kept in memory while active, with relevant evidence files saved on an alarm. Reports and evidence use attachment responses with cache control.

## Upgrade and operation

Startup creates missing tables and retains existing tables. The Phase 4 verification opened a populated Phase 3 snapshot and compared all original schemas and rows plus the saved evidence file. Back up the SQLite database and private evidence together before moving a real installation. The local prototype uses SQLite and a single Flask process.

The software simulator and deterministic surveillance exercise the operational logic. The final review verified optional CPU YOLOv8n inference, restricted-zone occupancy, and JPEG evidence capture on the HP webcam. Live multi-person tailgating remains unverified. Future hardware integration would connect authenticated reader and sensor adapters to the event pipeline and add per-device telemetry and health history.

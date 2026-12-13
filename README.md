# DataGuard

DataGuard is a local security operations dashboard for simulated facility access control. The React console uses the Flask backend to evaluate permissions and monitor access events, doors, and alarms. SQLite stores the decisions and operator activity.

## Project overview

Security staff need to turn door and credential signals into reviewable incidents while keeping evidence, corrective actions, and management updates together. DataGuard demonstrates that workflow with simulated readers and doors, live monitoring, incident investigation, PDF reports, facility inspections, and maintenance tickets.

```mermaid
flowchart LR
    Browser["React console"] <-->|"REST and Socket.IO"| API["Flask"]
    API --> Data[("SQLite")]
    API --> Evidence["SHA-256 evidence"]
    API --> Reports["ReportLab PDFs"]
    CV["Optional OpenCV and YOLOv8n"] --> API
```

The stack includes React, Vite, Flask, SQLAlchemy, SQLite, Flask-SocketIO, ReportLab, pytest, pypdf, and Playwright/Chromium. OpenCV and YOLOv8n are optional. See the [architecture and security design](docs/ARCHITECTURE.md), [capability alignment](docs/JD_ALIGNMENT.md), and [two-minute demonstration script](docs/DEMO_SCRIPT.md).

## Reporting, inspections, and maintenance

- Download an incident report from case detail. Open investigations produce preliminary PDFs. Resolved and closed cases produce final reports with recorded timings, findings, source labels, and evidence integrity.
- Open **Reports**, pick a facility-local date, and download the daily PDF. A day without attempts has no denial rate. Equipment availability is a current snapshot. Historical dates show that availability was unmeasured.
- Open **Inspections** to score a zone finding. Likelihood and impact range from 1 to 5. Their product is low for 1–4, moderate for 5–9, high for 10–14, and critical for 15–25. The inspection criteria are illustrative.
- Open **Maintenance** to link a vendor ticket to a camera location, door sensor, physical barrier zone, or finding. Move it through Open, Assigned, In Progress, and Resolved. Resolution requires notes. The workflow tracks vendor coordination internally.

## Screenshots

![Operations dashboard and facility floor plan](docs/screenshots/operations-dashboard.png)

[Incident investigation](docs/screenshots/incident-investigation.png) · [Inspection risk matrix](docs/screenshots/inspection-risk-matrix.png) · [Daily reports page](docs/screenshots/daily-reports.png)

## Incident investigation

1. Sign in as `security`, open **Access simulator**, and present the revoked demo credential `CARD-008` at a closed, operational door. The denial raises an alarm and opens an incident. Three matching denials at one door also qualify. Forced-open, held-open, potential-tailgating, and restricted-occupancy alarms can open incidents. Equipment warnings stay in the alarm center.
2. Open **Incidents** and filter by status, severity, zone, or assignee. Open a result to inspect the chronological timeline and the linked access-event and alarm IDs.
3. Assign an operator and move the incident through **Open → Acknowledged → Investigating → Resolved → Closed**. Resolution requires a root cause and corrective actions. Add investigation notes as needed. Auditors can inspect cases and verify evidence. Closed incidents are read-only.
4. Select **Collect event evidence** to save a structured JSON snapshot. The page displays its source and SHA-256 hash. **Verify integrity** re-reads the file and shows **Verified**, **Modified**, or **Unavailable**. Downloads require an operator session and pass an integrity check.

The engine groups qualifying alarms by zone, door, trigger family, and credential or detection source where applicable. It reuses eligible incidents within the five-minute correlation window and keeps links to distinct alarms and matching events. Forced-open severity is critical. Held-open, credential, tailgating, and occupancy incidents are high severity. New tables are created on startup. Existing access, alarm, and operator records remain in place. Incident creation starts with new qualifying alarms.

Evidence files live in `instance/evidence` by default. Keep this directory with its SQLite database when backing up or restoring the application. Set `DATAGUARD_EVIDENCE_DIRECTORY` to isolate evidence for a separate test database. JSON snapshots identify simulated, surveillance, or mixed sources. JPEG evidence captured by an active webcam is labeled as surveillance.

## Optional webcam and YOLOv8n

The core setup and **Deterministic simulation** mode work without a camera, model, or the optional AI packages. To enable live CPU inference on a compatible Windows Python installation, install CPU PyTorch and OpenCV/Ultralytics. If these wheel versions are unavailable for your Python, use a supported interpreter and matching CPU wheels.

```powershell
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0+cpu torchvision==0.29.2+cpu
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-vision.txt
.\.venv\Scripts\python.exe -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"
Move-Item -LiteralPath .\yolov8n.pt -Destination .\instance\yolov8n.pt
```

Use **Surveillance → Live webcam**, pick the door visible in the camera, and start the webcam. Select **Stop webcam** to end capture. While monitoring, the view shows normalized person boxes, confidence, recent distinct left-to-right crossings, count, and CPU inference latency. Position the camera so entrants travel across the center line from left to right. A potential-tailgating alarm requires multiple distinct crossings with more crossings than recent grants. Restricted-zone occupancy requires sustained detection in a level 3 or 4 zone without a recent grant. These are investigation signals from a single camera view.

The server looks for `instance/yolov8n.pt` unless `DATAGUARD_YOLO_MODEL` is set. It records an equipment warning if the requested webcam or model is unavailable. The tested unavailable-model workflow leaves access control and investigation operational.

Live webcam inference was unverified in the Phase 3 test environment. Windows recognized the camera, but the optional CPU PyTorch download stalled. The simulation and unavailable-model workflows passed.

For deterministic testing, use **Surveillance → Deterministic simulation**. The crossing scenario processes two synthetic tracks. Grant one access at the selected door immediately before running it to exercise potential tailgating. The occupancy scenario uses a synthetic person remaining in view and raises an alarm only in a restricted zone. Simulation results are labeled and carry no measured confidence or inference latency.

## Windows PowerShell setup

From the workspace root, verify the tools and run the setup script.

```powershell
python --version
python -m pip --version
node --version
npm.cmd --version
git --version
.\setup.ps1
.\start.ps1
```

Open <http://localhost:5173> and sign in with a local demo account. The launcher starts Vite and Flask together. Press Ctrl+C to stop them. Use `.\start.ps1 -BackendOnly` for the backend by itself.

If Windows launches a Store alias, pass the path to an installed interpreter to `setup.ps1 -Python`. If script execution is blocked locally, use the process-scoped commands below.

```powershell
# Use the installed Python path if the Windows alias is unavailable.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Python "C:\Users\HP\AppData\Local\Python\pythoncore-3.15-64\python.exe"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

The policy override applies only to each launched PowerShell process. From a shell that already permits local scripts, use the direct `.\setup.ps1` and `.\start.ps1` commands shown above.

To run the backend and frontend manually:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m flask --app backend.app:create_app seed
# In a separate PowerShell window
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
# In the backend window
.\.venv\Scripts\python.exe -m backend.app
```

The startup command listens on `127.0.0.1:5000` and starts the automatic held-open alarm check. Stop with Ctrl+C. The schema initializes on startup. The separate seed command can be rerun and preserves current records. The local database is `instance/dataguard.sqlite`. Tests run against temporary databases.

## Dashboard workflow

1. Sign in as `security` and select a zone on the floor plan to inspect its doors. Use **Simulate** next to a door to open the simulator.
2. Use `CARD-001` at `REC-01` for a granted attempt. Submit the same unknown credential three times at the same door within five minutes to trigger a repeated-denial alarm.
3. Return to **Overview** to see the new events, counters, and zone status. The first denial marks its zone for attention. The alarm appears when the backend threshold is met.
4. Open **Alarm center** to acknowledge and filter alarms. Use **Access events** to filter by zone or decision. An auditor can review records and the audit log. Simulator and acknowledgment controls require a security officer or administrator.

Access attempts and denials cover the trailing 24 hours. Active alarms count records awaiting acknowledgment. Online doors count every state except offline. The floor plan reflects recent denials, active alarms, and current door status. Times are shown in the configured facility timezone.

Socket.IO sends change notifications after the API commits its writes. The dashboard reconciles over REST every 15 seconds while connected and polls every three seconds if the socket drops. The connection indicator shows which mode is active.

## Frontend build and verification

```powershell
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
.\start.ps1 -Preview
```

The build output is in `frontend/dist`. The local preview uses port 5173 and proxies Flask and Socket.IO just like the development server. Stop the development launcher before using preview.

The Playwright browser acceptance runner uses a locally installed Chrome. Set `DATAGUARD_BROWSER_EXECUTABLE` to select another Chromium browser. In an unused shell, create a separate database before launching so test events stay out of the regular demo database.

```powershell
$env:DATAGUARD_DATABASE_PATH = Join-Path (Get-Location) ('instance\phase2-' + [guid]::NewGuid() + '.sqlite')
.\.venv\Scripts\python.exe -m flask --app backend.app:create_app seed
.\start.ps1
# Run in a second PowerShell window while the services are running
npm.cmd --prefix frontend run test:e2e
```

For the incident browser suite, point both the launcher shell and the test shell to the same new `DATAGUARD_EVIDENCE_DIRECTORY`, then run `npm.cmd --prefix frontend run test:incidents` against the isolated database. This suite modifies its own evidence file to verify integrity detection. Set `DATAGUARD_YOLO_MODEL` to a missing file for the unavailable-model scenario.

Run `npm.cmd --prefix frontend run test:delivery` against a fresh seeded database for the Phase 4 workflow. Optionally set `DATAGUARD_SCREENSHOTS` to an output directory before running it. The final verification passed 75 Python tests, three Node tests, three Chromium workflows, and the Vite production build. The [test report](TEST_REPORT.md) includes the acceptance mapping and actual results.

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
.\.venv\Scripts\python.exe -m pytest backend\tests
```

## Local-development-only demonstration accounts

| Role | Username | Password |
| --- | --- | --- |
| ADMIN | admin | DataGuard-Admin-Local! |
| SECURITY_OFFICER | security | DataGuard-Security-Local! |
| AUDITOR | auditor | DataGuard-Auditor-Local! |

Set the PowerShell environment variables shown in [.env.example](.env.example) before initially seeding to override the account names and passwords. This seed preserves existing passwords. It does not load the example file automatically. Set `DATAGUARD_SECRET_KEY` to a private random value if you need sessions to survive process restarts. The facility timezone defaults to `Asia/Kolkata` and can be set with `DATAGUARD_TIMEZONE`.

`CARD-001` can access `REC-01`, `SOC-01`, and `LOAD-01` at any hour. `CARD-004` has overnight access to `HALL-B-01` between 22:00 and 06:00 facility time. `CARD-007` is expired and `CARD-008` is revoked. Look up actual door IDs with `GET /api/doors`.

## Try an access decision

```powershell
$base = 'http://127.0.0.1:5000/api'
$csrf = Invoke-RestMethod "$base/auth/csrf" -SessionVariable dgSession
$login = Invoke-RestMethod "$base/auth/login" -Method Post -WebSession $dgSession -ContentType 'application/json' -Headers @{ 'X-CSRF-Token' = $csrf.csrf_token } -Body (@{ username = 'security'; password = 'DataGuard-Security-Local!' } | ConvertTo-Json)
$headers = @{ 'X-CSRF-Token' = $login.csrf_token }
$doors = Invoke-RestMethod "$base/doors" -WebSession $dgSession
$doorId = ($doors.items | Where-Object door_code -EQ 'REC-01').id
Invoke-RestMethod "$base/access/simulate" -Method Post -WebSession $dgSession -Headers $headers -ContentType 'application/json' -Body (@{ credential_code = 'CARD-001'; door_id = $doorId } | ConvertTo-Json)
Invoke-RestMethod "$base/access/events?decision=GRANTED&page=1&per_page=10" -WebSession $dgSession
```

Access simulation returns HTTP 200 with a `GRANTED` or `DENIED` decision and a reason code. A door ID that does not exist returns 404 because an event requires a real door and zone. Times in events and alarms are UTC. Validity intervals and daily windows include the start and exclude the end. Equal start and end times mean 24-hour access. Offline and forced-open states block access.

Use `POST /api/doors/{id}/simulate` with a `status` of `OPEN`, `CLOSED`, `FORCED_OPEN`, or `OFFLINE`. Forced-open and offline alarms appear immediately. An open door generates an alarm after it exceeds 30 seconds. The default repeated-denial threshold is three attempts in five minutes. Alarm thresholds and the polling interval are in [backend/config.py](backend/config.py).

## API

| Endpoints | Access |
| --- | --- |
| GET `/api/health`, GET `/api/auth/csrf`, POST `/api/auth/login` | Public |
| GET `/api/auth/me`, POST `/api/auth/logout` | Signed-in operator |
| GET `/api/employees`, `/api/zones`, `/api/doors`, `/api/permissions` | All roles |
| GET `/api/dashboard/overview` | All roles |
| GET `/api/reports/daily`, GET `/api/incidents/{id}/report` | All roles |
| GET `/api/inspections`, GET `/api/maintenance` | All roles |
| POST and PATCH `/api/inspections`, `/api/maintenance` | Admin or security officer |
| GET `/api/incidents`, `/api/incidents/assignees`, incident details and evidence verification/download | All roles |
| PATCH an incident, POST incident notes or evidence collection | Admin or security officer |
| GET surveillance status and POST surveillance start, stop, or simulation | Admin or security officer |
| GET `/api/credentials` | Admin |
| POST and PATCH `/api/employees`, `/api/credentials`, `/api/zones`, `/api/permissions` | Admin. PATCH takes a record ID. |
| POST `/api/access/simulate`, `/api/doors/{id}/simulate`, `/api/alarms/{id}/acknowledge` | Admin or security officer |
| GET `/api/access/events`, `/api/alarms` | All roles |
| GET `/api/audit-logs` | Admin or auditor |

Send the session cookie and `X-CSRF-Token` on writes, including login. Login rotates the token. Credentialed CORS allows `http://localhost:5173`. Use `localhost` for both frontend and backend hostnames when working through a browser.

Events support `door_id`, `zone_id`, `employee_id`, `decision`, and `reason`. Alarms support `door_id`, `zone_id`, `status`, `severity`, and `alarm_type`. Audit logs support `operator_id` and `action`. All three support UTC or offset-aware `from` and `until` timestamps, `page`, and `per_page` (maximum 100).

## Limits and future hardware integration

This is a local educational prototype. Reader and door signals are simulated, the inspection criteria are illustrative, and vendor tickets do not contact vendors. Historical equipment uptime and external device telemetry are unavailable. Live webcam inference and actual surveillance evidence capture remain unverified.

Future hardware work can add authenticated badge-reader and door-sensor adapters, camera placement calibration, and timestamped device health measurements. The access engine, event history, and incident workflow already accept the corresponding operational concepts.

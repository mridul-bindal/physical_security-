# DataGuard Phase 1 test report

## Automated acceptance

Command run in Windows PowerShell with Python 3.15.2 and pytest 8.4.2.

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend\tests
```

Actual output after the startup-path fix

```text
...........................                                              [100%]
27 passed in 20.07s
```

All mandatory scenarios P1-T01 through P1-T25 passed. The two additional tests cover CSRF, CORS, logout, zone management, and filtered event pagination. The tests used isolated temporary SQLite databases and a controllable clock.

## Live server verification

The Flask seed command created the demo records. The `python -m backend.app` startup command served a successful health check, accepted the development security account, and returned the seeded inventory over HTTP.

```text
DataGuard demo records are ready.
Live health=ok, role=SECURITY_OFFICER, zones=6, doors=6, employees=8
```

The first live check exposed different SQLite paths for CLI seeding and module startup. Both now use `instance/dataguard.sqlite`. The live check and full test suite passed after the fix.

## Environment

| Tool | Verified version |
| --- | --- |
| Python | 3.15.2 |
| pip in the virtual environment | 26.2.2 |
| Node.js | 26.13.1 |
| npm | 11.20.0 |
| Git | 2.56.1.windows.1 |

`pip check` reported no broken requirements.

## Phase 2 — Security operations dashboard

### Python regression and integration

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend\tests
```

```text
.............................                                            [100%]
29 passed in 21.53s
```

This run included all 27 Phase 1 checks. The two Phase 2 checks cover server-side totals and time windows, zone activity, authenticated Socket.IO delivery after commits, auditor write restrictions, and socket disconnection on logout.

### Frontend unit tests and production build

```powershell
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

Node reported `3 passed, 0 failed` for role visibility, floor-plan state precedence, and filter encoding. Vite built `frontend/dist` successfully in 3.31 seconds. The JS bundle was 81.43 kB gzipped and the CSS was 3.12 kB gzipped.

### Live browser acceptance

Ran `npm.cmd --prefix frontend run test:e2e` against `start.ps1 -Preview` with an isolated, seeded SQLite database, local Chrome, and separate operator sessions.

```text
PASS authentication, live connections and auditor authorization
PASS permission engine, cross-session events, totals, alarms, zone state and polling fallback
PASS background held-open alarm and live clearance on door closure
PASS authorized access, forced-open simulation, acknowledgment, records, session restore and logout
PASS mobile viewport fits the operations dashboard
```

The browser test blocked Socket.IO for one auditor session and verified the fallback still received the alarm. The standard live sessions received the same committed changes through Socket.IO. The held-open check used the running server's background evaluator with the default threshold.

The default `start.ps1` launcher also returned the Vite page, its JSX entry module, and the Flask health check through the frontend proxy.

## Phase 3 — Surveillance, evidence, and investigation

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend\tests
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

```text
54 passed in 51.86s
```

The Python run included 29 existing backend checks and 25 new Phase 3 acceptance scenarios. All three existing Node tests passed. The production build completed in 3.36 seconds. A read-only backup of the Phase 2 demo database verified unchanged schemas and rows for all nine original tables and the addition of three new tables.

The available project brief and attachments did not contain the referenced original 25-test list. The implemented scenarios in `backend/tests/test_phase3.py` cover the supplied requirements.

| Scenarios | Coverage |
| --- | --- |
| 01–09 | Alarm-to-incident creation, threshold, idempotence, association, zone isolation, ordering, severity, nonqualifying warnings, time-window isolation |
| 10–17 | Filters, lifecycle, invalid transitions, required resolution fields, assignment, role enforcement, audits, live counts |
| 18–21 | Evidence snapshot and SHA-256, tampering, authenticated download, traversal rejection |
| 22–25 | Distinct crossings against grants, permitted crossings, restricted occupancy, camera unavailability with working access control |

### Chromium workflows

The Phase 3 browser suite ran against the production preview with isolated SQLite and evidence storage. It verified that an officer's revoked-credential attempt appeared live in a separate auditor session, that the timeline contained the denial and alarm, and that altered evidence was reported as modified. It exercised assignment, notes, the full incident lifecycle, unavailable-model handling, and deterministic occupancy.

The Phase 2 Chromium regression also passed against the Phase 3 production preview, including multi-session live updates, polling fallback, alarm acknowledgment, held-open evaluation, and logout.

### Physical webcam verification

**BLOCKED.** Windows detected the HP HD Camera. The 128.6 MB CPU PyTorch wheel stalled and the install was stopped. Real webcam frames, YOLO confidence and latency, and real surveillance evidence capture remain unverified. The simulated workflow exercised the crossing and occupancy rules with explicitly synthetic detections.

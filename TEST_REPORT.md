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

## Phase 4 — Final delivery verification

| Verification | Executed result |
| --- | --- |
| `python -m pytest -q backend/tests` | **75 passed in 81.05s** |
| `npm.cmd --prefix frontend test` | **3 passed, 0 failed** |
| `npm.cmd --prefix frontend run build` | **Passed in 3.42s**. JS 88.65 kB gzipped, CSS 3.90 kB gzipped. |
| Chromium delivery and regression | **3 workflows passed** against the production preview |
| SQLite migration and evidence preservation | **Passed**. The verifier ran the GitHub Phase 3 commit against a database copy, created an incident and evidence file, then compared all 12 original schemas and rows and the evidence bytes after Phase 4 initialization. Only the inspection and maintenance tables were added. |

The total is 78 automated unit and API tests. It includes the 57 existing tests, 17 new Phase 4 Python cases, and four additional Python cases from the Phase 3 coverage audit. Browser workflows are tracked separately.

### Required Phase 4 acceptance scenarios

| ID | Passed verification |
| --- | --- |
| P4-T01 | Parse an attachment as a ReportLab PDF and check identifying details and unique IDs |
| P4-T02 | Confirm incident ID, title, zone and severity match persisted fields |
| P4-T03 | Confirm parsed timeline observations appear in chronological order |
| P4-T04 | Confirm a preliminary classification and pending resolution |
| P4-T05 | Generate and parse a PDF with a missing JPEG evidence file |
| P4-T06 | Confirm daily counts, percentage, durations, findings, ticket actions and equipment snapshot |
| P4-T07 | Confirm zero attempts and an unavailable denial rate and historical availability |
| P4-T08 | Confirm likelihood 4 × impact 5 yields score 20, critical |
| P4-T09 | Reject likelihood 6 and a boolean risk value |
| P4-T10 | Confirm a finding and its assigned details are stored |
| P4-T11 | Complete a corrective action and verify the audit and dashboard update |
| P4-T12 | Verify equipment link, lifecycle, required resolution notes and ticket audit |
| P4-T13 | Reject unauthenticated report downloads and auditor mutations |
| P4-T14 | Confirm simulated evidence labeling and independently recompute its SHA-256 |
| P4-T15 | Parse a multi-page report, including its final note and numbered pages |
| P4-T16 | Confirm all incident status transitions appear in audit details and case timeline |
| P4-T17 | Restart the application and read both new record types from SQLite |
| P4-T18 | Rerun all 57 existing automated checks and both earlier Chromium workflows |
| P4-T19 | Build the Vite production bundle successfully |
| P4-T20 | Run the documented Windows installer and default launcher against isolated data |

### Phase 3 coverage audit

| Requested items | Coverage |
| --- | --- |
| 1–5 | Phase 3 escalation, repeated-denial associations, idempotence, time-window exclusion and cross-zone exclusion |
| 6–9 | Existing one-grant/two-crossing and two-grant/two-crossing checks. Added one-grant/one-crossing and repeated frames with the same track. |
| 10–13 | Existing sustained restricted occupancy and model-unavailable checks. Added brief occupancy and an injected failed camera read that exercises the real warning and release logic. |
| 14–17 | Phase 3 evidence collection, verification, tampering and traversal tests. P4-T14 independently recomputes the saved hash. |
| 18–23 | P4-T16 verifies acknowledgment is recorded in the timeline. Existing Phase 3 tests cover valid transitions, mandatory findings, invalid transitions, auditor restrictions, resolution and closure. |
| 24–25 | Phase 3 simulation response and timeline ordering, plus the parsed PDF source label in P4-T14 |

### Browser and security review

The delivery browser run verified separate officer and administrator sessions, floor-plan selection, a granted request and three denials, live alarm and incident updates, chronological links, verified evidence, assignment, notes, required findings, resolution and administrator closure. Both PDFs downloaded as PDF files. The browser also created a critical inspection finding, linked it to a maintenance ticket, and resolved the ticket. Actual captures are in [docs/screenshots](docs/screenshots/).

The review exercised report authorization, auditor write restrictions, CSRF checks, local CORS, evidence traversal, duplicate prevention, invalid transitions, dashboard data sources, and navigation. Risk and due-date values are validated on the backend, and queries use SQLAlchemy-bound values. Demo passwords are labeled for local development and are hashed in SQLite. Local databases, evidence, YOLO weights, the virtual environment, dependencies and generated bundles are ignored by Git.

At the Phase 4 checkpoint, live YOLO inference and real webcam evidence capture were **UNVERIFIED**. The camera read-failure test injects a device failure to verify the warning path.

## Final surveillance and release verification

### Release regression and recovery

- The approved Phase 4 checkpoint was pushed to `main` at `44c037e`. Git ignore rules exclude local configuration, database files, evidence, model weights, virtual environments and the scratch verification directory. The local SQLite recovery copy passed `PRAGMA integrity_check`.
- The existing Python environment passed **75 backend tests in 83.51s**. The frontend passed **3 tests** and Vite built the final UI in **2.64s**.
- All **3 Chromium workflows** passed against a fresh export of the GitHub checkpoint after installing with the documented Windows setup. The updated Surveillance page also passed the incident workflow's unavailable-model and simulation checks.
- The release launcher accepted a separate Python executable and served the frontend and proxied Flask health endpoint. It continues to use the existing core virtual environment by default.
- Both [sample PDFs](docs/sample-reports/) were generated by the application from a temporary fictional database and parsed using pypdf. The two-page incident report links the verified simulated evidence. The one-page daily report shows four attempts, three denials, a 75% denial rate and one resolved incident.

### Isolated computer vision

Python is **3.15.2, 64-bit AMD64**. The workspace drive had about 71.6 GB available and the system drive about 18.1 GB. The original core environment did not contain the vision packages. Windows enumerated the HP HD Camera.

The official CPU index offered a matching Windows CPython 3.15 wheel. Index and range requests succeeded, while large transfers repeatedly hit TLS timeouts and resets. Resuming separate byte ranges and verifying the published SHA-256 recovered the 128,632,218-byte wheel. A CPU tensor calculation confirmed PyTorch **2.15.0+cpu** with `torch.version.cuda == None`. OpenCV **5.1.0**, SciPy **1.18.1**, and Ultralytics **8.4.237** imported in the isolated environment.

Pretrained YOLOv8n weights matched the publisher's SHA-256. On Ultralytics' 810×1080 local example JPEG, the detector returned **3 people** with confidence scores **0.866, 0.853, and 0.825**. The median of three post-warmup CPU predictions was **72.2 ms**. The first prediction took **3,215.6 ms**. These measurements are for this machine and image.

After installing the last declared vision dependency, `pip check` reported no broken requirements. The local image rerun returned the same detections and confidences. Its median post-warmup time was **169.0 ms**, with **3,383.5 ms** for the first prediction.

An independent OpenCV capture opened the webcam through Windows Media Foundation (MSMF). YOLOv8n detected **one person** at **0.898** confidence in a real **640×480** frame. The first webcam prediction took **3,658.7 ms**. OpenCV released the device, and the standalone check retained no image file.

### Live application verification

Chromium started the HP webcam from the Surveillance page and displayed a live JPEG, the **LIVE** label, a person box, confidence, count, and latency. A run of **109 status samples** measured a maximum person count of **1**, a reported sample confidence of **0.888**, a median reported inference time of **89.9 ms**, and a maximum observed health-request round trip of **41 ms** during inference.

Sustained occupancy in the selected restricted zone generated an alarm and linked an actual surveillance JPEG to the incident. The stored JPEG matched the authorized download, and the application verified its SHA-256. After Stop, OpenCV reopened and released the device independently. No completed crossing was observed in this live run. Actual detections entered the tracking pipeline, and the deterministic crossing tests cover the potential-tailgating rule.

A separate crossing-focused run with the visible dashboard also reported one person and zero completed crossings. Its crossing assertion failed. Live line crossing and multi-person tailgating remain unverified.

The live verification database and personal test frame were removed after the check. The downloadable release samples use fictional simulation records.

### Final acceptance

| ID | Result |
| --- | --- |
| FINAL-01 | **PASS**. Imported the CPU build and executed a CPU tensor operation. |
| FINAL-02 | **PASS**. Loaded publisher-verified pretrained YOLOv8n weights. |
| FINAL-03 | **PASS**. The official local test image produced three person detections. |
| FINAL-04 | **PASS**. OpenCV opened the HP webcam via MSMF and read a frame. |
| FINAL-05 | **PASS**. Real detection results were displayed in Chromium. |
| FINAL-06 | **PASS**. A live occupancy observation stored a genuine JPEG. |
| FINAL-07 | **PASS**. The evidence hash matched the stored file and authenticated download. |
| FINAL-08 | **PASS**. The camera reopened after dashboard Stop, then was released. |
| FINAL-09 | **PASS**. Chromium and backend regressions covered the missing-model warning and a deterministic camera read failure. |
| FINAL-10 | **PASS**. 75 backend tests. |
| FINAL-11 | **PASS**. 3 frontend tests. |
| FINAL-12 | **PASS**. Vite production build. |

The OpenCV DNN alternative was investigated using the official YOLOv8n ONNX asset. Its transfer stalled. Native PyTorch CPU inference subsequently worked, so the application continues to use the existing YOLO path.

[Official PyTorch setup](https://pytorch.org/get-started/locally/) · [Ultralytics YOLOv8](https://docs.ultralytics.com/models/yolov8/) · [Publisher model repository](https://huggingface.co/Ultralytics/YOLOv8)

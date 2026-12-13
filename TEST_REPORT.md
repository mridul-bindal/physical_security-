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

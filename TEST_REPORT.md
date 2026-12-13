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

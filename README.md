# DataGuard

DataGuard Phase 1 is a local Flask backend for simulated facility access control. Access decisions, event history, alarms, and operator activity are saved in SQLite.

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

If Windows launches a Store alias, pass the path to an installed interpreter to `setup.ps1 -Python`. If script execution is blocked locally, run these commands directly.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m flask --app backend.app:create_app seed
.\.venv\Scripts\python.exe -m backend.app
```

The startup command listens on `127.0.0.1:5000` and starts the automatic held-open alarm check. Stop with Ctrl+C. The schema initializes on startup. The separate seed command can be rerun and preserves current records. The local database is `instance/dataguard.sqlite`. Tests run against temporary databases.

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
| GET `/api/credentials` | Admin |
| POST and PATCH `/api/employees`, `/api/credentials`, `/api/zones`, `/api/permissions` | Admin. PATCH takes a record ID. |
| POST `/api/access/simulate`, `/api/doors/{id}/simulate`, `/api/alarms/{id}/acknowledge` | Admin or security officer |
| GET `/api/access/events`, `/api/alarms` | All roles |
| GET `/api/audit-logs` | Admin or auditor |

Send the session cookie and `X-CSRF-Token` on writes, including login. Login rotates the token. Credentialed CORS allows `http://localhost:5173`. Use `localhost` for both frontend and backend hostnames when working through a browser.

Events support `door_id`, `zone_id`, `employee_id`, `decision`, and `reason`. Alarms support `door_id`, `zone_id`, `status`, `severity`, and `alarm_type`. Audit logs support `operator_id` and `action`. All three support UTC or offset-aware `from` and `until` timestamps, `page`, and `per_page` (maximum 100).

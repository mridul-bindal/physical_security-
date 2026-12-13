import { useCallback, useEffect, useState } from 'react'
import {
  Activity, ArrowRight, Bell, Camera, ClipboardCheck, DoorClosed, FileClock, FileText, LayoutDashboard, LogOut,
  Radio, ScanLine, ShieldAlert, ShieldCheck, ShieldX, Wrench,
} from 'lucide-react'
import { request, signIn } from './api'
import { canAudit, canOperate, displayTime, human } from './domain'
import { Facility } from './Facility'
import { AlarmList, EventsTable, Records } from './Records'
import { Simulator } from './Simulator'
import { useOperations } from './useOperations'
import { Incidents } from './Incidents'
import { Surveillance } from './Surveillance'
import { Compliance } from './Compliance'
import { Reports } from './Reports'

const views = {
  overview: ['Operations overview', 'Facility access, door status, and active alarms', LayoutDashboard],
  events: ['Access events', 'Review credential decisions across the facility', Activity],
  alarms: ['Alarm center', 'Review and acknowledge facility alarms', Bell],
  incidents: ['Incidents', 'Investigate correlated security activity', ShieldAlert],
  simulator: ['Access simulator', 'Test facility access rules and door states', ScanLine],
  surveillance: ['Surveillance', 'Monitor and simulate person crossings', Camera],
  reports: ['Reports', 'Download facility-local management reports', FileText],
  inspections: ['Inspections', 'Assess zone risks and track corrective actions', ClipboardCheck],
  maintenance: ['Maintenance', 'Coordinate equipment and corrective-action tickets', Wrench],
  audit: ['Audit log', 'Review operator actions recorded by DataGuard', FileClock],
}

function Brand() {
  return <div className="brand"><span className="brand-mark"><ShieldCheck size={23} /></span><div><strong>DataGuard</strong><span>Security Operations</span></div></div>
}

function Login({ onLogin }) {
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setPending(true)
    setError('')
    try {
      onLogin(await signIn(form.get('username'), form.get('password')))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setPending(false)
    }
  }
  return <main className="login-screen"><section className="panel login-panel">
    <Brand /><h1>Operator sign-in</h1>
    <form onSubmit={submit}>
      <label>Username<input name="username" autoComplete="username" required autoFocus /></label>
      <label>Password<input name="password" autoComplete="current-password" type="password" required /></label>
      {error && <p className="notice" role="alert">{error}</p>}
      <button className="primary" disabled={pending}>{pending ? 'Signing in…' : 'Sign in'}</button>
    </form>
  </section></main>
}

const metricIcon = [Activity, ShieldX, Bell, DoorClosed, ShieldAlert]
function Metrics({ summary }) {
  const doors = Object.values(summary.doors).reduce((sum, count) => sum + count, 0)
  const metrics = [
    ['Access attempts', summary.events_24h.granted + summary.events_24h.denied, 'Last 24 hours', 'blue'],
    ['Access denials', summary.events_24h.denied, 'Last 24 hours', 'warning'],
    ['Active alarms', summary.active_alarms, 'Awaiting acknowledgment', 'critical'],
    ['Doors online', `${doors - (summary.doors.OFFLINE || 0)} / ${doors}`, 'Live inventory', 'normal'],
    ['Active incidents', ['OPEN', 'ACKNOWLEDGED', 'INVESTIGATING'].reduce((total, status) => total + (summary.incident_counts[status] || 0), 0), 'Open investigations', 'blue'],
  ]
  return <section className="metrics" aria-label="Facility metrics">{metrics.map(([label, value, caption, tone], index) => {
    const Icon = metricIcon[index]
    return <article className="metric panel" key={label} aria-label={label}><div><p>{label}</p><strong>{value}</strong><small>{caption}</small></div><span className={`metric-icon ${tone}`}><Icon size={20} /></span></article>
  })}</section>
}

function Management({ data }) {
  const metrics = data.management
  const duration = value => value == null ? 'Not measured' : `${(value / 60).toFixed(1)} min`
  const equipment = metrics.equipment
  const camera = equipment.camera_status === 'STOPPED' ? 'Not measured' : human(equipment.camera_status)
  const fields = [
    ['Critical incidents', metrics.critical_incidents],
    ['Mean time to acknowledge', duration(metrics.mean_ack_seconds)],
    ['Mean time to resolve', duration(metrics.mean_resolution_seconds)],
    ['Equipment availability', `Doors ${equipment.doors_online}/${equipment.doors_total} · Webcam: ${camera}`],
    ['Outstanding findings', metrics.outstanding_findings],
    ['Overdue maintenance', metrics.overdue_tickets],
  ]
  return <section className="panel management" aria-labelledby="management-title">
    <header className="panel-head"><h2 id="management-title">Management indicators</h2></header>
    <dl>{fields.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
  </section>
}

function Dashboard({ auth, onExpired }) {
  const [route, setRoute] = useState(() => location.hash.slice(1) || 'overview')
  const [zoneId, setZoneId] = useState(null)
  const [initialDoor, setInitialDoor] = useState(null)
  const [acknowledging, setAcknowledging] = useState(false)
  const [actionError, setActionError] = useState('')
  const [signingOut, setSigningOut] = useState(false)
  const { data, revision, transport, error, reload } = useOperations(onExpired)
  const manage = canOperate(auth.operator.role)
  const permitted = Object.keys(views).filter(key =>
    (!['simulator', 'surveillance'].includes(key) || manage) && (key !== 'audit' || canAudit(auth.operator.role)))
  const current = permitted.includes(route) ? route : 'overview'
  const [title, description] = views[current]

  useEffect(() => {
    function navigate() {
      setRoute(location.hash.slice(1) || 'overview')
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  async function run(path, body, method = 'POST') {
    try {
      const result = await request(path, { method, body, token: auth.csrf_token })
      if (path !== '/auth/logout') reload()
      return result
    } catch (failure) {
      if (failure.status === 401) onExpired()
      throw failure
    }
  }

  async function acknowledge(id) {
    setAcknowledging(true)
    setActionError('')
    try {
      await run(`/alarms/${id}/acknowledge`)
    } catch (failure) {
      setActionError(failure.message)
    } finally {
      setAcknowledging(false)
    }
  }

  async function signOut() {
    setSigningOut(true)
    try {
      await run('/auth/logout')
      onExpired()
    } catch (failure) {
      setActionError(failure.message)
    } finally {
      setSigningOut(false)
    }
  }

  function openSimulator(id) {
    setInitialDoor(id)
    location.hash = 'simulator'
  }

  const status = error ? 'Connection interrupted' : ({ live: 'Live monitoring', polling: 'Polling fallback', connecting: 'Connecting' })[transport]
  return <div className="shell">
    <aside className="sidebar">
      <Brand />
      <nav aria-label="Operations navigation">{permitted.map(key => {
        const Icon = views[key][2]
        const label = key === 'overview' ? 'Overview' : views[key][0]
        return <a key={key} href={`#${key}`} aria-current={current === key ? 'page' : undefined}><Icon size={18} />{label}</a>
      })}</nav>
      <div className="operator">
        <span className="avatar" aria-hidden="true">{auth.operator.username.slice(0, 2).toUpperCase()}</span>
        <div><strong>{auth.operator.username}</strong><small>{human(auth.operator.role)}</small></div>
        <button className="icon-button" type="button" aria-label="Sign out" onClick={signOut} disabled={signingOut}><LogOut size={17} /></button>
      </div>
    </aside>
    <main className="workspace">
      <header className="workspace-head">
        <div><h1>{title}</h1><p>{description}</p></div>
        <div className="connection"><span className={`connection-status ${error ? 'critical' : transport === 'live' ? 'normal' : 'warning'}`}><Radio size={16} />{status}</span>
          {data && <small>Updated {displayTime(data.summary.as_of, data.summary.facility_timezone)} · {data.summary.facility_timezone}</small>}
        </div>
      </header>
      {(error || actionError) && <p className="notice" role="alert">{actionError || error}</p>}
      {!data && !error && <div className="panel empty" role="status">Loading facility operations…</div>}
      {data && current === 'overview' && <>
        <Metrics summary={data.summary} />
        <div className="overview-grid">
          <Facility zones={data.zones} doors={data.doors} summary={data.summary} selected={zoneId} onSelect={setZoneId} onSimulate={openSimulator} canControl={manage} />
          <section className="panel alarm-panel" aria-labelledby="alarm-title">
            <header className="panel-head"><div><h2 id="alarm-title">Alarm center</h2><p>{data.summary.active_alarms} active {data.summary.active_alarms === 1 ? 'alarm' : 'alarms'}</p></div><Bell size={20} /></header>
            <AlarmList compact items={data.alarms} doors={data.doors} timeZone={data.summary.facility_timezone} onAcknowledge={manage ? acknowledge : null} pending={acknowledging} />
            <a className="panel-link" href="#alarms">View all alarms <ArrowRight size={16} /></a>
          </section>
        </div>
        <section className="panel events-panel" aria-labelledby="events-title">
          <header className="panel-head"><div><h2 id="events-title">Recent access events</h2><p>Latest credential decisions</p></div><a className="button" href="#events">View events <ArrowRight size={16} /></a></header>
          <EventsTable items={data.events} doors={data.doors} employees={data.employees} timeZone={data.summary.facility_timezone} />
        </section>
        <Management data={data.summary} />
      </>}
      {data && current === 'simulator' && <Simulator key={initialDoor ?? 'default'} doors={data.doors} initialDoor={initialDoor} run={run} />}
      {data && current === 'incidents' && <Incidents data={data} revision={revision} run={run} canControl={manage} onExpired={onExpired} />}
      {data && current === 'surveillance' && <Surveillance doors={data.doors} run={run} onExpired={onExpired} />}
      {data && current === 'reports' && <Reports summary={data.summary} />}
      {data && ['inspections', 'maintenance'].includes(current) && <Compliance key={current} view={current} data={data} revision={revision} run={run} canControl={manage} onExpired={onExpired} />}
      {data && ['events', 'alarms', 'audit'].includes(current) && <Records key={current} view={current} data={data} revision={revision} onExpired={onExpired} onAcknowledge={manage ? acknowledge : null} pending={acknowledging} />}
    </main>
  </div>
}

export function App() {
  const [auth, setAuth] = useState(undefined)
  const [startupError, setStartupError] = useState('')
  const expire = useCallback(() => setAuth(null), [])
  const restore = useCallback(async signal => {
    setStartupError('')
    try {
      const session = await request('/auth/me', { signal })
      if (!signal?.aborted) setAuth(session)
    } catch (failure) {
      if (signal?.aborted) return
      if (failure.status === 401) setAuth(null)
      else setStartupError(failure.message)
    }
  }, [])

  useEffect(() => {
    const aborter = new AbortController()
    restore(aborter.signal)
    return () => aborter.abort()
  }, [restore])

  if (auth === undefined) return <main className="login-screen"><section className="panel login-panel">
    <Brand />{startupError ? <><p className="notice" role="alert">{startupError}</p><button className="primary" onClick={() => restore()}>Retry</button></> : <p role="status">Checking operator session…</p>}
  </section></main>
  return auth ? <Dashboard auth={auth} onExpired={expire} /> : <Login onLogin={setAuth} />
}

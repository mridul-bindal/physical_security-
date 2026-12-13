import { useEffect, useState } from 'react'
import { AlertTriangle, ArrowLeft, ArrowRight, Bell, Clock } from 'lucide-react'
import { collectionUrl, request } from './api'
import { displayTime, human } from './domain'

export function AlarmList({ items, doors, timeZone, onAcknowledge, pending, compact = false }) {
  if (!items.length) return <div className="empty"><Bell size={24} /><p>{compact ? 'No active alarms' : 'No alarms match these filters.'}</p></div>
  return <ul className="alarm-list">{items.map(alarm => {
    const severity = alarm.severity === 'CRITICAL' ? 'critical' : 'warning'
    return <li key={alarm.id} className="alarm-row">
      <span className={`alarm-icon ${severity}`}><AlertTriangle size={17} /></span>
      <div className="alarm-content">
        <div className="alarm-title"><strong>{human(alarm.alarm_type)}</strong><span className={`tag ${severity}`}>{human(alarm.severity)}</span></div>
        <p>{doors.find(door => door.id === alarm.door_id)?.door_code || 'Door ' + alarm.door_id} · {displayTime(alarm.created_at, timeZone, true)}</p>
        {!compact && <p>{alarm.description} · {human(alarm.status)}</p>}
        {onAcknowledge && alarm.status === 'ACTIVE' && <button className="text-button" disabled={pending} onClick={() => onAcknowledge(alarm.id)}>Acknowledge</button>}
      </div>
    </li>
  })}</ul>
}

export function EventsTable({ items, doors, employees, timeZone }) {
  if (!items.length) return <div className="empty"><Clock size={24} /><p>No access events to display.</p></div>
  return <div className="table-scroll"><table><thead><tr>
    <th>Time</th><th>Employee</th><th>Door</th><th>Decision</th><th>Reason</th>
  </tr></thead><tbody>{items.map(event => <tr key={event.id}>
    <td><time dateTime={event.timestamp}>{displayTime(event.timestamp, timeZone, true)}</time></td>
    <td>{event.employee_id ? employees.find(person => person.id === event.employee_id)?.full_name || `Employee ${event.employee_id}` : 'Unknown credential'}</td>
    <td>{doors.find(door => door.id === event.door_id)?.door_code || event.door_id}</td>
    <td><span className={`tag ${event.decision === 'GRANTED' ? 'normal' : 'critical'}`}>{human(event.decision)}</span></td>
    <td>{human(event.reason)}</td>
  </tr>)}</tbody></table></div>
}

const filtersByView = {
  events: [['decision', 'Decision', ['GRANTED', 'DENIED']]],
  alarms: [['status', 'Status', ['ACTIVE', 'ACKNOWLEDGED', 'RESOLVED']], ['severity', 'Severity', ['CRITICAL', 'HIGH', 'WARNING']]],
  audit: [],
}
const paths = { events: '/access/events', alarms: '/alarms', audit: '/audit-logs' }

export function Records({ view, data, revision, onExpired, onAcknowledge, pending }) {
  const [filters, setFilters] = useState({})
  const [page, setPage] = useState(1)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const timeZone = data.summary.facility_timezone
  useEffect(() => {
    const aborter = new AbortController()
    request(collectionUrl(paths[view], { ...filters, page, per_page: 15 }), { signal: aborter.signal })
      .then(payload => {
        if (aborter.signal.aborted) return
        setError('')
        if (page > 1 && page > payload.pages) setPage(Math.max(payload.pages, 1))
        else setResult(payload)
      })
      .catch(failure => {
        if (aborter.signal.aborted) return
        if (failure.status === 401) onExpired()
        else setError(failure.message)
      })
    return () => aborter.abort()
  }, [view, revision, filters, page, onExpired])

  const update = (name, value) => {
    setFilters(prev => ({ ...prev, [name]: value }))
    setPage(1)
  }
  return <section className="panel record-panel" aria-label="Security records">
    {view !== 'audit' && <div className="filters">
      <label>Zone<select value={filters.zone_id || ''} onChange={event => update('zone_id', event.target.value)}>
        <option value="">All zones</option>{data.zones.map(zone => <option key={zone.id} value={zone.id}>{zone.name}</option>)}
      </select></label>
      {filtersByView[view].map(([name, label, options]) => <label key={name}>{label}
        <select value={filters[name] || ''} onChange={event => update(name, event.target.value)}>
          <option value="">All</option>{options.map(value => <option key={value} value={value}>{human(value)}</option>)}
        </select>
      </label>)}
    </div>}
    {error && <p className="notice" role="alert">{error}</p>}
    {!result && !error && <p className="empty">Loading records…</p>}
    {result && <>
      {view === 'events' && <EventsTable items={result.items} doors={data.doors} employees={data.employees} timeZone={timeZone} />}
      {view === 'alarms' && <AlarmList items={result.items} doors={data.doors} timeZone={timeZone} onAcknowledge={onAcknowledge} pending={pending} />}
      {view === 'audit' && <div className="table-scroll"><table><thead><tr><th>Time</th><th>Operator</th><th>Action</th><th>Entity</th></tr></thead><tbody>
        {result.items.map(row => <tr key={row.id}><td>{displayTime(row.timestamp, timeZone, true)}</td><td>Operator {row.operator_id}</td><td>{human(row.action)}</td><td>{row.entity_type} #{row.entity_id}</td></tr>)}
      </tbody></table></div>}
      <div className="pagination"><span>{result.total} {result.total === 1 ? 'record' : 'records'}</span>
        <div><button className="icon-button" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}><ArrowLeft size={16} /></button>
          <span>Page {page} of {result.pages || 1}</span><button className="icon-button" aria-label="Next page" disabled={page >= result.pages} onClick={() => setPage(page + 1)}><ArrowRight size={16} /></button>
        </div>
      </div>
    </>}
  </section>
}

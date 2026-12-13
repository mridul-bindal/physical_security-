import { useEffect, useState } from 'react'
import { ArrowLeft, Fingerprint, ShieldAlert } from 'lucide-react'
import { collectionUrl, request } from './api'
import { displayTime, human } from './domain'
import { PdfButton } from './Reports'

const flow = ['OPEN', 'ACKNOWLEDGED', 'INVESTIGATING', 'RESOLVED', 'CLOSED']
const severityTone = { CRITICAL: 'critical', HIGH: 'warning', WARNING: 'warning' }

function Severity({ value }) {
  return <span className={`tag ${severityTone[value]}`}>{human(value)}</span>
}

export function Incidents({ data, revision, run, canControl, onExpired }) {
  const [filters, setFilters] = useState({ status: '', severity: '', zone_id: '', assigned_to: '' })
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState(null)
  const [records, setRecords] = useState(null)
  const [assignees, setAssignees] = useState([])
  const [error, setError] = useState('')
  const timeZone = data.summary.facility_timezone
  useEffect(() => {
    const controller = new AbortController()
    const options = { signal: controller.signal }
    request('/incidents/assignees', options).then(result => setAssignees(result.items)).catch(failure => {
      if (controller.signal.aborted) return
      if (failure.status === 401) onExpired()
      else setError(failure.message)
    })
    return () => controller.abort()
  }, [onExpired])
  useEffect(() => {
    if (selected) return
    const controller = new AbortController()
    request(collectionUrl('/incidents', { ...filters, page, per_page: 20 }), { signal: controller.signal })
      .then(result => {
        if (controller.signal.aborted) return
        if (page > 1 && page > result.pages) setPage(Math.max(result.pages, 1))
        else setRecords(result)
        setError('')
      }).catch(failure => {
        if (controller.signal.aborted) return
        if (failure.status === 401) onExpired()
        else setError(failure.message)
      })
    return () => controller.abort()
  }, [filters, revision, selected, page, onExpired])

  if (selected) {
    return <IncidentDetail key={selected} id={selected} close={() => setSelected(null)} revision={revision}
      run={run} canControl={canControl} onExpired={onExpired} assignees={assignees} timeZone={timeZone} />
  }

  const changeFilter = (key, value) => {
    setFilters(previous => ({ ...previous, [key]: value }))
    setPage(1)
  }
  const fields = [
    ['status', 'Status', flow.map(value => [value, human(value)])],
    ['severity', 'Severity', ['CRITICAL', 'HIGH', 'WARNING'].map(value => [value, human(value)])],
    ['zone_id', 'Zone', data.zones.map(zone => [zone.id, zone.name])],
    ['assigned_to', 'Assignee', assignees.map(operator => [operator.id, operator.username])],
  ]
  return <section className="panel record-panel">
    <div className="filters">{fields.map(([key, label, options]) => <label key={key}>{label}
      <select value={filters[key]} onChange={event => changeFilter(key, event.target.value)}>
        <option value="">All</option>{options.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </select>
    </label>)}</div>
    {error && <p className="notice" role="alert">{error}</p>}
    {!records && !error && <p className="empty">Loading incidents…</p>}
    {records?.items.length === 0 && <div className="empty"><ShieldAlert size={24} />No incidents match these filters.</div>}
    {records?.items.length > 0 && <div className="table-scroll"><table><thead><tr>
      <th>Incident</th><th>Zone</th><th>Severity</th><th>Status</th><th>Assignee</th><th>Updated</th>
    </tr></thead><tbody>{records.items.map(item => <tr key={item.id}>
      <td><button className="text-button" onClick={() => setSelected(item.id)}>#{item.id} · {item.title}</button></td>
      <td>{data.zones.find(zone => zone.id === item.zone_id)?.name || item.zone_id}</td>
      <td><Severity value={item.severity} /></td><td>{human(item.status)}</td>
      <td>{assignees.find(person => person.id === item.assigned_to)?.username || (item.assigned_to ? `Operator ${item.assigned_to}` : 'Unassigned')}</td>
      <td>{displayTime(item.updated_at, timeZone, true)}</td>
    </tr>)}</tbody></table></div>}
    {records && <div className="pagination"><span>{records.total} incidents</span><div>
      <button className="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
      <span>Page {page} of {records.pages || 1}</span>
      <button className="button" disabled={page >= records.pages} onClick={() => setPage(page + 1)}>Next</button>
    </div></div>}
  </section>
}

function IncidentDetail({ id, close, revision, run, canControl, onExpired, assignees, timeZone }) {
  const base = `/incidents/${id}`
  const [detail, setDetail] = useState(null)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [verified, setVerified] = useState({})
  const [localRevision, setLocalRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    request(base, { signal: controller.signal }).then(setDetail).catch(failure => {
      if (controller.signal.aborted) return
      if (failure.status === 401) onExpired()
      else setError(failure.message)
    })
    return () => controller.abort()
  }, [base, revision, localRevision, onExpired])

  async function mutate(path, body, method) {
    setPending(true)
    setError('')
    try {
      await run(path, body, method)
      setLocalRevision(count => count + 1)
      return true
    } catch (failure) {
      setError(failure.message)
      return false
    } finally {
      setPending(false)
    }
  }

  async function verify(evidenceId) {
    setError('')
    try {
      const result = await request(`${base}/evidence/${evidenceId}/verify`)
      setVerified(previous => ({ ...previous, [evidenceId]: result }))
    } catch (failure) {
      if (failure.status === 401) onExpired()
      else setError(failure.message)
    }
  }

  const item = detail?.incident
  const next = item && flow[flow.indexOf(item.status) + 1]
  return <div className="incident-detail">
    <button className="button" onClick={close}><ArrowLeft size={16} /> Back to incidents</button>
    {error && <p className="notice" role="alert">{error}</p>}
    {item ? <>
      <section className="panel">
        <header className="panel-head"><div><h2>#{id} · {item.title}</h2><p data-testid="incident-status">{human(item.status)}</p></div><div className="button-row"><Severity value={item.severity} /><PdfButton path={`${base}/report`}>Download Incident Report</PdfButton></div></header>
        {canControl && next && <div className="incident-section">
          <form className="incident-controls" onSubmit={event => {
            event.preventDefault()
            const fields = new FormData(event.currentTarget)
            const body = {}
            for (const key of ['root_cause', 'corrective_actions']) {
              const value = fields.get(key).trim()
              if (value && value !== item[key]) body[key] = value
            }
            if (fields.get('assigned_to') && Number(fields.get('assigned_to')) !== item.assigned_to) {
              body.assigned_to = Number(fields.get('assigned_to'))
            }
            if (event.nativeEvent.submitter?.value === 'advance') body.status = next
            if (Object.keys(body).length) mutate(base, body, 'PATCH')
          }}>
            <label>Assignee<select name="assigned_to" defaultValue={item.assigned_to || ''}>
              <option value="" disabled>Unassigned</option>
              {assignees.map(person => <option key={person.id} value={person.id}>{person.username}</option>)}
            </select></label>
            <label>Root cause<textarea name="root_cause" maxLength={2000} defaultValue={item.root_cause || ''} /></label>
            <label>Corrective actions<textarea name="corrective_actions" maxLength={2000} defaultValue={item.corrective_actions || ''} /></label>
            <div className="button-row"><button className="button" disabled={pending}>Save investigation</button>
              <button className="primary" value="advance" disabled={pending}>Move to {human(next).toLowerCase()}</button></div>
          </form>
          <form className="note-form" onSubmit={async event => {
            event.preventDefault()
            const form = event.currentTarget
            const text = new FormData(form).get('note')
            if (await mutate(`${base}/notes`, { text })) form.reset()
          }}>
            <label>Investigation note<textarea name="note" required maxLength={4000} /></label>
            <button className="button" disabled={pending}>Add note</button>
          </form>
        </div>}
        {(!canControl || !next) && <dl className="incident-section">
          <dt>Assignee</dt><dd>{assignees.find(person => person.id === item.assigned_to)?.username || (item.assigned_to ? `Operator ${item.assigned_to}` : 'Unassigned')}</dd>
          <dt>Root cause</dt><dd>{item.root_cause || 'Pending investigation'}</dd>
          <dt>Corrective actions</dt><dd>{item.corrective_actions || 'Pending investigation'}</dd>
        </dl>}
      </section>
      <section className="panel">
        <header className="panel-head"><h2>Investigation timeline</h2></header>
        <ol className="timeline">{detail.timeline.map(entry => <li key={entry.id}>
          <time dateTime={entry.timestamp}>{displayTime(entry.timestamp, timeZone, true)}</time>
          <div><strong>{human(entry.kind)}{entry.access_event_id ? ` #${entry.access_event_id}` : ''}{entry.alarm_id ? ` #${entry.alarm_id}` : ''}</strong>
            <p>{entry.message}</p></div>
        </li>)}</ol>
      </section>
      <section className="panel">
        <header className="panel-head"><div><h2>Evidence</h2><p>Collected artifacts and SHA-256 integrity checks</p></div>
          {canControl && next && <button className="button" disabled={pending} onClick={() => mutate(`${base}/evidence`)}>Collect event evidence</button>}
        </header>
        {!detail.evidence.length && <p className="empty">No evidence has been collected.</p>}
        <ul className="evidence-list">{detail.evidence.map(record => <li key={record.id}>
          <div><strong><Fingerprint size={17} /> {{ SIMULATED: 'Simulated security evidence', SURVEILLANCE: 'Webcam surveillance evidence', MIXED: 'Mixed-source evidence' }[record.source]} #{record.id}</strong>
            <p>{displayTime(record.created_at, timeZone, true)} · {record.byte_count} bytes</p><code>{record.sha256}</code></div>
          <div className="button-row"><button className="button" onClick={() => verify(record.id)}>Verify integrity</button>
            <a className="button" href={`/api${base}/evidence/${record.id}/download`}>Download</a></div>
          {verified[record.id] && <p role="status" className={verified[record.id].status === 'VERIFIED' ? 'normal' : 'critical'}>{human(verified[record.id].status)}</p>}
        </li>)}</ul>
      </section>
    </> : !error && <p className="empty">Loading investigation…</p>}
  </div>
}

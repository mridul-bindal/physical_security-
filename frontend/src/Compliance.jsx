import { useEffect, useState } from 'react'
import { ClipboardCheck, Wrench } from 'lucide-react'
import { collectionUrl, request } from './api'
import { human } from './domain'

const categories = [
  'PHYSICAL_BARRIERS', 'DOOR_AND_LOCK_CONDITION', 'CCTV_AVAILABILITY', 'ALARM_FUNCTIONALITY',
  'SECURITY_OFFICER_PROCEDURES', 'VISITOR_MANAGEMENT', 'EMERGENCY_EXIT_ACCESSIBILITY', 'EQUIPMENT_MAINTENANCE',
]
const ticketTypes = ['OFFLINE_CAMERA', 'FAULTY_DOOR_SENSOR', 'DAMAGED_PHYSICAL_BARRIER', 'INSPECTION_FINDING']
const findingStates = ['OPEN', 'IN_PROGRESS', 'COMPLETED']
const ticketStates = ['OPEN', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED']
const priorities = ['LOW', 'MODERATE', 'HIGH', 'CRITICAL']
const riskLevels = [1, 2, 3, 4, 5]
const severity = score => score >= 15 ? 'CRITICAL' : score >= 10 ? 'HIGH' : score >= 5 ? 'MODERATE' : 'LOW'
const tone = value => ({ CRITICAL: 'critical', HIGH: 'warning', MODERATE: 'open', LOW: 'normal' })[value]

function RiskMatrix() {
  return <section className="panel"><header className="panel-head"><div><h2>Risk matrix</h2><p>Likelihood × impact on illustrative inspection criteria.</p></div></header>
    <div className="table-scroll risk-matrix"><table aria-label="Risk matrix">
      <thead><tr><th>Likelihood / Impact</th>{riskLevels.map(value => <th scope="col" key={value}>{value}</th>)}</tr></thead>
      <tbody>{[...riskLevels].reverse().map(likelihood => <tr key={likelihood}>
        <th scope="row">{likelihood}</th>
        {riskLevels.map(impact => <td key={impact} className={tone(severity(likelihood * impact))} title={human(severity(likelihood * impact))}>
          {likelihood * impact}
        </td>)}
      </tr>)}</tbody>
    </table></div>
    <div className="legend">{priorities.map(value => <span key={value} className={tone(value)}><i className="dot" />{human(value)}</span>)}</div>
  </section>
}

function Options({ values }) {
  return values.map(value => <option key={value} value={value}>{typeof value === 'string' ? human(value) : value}</option>)
}

function ZoneOptions({ zones }) {
  return zones.map(zone => <option value={zone.id} key={zone.id}>{zone.name}</option>)
}

function FindingForm({ zones, submit }) {
  const [likelihood, setLikelihood] = useState(1)
  const [impact, setImpact] = useState(1)
  return <form className="compliance-form" onSubmit={submit}>
    <label>Facility zone<select name="zone_id" required><ZoneOptions zones={zones} /></select></label>
    <label>Category<select name="category"><Options values={categories} /></select></label>
    <label>Likelihood<select name="likelihood" value={likelihood} onChange={event => setLikelihood(Number(event.target.value))}><Options values={riskLevels} /></select></label>
    <label>Impact<select name="impact" value={impact} onChange={event => setImpact(Number(event.target.value))}><Options values={riskLevels} /></select></label>
    <label>Description<textarea name="description" maxLength={3000} required /></label>
    <label>Corrective action<textarea name="corrective_action" maxLength={3000} required /></label>
    <label>Responsible person<input name="responsible_person" required maxLength={120} /></label>
    <label>Due date<input name="due_date" type="date" required /></label>
    <div className="button-row"><button className="primary" disabled={!zones.length}>Create finding</button>
      <span className={`tag ${tone(severity(likelihood * impact))}`}>{likelihood * impact} · {human(severity(likelihood * impact))}</span></div>
  </form>
}

function TicketForm({ zones, doors, submit }) {
  const [kind, setKind] = useState(ticketTypes[0])
  const doorSelected = ticketTypes.slice(0, 2).includes(kind)
  return <form className="compliance-form" onSubmit={submit}>
    <label>Equipment or finding<select name="equipment_type" value={kind} onChange={event => setKind(event.target.value)}><Options values={ticketTypes} /></select></label>
    {doorSelected && <label>Associated door<select name="door_id" required>{doors.map(door => <option key={door.id} value={door.id}>{door.door_code}</option>)}</select></label>}
    {kind === 'DAMAGED_PHYSICAL_BARRIER' && <label>Facility zone<select name="zone_id" required><ZoneOptions zones={zones} /></select></label>}
    {kind === 'INSPECTION_FINDING' && <label>Inspection finding ID<input name="finding_id" required type="number" min="1" step="1" /></label>}
    <label>Vendor name<input name="vendor_name" maxLength={120} required /></label>
    <label>Assigned contact<input name="assigned_contact" maxLength={120} required /></label>
    <label>Priority<select name="priority"><Options values={priorities} /></select></label>
    <label>Due date<input name="due_date" type="date" required /></label>
    <label className="full-width">Description<textarea name="description" maxLength={3000} required /></label>
    <div className="button-row"><button className="primary" disabled={doorSelected && !doors.length}>Create ticket</button></div>
  </form>
}

function Progress({ row, inspection, mutate }) {
  const states = inspection ? findingStates : ticketStates
  const next = states[states.indexOf(row.status) + 1]
  if (!next) return null
  return <form onSubmit={event => {
    event.preventDefault()
    const notes = new FormData(event.currentTarget).get('resolution_notes')
    mutate(row.id, { status: next, ...(notes ? { resolution_notes: notes } : {}) })
  }}>
    {!inspection && next === 'RESOLVED' && <label>Resolution notes<input required name="resolution_notes" maxLength={3000} /></label>}
    <button className="button">Move to {human(next).toLowerCase()}</button>
  </form>
}

const numericFields = ['zone_id', 'door_id', 'finding_id', 'likelihood', 'impact']

export function Compliance({ view, data, revision, run, canControl, onExpired }) {
  const inspection = view === 'inspections'
  const endpoint = inspection ? '/inspections' : '/maintenance'
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const [result, setResult] = useState(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const aborter = new AbortController()
    request(collectionUrl(endpoint, { status, page, per_page: 15 }), { signal: aborter.signal })
      .then(response => {
        if (aborter.signal.aborted) return
        if (page > 1 && page > response.pages) setPage(Math.max(response.pages, 1))
        else setResult(response)
      }).catch(failure => {
        if (aborter.signal.aborted) return
        if (failure.status === 401) onExpired()
        else setError(failure.message)
      })
    return () => aborter.abort()
  }, [endpoint, status, page, revision, onExpired])

  async function save(path, body, method) {
    setPending(true)
    setError('')
    try {
      await run(path, body, method)
      return true
    } catch (failure) {
      setError(failure.message)
      return false
    } finally {
      setPending(false)
    }
  }

  async function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    for (const field of numericFields) if (field in values) values[field] = Number(values[field])
    if (await save(endpoint, values, 'POST')) {
      setStatus('')
      setPage(1)
      form.reset()
    }
  }

  const Icon = inspection ? ClipboardCheck : Wrench
  return <div className="compliance">
    {error && <p className="notice" role="alert">{error}</p>}
    <div className={inspection ? 'compliance-grid' : undefined}>
      {inspection && <RiskMatrix />}
      {canControl && <section className="panel">
        <header className="panel-head"><h2>{inspection ? 'Record inspection finding' : 'Create maintenance ticket'}</h2><Icon size={20} /></header>
        <fieldset disabled={pending}>
          {inspection ? <FindingForm zones={data.zones} submit={submit} /> : <TicketForm zones={data.zones} doors={data.doors} submit={submit} />}
        </fieldset>
      </section>}
    </div>
    <section className="panel">
      <header className="panel-head"><h2>{inspection ? 'Corrective-action tracker' : 'Maintenance tickets'}</h2></header>
      <div className="filters"><label>Status<select value={status} onChange={event => { setStatus(event.target.value); setPage(1) }}>
        <option value="">All statuses</option><Options values={inspection ? findingStates : ticketStates} />
      </select></label></div>
      {result?.items.length === 0 && <p className="empty">No matching records.</p>}
      {!result && !error && <p className="empty">Loading records…</p>}
      <ul className="compliance-records">{result?.items.map(row => {
        const type = inspection ? row.category : row.equipment_type
        const value = inspection ? row.severity : row.priority
        const zone = data.zones.find(item => item.id === row.zone_id)
        return <li key={row.id}>
          <div><h3>#{row.id} · {human(type)}</h3><p>{zone?.name} · Due {row.due_date} · {human(row.status)}</p>
            <p>{row.description}</p><p>{inspection ? `${row.responsible_person} · ${row.corrective_action}`
              : `${row.vendor_name} · ${row.assigned_contact}`}</p>
            {!inspection && row.resolution_notes && <p>Resolution: {row.resolution_notes}</p>}
            {!inspection && row.finding_id && <p>Inspection finding #{row.finding_id}</p>}
            {!inspection && row.door_id && <p>Door {data.doors.find(door => door.id === row.door_id)?.door_code}</p>}
          </div>
          <div className="compliance-record-actions">
            <span className={`tag ${tone(value)}`}>{inspection ? `${row.risk_score} · ` : ''}{human(value)}</span>
            {canControl && <fieldset disabled={pending}><Progress row={row} inspection={inspection}
              mutate={(id, body) => save(`${endpoint}/${id}`, body, 'PATCH')} /></fieldset>}
          </div>
        </li>
      })}</ul>
      {result && <div className="pagination"><span>{result.total} records</span><div>
        <button className="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page} of {result.pages || 1}</span>
        <button className="button" disabled={page >= result.pages} onClick={() => setPage(page + 1)}>Next</button>
      </div></div>}
    </section>
  </div>
}

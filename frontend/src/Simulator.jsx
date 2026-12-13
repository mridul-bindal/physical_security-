import { useState } from 'react'
import { DoorOpen, ScanLine } from 'lucide-react'
import { human } from './domain'

export function Simulator({ doors, initialDoor, run }) {
  const [doorId, setDoorId] = useState(initialDoor || doors[0]?.id || '')
  const [credential, setCredential] = useState('')
  const [doorState, setDoorState] = useState('FORCED_OPEN')
  const [outcome, setOutcome] = useState(null)
  const [updatedDoor, setUpdatedDoor] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  async function submit(event, kind) {
    event.preventDefault()
    setBusy(kind)
    setError('')
    if (kind === 'access') setOutcome(null)
    else setUpdatedDoor(null)
    try {
      if (kind === 'access') {
        setOutcome(await run('/access/simulate', { door_id: Number(doorId), credential_code: credential }))
      } else {
        setUpdatedDoor(await run(`/doors/${doorId}/simulate`, { status: doorState }))
      }
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy('')
    }
  }

  return <section className="panel simulator">
    <header className="panel-head"><div><h2>Simulation controls</h2><p>Submit a badge presentation or change a simulated door state.</p></div></header>
    <div className="simulator-body">
      <label>Target door<select value={doorId} onChange={event => setDoorId(event.target.value)}>
        {!doors.length && <option value="">No doors available</option>}
        {doors.map(door => <option key={door.id} value={door.id}>{door.door_code} · {door.name}</option>)}
      </select></label>
      <div className="simulator-grid">
        <form onSubmit={event => submit(event, 'access')}>
          <h3><ScanLine size={19} /> Badge presentation</h3>
          <label>Credential code<input required maxLength={80} value={credential} onChange={event => setCredential(event.target.value)} placeholder="e.g. CARD-001" /></label>
          <button className="primary" disabled={Boolean(busy) || !doorId || !credential.trim()}>Run access check</button>
          {outcome && <p className={`simulation-result ${outcome.decision === 'GRANTED' ? 'normal' : 'critical'}`} role="status"><strong>{human(outcome.decision)}</strong> · {human(outcome.reason)}</p>}
        </form>
        <form onSubmit={event => submit(event, 'door')}>
          <h3><DoorOpen size={19} /> Door state</h3>
          <label>Door status<select value={doorState} onChange={event => setDoorState(event.target.value)}>
            {['FORCED_OPEN', 'OPEN', 'CLOSED', 'OFFLINE'].map(state => <option key={state} value={state}>{human(state)}</option>)}
          </select></label>
          <button className="primary" disabled={Boolean(busy) || !doorId}>Apply door state</button>
          {updatedDoor && <p className="simulation-result" role="status">{updatedDoor.door_code} · {human(updatedDoor.status)}</p>}
        </form>
      </div>
      {error && <p className="notice" role="alert">{error}</p>}
    </div>
  </section>
}

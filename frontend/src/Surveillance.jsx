import { useEffect, useState } from 'react'
import { Camera } from 'lucide-react'
import { request } from './api'
import { human } from './domain'

export function Surveillance({ doors, run, onExpired }) {
  const [door, setDoor] = useState(doors[0]?.id || '')
  const [state, setState] = useState(null)
  const [scenario, setScenario] = useState('CROSSINGS')
  const [mode, setMode] = useState('SIMULATED')
  const [simulation, setSimulation] = useState(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const aborter = new AbortController()
    let timer
    async function update() {
      try {
        const path = mode === 'WEBCAM' ? '/surveillance/status?frame=1' : '/surveillance/status'
        const result = await request(path, { signal: aborter.signal })
        if (aborter.signal.aborted) return
        setState(result)
      } catch (failure) {
        if (!aborter.signal.aborted) {
          if (failure.status === 401) onExpired()
          else setError(failure.message)
        }
      } finally {
        if (!aborter.signal.aborted) timer = setTimeout(update, 650)
      }
    }
    update()
    return () => { aborter.abort(); clearTimeout(timer) }
  }, [mode, onExpired])

  async function submit(path, body) {
    setPending(true)
    setError('')
    try {
      const response = await run(`/surveillance/${path}`, body)
      if (path === 'simulate') setSimulation(response)
      else setState(response)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setPending(false)
    }
  }

  const active = state?.status === 'MONITORING' || state?.status === 'STARTING'
  const data = mode === 'SIMULATED' ? simulation : state
  const frame = mode === 'WEBCAM' && state?.frame_jpeg ? `data:image/jpeg;base64,${state.frame_jpeg}` : null
  return <section className="panel">
    <header className="panel-head"><div><h2>Person detection</h2><p>Bind the camera view or simulation to a monitored door.</p></div><Camera size={21} /></header>
    <div className="incident-section surveillance-controls">
      <label>Source<select value={mode} onChange={event => setMode(event.target.value)}>
        <option value="SIMULATED">Deterministic simulation</option><option value="WEBCAM">Live webcam</option>
      </select></label>
      <label>Monitored door<select value={door} onChange={event => setDoor(event.target.value)}>
        {doors.map(item => <option value={item.id} key={item.id}>{item.door_code} · {item.name}</option>)}
      </select></label>
      {mode === 'SIMULATED' ? <>
        <label>Scenario<select value={scenario} onChange={event => setScenario(event.target.value)}>
          <option value="CROSSINGS">Two people cross the virtual line</option>
          <option value="OCCUPANCY">Sustained occupancy in a restricted zone</option>
        </select></label>
        <button className="primary" disabled={pending || !door} onClick={() => submit('simulate', { door_id: Number(door), scenario })}>Run surveillance simulation</button>
      </> : <div className="button-row">
        <button className="primary" disabled={pending || active || !door} onClick={() => submit('start', { door_id: Number(door) })}>Start webcam</button>
        <button className="button" disabled={pending || !active} onClick={() => submit('stop')}>Stop webcam</button>
      </div>}
      {error && <p className="notice" role="alert">{error}</p>}
      {mode === 'WEBCAM' && state && <p role="status">
        {state.status === 'MONITORING' && data.frame_jpeg && <><span className="tag normal">LIVE</span>{' '}</>}
        <strong>{human(state.status)}</strong>{state.message ? ` · ${state.message}` : ''}
      </p>}
      {mode === 'SIMULATED' && <p className="muted">Simulated detections use synthetic positions. Grant access at the same door immediately before running the crossings scenario.</p>}
      {(mode === 'SIMULATED' || frame) && <div className="camera-frame">
        {mode === 'WEBCAM' && frame && <img src={frame} alt="Live view of the monitored door" />}
        <div className="camera-line" />
        {data?.detections?.map(([x, y, right, bottom, confidence], index) =>
          <span className="detection-box" key={index} style={{ left: `${100 * x}%`, top: `${100 * y}%`,
            width: `${100 * (right - x)}%`, height: `${100 * (bottom - y)}%` }}>
            Person{confidence == null ? ' · simulated' : ` · ${(100 * confidence).toFixed(0)}%`}
          </span>)}
      </div>}
      {data && <div className="camera-stats">
        <span>People: {data.person_count}</span><span>Recent crossings: {data.crossings || 0}</span>
        <span>Inference: {data.latency_ms == null ? 'Unavailable' : `${data.latency_ms} ms`}</span>
        {mode === 'SIMULATED' && <span>New alarms: {data.alarm_ids.length}</span>}
      </div>}
    </div>
  </section>
}

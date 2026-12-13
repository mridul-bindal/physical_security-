import { AlertTriangle, DoorClosed, DoorOpen, Layers, MapPin, Server, Shield, Truck, Zap } from 'lucide-react'
import { human, zoneState } from './domain'

const layouts = {
  REC: [MapPin, 'reception'],
  SOC: [Shield, 'soc'],
  'HALL-A': [Server, 'hall-a'],
  'HALL-B': [Server, 'hall-b'],
  POWER: [Zap, 'power'],
  LOAD: [Truck, 'loading'],
}

export function Facility({ zones, doors, summary, selected, onSelect, onSimulate, canControl }) {
  const zone = zones.find(item => item.id === selected) || zones[0]
  const zoneDoors = zone ? doors.filter(door => door.zone_id === zone.id) : []
  const activity = summary.zone_activity[zone?.id]
  return <section className="panel facility" aria-labelledby="map-title">
    <header className="panel-head">
      <div><h2 id="map-title">Facility floor plan</h2><p>Select a zone to inspect its doors and activity.</p></div>
      <span className="floor-label"><Layers size={16} /> Ground floor</span>
    </header>
    <div className="map-stage">
      {zones.length ? <div className="floor-grid">{zones.map(item => {
        const itemDoors = doors.filter(door => door.zone_id === item.id)
        const state = zoneState(summary.zone_activity[item.id], itemDoors)
        const [Icon, position] = layouts[item.zone_code] || [MapPin, 'extra-zone']
        return <button key={item.id} type="button" className={`room ${position} ${state.key}`}
          aria-pressed={zone?.id === item.id} onClick={() => onSelect(item.id)}
          data-zone={item.zone_code} data-state={state.key}>
          <span className="room-top"><Icon size={19} /><span>L{item.security_level}</span></span>
          <strong>{item.name}</strong>
          <span className="room-foot"><span className="dot" />{state.label}</span>
        </button>
      })}</div> : <p className="empty">No security zones have been configured.</p>}
    </div>
    <div className="legend" aria-label="Floor plan legend">
      <span className="normal"><i className="dot" />Normal</span>
      <span className="open"><i className="dot" />Door open</span>
      <span className="warning"><i className="dot" />Attention</span>
      <span className="critical"><i className="dot" />Critical</span>
    </div>
    {zone && <div className="zone-details">
      <div className="zone-detail-head">
        <div><h3>{zone.name}</h3><p>{zone.zone_code} · Security level {zone.security_level}</p></div>
        {Boolean(activity?.recent_denials) && <span className="tag warning"><AlertTriangle size={14} /> {activity.recent_denials} recent {activity.recent_denials === 1 ? 'denial' : 'denials'}</span>}
      </div>
      {zoneDoors.length ? zoneDoors.map(door => <div className="zone-door" key={door.id}>
        {door.status === 'CLOSED' ? <DoorClosed size={17} /> : <DoorOpen size={17} />}
        <span>{door.door_code}</span><span className="tag">{human(door.status)}</span>
        {canControl && <button className="text-button" onClick={() => onSimulate(door.id)}>Simulate</button>}
      </div>) : <p className="muted">No doors assigned to this zone.</p>}
    </div>}
  </section>
}

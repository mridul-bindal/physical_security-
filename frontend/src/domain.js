export const canOperate = role => ['ADMIN', 'SECURITY_OFFICER'].includes(role)
export const canAudit = role => ['ADMIN', 'AUDITOR'].includes(role)

export const labels = {
  CLOSED: 'Closed', FORCED_OPEN: 'Forced open', OPEN: 'Open', OFFLINE: 'Offline',
  GRANTED: 'Granted', DENIED: 'Denied', ACTIVE: 'Active', ACKNOWLEDGED: 'Acknowledged',
  RESOLVED: 'Resolved', WARNING: 'Warning', HIGH: 'High', CRITICAL: 'Critical',
  ADMIN: 'Administrator', SECURITY_OFFICER: 'Security officer', AUDITOR: 'Auditor',
}

export function human(value) {
  if (labels[value]) return labels[value]
  return value.replaceAll('_', ' ').toLowerCase().replace(/^./, char => char.toUpperCase())
}

export function zoneState(activity, doors) {
  if (activity?.critical_alarms || doors.some(door => door.status === 'FORCED_OPEN')) {
    return { key: 'critical', label: 'Critical' }
  }
  if (activity?.active_alarms || activity?.recent_denials || doors.some(door => door.status === 'OFFLINE')) {
    return { key: 'warning', label: 'Attention' }
  }
  if (!doors.length) return { key: 'unknown', label: 'No doors' }
  if (doors.some(door => door.status === 'OPEN')) return { key: 'open', label: 'Door open' }
  return { key: 'normal', label: 'Normal' }
}

export function displayTime(value, timeZone, withDate = false) {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone, hour: '2-digit', minute: '2-digit', second: '2-digit',
    ...(withDate ? { day: 'numeric', month: 'short' } : {}),
  }).format(new Date(value))
}

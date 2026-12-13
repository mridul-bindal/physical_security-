import { useCallback, useEffect, useRef, useState } from 'react'
import { io } from 'socket.io-client'
import { request } from './api'

const FALLBACK_MS = 3000
const RECONCILE_MS = 15000

export function useOperations(onExpired) {
  const [data, setData] = useState(null)
  const [revision, setRevision] = useState(0)
  const [transport, setTransport] = useState('connecting')
  const [error, setError] = useState('')
  const refresh = useRef(null)

  useEffect(() => {
    const aborter = new AbortController()
    const options = { signal: aborter.signal }
    let timer
    let pending = false
    let repeat = false

    async function load() {
      if (aborter.signal.aborted) return
      if (pending) {
        repeat = true
        return
      }
      pending = true
      do {
        repeat = false
        try {
          const [summary, zones, doors, employees, events, alarms] = await Promise.all([
            request('/dashboard/overview', options),
            request('/zones', options),
            request('/doors', options),
            request('/employees', options),
            request('/access/events?per_page=8', options),
            request('/alarms?status=ACTIVE&per_page=6', options),
          ])
          if (!aborter.signal.aborted) {
            setData({ summary, zones: zones.items, doors: doors.items, employees: employees.items,
              events: events.items, alarms: alarms.items })
            setRevision(current => current + 1)
            setError('')
          }
        } catch (failure) {
          if (aborter.signal.aborted) break
          if (failure.status === 401) onExpired()
          else setError(failure.message)
        }
      } while (repeat && !aborter.signal.aborted)
      pending = false
    }

    const socket = io({ autoConnect: false })
    function schedule(mode) {
      setTransport(mode)
      clearInterval(timer)
      timer = setInterval(load, mode === 'live' ? RECONCILE_MS : FALLBACK_MS)
      load()
    }
    socket.on('connect', () => schedule('live'))
    socket.on('disconnect', () => schedule('polling'))
    socket.on('connect_error', () => schedule('polling'))
    socket.on('operations:updated', load)
    refresh.current = load
    schedule('connecting')
    socket.connect()
    return () => {
      aborter.abort()
      clearInterval(timer)
      socket.removeAllListeners()
      socket.disconnect()
      refresh.current = null
    }
  }, [onExpired])

  return { data, revision, transport, error, reload: useCallback(() => refresh.current?.(), []) }
}

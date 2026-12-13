import test from 'node:test'
import assert from 'node:assert/strict'
import { collectionUrl } from '../src/api.js'
import { canAudit, canOperate, zoneState } from '../src/domain.js'

test('operator and audit controls follow the backend role matrix', () => {
  assert.deepEqual(['ADMIN', 'SECURITY_OFFICER', 'AUDITOR'].map(canOperate), [true, true, false])
  assert.deepEqual(['ADMIN', 'SECURITY_OFFICER', 'AUDITOR'].map(canAudit), [true, false, true])
})

test('facility status prioritizes critical alarms, denials and door health', () => {
  assert.equal(zoneState({ critical_alarms: 1, recent_denials: 3 }, []).key, 'critical')
  assert.equal(zoneState({}, [{ status: 'FORCED_OPEN' }]).key, 'critical')
  assert.equal(zoneState({ recent_denials: 1 }, [{ status: 'OPEN' }]).key, 'warning')
  assert.equal(zoneState({}, [{ status: 'OFFLINE' }]).key, 'warning')
  assert.equal(zoneState({}, [{ status: 'OPEN' }]).key, 'open')
  assert.equal(zoneState({}, [{ status: 'CLOSED' }]).key, 'normal')
  assert.equal(zoneState({}, []).key, 'unknown')
})

test('record filters include selected values and omit empty ones', () => {
  assert.equal(collectionUrl('/access/events', {
    decision: 'DENIED', zone_id: 4, reason: '', page: 2,
  }), '/access/events?decision=DENIED&zone_id=4&page=2')
})

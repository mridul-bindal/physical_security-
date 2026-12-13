import assert from 'node:assert/strict'
import { readdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { chromium } from 'playwright-core'

const browser = await chromium.launch(process.env.DATAGUARD_BROWSER_EXECUTABLE
  ? { executablePath: process.env.DATAGUARD_BROWSER_EXECUTABLE }
  : { channel: 'chrome' })
const origin = process.env.DATAGUARD_E2E_URL || 'http://localhost:5173'
const evidenceDirectory = process.env.DATAGUARD_EVIDENCE_DIRECTORY
assert(evidenceDirectory, 'Use a fresh and isolated evidence directory for this test')
const errors = []

async function login(username, password) {
  const page = await browser.newPage()
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(origin)
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByText('Live monitoring', { exact: true }).waitFor()
  return page
}

try {
  const officer = await login('security', 'DataGuard-Security-Local!')
  const auditor = await login('auditor', 'DataGuard-Auditor-Local!')
  const liveTotal = auditor.getByRole('article', { name: 'Active incidents' }).locator('strong')
  const initialCount = Number(await liveTotal.textContent())
  await officer.getByRole('link', { name: 'Access simulator' }).click()
  await officer.getByLabel('Target door').selectOption({ label: 'POWER-01 · Electrical and Power Room entrance' })
  await officer.getByLabel('Credential code').fill('CARD-008')
  await officer.getByRole('button', { name: 'Run access check' }).click()
  await officer.getByRole('status').filter({ hasText: 'Denied · Revoked credential' }).waitFor()
  await auditor.waitForFunction(count => document.querySelector('[aria-label="Active incidents"] strong').textContent === String(count), initialCount + 1)
  await auditor.getByRole('link', { name: 'Incidents', exact: true }).click()
  const incident = page => page.getByRole('row').filter({ hasText: 'Electrical and Power Room' })
    .getByRole('button', { name: /Unauthorized credential activity/ })
  await incident(auditor).click()
  await auditor.getByText('DENIED: REVOKED_CREDENTIAL', { exact: true }).waitFor()
  await auditor.getByText('A revoked credential was presented.', { exact: true }).waitFor()
  assert.equal(await auditor.getByRole('button', { name: /Move to/ }).count(), 0)
  console.log('PASS live incident count, correct timeline and auditor read-only investigation')

  await officer.getByRole('link', { name: 'Incidents', exact: true }).click()
  await officer.getByLabel('Severity').selectOption('HIGH')
  await incident(officer).click()
  const status = value => officer.getByTestId('incident-status').getByText(value, { exact: true }).waitFor()
  const move = async value => {
    await officer.getByRole('button', { name: `Move to ${value.toLowerCase()}` }).click()
    await status(value)
  }
  await officer.getByLabel('Assignee').selectOption({ label: 'security' })
  await move('Acknowledged')
  await move('Investigating')
  await officer.getByLabel('Investigation note').fill('Verified the revoked credential and access record.')
  await officer.getByRole('button', { name: 'Add note' }).click()
  await auditor.getByText('Verified the revoked credential and access record.', { exact: true }).waitFor()

  await officer.getByRole('button', { name: 'Collect event evidence' }).click()
  await officer.getByText(/Simulated security evidence/).waitFor()
  await officer.getByRole('button', { name: 'Verify integrity' }).click()
  await officer.getByText('Verified', { exact: true }).waitFor()
  const files = (await readdir(evidenceDirectory)).filter(name => /^[0-9a-f]{32}\.json$/.test(name))
  assert.equal(files.length, 1)
  await writeFile(join(evidenceDirectory, files[0]), '{"tampered":true}')
  await officer.getByRole('button', { name: 'Verify integrity' }).click()
  await officer.getByText('Modified', { exact: true }).waitFor()
  console.log('PASS evidence collection and a browser-visible integrity failure after file modification')

  await officer.getByLabel('Root cause').fill('A deactivated badge was presented.')
  await officer.getByLabel('Corrective actions').fill('Confirmed deactivation and notified the shift lead.')
  await move('Resolved')
  await move('Closed')
  assert.equal(await officer.getByRole('button', { name: 'Add note' }).count(), 0)
  await auditor.getByTestId('incident-status').getByText('Closed', { exact: true }).waitFor()
  console.log('PASS assignment, notes, root cause, corrective actions and the full incident lifecycle')

  await officer.getByRole('link', { name: 'Surveillance' }).click()
  await officer.getByLabel('Source').selectOption('WEBCAM')
  await officer.getByRole('button', { name: 'Start webcam' }).click()
  await officer.getByRole('status').getByText('Unavailable', { exact: true }).waitFor()
  await officer.getByRole('heading', { name: 'Surveillance', exact: true }).waitFor()
  await officer.getByLabel('Source').selectOption('SIMULATED')
  await officer.getByLabel('Monitored door').selectOption({ label: 'HALL-A-01 · Server Hall A entrance' })
  await officer.getByLabel('Scenario').selectOption('OCCUPANCY')
  await officer.getByRole('button', { name: 'Run surveillance simulation' }).click()
  await officer.getByText('New alarms: 1').waitFor()
  console.log('PASS missing-model warning and deterministic restricted-zone surveillance')
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}

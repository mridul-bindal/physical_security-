import assert from 'node:assert/strict'
import { mkdir, readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { chromium } from 'playwright-core'

const origin = process.env.DATAGUARD_E2E_URL || 'http://localhost:5173'
const screenshots = process.env.DATAGUARD_SCREENSHOTS
const browser = await chromium.launch(process.env.DATAGUARD_BROWSER_EXECUTABLE
  ? { executablePath: process.env.DATAGUARD_BROWSER_EXECUTABLE }
  : { channel: 'chrome' })
const errors = []

async function login(username, password) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1030 } })
  page.on('pageerror', failure => errors.push(failure.message))
  await page.goto(origin)
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByText('Live monitoring', { exact: true }).waitFor()
  return page
}

async function capture(page, name) {
  if (!screenshots) return
  await mkdir(screenshots, { recursive: true })
  await page.screenshot({ path: join(screenshots, name), fullPage: true })
}

async function downloadPdf(page, button, prefix) {
  const waiting = page.waitForEvent('download')
  await page.getByRole('button', { name: button }).click()
  const download = await waiting
  assert(download.suggestedFilename().startsWith(prefix))
  assert(download.suggestedFilename().endsWith('.pdf'))
  const bytes = await readFile(await download.path())
  assert.equal(bytes.subarray(0, 4).toString(), '%PDF')
}

const caseButton = page => page.getByRole('button', { name: /Unauthorized credential activity/ })
const status = (page, value) => page.getByTestId('incident-status').getByText(value, { exact: true }).waitFor()
async function move(page, value) {
  await page.getByRole('button', { name: `Move to ${value.toLowerCase()}` }).click()
  await status(page, value)
}

try {
  const officer = await login('security', 'DataGuard-Security-Local!')
  const admin = await login('admin', 'DataGuard-Admin-Local!')
  await officer.locator('[data-zone="REC"]').click()
  await officer.getByRole('button', { name: 'Simulate', exact: true }).click()
  const badge = officer.getByLabel('Credential code')
  await badge.fill('CARD-001')
  await officer.getByRole('button', { name: 'Run access check' }).click()
  await officer.getByRole('status').filter({ hasText: 'Granted · Access granted' }).waitFor()
  await capture(officer, 'access-simulator.png')

  await badge.fill('DELIVERY-UNKNOWN-' + Date.now())
  for (let count = 1; count <= 3; count++) {
    await officer.getByRole('button', { name: 'Run access check' }).click()
    await officer.getByRole('status').filter({ hasText: 'Denied · Unknown credential' }).waitFor()
    await admin.getByRole('article', { name: 'Access denials' }).getByText(String(count), { exact: true }).waitFor()
  }
  await admin.getByText('Repeated access denial', { exact: true }).waitFor()
  await admin.getByRole('article', { name: 'Active incidents' }).getByText('1', { exact: true }).waitFor()
  await admin.locator('[data-zone="REC"][data-state="warning"]').waitFor()
  await capture(admin, 'operations-dashboard.png')
  if (screenshots) {
    await admin.getByRole('link', { name: 'Alarm center' }).click()
    await admin.getByText('Repeated access denial', { exact: true }).waitFor()
    await capture(admin, 'alarm-center.png')
  }
  console.log('PASS officer login, interactive floor plan, grant, three denials, live alarm and incident')

  await officer.getByRole('link', { name: 'Incidents', exact: true }).click()
  await caseButton(officer).click()
  const entries = officer.locator('.timeline li')
  await entries.filter({ hasText: 'The same credential was denied repeatedly' }).waitFor()
  assert.equal(await entries.count(), 4)
  const chronology = await entries.locator('time').evaluateAll(items => items.map(item => item.dateTime))
  assert.deepEqual(chronology, [...chronology].sort())
  await officer.getByRole('button', { name: 'Collect event evidence' }).click()
  await officer.getByRole('button', { name: 'Verify integrity' }).click()
  await officer.getByText('Verified', { exact: true }).waitFor()
  await officer.getByLabel('Assignee').selectOption({ label: 'security' })
  await move(officer, 'Acknowledged')
  await move(officer, 'Investigating')
  await officer.getByLabel('Investigation note').fill('Reviewed the repeated badge denials at Reception.')
  await officer.getByRole('button', { name: 'Add note' }).click()
  await officer.getByText('Reviewed the repeated badge denials at Reception.', { exact: true }).waitFor()
  await officer.getByLabel('Root cause').fill('An unknown badge was presented repeatedly.')
  await officer.getByLabel('Corrective actions').fill('Confirm visitor identification and brief the desk operator.')
  await move(officer, 'Resolved')
  await admin.getByRole('link', { name: 'Incidents', exact: true }).click()
  await caseButton(admin).click()
  await move(admin, 'Closed')
  await status(officer, 'Closed')
  await capture(admin, 'incident-investigation.png')
  await downloadPdf(admin, 'Download Incident Report', 'DG-INC-')
  console.log('PASS timeline, evidence integrity, officer assignment and findings, resolution, administrator closure and PDF')

  await admin.getByRole('link', { name: 'Inspections' }).click()
  await admin.getByLabel('Facility zone').selectOption({ label: 'Reception' })
  await admin.getByLabel('Category').selectOption('DOOR_AND_LOCK_CONDITION')
  await admin.getByLabel('Likelihood').selectOption('4')
  await admin.getByLabel('Impact').selectOption('5')
  await admin.getByLabel('Description').fill('Strike plate moves during manual inspection.')
  await admin.getByLabel('Corrective action').fill('Replace loose fasteners and retest the latch.')
  await admin.getByLabel('Responsible person').fill('Facilities lead')
  await admin.getByLabel('Due date').fill('2026-01-01')
  await admin.getByRole('button', { name: 'Create finding' }).click()
  const finding = admin.getByRole('listitem').filter({ hasText: 'Strike plate moves' })
  await finding.getByText('20 · Critical').waitFor()
  await capture(admin, 'inspection-risk-matrix.png')

  await admin.getByRole('link', { name: 'Maintenance' }).click()
  await admin.getByLabel('Equipment or finding').selectOption('INSPECTION_FINDING')
  await admin.getByLabel('Inspection finding ID').fill('1')
  await admin.getByLabel('Vendor name').fill('Local Maintenance')
  await admin.getByLabel('Assigned contact').fill('Service desk')
  await admin.getByLabel('Priority').selectOption('HIGH')
  await admin.getByLabel('Due date').fill('2026-01-01')
  await admin.getByLabel('Description').fill('Resecure the Reception strike plate.')
  await admin.getByRole('button', { name: 'Create ticket' }).click()
  await admin.getByText('Inspection finding #1', { exact: true }).waitFor()
  await admin.getByRole('button', { name: 'Move to assigned' }).click()
  await admin.getByRole('button', { name: 'Move to in progress' }).click()
  await admin.getByLabel('Resolution notes').fill('Strike plate secured and latch tested.')
  await admin.getByRole('button', { name: 'Move to resolved' }).click()
  await admin.getByText('Resolution: Strike plate secured and latch tested.').waitFor()
  await capture(admin, 'maintenance-ticket.png')
  console.log('PASS inspection risk score, ticket association and maintenance lifecycle')

  await admin.getByRole('link', { name: 'Reports' }).click()
  await admin.getByLabel('Report date').waitFor()
  await downloadPdf(admin, 'Download Daily Operations Report', 'DG-DAY-')
  await capture(admin, 'daily-reports.png')
  if (screenshots) {
    await officer.getByRole('link', { name: 'Surveillance' }).click()
    await officer.getByLabel('Monitored door').selectOption({ label: 'HALL-A-01 · Server Hall A entrance' })
    await officer.getByLabel('Scenario').selectOption('OCCUPANCY')
    await officer.getByRole('button', { name: 'Run surveillance simulation' }).click()
    await officer.getByText('New alarms: 1').waitFor()
    await capture(officer, 'surveillance-simulation.png')
  }
  console.log('PASS facility-local daily PDF download')
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}

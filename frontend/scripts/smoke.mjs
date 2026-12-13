import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'

const url = process.env.DATAGUARD_E2E_URL || 'http://localhost:5173'
const browser = await chromium.launch(process.env.DATAGUARD_BROWSER_EXECUTABLE
  ? { executablePath: process.env.DATAGUARD_BROWSER_EXECUTABLE }
  : { channel: 'chrome' })
const problems = []
const attach = page => page.on('pageerror', error => problems.push(error.message))
const show = (locator, timeout = 10000) => locator.waitFor({ state: 'visible', timeout })

async function login(page, username, password) {
  await page.goto(url)
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await show(page.getByRole('heading', { name: 'Operations overview' }))
}

async function metric(p, label) {
  return Number(await p.getByRole('article', { name: label }).locator('strong').textContent())
}

try {
  const security = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  attach(security)
  const unauthorized = await security.request.get(url + '/api/dashboard/overview')
  assert.equal(unauthorized.status(), 401)
  await login(security, 'security', 'DataGuard-Security-Local!')
  await show(security.getByText('Live monitoring', { exact: true }))
  const denials = await metric(security, 'Access denials')
  const attempts = await metric(security, 'Access attempts')
  assert.equal(await security.locator('[data-zone]').count(), 6)

  const auditor = await browser.newPage()
  attach(auditor)
  await login(auditor, 'auditor', 'DataGuard-Auditor-Local!')
  await show(auditor.getByText('Live monitoring', { exact: true }))
  assert.equal(await auditor.getByRole('link', { name: 'Access simulator' }).count(), 0)
  const forbidden = await auditor.evaluate(async () => {
    const me = await (await fetch('/api/auth/me')).json()
    const response = await fetch('/api/access/simulate', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': me.csrf_token },
      body: JSON.stringify({ door_id: 1, credential_code: 'CARD-001' }),
    })
    return response.status
  })
  assert.equal(forbidden, 403)
  console.log('PASS authentication, live connections and auditor authorization')

  const polling = await browser.newPage()
  await polling.route('**/socket.io/**', route => route.abort())
  attach(polling)
  await login(polling, 'auditor', 'DataGuard-Auditor-Local!')
  await show(polling.getByText('Polling fallback', { exact: true }))

  await security.locator('[data-zone="REC"]').click()
  await security.getByRole('button', { name: 'Simulate', exact: true }).click()
  assert.match(await security.getByLabel('Target door').locator('option:checked').textContent(), /REC-01/)
  const code = 'QA-UNKNOWN-' + Date.now()
  await security.getByLabel('Credential code').fill(code)
  for (let count = 1; count <= 3; count++) {
    await security.getByRole('button', { name: 'Run access check' }).click()
    await show(security.getByRole('status').filter({ hasText: 'Denied · Unknown credential' }))
    await auditor.getByRole('article', { name: 'Access denials' }).getByText(String(denials + count), { exact: true }).waitFor()
  }
  await show(auditor.getByText('Repeated access denial', { exact: true }))
  await show(polling.getByText('Repeated access denial', { exact: true }))
  assert.equal(await auditor.locator('[data-zone="REC"]').getAttribute('data-state'), 'warning')
  assert.equal(await metric(auditor, 'Access attempts'), attempts + 3)
  await show(auditor.getByRole('table').getByText('Denied', { exact: true }).first())
  assert.equal(await auditor.getByRole('button', { name: 'Acknowledge' }).count(), 0)
  console.log('PASS permission engine, cross-session events, totals, alarms, zone state and polling fallback')

  await security.getByLabel('Credential code').fill('CARD-001')
  await security.getByRole('button', { name: 'Run access check' }).click()
  await show(security.getByRole('status').filter({ hasText: 'Granted · Access granted' }))
  await security.getByRole('button', { name: 'Apply door state' }).click()
  await show(security.getByRole('status').filter({ hasText: 'REC-01 · Forced open' }))
  await show(auditor.locator('[data-zone="REC"][data-state="critical"]'))
  await security.getByRole('link', { name: 'Alarm center' }).click()
  const forced = security.getByRole('listitem').filter({ hasText: 'Door forced open' })
  await forced.getByRole('button', { name: 'Acknowledge' }).click()
  await show(forced.getByText(/· Acknowledged/))
  await security.getByLabel('Status').selectOption('ACKNOWLEDGED')
  await show(forced)
  await security.getByRole('link', { name: 'Access simulator' }).click()
  await security.getByLabel('Door status').selectOption('OPEN')
  await security.getByRole('button', { name: 'Apply door state' }).click()
  await show(security.getByRole('status').filter({ hasText: 'REC-01 · Open' }))
  await show(auditor.getByText('Door held open', { exact: true }), 45000)
  await security.getByLabel('Door status').selectOption('CLOSED')
  await security.getByRole('button', { name: 'Apply door state' }).click()
  await show(security.getByRole('status').filter({ hasText: 'REC-01 · Closed' }))
  await auditor.getByText('Door held open', { exact: true }).waitFor({ state: 'hidden' })
  console.log('PASS background held-open alarm and live clearance on door closure')
  await security.getByRole('link', { name: 'Access events' }).click()
  await security.getByLabel('Decision').selectOption('DENIED')
  await show(security.getByRole('table').getByText('Denied', { exact: true }).first())
  await security.waitForFunction(() => [...document.querySelectorAll('tbody .tag')].every(tag => tag.textContent === 'Denied'))
  await security.reload()
  await show(security.getByRole('heading', { name: 'Access events' }))
  await auditor.getByRole('link', { name: 'Audit log' }).click()
  await show(auditor.getByRole('table').getByText('Acknowledge', { exact: true }).first())
  await security.getByRole('button', { name: 'Sign out' }).click()
  await show(security.getByRole('heading', { name: 'Operator sign-in' }))
  assert.equal((await security.request.get(url + '/api/auth/me')).status(), 401)
  console.log('PASS authorized access, forced-open simulation, acknowledgment, records, session restore and logout')

  if (process.env.DATAGUARD_SCREENSHOT) {
    await auditor.getByRole('link', { name: 'Overview' }).click()
    await show(auditor.getByRole('heading', { name: 'Facility floor plan' }))
    await auditor.screenshot({ path: process.env.DATAGUARD_SCREENSHOT, fullPage: true })
  }
  await auditor.setViewportSize({ width: 390, height: 844 })
  await auditor.getByRole('link', { name: 'Overview' }).click()
  await show(auditor.getByRole('heading', { name: 'Facility floor plan' }))
  assert(await auditor.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
  console.log('PASS mobile viewport fits the operations dashboard')
  assert.deepEqual(problems, [])
} finally {
  await browser.close()
}

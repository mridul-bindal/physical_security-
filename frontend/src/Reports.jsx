import { useState } from 'react'
import { Download, FileText } from 'lucide-react'
import { collectionUrl } from './api'

export function PdfButton({ path, children }) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  async function download() {
    setPending(true)
    setError('')
    try {
      const response = await fetch(`/api${path}`, { credentials: 'same-origin', cache: 'no-store' })
      if (!response.ok || !response.headers.get('Content-Type')?.includes('application/pdf')) {
        const problem = await response.json().catch(() => null)
        throw new Error(problem?.error || 'The PDF could not be downloaded')
      }
      const filename = response.headers.get('Content-Disposition')?.match(/filename="?([\w.-]+)\.pdf"?/i)
      const object = URL.createObjectURL(await response.blob())
      const link = document.createElement('a')
      link.href = object
      link.download = filename ? filename[1] + '.pdf' : 'dataguard-report.pdf'
      link.click()
      setTimeout(() => URL.revokeObjectURL(object), 1000)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setPending(false)
    }
  }

  return <div className="pdf-action">
    <button className="button" disabled={pending} onClick={download}><Download size={16} />{pending ? 'Generating PDF…' : children}</button>
    {error && <p className="notice" role="alert">{error}</p>}
  </div>
}

export function Reports({ summary }) {
  const [day, setDay] = useState(summary.facility_date)
  return <section className="panel">
    <header className="panel-head"><div><h2>Daily security operations</h2><p>Access, alarms, response times, equipment, and inspection findings for a facility-local reporting date.</p></div><FileText size={22} /></header>
    <div className="incident-section report-controls">
      <label>Report date<input type="date" required value={day} max={summary.facility_date} onChange={event => setDay(event.target.value)} /></label>
      {day && <PdfButton path={collectionUrl('/reports/daily', { date: day })}>Download Daily Operations Report</PdfButton>}
      <p className="muted">Facility timezone: {summary.facility_timezone}</p>
    </div>
  </section>
}

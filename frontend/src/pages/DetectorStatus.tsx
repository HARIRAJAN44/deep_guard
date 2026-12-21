import {useEffect, useState} from 'react'
import {healthService} from '../services/api'
import {MODEL_DISPLAY_NAMES} from '../types'

export default function DetectorStatus() {
  const [models, setModels] = useState<Record<string, string>>()
  useEffect(() => {
    let live = true
    async function check() {
      try {
        const status = await healthService.check()
        if (live) setModels(status.models ?? {})
      } catch {
        if (live) setModels({})
      }
    }
    check()
    const timer = setInterval(check, 30000)
    return () => { live = false; clearInterval(timer) }
  }, [])
  const entries = Object.entries(models ?? {})
  const ready = entries.filter(([,state]) => state === 'loaded').length
  return <details className="detectors">
    <summary aria-live="polite">
      <span style={{color: ready === 3 ? 'var(--success)' : 'var(--warning)'}}>● </span>
      {!models ? 'Checking detectors…' : !entries.length ? 'Cannot confirm detector status' :
       ready + ' of 3 visual detectors ready'}
    </summary>
    {entries.map(([key,state]) => <div key={key}>{MODEL_DISPLAY_NAMES[key] ?? key} · {state}</div>)}
    {models && ready < 3 && <p>Visual analysis may be incomplete. Check the report for completed detectors.</p>}
  </details>
}

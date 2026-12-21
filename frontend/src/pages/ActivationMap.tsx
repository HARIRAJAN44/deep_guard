import { useEffect, useRef, useState } from 'react'
import type { AnalysisResult } from '../types'

import { getPreviewForMap, clearPreviewForMap } from '../services/mapPreview'

export function ActivationMap({result}: {result: AnalysisResult}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [strength, setStrength] = useState(75)
  const map = result.gradcam
  const [src] = useState(() => getPreviewForMap(result.request_id))
  useEffect(() => {
    clearPreviewForMap(result.request_id)
  }, [result.request_id])
  useEffect(() => {
    const el = canvas.current
    const ctx = el?.getContext('2d')
    if (!ctx || !el || !map?.values) return
    el.height = map.values.length
    el.width = map.values[0].length
    map.values.forEach((row,y) => row.forEach((v,x) => {
      ctx.fillStyle = 'rgba(255, ' + Math.round(v * 220) + ', 0, ' + Math.sqrt(v) + ')'
      ctx.fillRect(x,y,1,1)
    }))
  }, [map])
  if (!map) return null
  if (!map.values || !src) return <p>Visual explanation unavailable for this report.</p>
  return <section className="card" style={{marginBottom:16}}>
    <h2>What influenced EfficientNet?</h2>
    <p>Grad-CAM · Full image · {map.target} direction · {map.elapsed_ms} ms extra</p>
    <div className="activation">
      <img src={src} alt="Uploaded image with adjustable activation overlay" />
      <canvas ref={canvas} style={{opacity:strength / 100}} />
    </div>
    <label>Overlay intensity <input type="range" min="0" max="100" value={strength}
      onChange={event=>setStrength(Number(event.target.value))}/></label>
    <p>Yellow marks the strongest supporting regions in this model’s full view. The ensemble also considers other models and, for larger images, crops. This map cannot locate or prove edits.</p>
  </section>
}

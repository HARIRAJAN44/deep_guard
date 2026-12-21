import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, ArrowRight, ArrowUpRight, X } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import reports from '../sampleReports.json'
import './landing.css'

const samples = ['Coastal portrait', 'Street, Palermo', 'Alpine morning', 'Market still life']
const photo = (id: number) => import.meta.env.BASE_URL + 'samples/' + id + '.webp'
const caption = (id: number) => 'FIG. 0' + (id + 1) + '  /  ' + samples[id]
const modelNames = { efficientnet_b0: 'EfficientNet-B0', convnext_tiny: 'ConvNeXt-Tiny', srm_noise_cnn: 'SRM Noise CNN' }

export default function LandingPage() {
  const { isAuthenticated } = useAuth()
  const [index, setIndex] = useState(0)
  const dialog = useRef<HTMLDialogElement>(null)
  const report = reports[index]
  function select(id: number) {
    setIndex((id + samples.length) % samples.length)
    document.querySelector('.feature')?.scrollIntoView({ block: 'nearest' })
  }
  const how = () => document.getElementById('method')?.scrollIntoView()
  return <div className="edition">
    <header>
      <Link className="nav-brand" to="/">DeepGuard</Link>
      <nav><button onClick={how}>How it works</button><Link to="/docs">API docs</Link></nav>
      <div>{isAuthenticated ? <Link className="ink" to="/dashboard">Dashboard <ArrowUpRight /></Link> :
        <><Link to="/login">Log in</Link><Link className="ink" to="/signup">Get started <ArrowUpRight /></Link></>}</div>
    </header>
    <main>
      <section className="feature">
        <div className="intro">
          <div className="eyebrow">Image forensics</div>
          <h1>Is this image<br/><em>real<span>?</span></em></h1>
          <p>Check for signs of AI generation and editing using image details, metadata, and three detection models.</p>
          <div className="actions">
            <Link className="action" to="/dashboard/analyze">Analyze an image <ArrowUpRight /></Link>
            <button onClick={() => dialog.current?.showModal()}>See sample report</button>
          </div>
        </div>
        <figure>
          <div className="viewfinder"><img key={index} src={photo(index)} alt={samples[index]} /></div>
          <figcaption><span aria-live="polite">{caption(index)}</span>
            <button aria-label="Previous image" onClick={() => select(index-1)}><ArrowLeft /></button>
            <button aria-label="Next image" onClick={() => select(index+1)}><ArrowRight /></button>
          </figcaption>
        </figure>
      </section>
      <section className="strip">
        <h2>Try a sample</h2>
        {samples.map((title, id) => id !== index && <button key={id} onClick={() => select(id)}>
          <img src={photo(id)} alt={title}/><span>{caption(id)}</span>
        </button>)}
      </section>
      <section id="method" className="strip">
        <h2>How it works</h2>
        <article><h3>01 / Provenance</h3>We look for known AI tool names and content credentials in the file. These clues can be edited or removed, so a full scan also checks the pixels.</article>
        <article><h3>02 / Metadata</h3>We check for camera details and traces of editing software. Sharing a photo can remove this information.</article>
        <article><h3>03 / Image analysis</h3>Three models examine visual patterns and noise. We combine their scores with the metadata to estimate authenticity.</article>
      </section>
    </main>
    <footer><span>DeepGuard</span><Link to="/docs">API docs ↗</Link></footer>
    <dialog ref={dialog} aria-labelledby="sample-title">
      <button className="close-report" aria-label="Close report" onClick={() => dialog.current?.close()}><X/></button>
      <div className="eyebrow">Sample report · {samples[index]}</div>
      <h2 id="sample-title">{report.verdict === 'likely_manipulated' ? 'Likely manipulated' : 'Inconclusive'}</h2>
      <img src={photo(index)} alt={samples[index]} />
      <p>This AI-generated example had no recognized AI tags or camera metadata. These are saved results from DeepGuard v2.</p>
      {Object.entries(modelNames).map(([key,name]) => {
        const score = report.scores[key as keyof typeof report.scores]
        return <div className="score" key={key}>{name}<meter value={score} max={1} aria-label={name}/>{score.toFixed(2)}</div>
      })}
      <small>Higher scores lean toward real. A scan alone cannot prove authenticity.</small>
    </dialog>
  </div>
}

import React, { useEffect, useState } from 'react'
import { api, type Yue2Job, type Yue2Status } from '../../lib/api'

const panel: React.CSSProperties = {
  background: 'var(--bg-secondary)', border: '1px solid var(--border)', borderRadius: 10,
  padding: 16, display: 'flex', flexDirection: 'column', gap: 12
}
const muted: React.CSSProperties = { color: 'var(--text-secondary)', fontSize: 12, lineHeight: 1.55 }
const field: React.CSSProperties = { width: '100%', boxSizing: 'border-box' }

export function Yue2Studio(): React.ReactElement {
  const [status, setStatus] = useState<Yue2Status | null>(null)
  const [style, setStyle] = useState('Regional Mexicano romántico, Mexican male vocals, expressive melody, acoustic band')
  const [lyrics, setLyrics] = useState('')
  const [duration, setDuration] = useState(90)
  const [steps, setSteps] = useState(16)
  const [job, setJob] = useState<Yue2Job | null>(null)
  const [score, setScore] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const refresh = async (): Promise<void> => setStatus(await api.yue2.status())

  useEffect(() => {
    void refresh().catch((e: Error) => setError(e.message))
  }, [])

  useEffect(() => {
    if (!job?.id || !['queued', 'running'].includes(job.status)) return
    const timer = window.setInterval(() => {
      api.yue2.job(job.id!).then((next) => {
        setJob(next)
        if (next.status === 'done' && next.result) {
          setScore(next.result.score || '')
          setNotice('YuE2 terminó. El audio y la partitura quedaron guardados en este equipo.')
          void refresh()
        } else if (next.status === 'error') setError(next.error || 'YuE2 no pudo generar la canción.')
      }).catch((e: Error) => setError(e.message))
    }, 2500)
    return () => window.clearInterval(timer)
  }, [job?.id, job?.status])

  const start = async (): Promise<void> => {
    setBusy(true); setError(''); setNotice('')
    try { setStatus(await api.yue2.start()); setNotice('Motor YuE2 iniciado en modo CPU.') }
    catch (e) { setError((e as Error).message); await refresh().catch(() => undefined) }
    finally { setBusy(false) }
  }

  const stop = async (): Promise<void> => {
    setBusy(true); setError('')
    try { await api.yue2.stop(); setStatus(await api.yue2.status()); setNotice('Motor YuE2 detenido.') }
    catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }

  const generate = async (): Promise<void> => {
    if (!lyrics.trim() && !style.trim()) { setError('Escribe una descripción musical o una letra.'); return }
    setBusy(true); setError(''); setNotice(''); setScore(''); setJob(null)
    try {
      const result = await api.yue2.generate({ style, lyrics, duration, steps, output_format: 'wav16', abc: score })
      setJob({ id: result.job_id, status: 'queued' })
      setNotice('Solicitud enviada. YuE2 está trabajando en la canción.')
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }

  const cancel = async (): Promise<void> => {
    if (!job?.id) return
    try { await api.yue2.cancel(job.id); setJob({ ...job, status: 'cancelled' }); setNotice('Cancelación solicitada.') }
    catch (e) { setError((e as Error).message) }
  }

  const openAudio = async (): Promise<void> => {
    const file = job?.result?.file
    if (file) await window.api.shell.openPath(file)
  }

  const missing = status?.missing ?? []
  const active = job?.status === 'queued' || job?.status === 'running'

  return (
    <div style={{ height: '100%', overflow: 'auto', padding: 22, display: 'flex', flexDirection: 'column', gap: 18, maxWidth: 1050, margin: '0 auto', color: 'var(--text-primary)' }}>
      <header>
        <div style={{ color: 'var(--accent-light)', fontSize: 11, fontWeight: 800, letterSpacing: '0.14em' }}>CÓDIGO31 · MOTOR DE GENERACIÓN</div>
        <h1 style={{ margin: '6px 0', fontSize: 25 }}>YuE2 Studio</h1>
        <p style={muted}>Genera canciones completas con voz, acompañamiento y una partitura ABC que puedes revisar y editar. Es un motor separado de Seed-VC y ACE-Step. La voz que genera YuE2 no es todavía tu voz personal; la conversión posterior con Seed-VC se conectará en una etapa siguiente.</p>
      </header>

      <section style={panel}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
          <strong>Estado del motor</strong>
          <span style={{ color: status?.healthy ? 'var(--green)' : 'var(--orange)', fontSize: 12, fontWeight: 700 }}>
            {status?.healthy ? 'EN EJECUCIÓN · CPU' : 'DETENIDO / SIN INSTALAR'}
          </span>
        </div>
        <p style={muted}>{status?.note || 'YuE2 funciona en modo CPU en esta primera versión. No se activa automáticamente.'}</p>
        {status && <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(190px,1fr))', gap: 8 }}>
            <div style={{ background: 'var(--bg-primary)', borderRadius: 8, padding: 10 }}>
              <div style={muted}>RAM disponible</div>
              <strong>{status.free_ram_gb === null ? 'No detectada' : `${status.free_ram_gb.toFixed(1)} GB`}</strong>
            </div>
            <div style={{ background: 'var(--bg-primary)', borderRadius: 8, padding: 10 }}>
              <div style={muted}>Mínimo antes de iniciar</div>
              <strong>{status.minimum_free_ram_gb.toFixed(0)} GB libres</strong>
            </div>
            <div style={{ background: 'var(--bg-primary)', borderRadius: 8, padding: 10 }}>
              <div style={muted}>Dispositivo</div>
              <strong>CPU · modo seguro</strong>
            </div>
          </div>
          {missing.length > 0 && <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: 12 }}>
            <strong style={{ fontSize: 13 }}>Faltan archivos para instalar YuE2</strong>
            <p style={muted}>1. Descarga el runtime desde el artefacto de GitHub y extrae la carpeta <code>runtime</code> completa en la ruta indicada. Debe incluir yue-server.exe y los DLL que vienen junto a él.</p>
            <p style={muted}>2. Descarga los dos modelos Q8_0 / VAE F32 del repositorio de modelos y colócalos en la carpeta models.</p>
            <div style={{ display: 'grid', gap: 6, fontSize: 11 }}>
              <div><strong>Ejecutable:</strong> {status.paths.runtime}</div>
              <div><strong>Backbone:</strong> {status.paths.backbone}</div>
              <div><strong>VAE:</strong> {status.paths.vae}</div>
            </div>
            <p style={muted}>Modelos: <a href="https://huggingface.co/Serveurperso/YuE2-GGUF/tree/main" target="_blank" rel="noreferrer" style={{ color: 'var(--accent-light)' }}>Serveurperso / YuE2-GGUF</a>. Lee las licencias de los pesos antes de usarlos o distribuir resultados.</p>
            <p style={muted}>El par de modelos ocupa aproximadamente 4.4 GB en disco. No se descargan automáticamente.</p>
          </div>}
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button className="btn btn-primary" onClick={() => void start()} disabled={busy || status.healthy || !status.ready_to_start}>
              {busy ? 'Procesando…' : 'Iniciar motor YuE2'}
            </button>
            <button className="btn btn-ghost" onClick={() => void refresh()} disabled={busy}>Actualizar estado</button>
            <button className="btn btn-ghost" onClick={() => void stop()} disabled={busy || !status.running}>Detener motor</button>
          </div>
          {!status.ready_to_start && !status.healthy && <p style={{ ...muted, color: 'var(--orange)' }}>
            No se puede iniciar todavía: faltan archivos, no se pudo medir la RAM o hay menos de 6 GB libres.
          </p>}
        </>}
      </section>

      <section style={panel}>
        <strong>Crear canción con YuE2</strong>
        <p style={muted}>Primera prueba limitada a 3 minutos como máximo. En tu PC, la generación por CPU puede tardar bastante; comienza con 60–90 segundos para validar el motor.</p>
        <label style={{ display: 'grid', gap: 6, fontSize: 12, fontWeight: 700 }}>
          ESTILO MUSICAL
          <textarea value={style} onChange={(e) => setStyle(e.target.value)} rows={3} style={field} placeholder="Regional Mexicano romántico, banda sinaloense..." />
        </label>
        <label style={{ display: 'grid', gap: 6, fontSize: 12, fontWeight: 700 }}>
          LETRA
          <textarea value={lyrics} onChange={(e) => setLyrics(e.target.value)} rows={9} style={field} placeholder="[Verse 1]&#10;Escribe aquí tu letra..." />
        </label>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 12 }}>
          <label style={{ display: 'grid', gap: 6, fontSize: 12, fontWeight: 700 }}>
            DURACIÓN (SEGUNDOS)
            <input type="number" min={15} max={180} value={duration} onChange={(e) => setDuration(Math.max(15, Math.min(180, Number(e.target.value) || 90)))} />
          </label>
          <label style={{ display: 'grid', gap: 6, fontSize: 12, fontWeight: 700 }}>
            PASOS DE CALIDAD
            <input type="number" min={1} max={32} value={steps} onChange={(e) => setSteps(Math.max(1, Math.min(32, Number(e.target.value) || 16)))} />
          </label>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <button className="btn btn-primary" onClick={() => void generate()} disabled={busy || !status?.healthy || active}>
            {active ? 'Generando…' : 'Generar canción'}
          </button>
          {active && <button className="btn btn-ghost" onClick={() => void cancel()}>Cancelar generación</button>}
          {job?.status === 'done' && job.result?.file && <button className="btn btn-ghost" onClick={() => void openAudio()}>Abrir audio generado</button>}
          {job && <span style={muted}>Estado: {job.status}{job.progress ? ` · ${job.progress}%` : ''}</span>}
        </div>
        {score && <label style={{ display: 'grid', gap: 6, fontSize: 12, fontWeight: 700 }}>
          PARTITURA ABC · EDITABLE
          <textarea value={score} onChange={(e) => setScore(e.target.value)} rows={10} style={{ ...field, fontFamily: 'monospace' }} />
          <span style={muted}>Si vuelves a generar con esta partitura, YuE2 usará el arreglo editado en lugar de planear uno nuevo.</span>
        </label>}
      </section>

      {error && <div role="alert" style={{ border: '1px solid var(--red)', borderRadius: 8, padding: 12, color: 'var(--red)', fontSize: 12 }}>{error}</div>}
      {notice && <div role="status" style={{ border: '1px solid var(--border)', borderRadius: 8, padding: 12, color: 'var(--text-primary)', fontSize: 12 }}>{notice}</div>}
    </div>
  )
}

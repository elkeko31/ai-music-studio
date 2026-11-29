import React, { useEffect, useState } from 'react'
import { api, type Codigo31VoiceProfile, type Codigo31VoiceJob, type Codigo31LibraryFile, type Codigo31VocalCategory, type Codigo31ReviewStatus } from '../../lib/api'
import { tr } from '../../i18n/tr'

const panel: React.CSSProperties = {
  background: 'var(--bg-secondary)', border: '1px solid var(--border)', borderRadius: 10,
  padding: 16, display: 'flex', flexDirection: 'column', gap: 12
}
const muted: React.CSSProperties = { color: 'var(--text-secondary)', fontSize: 12, lineHeight: 1.5 }

export function VoiceLab(): React.ReactElement {
  const [profiles, setProfiles] = useState<Codigo31VoiceProfile[]>([])
  const [library, setLibrary] = useState<Codigo31LibraryFile[]>([])
  const [scanFiles, setScanFiles] = useState<Codigo31LibraryFile[]>([])
  const [checkedFiles, setCheckedFiles] = useState<string[]>([])
  const [scanFolder, setScanFolder] = useState('')
  const [libraryBusy, setLibraryBusy] = useState(false)
  const [reviewingId, setReviewingId] = useState('')
  const [exportBusy, setExportBusy] = useState(false)
  const [name, setName] = useState('Código31')
  const [selected, setSelected] = useState('')
  const [referenceBusy, setReferenceBusy] = useState(false)
  const [vocalBusy, setVocalBusy] = useState(false)
  const [job, setJob] = useState<Codigo31VoiceJob | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const jobBusy = Boolean(job && (job.status === 'queued' || job.status === 'running'))

  const refresh = async (): Promise<void> => {
    const r = await api.voiceLab.profiles()
    setProfiles(r.profiles)
    if (!selected && r.profiles.length) setSelected(r.profiles[0].id)
  }

  useEffect(() => {
    void refresh().catch((e: Error) => setError(e.message))
    api.voiceLab.library().then((r) => setLibrary(r.items)).catch((e: Error) => setError(e.message))
  }, [])
  useEffect(() => {
    if (!job || (job.status !== 'queued' && job.status !== 'running')) return
    const timer = window.setInterval(() => {
      api.voiceLab.job(job.id).then(setJob).catch((e: Error) => setError(e.message))
    }, 1500)
    return () => window.clearInterval(timer)
  }, [job?.id, job?.status])


  const scanLibrary = async (): Promise<void> => {
    setError(''); setNotice('')
    const folder = await window.api.dialog.pickFolder('Selecciona la carpeta con tus grabaciones y stems vocales')
    if (!folder) return
    setLibraryBusy(true)
    try {
      const result = await api.voiceLab.scanLibrary(folder)
      setScanFolder(result.folder)
      setScanFiles(result.files)
      setCheckedFiles(result.files.filter((f) => f.usable).map((f) => f.path))
      if (!result.files.length) setNotice('No encontré archivos WAV, FLAC o AIFF en esa carpeta.')
      else setNotice(`Encontré ${result.files.length} archivos de audio para revisar.${result.truncated ? ' Mostrando los primeros 300.' : ''}`)
    } catch (e) { setError((e as Error).message) }
    finally { setLibraryBusy(false) }
  }

  const importSelected = async (): Promise<void> => {
    if (!checkedFiles.length) { setError('Selecciona al menos un archivo válido.'); return }
    setLibraryBusy(true); setError('')
    try {
      const result = await api.voiceLab.importLibrary(checkedFiles)
      const current = await api.voiceLab.library()
      setLibrary(current.items)
      setNotice(`Importé ${result.added.length} grabaciones. ${result.skipped.length ? `${result.skipped.length} omitidas (duplicadas o no válidas).` : ''}`)
      setScanFiles([]); setCheckedFiles([])
    } catch (e) { setError((e as Error).message) }
    finally { setLibraryBusy(false) }
  }


  const updateLibraryItem = (id: string, patch: Partial<Codigo31LibraryFile>): void => {
    setLibrary((items) => items.map((item) => item.id === id ? { ...item, ...patch } : item))
  }

  const saveReview = async (file: Codigo31LibraryFile): Promise<void> => {
    if (!file.id) return
    setReviewingId(file.id); setError('')
    try {
      const saved = await api.voiceLab.reviewItem(file.id, {
        category: file.category ?? 'unknown',
        review_status: file.review_status ?? 'pending',
        notes: file.notes ?? ''
      })
      updateLibraryItem(file.id, saved)
      setNotice(`Clasificación guardada: ${file.name}`)
    } catch (e) { setError((e as Error).message) }
    finally { setReviewingId('') }
  }


  const exportApproved = async (): Promise<void> => {
    setExportBusy(true); setError(''); setNotice('')
    try {
      const result = await api.voiceLab.exportApproved()
      setNotice(`Preparé una copia de ${result.count} tomas aprobadas. El manifiesto quedó guardado. Esto organiza el dataset; todavía no entrena un modelo.`)
      await window.api.shell.openPath(result.folder)
    } catch (e) { setError((e as Error).message) }
    finally { setExportBusy(false) }
  }

  const addProfile = async (): Promise<void> => {
    setError(''); setNotice('')
    if (!name.trim()) { setError('Escribe un nombre para el perfil.'); return }
    const files = await window.api.dialog.openAudio()
    const path = files?.[0]
    if (!path) return
    setReferenceBusy(true)
    try {
      const p = await api.voiceLab.importProfile(path, name.trim())
      await refresh()
      setSelected(p.id)
      setNotice(`Referencia guardada: ${p.name} (${p.duration_seconds.toFixed(1)} s).`)
    } catch (e) { setError((e as Error).message) }
    finally { setReferenceBusy(false) }
  }

  const convert = async (): Promise<void> => {
    setError(''); setNotice(''); setJob(null)
    if (!selected) { setError('Primero agrega una referencia de tu voz.'); return }
    const files = await window.api.dialog.openAudio()
    const path = files?.[0]
    if (!path) return
    setVocalBusy(true)
    try {
      const r = await api.voiceLab.convert(path, selected, 25)
      setJob({ id: r.job_id, status: 'queued', progress: 0, text: 'En cola', error: null, elapsed: 0 })
    } catch (e) { setError((e as Error).message) }
    finally { setVocalBusy(false) }
  }

  const cancelConversion = async (): Promise<void> => {
    if (!job || !jobBusy) return
    try {
      await api.voiceLab.cancel(job.id)
      setJob((current) => current ? { ...current, text: 'Cancelando conversión…' } : current)
    } catch (e) { setError((e as Error).message) }
  }

  const remove = async (id: string): Promise<void> => {
    if (!window.confirm('¿Eliminar este perfil de voz? No se borrarán tus grabaciones originales.')) return
    try {
      await api.voiceLab.deleteProfile(id)
      if (selected === id) setSelected('')
      await refresh()
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <div style={{ height: '100%', overflow: 'auto', padding: 22, display: 'flex', flexDirection: 'column', gap: 18, maxWidth: 1100, margin: '0 auto', color: 'var(--text-primary)' }}>
      <header>
        <div style={{ color: 'var(--accent-light)', fontSize: 11, fontWeight: 800, letterSpacing: '0.14em' }}>CÓDIGO31 · VOICE LAB</div>
        <h1 style={{ margin: '6px 0', fontSize: 25 }}>Tu voz. Tu interpretación.</h1>
        <p style={muted}>Convierte una pista vocal cantada usando una grabación tuya como referencia. El audio original se conserva; el resultado se guarda como un WAV nuevo.</p>
      </header>


      <section style={panel}>
        <h2 style={{ margin: 0, fontSize: 16 }}>Biblioteca vocal · preparar tus grabaciones</h2>
        <p style={muted}>Busca en una carpeta tus tomas originales y stems vocales. El análisis lee los archivos por bloques para cuidar la memoria; al importar, hace una copia y nunca mueve ni modifica los originales. Esta biblioteca es la preparación del dataset, todavía no entrena el modelo.</p>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <button onClick={() => void scanLibrary()} disabled={libraryBusy} style={{ padding: '9px 14px', border: 0, borderRadius: 7, background: 'var(--accent)', color: 'white', fontWeight: 700, cursor: 'pointer' }}>
            {libraryBusy ? 'Analizando…' : 'Elegir carpeta y analizar'}
          </button>
          {scanFolder && <span style={muted}>{scanFolder}</span>}
        </div>
        {scanFiles.length > 0 && <>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <strong style={{ fontSize: 13 }}>{scanFiles.length} archivos encontrados · {checkedFiles.length} seleccionados</strong>
            <button onClick={() => setCheckedFiles(scanFiles.filter((f) => f.usable).map((f) => f.path))} style={{ background: 'transparent', border: 0, color: 'var(--accent-light)', cursor: 'pointer' }}>Seleccionar válidos</button>
          </div>
          <div style={{ maxHeight: 260, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 8 }}>
            {scanFiles.map((file) => (
              <label key={file.path} style={{ display: 'grid', gridTemplateColumns: '22px minmax(0,1fr) auto', gap: 8, alignItems: 'center', padding: '8px 10px', borderBottom: '1px solid var(--border)', opacity: file.usable ? 1 : 0.55 }}>
                <input type="checkbox" disabled={!file.usable} checked={checkedFiles.includes(file.path)} onChange={(e) => setCheckedFiles((old) => e.target.checked ? [...old, file.path] : old.filter((p) => p !== file.path))} />
                <span style={{ minWidth: 0 }}>
                  <strong style={{ display: 'block', fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{file.name}</strong>
                  <span style={muted}>{file.duration_seconds.toFixed(1)} s · {file.sample_rate} Hz · {file.channels} ch · pico {file.peak.toFixed(2)} · clipping {file.clipped_percent}%</span>
                </span>
                <span style={{ fontSize: 10, color: file.usable ? 'var(--green)' : 'var(--orange)' }}>{file.usable ? 'Válido' : 'Revisar'}</span>
              </label>
            ))}
          </div>
          <button onClick={() => void importSelected()} disabled={libraryBusy || !checkedFiles.length} style={{ alignSelf: 'flex-start', padding: '9px 14px', border: 0, borderRadius: 7, background: 'var(--accent)', color: 'white', fontWeight: 700, cursor: 'pointer' }}>
            {libraryBusy ? 'Copiando…' : `Importar ${checkedFiles.length} grabaciones`}
          </button>
        </>}
        <div style={{ ...muted, borderTop: '1px solid var(--border)', paddingTop: 9 }}>
          Biblioteca guardada en este equipo: <strong>{library.length} archivos</strong>. Escucha cada toma y clasifícala. Solo las tomas que tú confirmes como voz principal limpia podrán marcarse como aprobadas para entrenamiento.
        </div>
        {library.length > 0 && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <button onClick={() => void exportApproved()} disabled={exportBusy || !library.some((f) => f.category === 'clean_solo' && f.review_status === 'approved')} style={{ padding: '9px 13px', border: 0, borderRadius: 7, background: 'var(--accent)', color: 'white', fontWeight: 700, cursor: 'pointer', opacity: exportBusy || !library.some((f) => f.category === 'clean_solo' && f.review_status === 'approved') ? 0.5 : 1 }}>
              {exportBusy ? 'Preparando copia…' : `Preparar dataset aprobado (${library.filter((f) => f.category === 'clean_solo' && f.review_status === 'approved').length})`}
            </button>
            <span style={muted}>Crea una instantánea independiente con copias y un manifiesto SHA-256; no inicia entrenamiento.</span>
          </div>
        )}
        {library.length > 0 && (
          <div style={{ display: 'grid', gap: 10 }}>
            {library.map((file) => (
              <div key={file.id ?? file.path} style={{ border: '1px solid var(--border)', borderRadius: 8, padding: 11, display: 'grid', gap: 9 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <div style={{ minWidth: 0 }}>
                    <strong style={{ display: 'block', fontSize: 13, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{file.name}</strong>
                    <span style={muted}>{file.duration_seconds.toFixed(1)} s · {file.sample_rate} Hz · {file.channels} canal(es) · clipping {file.clipped_percent}%</span>
                  </div>
                  <button onClick={() => void window.api.shell.openPath(file.path)} style={{ border: '1px solid var(--border)', borderRadius: 6, background: 'var(--bg-primary)', color: 'var(--text-primary)', padding: '7px 10px', cursor: 'pointer' }}>▶ Escuchar</button>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 8 }}>
                  <label style={{ display: 'grid', gap: 4, fontSize: 11, color: 'var(--text-secondary)' }}>Tipo de grabación
                    <select value={file.category ?? 'unknown'} onChange={(e) => {
                      const category = e.target.value as Codigo31VocalCategory
                      updateLibraryItem(file.id ?? '', { category, review_status: category === 'clean_solo' ? (file.review_status ?? 'pending') : 'pending' })
                    }} style={{ background: 'var(--bg-primary)', color: 'var(--text-primary)', border: '1px solid var(--border)', borderRadius: 6, padding: 8 }}>
                      <option value="unknown">Sin clasificar</option>
                      <option value="clean_solo">Voz principal limpia</option>
                      <option value="processed_solo">Voz principal con efectos</option>
                      <option value="double">Doble voz</option>
                      <option value="backing_vocal">Coro / armonía</option>
                      <option value="music_bleed">Voz con instrumentos</option>
                    </select>
                  </label>
                  <label style={{ display: 'grid', gap: 4, fontSize: 11, color: 'var(--text-secondary)' }}>Revisión para dataset
                    <select value={file.review_status ?? 'pending'} disabled={(file.category ?? 'unknown') !== 'clean_solo'} onChange={(e) => updateLibraryItem(file.id ?? '', { review_status: e.target.value as Codigo31ReviewStatus })} style={{ background: 'var(--bg-primary)', color: 'var(--text-primary)', border: '1px solid var(--border)', borderRadius: 6, padding: 8 }}>
                      <option value="pending">Pendiente de escuchar</option>
                      <option value="approved">Aprobada para evaluar</option>
                      <option value="rejected">Descartada</option>
                    </select>
                  </label>
                </div>
                <textarea value={file.notes ?? ''} onChange={(e) => updateLibraryItem(file.id ?? '', { notes: e.target.value })} maxLength={500} rows={2} placeholder="Notas: voz clara, raspado natural, grito, respiraciones, ruido, etc." style={{ width: '100%', boxSizing: 'border-box', resize: 'vertical', background: 'var(--bg-primary)', color: 'var(--text-primary)', border: '1px solid var(--border)', borderRadius: 6, padding: 8, font: 'inherit', fontSize: 12 }} />
                <button onClick={() => void saveReview(file)} disabled={!file.id || reviewingId === file.id} style={{ justifySelf: 'start', padding: '7px 12px', border: 0, borderRadius: 6, background: 'var(--accent)', color: 'white', cursor: 'pointer', fontWeight: 700 }}>
                  {reviewingId === file.id ? 'Guardando…' : 'Guardar clasificación'}
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section style={panel}>
        <h2 style={{ margin: 0, fontSize: 16 }}>1. Crear perfil de voz</h2>
        <p style={muted}>Usa una toma limpia, seca y sin música: idealmente 8–15 segundos cantando. El sistema acepta de 4 a 30 segundos. Evita coros, reverberación fuerte y voces de otras personas.</p>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} placeholder="Nombre del perfil"
            style={{ flex: '1 1 220px', minWidth: 180, background: 'var(--bg-primary)', color: 'var(--text-primary)', border: '1px solid var(--border)', borderRadius: 7, padding: '9px 11px' }} />
          <button onClick={() => void addProfile()} disabled={referenceBusy} style={{ padding: '9px 15px', border: 0, borderRadius: 7, background: 'var(--accent)', color: 'white', fontWeight: 700, cursor: 'pointer' }}>
            {referenceBusy ? 'Guardando…' : '＋ Importar grabación'}
          </button>
        </div>
        <p style={muted}>La referencia se guarda localmente en tu PC. No se sube a la nube.</p>
        {profiles.length > 0 && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 8 }}>
            {profiles.map((p) => (
              <div key={p.id} style={{ border: selected === p.id ? '1px solid var(--accent)' : '1px solid var(--border)', borderRadius: 8, padding: 10, background: 'var(--bg-primary)' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                  <input type="radio" checked={selected === p.id} onChange={() => setSelected(p.id)} />
                  <strong>{p.name}</strong>
                </label>
                <div style={{ ...muted, margin: '5px 0' }}>{p.duration_seconds.toFixed(1)} s · {p.sample_rate} Hz</div>
                <button onClick={() => void remove(p.id)} style={{ background: 'transparent', color: 'var(--red)', border: 0, cursor: 'pointer', padding: 0, fontSize: 11 }}>Eliminar perfil</button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section style={panel}>
        <h2 style={{ margin: 0, fontSize: 16 }}>2. Convertir una pista vocal</h2>
        <p style={muted}>Selecciona un stem vocal aislado en WAV, FLAC o AIFF. Se generará otra pista con la interpretación, melodía y tiempos de la toma original, usando tu perfil como referencia.</p>
        <div>
          <button onClick={() => void convert()} disabled={vocalBusy || jobBusy || !selected} style={{ padding: '10px 16px', border: 0, borderRadius: 7, background: 'var(--accent)', color: 'white', fontWeight: 700, cursor: 'pointer', opacity: !selected ? 0.5 : 1 }}>
            {vocalBusy ? 'Preparando…' : jobBusy ? 'Conversión en curso…' : 'Elegir stem vocal y convertir'}
          </button>
        </div>
        {job && (
          <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
              <strong>{job.text}</strong>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span style={muted}>{job.elapsed.toFixed(1)} s transcurridos</span>
                {jobBusy && <button onClick={() => void cancelConversion()} style={{ border: '1px solid var(--red)', borderRadius: 6, background: 'transparent', color: 'var(--red)', padding: '6px 10px', cursor: 'pointer' }}>Cancelar</button>}
              </div>
            </div>
            {(job.status === 'queued' || job.status === 'running') && (
              <p style={muted}>El motor de conversión no proporciona un porcentaje real de avance; esta pantalla muestra el estado y el tiempo transcurrido, sin inventar progreso.</p>
            )}
            {job.status === 'done' && job.result && (
              <div style={{ ...muted, display: 'flex', flexWrap: 'wrap', gap: 12 }}>
                <span>Listo · {job.result.seconds.toFixed(1)} s · {job.result.profile}</span>
                <button onClick={() => void window.api.shell.openPath(job.result!.file)} style={{ border: 0, background: 'transparent', color: 'var(--accent-light)', cursor: 'pointer' }}>Abrir archivo</button>
              </div>
            )}
            {job.status === 'error' && <p style={{ color: 'var(--red)', fontSize: 12 }}>{job.error}</p>}
            {job.status === 'cancelled' && <p style={muted}>La conversión se detuvo. Tu grabación original permanece intacta.</p>}
          </div>
        )}
      </section>

      <section style={{ ...panel, borderColor: 'var(--border-mid)' }}>
        <h2 style={{ margin: 0, fontSize: 14 }}>Importante: cómo funciona</h2>
        <p style={muted}>Esta primera versión usa conversión por referencia (Seed-VC, zero-shot): no entrena todavía un modelo exclusivo con tus 80 canciones. Sirve para probar el parecido con una buena muestra de tu voz. El entrenamiento personalizado y la preparación automática de tu biblioteca vocal serán etapas posteriores.</p>
        <p style={muted}>Necesita tener instalado “Voice exchange” en Configuración → AI Engines. El motor usa un entorno Python independiente. En modo CPU requiere al menos 6 GB de RAM libre al iniciar; si no alcanza, cierra programas y reinicia Windows antes de probar. Empieza con un stem corto. La cancelación detiene el proceso y conserva intacto el audio original.</p>
      </section>
      {notice && <p style={{ color: 'var(--green)', fontSize: 12 }}>{notice}</p>}
      {error && <p style={{ color: 'var(--red)', fontSize: 12 }}>{error}</p>}
    </div>
  )
}

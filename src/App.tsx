import { useEffect, useState } from 'react'
import { Activity, AlertTriangle, ArrowLeft, CheckCircle2, ChevronRight, ClipboardCheck, Clock3, FileAudio, FileCheck2, FileText, LayoutDashboard, LoaderCircle, Menu, Plus, Save, ShieldCheck, Stethoscope, Trash2, Upload, UserRound, WifiOff, X } from 'lucide-react'
import { api, ApiError } from './api'
import type { Clip, Consultation, Disagreement, Health, Snapshot, SpeakerRole, SymptomEntry, Transcript } from './types'
import { Badge, DraftNotes, EmptyState, IconButton, Recorder, SectionHeader, StatusBadge, TranscriptCard, VersionHistory } from './components'

type PendingRecording = { id: string; file: File; url: string; role: SpeakerRole }

function formatDate(value: string) { return new Intl.DateTimeFormat('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }).format(new Date(value)) }
function modelLabel(model: string) { return model === 'whisper' ? 'Whisper Small' : 'IndicConformer' }

function ModeLabel({ health }: { health: Health | null }) {
  return <p data-testid="mode-label" className="mb-3 rounded-lg bg-slate-100 px-3 py-2 text-sm font-semibold print:hidden">
    {!health ? 'Mode unconfirmed' : health.demo_mode ? 'Demo · Scripted fixtures · Uploads are not transcribed' : 'Real inference mode · Local models · Fictional speech only'}
  </p>
}

function App() {
  const [signInHealth, setSignInHealth] = useState<Health | null>(null)
  const [username, setUsername] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  useEffect(() => {
    void api.health().then(setSignInHealth).catch(() => setSignInHealth(null))
    const clear = () => setUsername(null)
    const sync = (e: StorageEvent) => { if (e.key === 'mr-session') window.location.reload() }
    window.addEventListener('signed-out', clear)
    window.addEventListener('storage', sync)
    void api.me().then(u => setUsername(u.username)).catch(clear).finally(() => setBusy(false))
    return () => {
      window.removeEventListener('signed-out', clear)
      window.removeEventListener('storage', sync)
    }
  }, [])
  const announce = () => localStorage.setItem('mr-session', crypto.randomUUID())
  const logout = async () => {
    try { await api.logout(); setUsername(null); announce() }
    catch { setError('Sign-out failed. Retry before leaving this machine.') }
  }
  if (username) return <>
    <div className="flex justify-end gap-4 bg-slate-800 px-6 py-2 text-sm text-white print:hidden">
      {error} {username} <button onClick={() => void logout()}>Sign out</button>
    </div>
    <SignedIn key={username}/>
  </>
  return <main className="grid min-h-screen place-items-center bg-slate-50 p-6">
    <form className="grid w-full max-w-sm gap-4 rounded-2xl border bg-white p-7 shadow-sm" onSubmit={async e => {
      e.preventDefault()
      const form = e.currentTarget
      const fields = new FormData(form)
      setBusy(true); setError(''); form.reset()
      try {
        const user = await api.login(String(fields.get('username')), String(fields.get('password')))
        setUsername(user.username); announce()
      } catch (e) {
        setError(e instanceof ApiError && e.status === 0 ? e.message : 'Sign-in failed. Check your local account or wait a minute and retry.')
      }
      finally { setBusy(false) }
    }}>
      <h1 className="text-xl font-bold text-teal-800">MediScribe-MR</h1>
      <p className="text-sm">Local workspace · fictional consultations only</p><ModeLabel health={signInHealth} />
      <label className="grid gap-1">Account alias<input className="rounded border p-2" name="username" required autoComplete="off"/></label>
      <label className="grid gap-1">Passphrase<input className="rounded border p-2" name="password" type="password" required autoComplete="off"/></label>
      {error && <p role="alert" className="text-rose-800">{error}</p>}
      <button disabled={busy} className="rounded bg-teal-700 p-2 font-semibold text-white disabled:opacity-50">Sign in</button>
    </form>
  </main>
}

function SignedIn() {
  const [health, setHealth] = useState<Health | null>(null); const [consultations, setConsultations] = useState<Consultation[]>([]); const [current, setCurrent] = useState<Consultation | null>(null); const [loading, setLoading] = useState(true); const [error, setError] = useState(''); const [showMobileNav, setShowMobileNav] = useState(false)
  const refresh = async () => { try { setLoading(true); const [status, list] = await Promise.all([api.health(), api.consultations()]); setHealth(status); setConsultations(list); setError('') } catch (e) { setHealth(null); setError(e instanceof Error ? e.message : 'Could not connect to the MediScribe API.') } finally { setLoading(false) } }
  useEffect(() => { void refresh() }, [])
  if (current) return <Workspace consultation={current} health={health} onBack={() => { setCurrent(null); void refresh() }} />
  return <Shell health={health} mobileOpen={showMobileNav} setMobileOpen={setShowMobileNav}><ModeLabel health={health} /><Dashboard demoMode={health?.demo_mode === true} consultations={consultations} loading={loading} error={error} onRetry={() => void refresh()} onOpen={setCurrent} onCreated={consultation => { setConsultations(list => [consultation, ...list]); setCurrent(consultation) }} /></Shell>
}

function Shell({ children, health, mobileOpen, setMobileOpen }: { children: React.ReactNode; health: Health | null; mobileOpen: boolean; setMobileOpen: (open: boolean) => void }) {
  return <div className="min-h-screen bg-[#f7faf9] text-slate-800"><aside className={`fixed inset-y-0 left-0 z-30 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform lg:translate-x-0 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'}`}><div className="flex h-20 items-center gap-3 border-b border-slate-100 px-6"><div className="grid h-10 w-10 place-items-center rounded-xl bg-teal-700 text-white shadow-sm"><Stethoscope className="h-5 w-5"/></div><div><p className="text-[15px] font-bold tracking-tight text-slate-900">MediScribe<span className="text-teal-700">-MR</span></p><p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">Clinical documentation</p></div></div><nav className="flex-1 space-y-1 px-3 py-6"><NavItem active icon={<LayoutDashboard/>} label="Dashboard"/><NavItem icon={<ClipboardCheck/>} label="Review queue" badge="Prototype"/><NavItem icon={<FileText/>} label="Documentation"/></nav><div className="border-t border-slate-100 p-4"><div className="rounded-xl bg-teal-50 p-3"><div className="mb-2 flex items-center gap-2 text-xs font-bold text-teal-800"><ShieldCheck className="h-4 w-4"/> Environment</div><p className="text-[11px] leading-4 text-teal-700">{!health ? 'Mode unconfirmed' : health.demo_mode ? 'Scripted fixtures only' : 'Real inference mode. Availability is checked during processing.'}</p></div></div></aside>{mobileOpen && <button aria-label="Close navigation" onClick={() => setMobileOpen(false)} className="fixed inset-0 z-20 bg-slate-900/20 lg:hidden"/>}<main className="lg:pl-64"><header className="sticky top-0 z-10 flex h-16 items-center justify-between border-b border-slate-200/80 bg-white/95 px-4 backdrop-blur sm:px-8"><button aria-label="Open navigation" onClick={() => setMobileOpen(true)} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"><Menu className="h-5 w-5"/></button><div className="hidden lg:block"><p className="text-xs font-medium text-slate-400">Marathi voice documentation</p><p className="text-sm font-semibold text-slate-800">Fictional cases for reviewer practice</p></div><div className="ml-auto flex items-center gap-3"><span className="hidden items-center gap-1.5 text-xs text-slate-500 sm:flex"><span className={`h-2 w-2 rounded-full ${health ? 'bg-emerald-500' : 'bg-slate-300'}`}/>{health ? 'API connected' : 'Connecting…'}</span><div className="grid h-8 w-8 place-items-center rounded-full bg-slate-100 text-slate-600"><UserRound className="h-4 w-4"/></div></div></header><div className="mx-auto max-w-[1440px] p-4 sm:p-8">{children}</div></main></div>
}
function NavItem({ icon, label, active, badge }: { icon: React.ReactNode; label: string; active?: boolean; badge?: string }) { return <button className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-semibold ${active ? 'bg-teal-50 text-teal-800' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-800'}`}>{icon}<span className="flex-1">{label}</span>{badge && <span className="text-[9px] font-bold uppercase text-slate-400">{badge}</span>}</button> }

function Dashboard({ demoMode, consultations, loading, error, onRetry, onOpen, onCreated }: { demoMode: boolean; consultations: Consultation[]; loading: boolean; error: string; onRetry: () => void; onOpen: (c: Consultation) => void; onCreated: (c: Consultation) => void }) {
  const [formOpen, setFormOpen] = useState(false); const [creating, setCreating] = useState(false); const [title, setTitle] = useState(''); const [demoLoading, setDemoLoading] = useState(false); const [actionError, setActionError] = useState('')
  const create = async () => { if (creating) return; try { setCreating(true); const item = await api.createConsultation(title.trim() || 'Untitled consultation'); onCreated(item); setTitle(''); setActionError('') } catch (e) { setActionError(e instanceof Error ? e.message : 'Could not create consultation') } finally { setCreating(false) } }
  const demo = async () => { try { setDemoLoading(true); const item = await api.demoConsultation(); onCreated(item) } catch (e) { setActionError(e instanceof Error ? e.message : 'Could not create demo') } finally { setDemoLoading(false) } }
  const pending = consultations.filter(item => item.status !== 'approved').length
  const approved = consultations.filter(item => item.status === 'approved').length
  return <><div className="mb-8 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><p className="mb-2 text-xs font-bold uppercase tracking-[.18em] text-teal-700">Overview</p><h1 className="text-3xl font-bold tracking-tight text-slate-950">Good morning, doctor.</h1><p className="mt-2 text-sm text-slate-500">Turn Marathi conversation into reviewable English documentation.</p></div><div className="flex flex-wrap gap-2">{demoMode && <button onClick={() => void demo()} disabled={demoLoading} className="inline-flex items-center gap-2 rounded-lg border border-teal-200 bg-white px-4 py-2.5 text-sm font-semibold text-teal-800 hover:bg-teal-50 disabled:opacity-60"><Activity className="h-4 w-4"/>{demoLoading ? 'Loading demo…' : 'Open demo fixture'}</button>}<button onClick={() => setFormOpen(true)} className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-teal-800"><Plus className="h-4 w-4"/> New consultation</button></div></div>{(error || actionError) && <div className="mb-5 flex items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"><WifiOff className="h-4 w-4 shrink-0"/><span className="flex-1">{error || actionError}</span><button onClick={onRetry} className="font-semibold underline">Retry</button></div>}{formOpen && <div className="mb-6 rounded-2xl border border-teal-100 bg-white p-5 shadow-sm"><div className="flex items-center justify-between"><div><h2 className="font-bold text-slate-900">Start a consultation</h2><p className="mt-1 text-xs text-slate-500">You can add separate doctor and patient audio turns next.</p></div><IconButton label="Close" onClick={() => setFormOpen(false)}><X className="h-4 w-4"/></IconButton></div><div className="mt-4 flex flex-col gap-2 sm:flex-row"><input autoFocus value={title} onChange={e => setTitle(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') void create() }} placeholder="e.g. Respiratory follow-up" className="flex-1 rounded-lg border border-slate-200 px-3 py-2.5 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100"/><button onClick={() => void create()} disabled={creating} className="rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60">{creating ? 'Creating…' : 'Create workspace'}</button></div></div>}{loading ? <LoadingDashboard/> : <><div className="mb-8 grid gap-4 sm:grid-cols-3"><Metric icon={<FileAudio/>} value={consultations.length} label="Total consultations" tone="teal"/><Metric icon={<Clock3/>} value={pending} label="Pending review" tone="amber"/><Metric icon={<FileCheck2/>} value={approved} label="Approved notes" tone="green"/></div><SectionHeader eyebrow="Your workspace" title="Recent consultations" action={<button className="hidden items-center gap-1 text-sm font-semibold text-teal-700 sm:flex">View all <ChevronRight className="h-4 w-4"/></button>}/>{consultations.length === 0 ? <EmptyState icon={FileAudio} title="Your consultations will appear here" description="Create a consultation to start recording doctor and patient turns." action={<button onClick={() => setFormOpen(true)} className="text-sm font-semibold text-teal-700">Create your first consultation <ChevronRight className="inline h-4 w-4"/></button>}/> : <div className="grid gap-3">{consultations.map(item => <button key={item.id} onClick={() => onOpen(item)} className="group flex items-center gap-4 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-teal-200 hover:shadow-md"><div className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-teal-50 text-teal-700"><FileText className="h-5 w-5"/></div><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><p className="truncate font-bold text-slate-800">{item.title}</p><Badge tone={item.status === 'approved' ? 'green' : 'amber'}>{item.status === 'approved' ? 'Approved' : 'Pending review'}</Badge></div><p className="mt-1 text-xs text-slate-500">{formatDate(item.created_at)} · ID {item.id.slice(0, 8)}</p></div><ChevronRight className="h-5 w-5 text-slate-300 transition group-hover:translate-x-1 group-hover:text-teal-600"/></button>)}</div>}</>}</>
}
function Metric({ icon, value, label, tone }: { icon: React.ReactNode; value: number|string; label: string; tone: 'teal'|'amber'|'green' }) { const styles = { teal: 'bg-teal-50 text-teal-700', amber: 'bg-amber-50 text-amber-700', green: 'bg-emerald-50 text-emerald-700' }; return <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className={`mb-4 grid h-9 w-9 place-items-center rounded-lg ${styles[tone]}`}>{icon}</div><p className="text-2xl font-bold tracking-tight text-slate-900">{value}</p><p className="mt-1 text-xs font-medium text-slate-500">{label}</p></div> }
function LoadingDashboard() { return <div className="grid gap-4 sm:grid-cols-3">{[1,2,3].map(i => <div key={i} className="h-32 animate-pulse rounded-xl bg-slate-200/60"/> )}</div> }

function Workspace({ consultation, health, onBack }: { consultation: Consultation; health: Health | null; onBack: () => void }) {
  const [reviewers, setReviewers] = useState<string[]>([])
  const [alias, setAlias] = useState('')
  const [role, setRole] = useState<SpeakerRole>('patient')
  const [pending, setPending] = useState<PendingRecording[]>([])
  const [state, setState] = useState<Snapshot | null>(null)
  const [notes, setNotes] = useState<SymptomEntry[]>([])
  const [resolved, setResolved] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [stale, setStale] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const id = consultation.id
  const load = (next: Snapshot) => {
    setState(next); setNotes(next.notes); setResolved(next.resolved)
    setDirty(false); setSaved(false); setStale(false); setError('')
  }
  const announce = (revision: number) => localStorage.setItem('mediscribe-rev-' + id, String(revision))
  useEffect(() => {
    let cancelled = false
    void api.notes(id).then(data => { if (!cancelled) load(data) })
      .catch(() => { if (!cancelled) setError('Could not load consultation.') })
    return () => { cancelled = true }
  }, [id])
  useEffect(() => {
    const notify = (event: StorageEvent) => {
      if (event.key === 'mediscribe-rev-' + id && state && Number(event.newValue) > state.revision) {
        setStale(true); setSaved(false)
      }
    }
    window.addEventListener('storage', notify)
    return () => window.removeEventListener('storage', notify)
  }, [state, id])
  useEffect(() => {
    if (state?.owner) void api.reviewers(id).then(setReviewers).catch(() => setError('Unable to check reviewers.'))
  }, [state?.owner, id])
  useEffect(() => {
    if (!state || busy) return
    let active = true
    const check = async () => {
      try {
        const latest = await api.access(id)
        if (active && latest.revision !== state.revision) setStale(true)
      } catch (e) {
        if (!active) return
        if (e instanceof ApiError && e.status === 404) onBack()
        else setError('Cannot verify access. Check the local server.')
      }
    }
    window.addEventListener('focus', check)
    const timer = window.setInterval(check, 30000)
    return () => { active = false; window.clearInterval(timer); window.removeEventListener('focus', check) }
  }, [id, state, busy, onBack])
  const perform = async (work: () => Promise<void>) => {
    if (busy) return
    setBusy(true); setSaved(false); setError('')
    try { await work() }
    catch (e) {
      const message = e instanceof Error ? e.message : 'Request failed'
      if (/reload/i.test(message)) setStale(true)
      setError(message)
    } finally { setBusy(false) }
  }
  if (!state) return <div>{error || 'Loading consultation…'} <button onClick={onBack}>Dashboard</button></div>
  const clips = state.clips
  const clipUrls = Object.fromEntries(clips.filter(c => !health?.demo_mode || c.original_filename !== 'fictional-marathi-fixture.webm')
    .map(c => [c.id, api.clipAudioUrl(c.id)]))
  const approved = state.approved && !dirty && !stale && !pending.length
  const hasPatient = notes.some(included)
  const blocked = state.needs_processing || !!pending.length || stale || busy
  const checks = [...state.disagreements.map(f => f.flag_id), ...state.changed_clips.map(cid => 'changed-' + cid)]
  const unresolved = checks.filter(key => !resolved.includes(key)).length
  const toggle = (key: string) => {
    setResolved(resolved.includes(key) ? resolved.filter(k => k !== key) : [...resolved, key])
    setDirty(true); setSaved(false)
  }
  const edit = (next: SymptomEntry[]) => {
    const changed = next.filter(n => !notes.includes(n))
    const affected = state.disagreements.filter(f => changed.some(n =>
      f.whisper?.evidence_id === n.evidence_id || f.indic_conformer?.evidence_id === n.evidence_id))
    setResolved(resolved.filter(key => !affected.some(f => f.flag_id === key) &&
      !changed.some(n => key === 'changed-' + n.source_audio_clip_id)))
    setNotes(next); setDirty(true); setSaved(false)
  }
  const addRecording = (file: File, url: string) => setPending(items => [...items, {id: crypto.randomUUID(), file, url, role}])
  const removePending = (key: string) => {
    const item = pending.find(x => x.id === key)
    if (item) URL.revokeObjectURL(item.url)
    setPending(items => items.filter(x => x.id !== key))
  }
  const process = () => perform(async () => {
    if (dirty && !window.confirm('Discard unsaved review changes and process again?')) return
    let revision = state.revision
    for (const item of pending) {
      await api.uploadClip(id, item.role, item.file, revision)
      removePending(item.id)
      announce(++revision)
      setState(s => s && {...s, approved: false, needs_processing: true})
      const uploaded = await api.notes(id)
      if (uploaded.revision !== revision) throw new Error('Consultation changed. Reload before processing.')
      load(uploaded)
    }
    const data = await api.process(id, revision)
    load(data); announce(data.revision)
  })
  const removeClip = (clip: Clip) => perform(async () => {
    if (!window.confirm('Delete this source audio and discard unsaved changes? Related transcripts, history entries and approvals will be removed.')) return
    await api.deleteClip(clip.id, state.revision)
    setState(s => s && {...s, approved: false, needs_processing: true})
    announce(state.revision + 1)
    load(await api.notes(id))
  })
  const save = (approve: boolean) => perform(async () => {
    if (!state.run_id || blocked) return
    const data = await api.review(id, {notes, approved: approve, revision: state.revision, run_id: state.run_id, resolved})
    load(data); announce(data.revision); setSaved(true)
  })
  const print = () => perform(async () => {
    const confirmed = await api.export(id, state.revision)
    if (approved && confirmed.approved_text !== state.approved_text) throw new Error('Consultation changed. Reload before printing.')
    window.print()
  })
  const button = 'rounded-lg border bg-white px-3 py-2 text-sm font-semibold text-teal-800 disabled:opacity-50'
  const demo = state.transcripts.length ? state.transcripts.some(t => t.is_demo) : health?.demo_mode
  return <main className="mx-auto max-w-[1440px] p-4 sm:p-8">
    <div className="print:hidden">
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <button onClick={onBack} className={button}><span aria-hidden="true">← </span>Dashboard</button>
        <h1 className="text-xl font-bold">{consultation.title}</h1>
        <Badge>Revision {state.revision}</Badge>
        {dirty && <Badge tone="amber">Unsaved edits</Badge>}
        <ModeLabel health={health} />
        <button className={button + ' ml-auto'} disabled={blocked || !notes.length || approved || (!dirty && !!state.review_id)} onClick={() => void save(false)}>Save draft</button>
      </div>
      <p className="mb-4 text-sm">{health?.demo_mode ? 'Demo uses fictional transcripts for every upload.' : 'Use fictional speech only, up to 30 seconds per clip.'}</p>
      {error && <p role="alert" className="mb-3 text-rose-800">{error}</p>}
      {saved && <p className="mb-3 text-teal-800">Review saved to the backend.</p>}
      {stale && <div className="mb-4 rounded-xl bg-amber-100 p-4">Another tab changed this consultation. Your edits have not been saved.{' '}
        <button className={button} onClick={() => void perform(async () => load(await api.notes(id)))}>Discard edits and reload</button></div>}
      {state.needs_processing && clips.length > 0 && <p className="mb-4 bg-amber-50 p-3">Pending processing · process the current clips before review.</p>}
      <fieldset disabled={busy || stale} className="grid min-w-0 gap-6 xl:grid-cols-2">
        <div className="space-y-5">
          {state.owner ? <>
          <details className="rounded-xl border bg-white p-4 text-sm">
            <summary className="cursor-pointer font-semibold">Reviewer access and deletion</summary>
            <p className="my-3">A reviewer can read all versions, play clips, edit, approve and print this consultation.</p>
            {reviewers.map(name => <div key={name}>{name} <button className={button} onClick={() => void perform(async () => {
              await api.grant(id,name,false); setReviewers(await api.reviewers(id))
            })}>Revoke access</button></div>)}
            <input aria-label="Reviewer alias" className="rounded border p-2" placeholder="Local reviewer alias" value={alias} onChange={e => setAlias(e.target.value)}/>
            <button className={button} disabled={!alias.trim()} onClick={() => void perform(async () => {
              await api.grant(id,alias.trim(),true); setReviewers(await api.reviewers(id)); setAlias('')
            })}>Grant access</button>
            <button className="mt-4 block text-rose-700" onClick={() => void perform(async () => {
              if (!window.confirm('Delete the entire consultation, audio and review history? Existing backups and printed copies are separate.')) return
              await api.remove(id,state.revision); announce(state.revision+1); onBack()
            })}>Delete consultation</button>
          </details>
          <RecordingPanel role={role} setRole={setRole} pending={pending} onRecorded={addRecording}
            onFile={file => addRecording(file, URL.createObjectURL(file))} onRemove={removePending}
            onProcess={() => void process()} processing={busy} clips={clips}/>
          {clips.map(c => <div key={c.id} className="flex items-center justify-between gap-2 text-xs">
            <span>{c.speaker_role} · {c.original_filename} · {c.id.slice(0,8)}</span>
            <button className={button} onClick={() => void removeClip(c)}>Delete clip</button>
          </div>)}
          </> : <Badge>Authorized reviewer</Badge>}
          <SectionHeader eyebrow="AI comparison" title="Dual transcripts"/>
          <div className="grid gap-4 md:grid-cols-2">{state.transcripts.map(t =>
            <TranscriptCard key={t.model + t.clip_id} transcript={t} role={t.speaker_role} clipUrl={t.clip_id ? clipUrls[t.clip_id] : undefined}/>)}</div>
        </div>
        <fieldset disabled={state.needs_processing} className="min-w-0 space-y-5">
          <SectionHeader eyebrow="Clinical draft" title="Structured medical notes" action={<Badge tone={unresolved ? 'amber' : 'slate'}>{unresolved} pending checks</Badge>}/>
          {state.changed_clips.map(cid => <label key={cid} className="block rounded-lg bg-amber-100 p-3 text-sm">
            <input type="checkbox" checked={resolved.includes('changed-' + cid)} onChange={() => toggle('changed-' + cid)}/>
            {' '}I reviewed changed evidence for clip {cid.slice(0,8)}. Previous edits were withheld.
          </label>)}
          <DraftNotes key={state.run_id} approved={approved} evidence={state.evidence} names={state.symptom_names} clips={clips} notes={notes} setNotes={edit}
            disagreements={state.disagreements} clipUrls={clipUrls}/>
          <ReviewPanel disagreements={state.disagreements} resolved={resolved} toggle={toggle} clipUrls={clipUrls}/>
        </fieldset>
      </fieldset>
      {state.run_id && <VersionHistory key={state.revision} id={id}/>}
    </div>
    <FinalNote notes={notes} approved={approved} state={state} demo={demo} onPrint={print}
      disabled={blocked || !hasPatient || unresolved > 0 || notes.some(n => n.decision === 'pending')} onApprove={() => void save(true)}/>
  </main>
}

function RecordingPanel({ role, setRole, pending, onRecorded, onFile, onRemove, onProcess, processing, clips, canProcess }: { role: SpeakerRole; setRole: (role: SpeakerRole) => void; pending: PendingRecording[]; onRecorded: (file: File, url: string) => void; onFile: (file: File) => void; onRemove: (id: string) => void; onProcess: () => void; processing: boolean; clips: Clip[]; canProcess?: boolean }) { const inputId = 'audio-upload'; const processEnabled = canProcess ?? (pending.length > 0 || clips.length > 0); return <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><SectionHeader eyebrow="1 · Add audio" title="Speaker turns" action={<span className="text-xs text-slate-400">{clips.length + pending.length} turn{clips.length + pending.length === 1 ? '' : 's'}</span>}/><div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl bg-slate-50 p-2"><span className="px-2 text-xs font-semibold text-slate-500">Recording as</span>{(['patient', 'doctor'] as SpeakerRole[]).map(item => <button key={item} onClick={() => setRole(item)} className={`rounded-lg px-3 py-2 text-xs font-bold capitalize ${role === item ? 'bg-white text-teal-800 shadow-sm ring-1 ring-slate-200' : 'text-slate-500 hover:text-slate-800'}`}><UserRound className="mr-1 inline h-3.5 w-3.5"/>{item}</button>)}</div><div className="flex flex-wrap items-center gap-3"><Recorder role={role} onRecorded={onRecorded}/><label htmlFor={inputId} className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"><Upload className="h-4 w-4"/> Upload audio</label><input id={inputId} type="file" accept="audio/*,.webm,.m4a" className="sr-only" onChange={e => { const file = e.target.files?.[0]; if (file) onFile(file); e.currentTarget.value = '' }}/></div>{pending.length > 0 && <div className="mt-5 space-y-2 border-t border-slate-100 pt-4">{pending.map(item => <div key={item.id} className="flex items-center gap-3 rounded-lg border border-slate-100 p-2.5"><audio controls src={item.url} className="h-8 w-28"/><div className="min-w-0 flex-1"><p className="truncate text-xs font-semibold text-slate-700">{item.file.name}</p><p className="text-[11px] capitalize text-slate-400">{item.role} · ready to upload</p></div><IconButton label="Delete recording" danger onClick={() => onRemove(item.id)}><Trash2 className="h-4 w-4"/></IconButton></div>)}</div>}<div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4"><p className="max-w-md text-xs leading-5 text-slate-500">Keep doctor and patient turns separate. In demo mode, both transcripts are fictional.</p><button onClick={e => { if (e.detail < 2) onProcess() }} disabled={processing || !processEnabled} className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40">{processing ? <LoaderCircle className="h-4 w-4 animate-spin"/> : <Activity className="h-4 w-4"/>}{processing ? 'Processing…' : 'Process clips'}</button></div></section> }
function ProcessingState() { return <div className="flex items-center gap-3 rounded-xl border border-teal-100 bg-teal-50 px-4 py-3 text-sm text-teal-800"><LoaderCircle className="h-4 w-4 animate-spin"/><span><b>Processing audio</b> — sending the same audio independently to Whisper Small and IndicConformer. This may take a few minutes on CPU.</span></div> }
function ReviewPanel({ disagreements, resolved, toggle, clipUrls }: { disagreements: Disagreement[]; resolved: string[]; toggle: (key: string) => void; clipUrls: Record<string, string> }) { return <section className="print:hidden"><SectionHeader eyebrow="Review queue" title="Model disagreements" action={disagreements.length > 0 && <Badge tone="red"><AlertTriangle className="mr-1 h-3 w-3"/>{disagreements.length} flags</Badge>}/>{disagreements.length === 0 ? <div className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-500 shadow-sm">No flags. Both models can make the same mistake. Check the source before approval.</div> : <div className="space-y-3">{disagreements.map((item, index) => <div key={item.flag_id} className="rounded-xl border border-amber-200 bg-amber-50/70 p-4"><div className="flex items-start gap-3"><div className="mt-0.5 rounded-lg bg-amber-100 p-2 text-amber-700"><AlertTriangle className="h-4 w-4"/></div><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><h3 className="font-bold capitalize text-slate-800">{item.english_name}</h3><Badge tone="amber">{item.kind.replace('_', ' ')}</Badge></div><p className="mt-1 text-xs leading-5 text-slate-600">{item.message}</p><label className="my-2 block text-sm font-semibold"><input type="checkbox" checked={resolved.includes(item.flag_id)} onChange={() => toggle(item.flag_id)}/> I reviewed this flag</label><div className="mt-3 grid gap-2 sm:grid-cols-2"><ModelFinding label="Whisper Small" entry={item.whisper}/><ModelFinding label="IndicConformer" entry={item.indic_conformer}/></div>{clipUrls[(item.whisper ?? item.indic_conformer)?.source_audio_clip_id ?? ''] && <audio controls src={clipUrls[(item.whisper ?? item.indic_conformer)?.source_audio_clip_id ?? '']} className="mt-3 h-8 w-full"/>}</div></div></div>)}</div>}</section> }
function ModelFinding({ label, entry }: { label: string; entry?: SymptomEntry }) { return <div className="rounded-lg border border-amber-100 bg-white/80 p-2.5"><p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{label}</p>{entry ? <><div className="mt-1"><StatusBadge status={entry.status}/></div><p className="mt-1 text-[11px] text-slate-500">{entry.marathi_phrase} · {entry.speaker_role} · {entry.duration || 'Duration not stated'}</p></> : <p className="mt-2 text-xs italic text-slate-400">Not extracted</p>}</div> }
function included(note: SymptomEntry) {
  return note.speaker_role === 'patient' && note.decision === 'draft' && !note.unresolved_reply && note.status !== 'question'
}

function FinalNote({ notes, state, demo, approved, disabled, onApprove, onPrint }: {
  notes: SymptomEntry[]; state: Snapshot; demo: boolean | undefined; approved: boolean; disabled: boolean
  onApprove: () => void; onPrint: () => void
}) {
  const draft = notes.filter(included).map(n => `patient: ${n.english_name} (${n.status}${n.duration ? ', ' + n.duration : ''})`).join('; ')
  return <section className="mt-6 space-y-4 rounded-xl border bg-white p-5">
    <h2 className="text-lg font-bold">English consultation note</h2>
    <p className="text-xs font-semibold">{!state.transcripts.length ? 'No active transcripts' : demo ? 'Scripted fixtures' : 'Real inference · Fictional case'}</p>
    <p className="text-sm font-semibold">{demo && 'DEMO · FICTIONAL · '}{approved ? 'APPROVED' : 'DRAFT · NOT APPROVED'} · Revision {state.revision}</p>
    <p className="text-xs">Consultation {state.consultation_id}{approved && ' · Review ' + state.review_id}</p>
    <p data-testid="note-text" className="whitespace-pre-wrap">{approved ? state.approved_text : draft ? draft + '.' : 'No patient findings recorded.'}</p>
    <div className="space-y-3 print:hidden">
      <p className="text-xs">Doctor turns are excluded from patient findings. Review every finding, including agreements. Resolve all pending checks before approval.</p>
      <button onClick={onApprove} disabled={approved || disabled} className="mr-3 rounded-lg bg-teal-700 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">{approved ? 'Approved by reviewer' : 'Approve final note'}</button>
      <button onClick={onPrint} className="rounded-lg border px-3 py-2 text-sm">Print / save PDF</button>
    </div>
  </section>
}

export default App

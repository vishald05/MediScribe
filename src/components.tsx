import { useEffect, useRef, useState } from 'react'
import { AlertCircle, Check, ChevronRight, CircleHelp, Clock3, FileAudio, FileCheck2, FileText, LoaderCircle, Mic, Pause, Play, Plus, Radio, RotateCcw, ShieldAlert, Square, Trash2, Upload, UserRound, Volume2, X } from 'lucide-react'
import type { Clip, Consultation, Disagreement, HistoryItem, SpeakerRole, SymptomEntry, Transcript } from './types'
import { api } from './api'

export function Badge({ children, tone = 'slate' }: { children: React.ReactNode; tone?: 'teal'|'amber'|'red'|'slate'|'green' }) {
  const tones = { teal: 'bg-teal-50 text-teal-700 ring-teal-100', amber: 'bg-amber-50 text-amber-700 ring-amber-100', red: 'bg-rose-50 text-rose-700 ring-rose-100', slate: 'bg-slate-100 text-slate-600 ring-slate-200', green: 'bg-emerald-50 text-emerald-700 ring-emerald-100' }
  return <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ${tones[tone]}`}>{children}</span>
}

export function EmptyState({ icon: Icon = FileText, title, description, action }: { icon?: typeof FileText; title: string; description: string; action?: React.ReactNode }) {
  return <div className="flex min-h-52 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-white px-6 text-center"><Icon className="mb-3 h-8 w-8 text-slate-300"/><h3 className="text-sm font-semibold text-slate-700">{title}</h3><p className="mt-1 max-w-sm text-sm text-slate-500">{description}</p>{action && <div className="mt-4">{action}</div>}</div>
}

export function SectionHeader({ eyebrow, title, action }: { eyebrow?: string; title: string; action?: React.ReactNode }) {
  return <div className="mb-4 flex items-end justify-between gap-3"><div>{eyebrow && <p className="mb-1 text-[11px] font-bold uppercase tracking-[.14em] text-teal-600">{eyebrow}</p>}<h2 className="text-lg font-bold tracking-tight text-slate-900">{title}</h2></div>{action}</div>
}

export function StatusBadge({ status }: { status: SymptomEntry['status'] }) { return <Badge tone={status === 'reported' ? 'green' : status === 'denied' ? 'red' : 'amber'}>{status === 'reported' ? 'Reported' : status === 'denied' ? 'Explicitly denied' : status === 'question' ? 'Question' : 'Unclear'}</Badge> }

export function TranscriptCard({ transcript, role, clipUrl }: { transcript?: Transcript; role?: SpeakerRole; clipUrl?: string }) {
  const [playing, setPlaying] = useState(false); const audio = useRef<HTMLAudioElement>(null)
  if (!transcript) return <div className="flex min-h-40 items-center justify-center rounded-xl border border-dashed border-slate-200 text-sm text-slate-400">No transcript available</div>
  const label = transcript.model === 'whisper' ? 'Whisper Small' : 'IndicConformer'
  const toggle = () => { if (!audio.current) return; if (playing) audio.current.pause(); else void audio.current.play(); setPlaying(!playing) }
  return <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="mb-3 flex items-center justify-between"><div className="flex items-center gap-2"><div className={`rounded-lg p-2 ${transcript.model === 'whisper' ? 'bg-indigo-50 text-indigo-600' : 'bg-teal-50 text-teal-600'}`}><Radio className="h-4 w-4"/></div><div><p className="text-sm font-bold text-slate-800">{label}</p><p className="text-xs text-slate-500">{role ? `${role[0].toUpperCase()}${role.slice(1)} turn` : 'Transcript'}</p></div></div>{transcript.is_demo ? <Badge tone="amber"><span>Demo fixture</span> · Scripted</Badge> : <Badge>Real inference</Badge>}</div><div className="rounded-lg bg-slate-50 p-3 text-[15px] leading-7 text-slate-700">{transcript.transcript}</div>{clipUrl && <><audio ref={audio} src={clipUrl} onEnded={() => setPlaying(false)}/><button onClick={toggle} className="mt-3 inline-flex items-center gap-2 text-xs font-semibold text-teal-700 hover:text-teal-800">{playing ? <Pause className="h-3.5 w-3.5"/> : <Play className="h-3.5 w-3.5"/>} Replay source clip</button></>}</div>
}

export function Recorder({ role, onRecorded }: { role: SpeakerRole; onRecorded: (file: File, url: string) => void }) {
  const recorder = useRef<MediaRecorder | null>(null); const chunks = useRef<Blob[]>([]); const [recording, setRecording] = useState(false); const [seconds, setSeconds] = useState(0); const timer = useRef<number | undefined>(undefined); const [error, setError] = useState('')
  useEffect(() => () => { if (timer.current) window.clearInterval(timer.current); recorder.current?.stream.getTracks().forEach(track => track.stop()) }, [])
  const start = async () => { try { setError(''); const stream = await navigator.mediaDevices.getUserMedia({ audio: true }); const mime = MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : ''; const instance = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined); chunks.current = []; instance.ondataavailable = e => { if (e.data.size) chunks.current.push(e.data) }; instance.onstop = () => { const blob = new Blob(chunks.current, { type: instance.mimeType || 'audio/webm' }); const file = new File([blob], `${role}-turn-${Date.now()}.webm`, { type: blob.type }); onRecorded(file, URL.createObjectURL(blob)); stream.getTracks().forEach(track => track.stop()) }; recorder.current = instance; instance.start(); setSeconds(0); setRecording(true); timer.current = window.setInterval(() => setSeconds(value => value + 1), 1000) } catch (e) { setError(e instanceof DOMException && e.name === 'NotAllowedError' ? 'Microphone access denied. Allow access or upload an audio file.' : 'Microphone unavailable. Check your device or upload an audio file.') } }
  const stop = () => { if (timer.current) window.clearInterval(timer.current); recorder.current?.stop(); setRecording(false) }
  return <div className="flex items-center gap-3">{recording ? <button onClick={stop} className="inline-flex items-center gap-2 rounded-lg bg-rose-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-rose-700"><Square className="h-4 w-4 fill-current"/> Stop {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}</button> : <button onClick={start} className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-teal-800"><Mic className="h-4 w-4"/> Record {role} turn</button>}{error && <span className="text-xs text-rose-600">{error}</span>}</div>
}

export function VersionHistory({ id }: {id: string}) {
  const [items, setItems] = useState<HistoryItem[]>([])
  const [failed, setFailed] = useState(false)
  const rows = (notes: SymptomEntry[]) => notes.map(n =>
    <li key={n.evidence_id}>{n.speaker_role} · {n.source_audio_clip_id.slice(0,8)} · {n.source_model} · {n.marathi_phrase} · {n.english_name} · {n.status} {n.duration} · {n.decision}</li>)
  return <details className="mt-5 rounded-xl border bg-white p-4 text-sm" onToggle={event => {
    if (!event.currentTarget.open) return
    setFailed(false)
    void api.history(id).then(setItems).catch(() => setFailed(true))
  }}>
    <summary className="cursor-pointer font-semibold">Version history · read only</summary>
    {failed ? <p>Unable to load history. Close and reopen to retry.</p> : items.map(({run, draft, reviews}) =>
      <details key={run.id} className="mt-3 border-t pt-3">
        <summary className="cursor-pointer">Run at revision {run.revision} · {run.id.slice(0,8)} {!run.transcripts.length ? '· No transcripts' : run.transcripts.some(t => t.is_demo) ? '· Scripted fixtures' : '· Real inference'}</summary>
        <p className="mt-2 font-semibold">Generated draft</p>
        <ul>{rows(draft.notes)}</ul>
        {reviews.map(r => <div key={r.id} className="mt-3 rounded bg-slate-50 p-3">
          <p className="font-semibold">Revision {r.revision} · {r.origin} · {r.approved ? 'Approved at save' : 'Draft'}</p>
          {r.output && <p>{r.output}</p>}
          <ul>{rows(r.notes)}</ul>
        </div>)}
      </details>)}
  </details>
}

type DraftProps = {
  approved: boolean
  notes: SymptomEntry[]
  setNotes: (notes: SymptomEntry[]) => void
  disagreements: Disagreement[]
  clipUrls: Record<string, string>
  evidence: SymptomEntry[]
  clips: Clip[]
  names: string[]
}

export function DraftNotes({ notes, setNotes, disagreements, clipUrls, evidence, clips, names, approved }: DraftProps) {
  const [source, setSource] = useState('')
  const [name, setName] = useState('')
  const [phrase, setPhrase] = useState('')
  const clip = clips.find(c => c.id === source)
  const field = 'rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm'
  const action = 'rounded-md border border-teal-200 bg-white px-3 py-1.5 text-xs font-semibold text-teal-800 disabled:opacity-50'
  const add = () => {
    if (!clip || !name || !phrase.trim()) return
    setNotes([...notes, {
      english_name: name, marathi_phrase: phrase.trim(), status: 'unclear', duration: null,
      speaker_role: clip.speaker_role, source_audio_clip_id: clip.id, source_model: 'reviewer',
      evidence_id: 'reviewer-' + crypto.randomUUID(), evidence_start: null, evidence_end: null,
      decision: 'draft', unresolved_reply: false,
    }])
    setName(''); setPhrase('')
  }
  return <div className="space-y-3">
    {notes.length > 0 && <p className="text-xs text-slate-600">Check every row against the source, including agreements. Rejected and pending rows stay out of the note.</p>}
    <div role="table" aria-label="Findings" className="divide-y divide-slate-200 rounded-xl border bg-white shadow-sm">
      {notes.map(note => {
        const update = (change: Partial<SymptomEntry>) => setNotes(notes.map(n => n === note ? {...n, ...change} : n))
        const original = evidence.find(e => e.evidence_id === note.evidence_id)
        const flags = disagreements.filter(f => [f.whisper, f.indic_conformer].some(e => e?.evidence_id === note.evidence_id))
        const rejected = note.decision === 'rejected'
        const pending = note.decision === 'pending'
        return <div role="row" key={note.evidence_id} className="space-y-2 p-4 text-sm">
          <div role="cell" className="flex flex-wrap items-center gap-2">
            <strong className="capitalize">{note.english_name}</strong>
            <Badge tone={rejected ? 'slate' : pending || flags.length ? 'amber' : 'teal'}>
              {rejected ? 'Rejected' : pending ? 'Pending review' : approved ? 'Reviewed' : note.source_model === 'reviewer' ? 'Reviewer addition' : 'Review required'}
            </Badge>
            {flags.map(f => <Badge key={f.kind} tone="amber">{f.kind.replaceAll('_', ' ')}</Badge>)}
          </div>
          <div role="cell" className="space-y-1 text-xs text-slate-600">
            <p>{note.speaker_role} · {note.source_model} · clip {note.source_audio_clip_id.slice(0,8)}</p>
            <p><span className="text-sm text-slate-900">{note.marathi_phrase}</span>
              {original && <> · chars [{original.evidence_start}, {original.evidence_end}) · original {original.status} {original.duration}</>}</p>
            {clipUrls[note.source_audio_clip_id] && <audio controls src={clipUrls[note.source_audio_clip_id]} className="h-8 w-full"/>}
          </div>
          {note.unresolved_reply && <p className="text-xs text-amber-800">No symptom named. Check the conversation and add a finding manually if supported, then dismiss this reply.</p>}
          <div role="cell" className="flex flex-wrap items-end gap-2">
            {!note.unresolved_reply && !pending && !rejected && <>
              <label className="grid gap-1 text-xs">Status
                <select className={field} value={note.status} onChange={e => update({status: e.target.value as SymptomEntry['status']})}>
                  <option value="reported">Reported</option><option value="denied">Denied</option>
                  <option value="unclear">Unclear</option><option value="question">Question</option>
                </select>
              </label>
              <label className="grid gap-1 text-xs">Duration
                <input className={field + ' w-32'} value={note.duration ?? ''} onChange={e => update({duration: e.target.value || null})} placeholder="Not stated"/>
              </label>
            </>}
            {pending && !note.unresolved_reply && <button className={action} onClick={() => update({decision:'draft'})}>Add to draft</button>}
            {rejected ? <button className={action} onClick={() => update({decision: note.unresolved_reply || note.source_model === 'indic_conformer' ? 'pending' : 'draft'})}>Restore</button>
              : <button className={action} onClick={() => update({decision:'rejected'})}>{note.unresolved_reply ? 'Dismiss reply' : 'Reject'}</button>}
          </div>
        </div>
      })}
    </div>
    {clips.length > 0 && <>
      <details className="rounded-xl border bg-white p-4 text-sm">
        <summary className="cursor-pointer font-semibold">Original model evidence ({evidence.length})</summary>
        {evidence.map(e => <p key={e.evidence_id} className="mt-2 border-t pt-2 text-xs">
          {e.speaker_role} · {e.source_audio_clip_id.slice(0,8)} · {e.source_model} · {e.marathi_phrase} [{e.evidence_start}, {e.evidence_end}) · {e.english_name} · {e.status} {e.duration}
        </p>)}
      </details>
      <div className="grid gap-2 rounded-xl border bg-white p-4">
        <strong className="text-sm">Add a missing symptom</strong>
        <select className={field + ' min-w-0'} aria-label="Source clip" value={source} onChange={e => {setSource(e.target.value); setPhrase('')}}>
          <option value="">Select source clip</option>
          {clips.map(c => <option key={c.id} value={c.id}>{c.speaker_role} · {c.original_filename} · {c.id.slice(0,8)}</option>)}
        </select>
        {clip && clipUrls[clip.id] && <audio controls className="h-8 w-full" src={clipUrls[clip.id]}/>}
        <select aria-label="Missing symptom" className={field} value={name} onChange={e => setName(e.target.value)}>
          <option value="">Select symptom</option>
          {names.map(n => <option key={n}>{n}</option>)}
        </select>
        <input className={field} aria-label="Original phrase" value={phrase} placeholder="Phrase heard in the clip" onChange={e => setPhrase(e.target.value)}/>
        <button className={action} disabled={!clip || !name || !phrase.trim()} onClick={add}>Add reviewer finding</button>
      </div>
    </>}
  </div>
}

export function IconButton({ label, onClick, children, danger = false }: { label: string; onClick?: () => void; children: React.ReactNode; danger?: boolean }) { return <button aria-label={label} title={label} onClick={onClick} className={`rounded-lg p-2 transition-colors ${danger ? 'text-slate-400 hover:bg-rose-50 hover:text-rose-600' : 'text-slate-500 hover:bg-slate-100 hover:text-slate-800'}`}>{children}</button> }

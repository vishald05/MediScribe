import type { Consultation, Health, Clip, Snapshot, ReviewUpdate, Transcript, HistoryItem } from './types'

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message) }
}

export const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
if (!['http://127.0.0.1:8000', 'http://127.0.0.1:8001', 'http://localhost:8000', 'http://localhost:8001'].includes(API_URL)) {
  throw new Error('Only local API addresses are permitted.')
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init, credentials: 'include', cache: 'no-store', redirect: 'error',
    headers: { 'X-MediScribe': '1', ...init?.headers }
  }).catch(() => { throw new ApiError('Local API unavailable. Check the server and retry.', 0) })
  if (response.status === 401) window.dispatchEvent(new Event('signed-out'))
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try { const body = await response.json(); detail = body.detail || detail } catch { /* non-json error */ }
    throw new ApiError(detail, response.status)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  me: () => request<{username:string}>('/auth/me'),
  access: (id:string) => request<{revision:number}>(`/consultations/${id}/access`),
  login: (username: string, password: string) => request<{username:string}>('/auth/login', {
    method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify({username,password})
  }),
  logout: () => request('/auth/logout', {method:'POST'}),
  reviewers: (id: string) => request<string[]>(`/consultations/${id}/reviewers`),
  grant: (id:string, username:string, enabled:boolean) => request(`/consultations/${id}/reviewers`, {
    method:'PUT', headers:{'content-type':'application/json'}, body:JSON.stringify({username, enabled})
  }),
  remove: (id:string, revision:number) => request<void>(`/consultations/${id}`, {
    method:'DELETE', headers:{'X-Revision':String(revision)}
  }),
  export: (id:string, revision:number) => request<Pick<Snapshot,'approved'|'approved_text'|'review_id'>>(`/consultations/${id}/export?revision=${revision}`),
  health: () => request<Health>('/health'),
  consultations: () => request<Consultation[]>('/consultations'),
  createConsultation: (title: string) => request<Consultation>('/consultations', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ title }) }),
  demoConsultation: () => request<Consultation>('/demo/consultation', { method: 'POST' }),
  uploadClip: (consultationId: string, role: string, file: File, revision: number) => {
    const body = new FormData(); body.append('audio', file)
    return request<Clip>(`/consultations/${consultationId}/clips?speaker_role=${role}`, { method: 'POST', headers: {'X-Revision': String(revision)}, body })
  },
  clips: (consultationId: string) => request<Clip[]>(`/consultations/${consultationId}/clips`),
  deleteClip: (clipId: string, revision: number) => request<void>(`/clips/${clipId}`, { method: 'DELETE', headers: {'X-Revision': String(revision)} }),
  clipAudioUrl: (clipId: string) => `${API_URL}/clips/${clipId}/audio`,
  process: (consultationId: string, revision: number) => request<Snapshot>(`/consultations/${consultationId}/process`, { method: 'POST', headers: {'X-Revision': String(revision)} }),
  transcripts: (consultationId: string) => request<Transcript[]>(`/consultations/${consultationId}/transcripts`),
  notes: (consultationId: string) => request<Snapshot>(`/consultations/${consultationId}/notes`),
  history: (consultationId: string) => request<HistoryItem[]>(`/consultations/${consultationId}/history`),
  review: (consultationId: string, payload: ReviewUpdate) => request<Snapshot>(`/consultations/${consultationId}/notes/review`, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(payload) }),
}

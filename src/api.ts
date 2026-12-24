import type { Consultation, Health, Clip, ProcessResult, ReviewUpdate, Transcript } from './types'

export const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init)
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try { const body = await response.json(); detail = body.detail || detail } catch { /* non-json error */ }
    throw new Error(detail)
  }
  return response.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/health'),
  consultations: () => request<Consultation[]>('/consultations'),
  createConsultation: (title: string) => request<Consultation>('/consultations', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ title }) }),
  demoConsultation: () => request<Consultation>('/demo/consultation', { method: 'POST' }),
  uploadClip: (consultationId: string, role: string, file: File) => {
    const body = new FormData(); body.append('audio', file)
    return request<Clip>(`/consultations/${consultationId}/clips?speaker_role=${role}`, { method: 'POST', body })
  },
  clips: (consultationId: string) => request<Clip[]>(`/consultations/${consultationId}/clips`),
  deleteClip: (clipId: string) => request<void>(`/clips/${clipId}`, { method: 'DELETE' }),
  clipAudioUrl: (clipId: string) => `${API_URL}/clips/${clipId}/audio`,
  process: (consultationId: string) => request<ProcessResult>(`/consultations/${consultationId}/process`, { method: 'POST' }),
  transcripts: (consultationId: string) => request<Transcript[]>(`/consultations/${consultationId}/transcripts`),
  notes: (consultationId: string) => request<{ notes: ProcessResult['notes']; disagreements: ProcessResult['disagreements'] }>(`/consultations/${consultationId}/notes`),
  review: (consultationId: string, payload: ReviewUpdate) => request(`/consultations/${consultationId}/notes/review`, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(payload) }),
}

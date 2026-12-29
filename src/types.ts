export type SpeakerRole = 'doctor' | 'patient'
export type SymptomStatus = 'reported' | 'denied' | 'unclear' | 'question'

export interface Consultation { id: string; title: string; created_at: string; status?: 'pending' | 'approved' }
export interface Clip { id: string; consultation_id: string; speaker_role: SpeakerRole; original_filename: string; created_at?: string }
export interface Transcript { model: 'whisper' | 'indic_conformer'; transcript: string; is_demo: boolean; clip_id?: string; speaker_role?: SpeakerRole }
export interface SymptomEntry {
  english_name: string; marathi_phrase: string; status: SymptomStatus; duration: string | null
  speaker_role: SpeakerRole; source_audio_clip_id: string; source_model: string
  evidence_id: string; evidence_start: number | null; evidence_end: number | null
  decision: 'draft' | 'pending' | 'rejected'; unresolved_reply: boolean
}
export interface Disagreement {
  flag_id: string
  english_name: string; kind: 'contradictory_status' | 'missing_symptom' | 'different_duration' | 'unclear'
  whisper?: SymptomEntry; indic_conformer?: SymptomEntry; message: string
}
export interface ProcessResult { consultation_id: string; transcripts: Transcript[]; evidence: SymptomEntry[]; notes: SymptomEntry[]; disagreements: Disagreement[] }
export interface Snapshot extends ProcessResult {
  owner: boolean
  revision: number; run_id: string | null; review_id: string | null; clips: Clip[]
  approved: boolean; approved_text: string | null; needs_processing: boolean
  resolved: string[]; changed_clips: string[]; symptom_names: string[]
}
export interface HistoryItem {
  run: {id: string; revision: number; transcripts: Transcript[]}
  draft: {notes: SymptomEntry[]}
  reviews: {id: string; revision: number; approved: boolean; output: string | null; origin: string; notes: SymptomEntry[]}[]
}
export interface ReviewUpdate { revision: number; run_id: string; resolved: string[]; notes: SymptomEntry[]; approved: boolean }
export interface Health { status: string; demo_mode: boolean; device: string; models: Record<string, { available: boolean; reason?: string }> }

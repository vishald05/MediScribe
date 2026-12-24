export type SpeakerRole = 'doctor' | 'patient'
export type SymptomStatus = 'reported' | 'denied' | 'unclear'

export interface Consultation { id: string; title: string; created_at: string; status?: 'pending' | 'approved' }
export interface Clip { id: string; consultation_id: string; speaker_role: SpeakerRole; original_filename: string; created_at?: string }
export interface Transcript { model: 'whisper' | 'indic_conformer'; transcript: string; is_demo: boolean; clip_id?: string; speaker_role?: SpeakerRole }
export interface SymptomEntry {
  english_name: string; marathi_phrase: string; status: SymptomStatus; duration: string | null
  speaker_role: SpeakerRole; source_audio_clip_id: string; source_model: string
}
export interface Disagreement {
  english_name: string; kind: 'contradictory_status' | 'missing_symptom' | 'different_duration' | 'unclear'
  whisper?: SymptomEntry; indic_conformer?: SymptomEntry; message: string
}
export interface ProcessResult { consultation_id: string; transcripts: Transcript[]; notes: SymptomEntry[]; disagreements: Disagreement[] }
export interface ReviewUpdate { notes: SymptomEntry[]; approved: boolean }
export interface Health { status: string; demo_mode: boolean; device: string; models: Record<string, { available: boolean; reason?: string }> }

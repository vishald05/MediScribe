# API reference

Base URL: `http://127.0.0.1:8000`

- `GET /health`: API, demo-mode, device and model availability.
- `GET /consultations`: recent consultations with `pending` or `approved` status.
- `POST /consultations` body `{"title":"..."}`: create a consultation.
- `POST /demo/consultation`: create the fictional demo consultation; only available in demo mode.
- `GET /consultations/{id}/clips`: list persisted doctor/patient clips.
- `POST /consultations/{id}/clips?speaker_role=doctor|patient`: multipart upload using `audio`.
- `DELETE /clips/{clip_id}`: delete a clip and its stored audio.
- `GET /clips/{clip_id}/audio`: stream one exact source clip for review playback.
- `POST /consultations/{id}/process`: run both models, extract notes and return disagreements.
- `GET /consultations/{id}/transcripts`: retrieve stored transcripts with clip and speaker metadata.
- `GET /consultations/{id}/notes`: regenerate structured notes/disagreements from stored inference rows.
- `PUT /consultations/{id}/notes/review`: save edited `notes` and `approved` boolean.

Interactive OpenAPI documentation is available at `/docs`.

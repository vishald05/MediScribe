"""Strict Phase 3 JSONL row models. No model loading or audio access."""
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from app.nlp import SYMPTOMS

Text = Annotated[str, Field(min_length=1, pattern=r"\S")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
RecordingId = Annotated[str, Field(pattern=r"^R[0-9]{3,8}$")]
Role = Literal["doctor", "patient"]
Language = Literal["mr", "mr-en"]
Symptom = Literal[tuple(s.english for s in SYMPTOMS)]
Assertion = Literal["reported", "denied", "unclear", "question"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LegacySymptom(Strict):
    english_name: Symptom
    status: Literal["reported", "denied", "unclear"]
    duration: Text | None


class Fixture(Strict):
    id: Annotated[str, Field(pattern=r"^mr-[0-9]{3}$")]
    text: Text
    gold_symptoms: list[LegacySymptom]
    notes: Text


class Intake(Strict):
    recording_id: RecordingId
    speaker_id: Annotated[str, Field(pattern=r"^S[0-9]{3,8}$")]
    consultation_id: Annotated[str, Field(pattern=r"^C[0-9]{3,8}$")]
    script_id: Annotated[str, Field(pattern=r"^T[0-9]{2,6}$")]
    scenario_id: Annotated[str, Field(pattern=r"^G[0-9]{2,6}$")]
    speaker_role: Role
    language_mix: Language
    condition: Literal["quiet", "fan"]
    script_review: Literal["approved"]
    consent: Literal["granted"]


class Recording(Intake):
    kind: Literal["recording"]
    schema_version: Literal["1"]
    audio_file: Annotated[str, Field(pattern=r"^R[0-9]{3,8}\.wav$")]
    audio_sha256: Digest
    pcm_sha256: Digest
    samples: int = Field(gt=0, le=480000)

    @model_validator(mode="after")
    def match_file(self):
        if self.audio_file != self.recording_id + ".wav":
            raise ValueError("audio_file must match recording_id")
        return self


class SyntheticTurn(Strict):
    """Previously used synthetic speech, never a volunteer or unseen example."""
    kind: Literal["synthetic"]
    schema_version: Literal["1"]
    use: Literal["regression"]
    recording_id: RecordingId
    consultation_id: Annotated[str, Field(pattern=r"^C[0-9]{3,8}$")]
    speaker_id: Annotated[str, Field(pattern=r"^V[0-9]{3,8}$")]
    speaker_role: Role
    language_mix: Language | None
    audio_file: Annotated[str, Field(pattern=r"^[0-9]{2}_(doctor|patient)_clear\.wav$")]
    audio_sha256: Digest
    pcm_sha256: Digest
    samples: int = Field(gt=0, le=480000)


class Span(Strict):
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def ordered(self):
        if self.start >= self.end:
            raise ValueError("evidence span must have positive length")
        return self


class Mention(Strict):
    english_name: Symptom
    status: Assertion
    duration: Annotated[str, Field(pattern=r"^(?:P(?:[1-9][0-9]*[DWMY]|T[1-9][0-9]*[HMS])|कालपासून|आजपासून)$")] | None
    evidence_chars: Span | None
    evidence_ms: Span | None


class Linked(Strict):
    schema_version: Literal["1"]
    recording_id: RecordingId
    audio_sha256: Digest

    def check_offsets(self, text, mentions):
        if any(m.evidence_chars and m.evidence_chars.end > len(text) for m in mentions):
            raise ValueError("character evidence exceeds transcript")
        return self


class Annotation(Linked):
    kind: Literal["annotation"]
    annotation_version: int = Field(ge=1)
    review_state: Literal["draft", "in_review", "adjudicated", "excluded"]
    reference_transcript: str
    gold_symptoms: list[Mention]
    gold_disagreement: bool | None

    @model_validator(mode="after")
    def reference_offsets(self):
        return self.check_offsets(self.reference_transcript, self.gold_symptoms)


class Prediction(Linked):
    kind: Literal["prediction"]
    model_id: Text
    revision: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    is_demo: Literal[False]
    predicted_transcript: str
    predicted_symptoms: list[Mention]
    predicted_disagreement: bool | None

    @model_validator(mode="after")
    def prediction_offsets(self):
        if self.is_demo is not False:
            raise ValueError("is_demo must be false")
        return self.check_offsets(self.predicted_transcript, self.predicted_symptoms)


PILOT_ROW = TypeAdapter(Annotated[Union[Recording, SyntheticTurn, Annotation, Prediction], Field(discriminator="kind")])

"""Real-mode boundaries. Model doubles here do not establish live inference."""
import io
import json
import wave

import numpy as np
import pytest
from conftest import signed_client

from app import main, models, smoke
from app.audio import AudioError, RATE, decode
from app.config import get_settings


@pytest.mark.parametrize("last_token", [50257, 42])
def test_whisper_checks_unstripped_end_token(last_token):
    from unittest.mock import Mock
    from contextlib import nullcontext
    from types import SimpleNamespace

    adapter = models.WhisperAdapter.__new__(models.WhisperAdapter)
    adapter.torch = SimpleNamespace(inference_mode=nullcontext)
    adapter.processor = Mock()
    adapter.processor.batch_decode.return_value = ["test"]
    adapter.model = Mock()
    adapter.model.generation_config.eos_token_id = 50257
    adapter.model.generate.return_value.sequences = np.array([[10, last_token]])
    audio = np.ones(16000, dtype=np.float32)
    if last_token == 50257:
        assert adapter.transcribe(audio) == "test"
    else:
        with pytest.raises(models.ModelUnavailable, match="truncated"):
            adapter.transcribe(audio)
    kwargs = adapter.model.generate.call_args.kwargs
    assert kwargs["return_dict_in_generate"] and not kwargs["return_timestamps"]
    assert kwargs["attention_mask"] is adapter.processor.return_value.attention_mask.to.return_value


@pytest.fixture
def retry_adapter():
    from unittest.mock import Mock
    adapter = models.WhisperAdapter.__new__(models.WhisperAdapter)
    adapter.processor = Mock()
    adapter.model = Mock()
    return adapter


def test_whisper_retries_without_dropping_or_duplicating_samples(retry_adapter):
    adapter = retry_adapter
    audio = np.linspace(0.1, 0.9, RATE * 30, dtype=np.float32)
    audio[15 * RATE:15 * RATE + RATE // 10] = 0
    chunks = []

    def generate(segment, **options):
        if segment.size < audio.size:
            assert options["no_repeat_ngram_size"] == 5
        if segment.size > 16 * RATE:
            raise models.TruncatedTranscript("truncated")
        chunks.append(segment)
        return str(len(chunks))

    adapter._generate = generate
    assert adapter.transcribe(audio) == "1 2"
    assert chunks[0].size == 15 * RATE + RATE // 20
    np.testing.assert_array_equal(np.concatenate(chunks), audio)


def test_whisper_repeated_truncation_fails_closed(retry_adapter):
    from unittest.mock import Mock
    adapter = retry_adapter
    adapter._generate = Mock(side_effect=models.TruncatedTranscript("truncated"))
    with pytest.raises(models.TruncatedTranscript):
        adapter.transcribe(np.ones(RATE * 30, dtype=np.float32))
    assert adapter._generate.call_count <= 5


def test_whisper_retries_incomplete_generation_before_splitting(retry_adapter):
    from unittest.mock import Mock
    adapter = retry_adapter
    adapter._generate = Mock(side_effect=[models.TruncatedTranscript("truncated"), "complete"])
    audio = np.ones(RATE * 30, dtype=np.float32)
    assert adapter.transcribe(audio) == "complete"
    assert adapter._generate.call_args.kwargs["no_repeat_ngram_size"] == 5
    adapter.processor.get_prompt_ids.assert_called_once_with("मराठी", return_tensors="pt")


def test_whisper_retries_unexpected_script_and_rejects_repeat_failure(retry_adapter):
    from unittest.mock import Mock
    audio = np.ones(RATE * 6, dtype=np.float32)
    retry_adapter._generate = Mock(side_effect=["ᵃ ḍ " * 15, "नमस्कार"])
    assert retry_adapter.transcribe(audio) == "नमस्कार"
    retry_adapter._generate = Mock(return_value="ᵃ ḍ " * 15)
    with pytest.raises(models.ModelUnavailable, match="no Marathi script"):
        retry_adapter.transcribe(audio)


def test_marathi_ctc_masks_other_languages_and_collapses_before_blank():
    vocab = [""] * 257
    vocab[0], vocab[1] = "▁ताप", "▁आहे"
    logits = np.zeros((1, 5, 258))
    logits[0, :, 0] = 99  # A higher score outside the Marathi mask.
    logits[0, np.arange(5), [1, 1, 257, 1, 2]] = 5
    mask = np.arange(258) != 0
    assert models._ctc_text(logits, mask, vocab) == "ताप ताप आहे"
    with pytest.raises(models.ModelUnavailable, match="mask"):
        models._ctc_text(logits, mask[:-1], vocab)


def wav(seconds=0.2, hz=440, rate=RATE, channels=1):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setparams((channels, 2, rate, 0, "NONE", "NONE"))
        samples = np.sin(2 * np.pi * hz * np.arange(int(rate * seconds)) / rate)
        out.writeframes((samples * 4000).astype("<i2").repeat(channels).tobytes())
    return buffer.getvalue()


@pytest.fixture
def real(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "demo_mode", False)
    monkeypatch.setattr(settings, "device", "cpu")
    monkeypatch.setattr(settings, "whisper_model", models.WHISPER[0])
    monkeypatch.setattr(settings, "indic_model", models.INDIC[0])


@pytest.mark.parametrize("payload, message", [
    (b"", "Empty"),
    (wav(0), "Empty"),
    (wav(hz=0), "Silent"),
    (b"invalid codec", "Unsupported"),
    (wav(30.1), "exceeds"),
], ids=["empty", "zero-frames", "silence", "unsupported", "long"])
def test_reject_invalid_input(tmp_path, payload, message):
    path = tmp_path / "clip.wav"
    path.write_bytes(payload)
    with pytest.raises(AudioError, match=message):
        decode(path)


def test_decode_stereo_resample_and_boundary(tmp_path):
    path = tmp_path / "stereo.wav"
    path.write_bytes(wav(30, rate=8000, channels=2))
    audio = decode(path)
    assert audio.shape == (30 * RATE,)
    assert audio.dtype == np.float32


def test_invalid_wav_codec(tmp_path):
    path = tmp_path / "unknown.wav"
    payload = bytearray(wav())
    payload[20:22] = b"\xff\x7f"  # Unknown WAVE format tag
    path.write_bytes(payload)
    with pytest.raises(AudioError, match="Unsupported"):
        decode(path)


def test_real_api_refuses_invalid_and_blocked_inputs(real, monkeypatch):
    monkeypatch.setattr(models, "REVIEWED_INDIC_REVISIONS", frozenset())
    with signed_client(main.app) as client:
        for payload, expected, message in [(wav(hz=0), 422, "Silent"), (wav(), 503, "review")]:
            cid = client.post("/consultations", json={"title": "Fictional check"}).json()["id"]
            base = f"/consultations/{cid}"
            upload = client.post(base + "/clips?speaker_role=doctor", headers={"X-Revision": "0"},
                                 files={"audio": ("check.wav", payload, "audio/wav")})
            if expected == 422:
                assert upload.status_code == 422 and "silent" in upload.json()["detail"]
                assert client.get(base+"/clips").json() == []
                continue
            assert upload.is_success
            response = client.post(base + "/process", headers={"X-Revision": str(client.get(base + "/notes").json()["revision"])})
            assert response.status_code == expected and message in response.json()["detail"]
            assert client.get(base + "/transcripts").json() == []


def test_model_error_does_not_expose_exception_detail(real, monkeypatch):
    class Broken:
        def transcribe(self, audio):
            raise RuntimeError("private test detail")

    monkeypatch.setattr(models, "load_model", lambda _: Broken())
    with pytest.raises(models.ModelUnavailable, match="whisper: inference failed") as exc:
        models.infer("whisper", np.zeros(16))
    assert "private test detail" not in str(exc.value)


def test_refuse_demo_and_unreviewed_code(tmp_path, real, monkeypatch):
    monkeypatch.setattr(models, "REVIEWED_INDIC_REVISIONS", frozenset())
    with pytest.raises(models.ModelUnavailable, match="review"):
        models.IndicConformerAdapter()
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    assert smoke.run([tmp_path / "missing.wav"]) == 2


def test_cli_isolation_and_duplicate_detection(tmp_path, monkeypatch, real, capsys):
    files = [tmp_path / "one.wav", tmp_path / "two.wav"]
    for path, frequency in zip(files, [440, 880]):
        path.write_bytes(wav(hz=frequency))

    def simulated(name, pcm):
        if name == "whisper":
            raise models.ModelUnavailable("Simulated load failure")
        return "constant simulated output", 1.0

    monkeypatch.setattr(smoke, "infer", simulated)
    assert smoke.run(files) == 1
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(rows) == 4 and all(row["is_demo"] is False for row in rows)
    assert len({row["model_id"] for row in rows}) == 2
    assert all(len(row["revision"]) == 40 for row in rows)
    assert "Simulated" in rows[0]["error"]
    assert rows[1]["latency_ms"] == 1
    assert "Identical output" in rows[3]["error"]
    assert smoke.run([files[0], files[0]]) == 1
    assert "identical PCM" in capsys.readouterr().err


def test_real_api_preserves_previous_review_on_failure(real, monkeypatch):
    def simulated(name, pcm):
        assert pcm.shape == (3200,)
        return "मला ताप आहे", 1.0

    monkeypatch.setattr(main, "check_config", lambda name: None)
    monkeypatch.setattr(main, "infer", simulated)
    with signed_client(main.app) as client:
        assert client.get("/health").json()["demo_mode"] is False
        assert client.post("/demo/consultation").status_code == 409
        cid = client.post("/consultations", json={"title": "Test only"}).json()["id"]
        base = f"/consultations/{cid}"
        clip = client.post(base + "/clips?speaker_role=patient", headers={"X-Revision": "0"},
                           files={"audio": ("test.wav", wav(), "audio/wav")}).json()
        result = client.post(base + "/process", headers={"X-Revision": str(client.get(base + "/notes").json()["revision"])}).json()
        assert len(result["transcripts"]) == 2
        assert all(t["clip_id"] == clip["id"] and not t["is_demo"] for t in result["transcripts"])
        assert client.put(base + "/notes/review", json={"approved": True, "notes": result["notes"], "revision": result["revision"], "run_id": result["run_id"]}).is_success
        before = client.get(base + "/notes").json()

        def second_fails(name, pcm):
            if name == "indic_conformer":
                raise models.ModelUnavailable("Simulated second failure")
            return "different text", 1.0

        monkeypatch.setattr(main, "infer", second_fails)
        response = client.post(base + "/process", headers={"X-Revision": str(client.get(base + "/notes").json()["revision"])})
        assert response.status_code == 503 and "second failure" not in response.json()["detail"]
        assert client.get(base + "/transcripts").json() == result["transcripts"]
        assert client.get(base + "/notes").json() == before

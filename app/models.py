"""Pinned, lazy Marathi ASR. Health checks never execute checkpoint code."""
import hashlib
import json
from pathlib import Path
from threading import Lock
from time import perf_counter

import numpy as np

from .audio import RATE
from .config import get_settings

WHISPER = ("openai/whisper-small", "973afd24965f72e36ca33b3055d56a652f456b4d")
INDIC = ("ai4bharat/indic-conformer-600m-multilingual", "2a77d305038dfc502fd9464e7d028b90381976cb")
CHECKPOINTS = {"whisper": WHISPER, "indic_conformer": INDIC}
# Reviewed CTC assets only. The upstream Python loader ignores revision and
# local_files_only in its internal snapshot_download call, so never invoke it.
REVIEWED_INDIC_REVISIONS = frozenset({"2a77d305038dfc502fd9464e7d028b90381976cb"})


class ModelUnavailable(RuntimeError):
    pass


class TruncatedTranscript(ModelUnavailable):
    pass


def check_config(name):
    settings = get_settings()
    if settings.demo_mode:
        raise ModelUnavailable("Real inference requires MEDISCRIBE_DEMO_MODE=false.")
    configured = settings.whisper_model if name == "whisper" else settings.indic_model
    if configured != CHECKPOINTS[name][0]:
        raise ModelUnavailable(f"{name}: configured model does not match the pinned checkpoint.")
    if name == "indic_conformer" and INDIC[1] not in REVIEWED_INDIC_REVISIONS:
        raise ModelUnavailable(
            "IndicConformer blocked: this revision requires review."
        )


class WhisperAdapter:
    def __init__(self):
        check_config("whisper")
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor

        repo, revision = WHISPER
        self.processor = WhisperProcessor.from_pretrained(repo, revision=revision, local_files_only=True)
        self.model = WhisperForConditionalGeneration.from_pretrained(
            repo, revision=revision, local_files_only=True, use_safetensors=True
        ).to(get_settings().resolved_device).eval()
        self.torch = torch

    def transcribe(self, audio: np.ndarray) -> str:
        try:
            text = self._generate(audio)
            if not self._unexpected_script(text):
                return text
        except TruncatedTranscript:
            if audio.size <= 8 * RATE:
                raise
        return self._segment(audio, 0)

    @staticmethod
    def _unexpected_script(text):
        # Long Marathi turns should contain Devanagari. Allow short code switches.
        return len(text) >= 40 and not any("\u0900" <= c <= "\u097f" for c in text)

    def _segment(self, audio, offset):
        try:
            # Provide only the language name, never a symptom or reference text.
            prompt = self.processor.get_prompt_ids("मराठी", return_tensors="pt")
            text = self._generate(audio, no_repeat_ngram_size=5, prompt_ids=prompt.to(self.model.device))
            if not self._unexpected_script(text):
                return text
            if audio.size <= 8 * RATE:
                raise ModelUnavailable(f"Whisper returned no Marathi script at {offset / RATE:.2f}s.")
        except TruncatedTranscript:
            if audio.size <= 8 * RATE:
                raise
        # Retry only incomplete output. Split at the quietest 100 ms near
        # the midpoint, retaining every sample and the original clip offsets.
        width = RATE // 10
        start = audio.size // 2 - RATE
        frames = audio[start:start + 2 * RATE].reshape(-1, width)
        split = start + int(np.argmin(np.mean(frames ** 2, axis=1))) * width + width // 2
        parts = []
        for left, right in ((0, split), (split, audio.size)):
            chunk = audio[left:right]
            if np.max(np.abs(chunk)) < 1e-4:
                continue
            text = self._segment(chunk, offset + left)
            if not text:
                raise ModelUnavailable(f"Whisper returned no text at {(offset + left) / RATE:.2f}s.")
            parts.append(text)
        return " ".join(parts)

    def _generate(self, audio, **generation_options):
        inputs = self.processor(audio, sampling_rate=RATE, return_tensors="pt", return_attention_mask=True)
        with self.torch.inference_mode():
            # The default Whisper return strips EOS during segment assembly.
            ids = self.model.generate(
                inputs.input_features.to(self.model.device),
                attention_mask=inputs.attention_mask.to(self.model.device),
                language="mr", task="transcribe",
                return_timestamps=False, return_dict_in_generate=True,
                **generation_options,
            ).sequences
        if ids[0, -1].item() != self.model.generation_config.eos_token_id:
            raise TruncatedTranscript("Whisper output may be truncated. Use a shorter recording.")
        return self.processor.batch_decode(ids, skip_special_tokens=True)[0].strip()


def _ctc_text(logits, mask, vocab):
    # Select Marathi before argmax. Collapse repeats before removing blanks.
    if logits.shape[-1] != mask.size or mask.sum() != len(vocab) or len(vocab) != 257:
        raise ModelUnavailable("IndicConformer: unexpected Marathi vocabulary or mask.")
    tokens = np.argmax(logits[0][:, mask], axis=-1)
    pieces = [vocab[token] for i, token in enumerate(tokens)
              if token != 256 and (i == 0 or token != tokens[i - 1])]
    return "".join(pieces).replace("\u2581", " ").strip()


class IndicConformerAdapter:
    def __init__(self):
        check_config("indic_conformer")
        import torch
        import onnxruntime as ort
        from huggingface_hub import snapshot_download

        if get_settings().resolved_device != "cpu":
            raise ModelUnavailable("IndicConformer: use the Phase 2 CPU launcher.")
        root = snapshot_download(INDIC[0], revision=INDIC[1], local_files_only=True)
        assets = Path(root) / "assets"
        preprocessor = assets / "preprocessor.ts"
        if hashlib.sha256(preprocessor.read_bytes()).hexdigest() != (
            "57d5f9decd0185e1ae4c3e5ac7dbee1f7a3c25936c9e950db1faa81188693101"
        ):
            raise ModelUnavailable("IndicConformer: unexpected preprocessor file.")
        self.preprocessor = torch.jit.load(str(preprocessor), map_location="cpu").eval()
        self.mask = np.asarray(json.loads((assets / "language_masks.json").read_text("utf8"))["mr"], dtype=bool)
        self.vocab = json.loads((assets / "vocab.json").read_text("utf8"))["mr"]
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.encoder = ort.InferenceSession(str(assets / "encoder.onnx"), options, providers=["CPUExecutionProvider"])
        self.decoder = ort.InferenceSession(str(assets / "ctc_decoder.onnx"), options, providers=["CPUExecutionProvider"])
        self.torch = torch

    def transcribe(self, audio: np.ndarray) -> str:
        with self.torch.inference_mode():
            features, length = self.preprocessor(
                input_signal=self.torch.from_numpy(audio).unsqueeze(0),
                length=self.torch.tensor([audio.size]),
            )
        encoded, _ = self.encoder.run(["outputs", "encoded_lengths"], {
            "audio_signal": features.numpy(), "length": length.numpy(),
        })
        logits = self.decoder.run(["logprobs"], {"encoder_output": encoded})[0]
        return _ctc_text(logits, self.mask, self.vocab)


_loaded = {}
_load_lock = Lock()


def load_model(name):
    check_config(name)
    try:
        with _load_lock:
            if name not in _loaded:
                _loaded[name] = (WhisperAdapter if name == "whisper" else IndicConformerAdapter)()
            return _loaded[name]
    except ModelUnavailable:
        raise
    except Exception as exc:
        raise ModelUnavailable(
            f"{name}: cannot load pinned local checkpoint ({type(exc).__name__}). "
            "Check the model cache, dependencies and device."
        ) from None


def model_status(name):
    repo, revision = CHECKPOINTS[name]
    status = dict(model_id=repo, revision=revision, available=False)
    try:
        check_config(name)
    except ModelUnavailable as exc:
        return dict(status, reason=str(exc))
    return dict(status, available=True) if name in _loaded else dict(status, reason="not_probed")


def infer(name, audio):
    check_config(name)
    model = load_model(name)
    start = perf_counter()
    try:
        text = model.transcribe(audio)
    except ModelUnavailable:
        raise
    except Exception as exc:
        raise ModelUnavailable(f"{name}: inference failed ({type(exc).__name__}).") from None
    if not isinstance(text, str) or not text.strip():
        raise ModelUnavailable(f"{name}: empty or invalid transcript.")
    return text.strip(), round((perf_counter() - start) * 1000, 2)

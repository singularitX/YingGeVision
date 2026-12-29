"""Offline Teochew narration with the presenter's synthetic Mandarin voice."""

import hashlib
import importlib.util
import io
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = ROOT / "cache/achui/voicefix/fp16"
REFERENCE = ROOT / "static/human/voice/zh/prop_chui.mp3"
VOICE = "CSY-Teochew-TTS-Edge-st+SeedVC2-Xiaoxiao-v1"
RATE = 22050
# moonbox-dev/Seed-VC-v2-ONNX, dc7f5b75ad555dfa5a9428e62f995bbef926aa08
HASHES = {
    "campplus.onnx": "efb8605c69a2053b17a8c811b980f381565f9577604f7df29bdf4c9a8b0c9359",
    "content.onnx": "3d97f097f695161888b0c94f3b6a5d73f14a022912a9d5099131585572eefead",
    "estimator.onnx": "ba218be8d52a153313240587bebf57c72cef060cc3592675cadf7c26fbddc0d8",
    "regulator.onnx": "5f433f2e28e5b1482715b5d14dbc76df799e30672581feca73bf9863edbd5cbf",
    "vocoder.onnx": "aad87ed5b37bef6879d976df175cfd5985774713a8dea4c1c14ebc78fde36f6a",
    "mel_basis.npy": "25597c053ff4b281f7ba2fa913adb777b4d092948647ef177eb9c93d34000360",
    "pipeline.py": "3f51cf2412b74bf0992f8f2d4fea70f128aa90a9908d565bd122a05710c05acb",
}


@lru_cache(maxsize=1)
def converter():
    for name, digest in HASHES.items():
        f = WEIGHTS / name
        if not f.is_file():
            raise FileNotFoundError(f"重制潮汕话女声需要 {f}，详见 docs/数字人方案.md")
        with f.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"音色模型文件校验失败 {f}")
    spec = importlib.util.spec_from_file_location("seedvc2", WEIGHTS / "pipeline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SeedVC2(WEIGHTS, provider="cpu")


def finish(source, converted):
    """Align energy envelopes, preserve sample count, and match the original RMS."""
    if (
        abs(len(source) - len(converted)) >= 256
        or not np.isfinite(converted).all()
        or np.std(converted) < 0.005
    ):
        raise ValueError("音色转换异常，未替换原讲解")

    def energy(wav):
        return np.sqrt(np.mean(wav[: len(wav) // 110 * 110].reshape(-1, 110) ** 2, axis=1))

    # Limit correction to +/-20 ms. Do not stretch the tonal contour.
    src, dst = energy(source), energy(converted)
    correlations = np.correlate(dst, src, "full")
    lag = np.argmax(correlations[len(src) - 5 : len(src) + 4]) - 4
    start = 1024 + int(lag) * 110
    audio = np.pad(converted, (1024, 1024))[start : start + len(source)]
    audio = audio - np.mean(audio)
    audio *= min(0.94 / np.max(np.abs(audio)), np.std(source) / np.std(audio))
    audio[:220] *= np.linspace(0, 1, 220)
    audio[-220:] *= np.linspace(1, 0, 220)
    # Write to a seekable file so the MP3 encoder records its priming delay.
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "track.mp3"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "f32le",
                "-ar",
                str(RATE),
                "-ac",
                "1",
                "-i",
                "pipe:0",
                "-b:a",
                "112k",
                str(dest),
            ],
            input=audio.astype("<f4").tobytes(),
            check=True,
        )
        return dest.read_bytes()


def narrate(mp3):
    source, rate = sf.read(io.BytesIO(mp3), dtype="float32")
    if rate != RATE or source.ndim != 1:
        raise ValueError("潮汕话音源须为 22050 Hz 单声道")
    ref, sr = sf.read(REFERENCE, dtype="float32")
    converted, _ = converter()(source, rate, ref[: int(sr * 7.05)], sr, steps=16, seed=0)
    return finish(source, converted)

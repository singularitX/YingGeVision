import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as rt
from scipy import signal
from scipy.spatial.distance import cdist

root = Path(__file__).resolve().parents[2]
work = root / "cache" / "achui"
base = root / "static/human"
fps = 20


def model(name):
    opt = rt.SessionOptions()
    opt.intra_op_num_threads = 5
    return rt.InferenceSession(str(work / (name + ".onnx")), opt, providers=["CPUExecutionProvider"])


def mels(path):
    a = np.frombuffer(
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ar", "16000", "-ac", "1", "-f", "f32le", "pipe:1"],
            capture_output=True,
            check=True,
        ).stdout,
        dtype="<f4",
    )
    aa = signal.lfilter([1, -0.97], [1], a)

    def mel(f):
        return f / (200 / 3) if f < 1000 else 15 + np.log(f / 1000) / np.log(6.4) * 27

    m = np.linspace(mel(55), mel(7600), 82)
    f = np.where(m < 15, m * (200 / 3), 1000 * np.exp((m - 15) * np.log(6.4) / 27))
    step = f[1:] - f[:-1]
    d = f[:, None] - np.arange(401)[None, :] * 20
    bank = (
        np.maximum(0, np.minimum(-d[:-2] / step[:-1, None], d[2:] / step[1:, None]))
        * (2 / (f[2:] - f[:-2]))[:, None]
    )
    _, times, s = signal.stft(aa, 16000, nperseg=800, noverlap=600, boundary="even")
    spec = np.clip(1.6 * np.log10(np.maximum(1e-5, bank @ np.abs(s * 400))) + 2.4, -4, 4)
    mel = np.pad(spec, ((0, 0), (0, 16)), constant_values=-4)
    return np.array([mel[:, i : i + 16] for i in range(0, len(times), 80 // fps)], np.float32)[:, None]


def run(wav, frames, acoustic):
    # Cropped speaker face from hairline to just below chin, BGR.
    small = np.array([cv2.resize(x, (96, 96), interpolation=cv2.INTER_AREA) for x in frames])
    batch = np.concatenate([small, small], axis=3)
    batch[:, 48:, :, :3] = 0
    raw = wav.run(None, {"source": acoustic, "target": batch.transpose(0, 3, 1, 2).astype("float32") / 255})[0]
    return np.uint8(raw.transpose(0, 2, 3, 1).clip(0, 1) * 255)


# Classify only the lip region (green channel). The 6x6 reference sheet contains
# cluster means of this speaker's Wav2Lip predictions, ordered by lower-lip position.
# Each mean was assigned a relaxed (0..6) or rounded (7..12) LivePortrait pose.
CODES = np.array(
    [
        [0, 0, 2, 1, 0, 0],
        [2, 2, 7, 2, 2, 2],
        [8, 2, 8, 3, 2, 9],
        [9, 2, 4, 3, 3, 3],
        [11, 4, 5, 12, 5, 6],
        [6, 4, 6, 4, 10, 3],
    ]
).ravel()


def classify(frames, levels):
    refs = cv2.imread(str(Path(__file__).with_name("mouth_codes.png")))
    refs = refs.reshape(6, 32, 6, 48, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 32, 48, 3)

    def features(a):
        return a[:, 7:28, 7:41, 1].astype("f").reshape(len(a), -1)

    ids = CODES[cdist(features(frames), features(refs)).argmin(axis=1)]
    # Allow anticipatory consonants, but close naturally in sentence breaks.
    envelope = np.array([int(ch, 16) for ch in levels])
    active = signal.convolve(envelope > 0, np.ones(6), mode="same")[::2] > 0
    return stabilize(ids[: len(active)], active[: len(ids)])


def stabilize(ids, active):
    """Reject 50 ms classification spikes while keeping closures and pauses aligned."""
    ids = np.where(active, ids, 0)

    def sustained(mask):
        # Require a neighbouring frame in the same state, without shifting the onset.
        padded = np.pad(mask, 1)
        return mask & (padded[:-2] | padded[2:])

    closed = sustained(ids == 0) | ~active
    opening = ids % 7
    # A lone zero in speech is often a missed prediction. Interpolate it before
    # smoothing the jaw, otherwise the teeth disappear and reappear in 100 ms.
    gaps = (ids == 0) & ~closed
    padded = np.pad(opening, 1)
    opening = np.where(gaps, (padded[:-2] + padded[2:]) * 0.5, opening)
    aperture = np.rint(signal.convolve(opening, [1, 4, 6, 4, 1], mode="same") / 16).astype(int)
    # Keep quiet frames closed. Extend isolated silence by one frame on the
    # quieter side, and remove isolated openings between two pauses.
    closed |= aperture == 0
    single = closed & ~sustained(closed)
    j = np.flatnonzero(single)
    left, right = np.maximum(j - 1, 0), np.minimum(j + 1, len(ids) - 1)
    closed[np.where(aperture[left] < aperture[right], left, right)] = True
    aperture[~sustained((aperture > 0) & ~closed)] = 0
    # A one-frame reversal of the quantized jaw position can expose the lower
    # teeth for just one frame. Preserve larger vowel peaks and true closures.
    for i in range(1, len(aperture) - 1):
        a, b, c = aperture[i - 1 : i + 2]
        if a and b and a == c and abs(a - b) == 1:
            aperture[i] = a
    # Limit jaw speed on both sides of a closure, without delaying the audio.
    for direction in (aperture, aperture[::-1]):
        for i in range(1, len(direction)):
            limit = 1 if direction[i - 1] == 0 else direction[i - 1] + 2
            direction[i] = min(direction[i], limit)
    # Round lips only on sustained predictions. Do not pulse between the two
    # sets of teeth for a single uncertain frame.
    rounded = signal.convolve((ids >= 7).astype(int), [1, 1, 1], mode="same") >= 2
    use_round = sustained(rounded & (aperture > 0))
    result = np.where(use_round, 7 + aperture.clip(0, 5), aperture)
    return "".join(format(x, "x") for x in result)


def save_track(path, frames):
    target = path.with_suffix(".json")
    data = json.loads(target.read_text(encoding="utf-8"))
    data["visemes"] = classify(frames, data["levels"])
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def build_track(path, model_session):
    face = cv2.imread(str(base / "achui.png"))[216:548, 427:705]
    features = mels(path)
    frames = []
    for i in range(0, len(features), 8):
        block = features[i : i + 8]
        pred = run(model_session, [face] * len(block), block)
        frames.append(pred[:, 50:82, 25:73].copy())
    save_track(path, np.concatenate(frames))


if __name__ == "__main__":
    session = None
    for path in sorted((base / "voice").glob("*/*.mp3")):
        target = path.with_suffix(".json")
        if (
            not json.loads(target.read_text(encoding="utf-8")).get("visemes")
            or target.stat().st_mtime < path.stat().st_mtime
        ):
            print(path, flush=True)
            if session is None:
                session = model("wav")
            build_track(path, session)

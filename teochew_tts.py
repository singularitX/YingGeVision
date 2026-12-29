"""本机 CSY Teochew TTS Edge 推理。模型文件见 models/teochew/NOTICE.md。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import onnxruntime as ort

MODEL = Path(__file__).resolve().parent / "models" / "teochew"


def read(name):
    return json.loads((MODEL / name).read_text(encoding="utf-8"))


def verify():
    for entry in read("manifest.json")["files"]:
        path = MODEL / entry["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"模型文件校验失败 {path.name}")


class Teochew:
    def __init__(self, accent="st"):
        verify()
        self.accent = read("tts_accent.json")["accents"][accent]["map"]
        self.g2p = read("tts_g2p.json")
        self.longest = max(map(len, self.g2p["words"]))
        self.ids = {s: i for i, s in enumerate(read("tts_symbols.json"))}
        self.meta = read("meta.json")
        self.rate = self.meta["sample_rate"]
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.mel, self.vocoder = [
            ort.InferenceSession(str(MODEL / name), options, providers=["CPUExecutionProvider"])
            for name in ("matcha_mel.onnx", "vocoder.onnx")
        ]

    def pengim(self, text):
        words = self.g2p["words"]
        out = []
        for part in re.findall(r"[\u3400-\u9fff]+|[，、。？！]", text):
            if part in "，、。？！":
                out.append({"，": ",", "、": ",", "。": ".", "？": "?", "！": "!"}[part])
                continue
            i = 0
            while i < len(part):
                for j in range(min(len(part), i + self.longest), i, -1):
                    word = part[i:j]
                    if word in words and len(words[word].split()) == len(word):
                        syllables = words[word].split()
                        break
                else:
                    word, syllables = part[i], [self.g2p["chars"][part[i]]]
                for char, syllable in zip(word, syllables):
                    out.append(self.accent.get(char, {}).get(syllable, syllable))
                i += len(word)
        return " ".join(out)

    def synthesize(self, text, speaker=0, blank=True):
        spelling = self.pengim(text)
        tokens = [self.ids[c] for c in spelling]
        if blank:
            x = np.zeros((1, 2 * len(tokens) + 1), dtype=np.int64)
            x[0, 1::2] = tokens
        else:
            x = np.array([tokens], dtype=np.int64)
        scales = [self.meta["temperature"], self.meta["default_length_scale"]]
        mel, length = self.mel.run(
            None,
            {
                "x": x,
                "x_lengths": np.array([x.shape[1]], np.int64),
                "scales": np.array(scales, np.float32),
                "spks": np.array([speaker], np.int64),
            },
        )
        wav = self.vocoder.run(None, {"mel": mel[:, :, : int(length[0])]})[0].reshape(-1)
        if not np.isfinite(wav).all() or np.max(np.abs(wav)) < 0.005:
            raise ValueError("合成结果无效")
        return wav

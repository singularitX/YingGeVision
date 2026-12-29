"""离线打包阿槌语音。仅制作素材时联网，页面播放不调用合成服务。"""

import argparse
import asyncio
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import edge_tts
import numpy as np

from culture_engine import explain_script
from culture_kb import NODES
from tools.presenter import voice as presenter_voice

OUT = Path(__file__).resolve().parent / "static" / "human" / "voice"
VOICES = {
    "zh": "zh-CN-XiaoxiaoNeural",
    "dialect": presenter_voice.VOICE,
    "en": "en-US-EmmaMultilingualNeural",
}


def envelope(audio):
    """25 ms RMS，经分位数归一化，静音归零。"""
    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1"],
        input=audio,
        capture_output=True,
        check=True,
    ).stdout
    samples = np.frombuffer(pcm, dtype="<f4")
    blocks = np.pad(samples, (0, -len(samples) % 400)).reshape(-1, 400)
    rms = np.sqrt(np.mean(blocks**2, axis=1))
    peak = np.percentile(rms, 95)
    if not peak > 0:
        raise ValueError("未检测到有效语音")
    level = np.sqrt(np.clip((rms / peak - 0.035) / 0.965, 0, 1))
    return "".join(format(round(x * 15), "x") for x in level)


@lru_cache(maxsize=1)
def teochew():
    from teochew_tts import Teochew

    return Teochew("st")


def dialect_track(text):
    # 单句合成并按实际采样数标定字幕，段间留出停顿。
    model = teochew()
    rate = model.rate
    samples, words = [], []
    cursor = 0
    for part in re.findall(r"[^。！？]+[。！？]?", text):
        sound = model.synthesize(part)
        # 保留原版的潮汕话声调和停顿，整段合成后再转换为讲解员音色。
        pcm = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "f32le",
                "-ar",
                str(rate),
                "-i",
                "pipe:0",
                "-af",
                "asetrate=29000,aresample=22050,atempo=0.735",
                "-f",
                "f32le",
                "pipe:1",
            ],
            input=sound.astype("<f4").tobytes(),
            capture_output=True,
            check=True,
        ).stdout
        clip = np.frombuffer(pcm, "<f4").copy()
        clip[:220] *= np.linspace(0, 1, 220)
        clip[-220:] *= np.linspace(1, 0, 220)
        words.append([round(1000 * cursor / rate), round(1000 * len(clip) / rate), part])
        rest = np.zeros(round(0.28 * rate), dtype=np.float32)
        samples.extend([clip, rest])
        cursor += len(clip) + len(rest)
    audio = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "f32le",
            "-ar",
            str(rate),
            "-i",
            "pipe:0",
            "-b:a",
            "80k",
            "-f",
            "mp3",
            "pipe:1",
        ],
        input=np.concatenate(samples).tobytes(),
        capture_output=True,
        check=True,
    ).stdout
    return presenter_voice.narrate(audio), words


async def build(lang, node_id):
    text = explain_script(node_id, lang)["script"]["text"]
    path = OUT / lang / (node_id + ".mp3")
    track = path.with_suffix(".json")
    if track.exists() and path.exists():
        saved = json.loads(track.read_text(encoding="utf-8"))
        if saved.get("text") == text and saved.get("voice") == VOICES[lang]:
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    if lang == "dialect":
        audio, words = dialect_track(text)
    else:
        audio = bytearray()
        words = []
        voice = edge_tts.Communicate(text, VOICES[lang], rate="-5%", boundary="WordBoundary")
        async for chunk in voice.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append([round(chunk["offset"] / 10000), round(chunk["duration"] / 10000), chunk["text"]])
    if not words:
        raise ValueError("缺少字词时间")
    data = {"text": text, "voice": VOICES[lang], "words": words, "levels": envelope(audio)}
    path.write_bytes(audio)
    track.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(lang, node_id, len(audio), flush=True)


async def main(args):
    ids = [n["id"] for n in NODES]
    ids.insert(0, ids.pop(ids.index("prop_chui")))
    for lang in args.lang:
        for node in args.node or ids:
            for attempt in range(3):
                try:
                    await build(lang, node)
                    break
                except Exception as exc:
                    print(lang, node, str(exc)[:160], flush=True)
                    if attempt == 2:
                        raise
                    await asyncio.sleep(3 * (attempt + 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", nargs="+", choices=VOICES, default=list(VOICES))
    parser.add_argument("--node", nargs="+", choices=[n["id"] for n in NODES])
    asyncio.run(main(parser.parse_args()))

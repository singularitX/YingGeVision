# -*- coding: utf-8 -*-
"""英歌舞数字人讲解：神经语音 + 本机口型视频，可选 D-ID 接口。"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import cv2
import edge_tts
import numpy as np
import requests
import torch

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache" / "human"
PRESENTER = ROOT / "static" / "human" / "presenter.jpg"
CONFIG = ROOT / "digital_human.json"
CHECKPOINT = ROOT / "models" / "wav2lip" / "wav2lip_gan.pth"
WORK = Path(os.environ.get("LOCALAPPDATA", str(CACHE))) / "yingge_human"
CACHE.mkdir(parents=True, exist_ok=True)
WORK.mkdir(parents=True, exist_ok=True)


def _local_work_path():
    """为不支持非 ASCII 路径的 OpenCV 提供指向私有工作目录的别名。"""
    if os.name != "nt" or str(WORK).isascii():
        return WORK
    public = Path(os.environ.get("PUBLIC", ""))
    if not public.is_dir() or not str(public).isascii():
        raise RuntimeError("无法为口型视频创建兼容的临时路径")
    suffix = hashlib.sha256(str(WORK).encode("utf-8")).hexdigest()[:12]
    alias = public / f"yingge_human_{suffix}"
    if not alias.exists():
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(alias), str(WORK)],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    if not alias.is_dir() or alias.resolve() != WORK.resolve():
        raise RuntimeError("无法为口型视频创建兼容的临时路径")
    return alias


def _ensure_ffmpeg():
    for folder in (ROOT / "runtime" / "ffmpeg", ROOT.parent / "runtime" / "ffmpeg"):
        if (folder / "ffmpeg.exe").exists():
            os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
            return


_ensure_ffmpeg()

VOICES = {
    "zh": "zh-CN-YunxiNeural",
    "dialect": "zh-CN-YunxiNeural",
    "en": "en-US-GuyNeural",
}
SAPI_VOICES = {
    "zh": "Microsoft Huihui Desktop",
    "dialect": "Microsoft Huihui Desktop",
    "en": "Microsoft Zira Desktop",
}

_talk_lock = threading.Lock()
_lipsync = None


def load_config():
    if CONFIG.exists():
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"provider": "auto", "did_api_key": ""}


def _key(text, lang):
    return hashlib.md5(f"{lang}:{text}".encode("utf-8")).hexdigest()[:16]


async def _edge_tts(text, lang, path: Path):
    voice = VOICES.get(lang, VOICES["zh"])
    await edge_tts.Communicate(text, voice).save(str(path))


def _sapi_tts(text, lang, path: Path):
    txt = WORK / "sapi.txt"
    wav = WORK / "sapi.wav"
    txt.write_text(text, encoding="utf-8")
    voice = SAPI_VOICES.get(lang, SAPI_VOICES["zh"])
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SelectVoice('{voice}'); "
        f"$s.SetOutputToWaveFile('{wav}'); "
        f"$s.Speak([IO.File]::ReadAllText('{txt}', [Text.Encoding]::UTF8)); "
        "$s.Dispose();"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True)
    shutil.copyfile(wav, path)


def synthesize_audio(text, lang="zh"):
    audio_id = _key(text, lang)
    mp3 = CACHE / f"{audio_id}.mp3"
    wav = CACHE / f"{audio_id}.wav"
    if mp3.exists() and mp3.stat().st_size > 1000:
        audio_name = mp3.name
    elif wav.exists() and wav.stat().st_size > 1000:
        audio_name = wav.name
    else:
        try:
            asyncio.run(asyncio.wait_for(_edge_tts(text, lang, mp3), timeout=30))
            if not mp3.exists() or mp3.stat().st_size < 1000:
                raise RuntimeError("语音文件为空")
            audio_name = mp3.name
        except Exception:
            _sapi_tts(text, lang, wav)
            if not wav.exists() or wav.stat().st_size < 1000:
                raise RuntimeError("本机语音合成失败")
            audio_name = wav.name
    return {
        "audio_id": audio_id,
        "audio_name": audio_name,
        "audio_url": f"/api/culture/human/audio/{audio_name}",
        "presenter_url": "/static/human/presenter.jpg",
    }


def _audio_path(audio):
    return CACHE / audio["audio_name"]


def _cascade_path():
    src = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    dst = _local_work_path() / "haarcascade_frontalface_default.xml"
    if src.exists() and (not dst.exists() or dst.stat().st_size != src.stat().st_size):
        shutil.copyfile(src, dst)
    return dst if dst.exists() else src


def _detect_face_box(image_path: Path):
    img = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return [-1, -1, -1, -1]
    height, width = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = []
    try:
        cascade = cv2.CascadeClassifier(str(_cascade_path()))
        if not cascade.empty():
            faces = cascade.detectMultiScale(gray, 1.1, 5)
    except Exception:
        faces = []
    if len(faces) == 0:
        x, y, fw, fh = int(width * 0.23), int(height * 0.16), int(width * 0.48), int(height * 0.36)
    else:
        x, y, fw, fh = max(faces, key=lambda item: item[2] * item[3])
    pad_x = int(fw * 0.04)
    pad_top = int(fh * 0.06)
    pad_bot = int(fh * 0.10)
    x1 = max(0, x - pad_x)
    x2 = min(width, x + fw + pad_x)
    y1 = max(0, y - pad_top)
    y2 = min(height, y + fh + pad_bot)
    return [int(y1), int(y2), int(x1), int(x2)]


def _load_wav2lip(model_name, device, checkpoint):
    from lipsync.models.wav2lip import Wav2Lip

    model = Wav2Lip()
    ckpt = torch.load(checkpoint, map_location=device, weights_only=False)
    state = ckpt["state_dict"] if isinstance(ckpt, dict) and "state_dict" in ckpt else ckpt
    state = {key.replace("module.", ""): value for key, value in state.items()}
    model.load_state_dict(state)
    return model.to(device).eval()


def _write_blended_frames(pred, frames, coords, out):
    pred_np = (pred.cpu().numpy().transpose(0, 2, 3, 1) * 255.0).astype(np.uint8)
    for patch, frame, coord in zip(pred_np, frames, coords):
        y1, y2, x1, x2 = coord
        roi = frame[y1:y2, x1:x2]
        resized = cv2.resize(patch, (x2 - x1, y2 - y1), interpolation=cv2.INTER_CUBIC)
        mask = np.zeros(roi.shape[:2], np.float32)
        center = ((x2 - x1) // 2, int((y2 - y1) * 0.70))
        axes = (max(8, int((x2 - x1) * 0.30)), max(8, int((y2 - y1) * 0.26)))
        cv2.ellipse(mask, center, axes, 0, 0, 360, 1.0, -1)
        mask = cv2.GaussianBlur(mask, (31, 31), 0)[..., None]
        blended = resized.astype(np.float32) * mask + roi.astype(np.float32) * (1.0 - mask)
        frame[y1:y2, x1:x2] = blended.astype(np.uint8)
        out.write(frame)


def _get_lipsync():
    global _lipsync
    if _lipsync is not None:
        return _lipsync
    if not CHECKPOINT.exists():
        raise FileNotFoundError("缺少数字人口型模型")
    import lipsync.lipsync as lipsync_mod
    from lipsync import LipSync

    lipsync_mod.load_model = _load_wav2lip
    LipSync._write_predicted_frames = staticmethod(_write_blended_frames)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    _lipsync = LipSync(
        model="wav2lip",
        checkpoint_path=str(CHECKPOINT),
        nosmooth=True,
        device=device,
        cache_dir=str(_local_work_path()),
        save_cache=False,
        wav2lip_batch_size=16,
        fps=25.0,
        ffmpeg_loglevel="error",
        box=_detect_face_box(PRESENTER),
    )
    return _lipsync


def create_local_talk(text, lang="zh"):
    audio = synthesize_audio(text, lang)
    video_path = CACHE / f"{audio['audio_id']}.mp4"
    if video_path.exists() and video_path.stat().st_size > 10000:
        return {**audio, "mode": "wav2lip", "video_url": f"/api/culture/human/video/{video_path.name}"}

    work = _local_work_path()
    face_path = work / "presenter.jpg"
    audio_path = work / f"speech{Path(audio['audio_name']).suffix}"
    out_path = work / f"{audio['audio_id']}.mp4"
    shutil.copyfile(PRESENTER, face_path)
    shutil.copyfile(_audio_path(audio), audio_path)

    with tempfile.TemporaryDirectory(prefix="lip_", dir=work) as temp_dir:
        lip = _get_lipsync()
        def create_temp_file(ext):
            fd, name = tempfile.mkstemp(suffix=f".{ext}", dir=temp_dir)
            os.close(fd)
            return name

        lip.create_temp_file = create_temp_file
        lip.sync(str(face_path), str(audio_path), str(out_path))
    if not out_path.exists() or out_path.stat().st_size < 10000:
        raise RuntimeError("数字人口型视频生成失败")
    shutil.copyfile(out_path, video_path)
    return {**audio, "mode": "wav2lip", "video_url": f"/api/culture/human/video/{video_path.name}"}


def _did_headers(api_key):
    token = api_key.strip()
    if not token.lower().startswith("basic "):
        token = "Basic " + token
    return {"Authorization": token, "Accept": "application/json"}


def create_did_talk(text, lang="zh"):
    cfg = load_config()
    api_key = (cfg.get("did_api_key") or "").strip()
    if not api_key:
        return None
    audio = synthesize_audio(text, lang)
    audio_path = _audio_path(audio)
    headers = _did_headers(api_key)
    mime = "audio/wav" if audio_path.suffix.lower() == ".wav" else "audio/mpeg"

    with PRESENTER.open("rb") as fh:
        img_resp = requests.post(
            "https://api.d-id.com/images",
            headers=headers,
            files={"image": ("presenter.jpg", fh, "image/jpeg")},
            timeout=60,
        )
    img_resp.raise_for_status()
    source_url = img_resp.json().get("url")
    if not source_url:
        raise RuntimeError("D-ID 未返回形象地址")

    with audio_path.open("rb") as fh:
        aud_resp = requests.post(
            "https://api.d-id.com/audios",
            headers=headers,
            files={"audio": (audio_path.name, fh, mime)},
            timeout=60,
        )
    aud_resp.raise_for_status()
    audio_url = aud_resp.json().get("url")
    if not audio_url:
        raise RuntimeError("D-ID 未返回语音地址")

    talk_resp = requests.post(
        "https://api.d-id.com/talks",
        headers={**headers, "Content-Type": "application/json"},
        json={
            "source_url": source_url,
            "script": {"type": "audio", "audio_url": audio_url},
            "config": {"stitch": True},
        },
        timeout=60,
    )
    talk_resp.raise_for_status()
    talk_id = talk_resp.json().get("id")
    if not talk_id:
        raise RuntimeError("D-ID 未返回任务编号")

    for _ in range(40):
        time.sleep(1.5)
        poll = requests.get(f"https://api.d-id.com/talks/{talk_id}", headers=headers, timeout=30)
        poll.raise_for_status()
        info = poll.json()
        status = info.get("status")
        if status == "done":
            result_url = info.get("result_url")
            video_path = CACHE / f"{audio['audio_id']}.mp4"
            video = requests.get(result_url, timeout=60)
            video.raise_for_status()
            video_path.write_bytes(video.content)
            return {
                **audio,
                "mode": "did",
                "video_url": f"/api/culture/human/video/{audio['audio_id']}.mp4",
            }
        if status in {"error", "rejected"}:
            raise RuntimeError(info.get("error", {}).get("description") or "D-ID 生成失败")
    raise RuntimeError("D-ID 生成超时")


def speak(text, lang="zh"):
    # 语音回退和口型库使用固定文件名，合成、复制输入和读取结果必须串行。
    with _talk_lock:
        return _speak(text, lang)


def _speak(text, lang):
    cfg = load_config()
    if (cfg.get("did_api_key") or "").strip():
        try:
            video = create_did_talk(text, lang)
            if video:
                return {"ok": True, **video}
        except Exception as exc:
            local = create_local_talk(text, lang)
            local["warning"] = f"付费数字人接口暂不可用，已改用本机口型讲解：{exc}"
            return {"ok": True, **local}
    try:
        return {"ok": True, **create_local_talk(text, lang)}
    except Exception as exc:
        audio = synthesize_audio(text, lang)
        return {
            "ok": True,
            **audio,
            "mode": "local",
            "warning": f"口型视频暂不可用，已改用讲解员播报：{exc}",
        }

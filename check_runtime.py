"""双击安装与启动时共用的本地检查。只用标准库探测环境。"""
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FFMPEG = ROOT / "runtime" / "ffmpeg" / "ffmpeg.exe"


def interpreter():
    if sys.version_info[:2] != (3, 12) or sys.maxsize <= 2**32:
        raise SystemExit("需要 Python 3.12 64 位，当前为 " + sys.version.split()[0]
                         + (" 64 位" if sys.maxsize > 2**32 else " 32 位"))


def runnable(path):
    try:
        return subprocess.run([str(path), "-version"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def install_ffmpeg():
    if not FFMPEG.exists():
        import imageio_ffmpeg
        source = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if not runnable(source):
            raise SystemExit("依赖中的 FFmpeg 不可用，请检查 imageio-ffmpeg。")
        FFMPEG.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, FFMPEG)
    if not runnable(FFMPEG):
        raise SystemExit("项目内 FFmpeg 无法运行。请备份并检查 runtime\\ffmpeg\\ffmpeg.exe 后重试。")
    print("项目内 FFmpeg 可用。")


def check_start():
    required = ["cv2", "flask", "numpy", "torch", "ultralytics", "requests", "edge_tts", "onnxruntime", "scipy"]
    missing = [m for m in required if not importlib.util.find_spec(m)]
    if missing:
        raise SystemExit("缺少运行依赖 " + "、".join(missing) + "，请双击 安装依赖.bat。")
    pose = ROOT / "models" / "yolo26l-pose.pt"
    if not pose.is_file() or pose.stat().st_size < 1_000_000:
        raise SystemExit("缺少有效姿态模型，请恢复 models/yolo26l-pose.pt。")
    for name in ("models/yoloe-26s-seg.pt", "models/person-robot.npy", "models/rtmpose-t-body7.onnx",
                 "subject_detection.py", "models/yolo26n-reid.onnx", "person_reid.py", "index.html", "culture.html", "app.py", "static/common.js", "static/site.css",
                 "static/lesson.js", "static/lesson.css", "static/culture.js", "static/culture.css"):
        if not (ROOT / name).is_file():
            raise SystemExit("缺少网站文件 " + name + "，请从备份恢复。")
    if not any(runnable(p) for p in (FFMPEG, ROOT.parent / "runtime/ffmpeg/ffmpeg.exe", "ffmpeg")):
        print("未找到可用 FFmpeg，请运行 安装依赖.bat 恢复数字人口型。")
    for name in ("models/wav2lip/wav2lip_gan.pth", "static/human/presenter.jpg"):
        if not (ROOT / name).is_file():
            print("缺少数字人文件", name, "，口型讲解不可用。")
    if not all(importlib.util.find_spec(m) for m in ("lipsync", "librosa", "av", "face_alignment")):
        print("缺少口型依赖，请运行 安装依赖.bat。")


if __name__ == "__main__":
    interpreter()
    if "--ffmpeg" in sys.argv:
        install_ffmpeg()
    if "--start" in sys.argv:
        check_start()

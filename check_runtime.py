"""双击安装与启动时共用的本地检查。只用标准库探测环境。"""
import importlib.metadata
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


def install_specs():
    """CPU 与 GPU 包共用 onnxruntime 目录，安装时只选择其中一种。"""
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8-sig").splitlines()
    specs = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    try:
        importlib.metadata.version("onnxruntime-gpu")
    except importlib.metadata.PackageNotFoundError:
        return specs
    return [s.replace("onnxruntime==", "onnxruntime-gpu==", 1)
            if s.startswith("onnxruntime==") else s for s in specs]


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
                 "static/practice.js", "static/lesson.js", "static/lesson.css", "static/culture.js", "static/culture.css"):
        if not (ROOT / name).is_file():
            raise SystemExit("缺少网站文件 " + name + "，请从备份恢复。")
    for name in ("static/human/achui.png", "static/human/gestures.mp4", "static/human/motion.json",
                 "static/human/player.js", "static/human/speech.webp", "static/human/rest.webp",
                 "presenter_en.py", "presenter_teo.py"):
        if not (ROOT / name).is_file():
            raise SystemExit("缺少讲解文件 " + name + "，请从仓库恢复。")
    for lang in ("zh", "dialect", "en"):
        if not all((ROOT / "static/human/voice" / lang / ("yingge." + suffix)).is_file()
                   for suffix in ("json", "mp3")):
            print("缺少讲解素材，请恢复 static/human/voice/" + lang)


if __name__ == "__main__":
    interpreter()
    if "--install" in sys.argv:
        raise SystemExit(subprocess.call([sys.executable, "-m", "pip", "install", "--retries", "3",
                                        "--timeout", "45", *install_specs()]))
    if "--ffmpeg" in sys.argv:
        install_ffmpeg()
    if "--start" in sys.argv:
        check_start()

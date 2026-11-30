"""PyInstaller 打包脚本（跨 shell 稳定，避免 PowerShell 续行/转义问题）。"""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent

icon = str(root / "assets" / "app.ico")

args = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--windowed",
    "--name", "简播",
    "--icon", icon,
    "--add-data", str(root / "bin" / "mpv") + ";" + "bin/mpv",
    "--add-data", str(root / "bin" / "ffmpeg") + ";" + "bin/ffmpeg",
    "--add-data", str(root / "assets") + ";" + "assets",
    "--hidden-import", "mpv",
    "--exclude-module", "PySide6.QtWebEngineCore",
    "--exclude-module", "PySide6.QtWebEngineWidgets",
    "--exclude-module", "PySide6.QtWebEngineQuick",
    "--exclude-module", "PySide6.QtPdf",
    "--exclude-module", "PySide6.Qt3DCore",
    "--exclude-module", "PySide6.QtMultimedia",
    str(root / "launcher.py"),
]

print(" ".join(args))
subprocess.run(args, cwd=str(root), check=True)

# 打包后把许可声明、第三方声明与注册脚本复制到 exe 同级目录
# （PyInstaller onedir 的 --add-data 默认进 _internal，注册脚本需与 exe 同级，故在此后置拷贝）
dist_root = root / "dist" / "简播"
for fname in ("LICENSE", "THIRD_PARTY_NOTICES.md", "register-player.bat"):
    src = root / fname
    if src.exists():
        (dist_root / fname).write_bytes(src.read_bytes())

print("\n打包完成，输出目录：dist/简播")

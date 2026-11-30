"""
mpv 内核封装：基于 libmpv 动态库（进程内嵌入），通过 python-mpv 绑定控制。
画面嵌入到指定窗口句柄；退出时 terminate 内核，无外部子进程与后台残留。
"""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Signal


def resource_base_dir() -> Path:
    """返回资源根目录（兼容 PyInstaller onedir 打包后的 _internal 目录）。"""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).parent
        internal = exe_dir / "_internal"
        if internal.exists():
            return internal
        return exe_dir
    return Path(__file__).resolve().parent.parent


def _add_dll_dir_to_path():
    """在 import mpv 之前把 libmpv-2.dll 所在目录加入 PATH。"""
    dll_dir = str(resource_base_dir() / "bin" / "mpv")
    if os.path.isdir(dll_dir) and dll_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = dll_dir + os.pathsep + os.environ["PATH"]


_add_dll_dir_to_path()
import mpv  # noqa: E402  必须在 PATH 配置之后导入


class MpvPlayer(QObject):
    # ---- 对外信号（由 libmpv 事件线程抛出，Qt 自动队列到主线程） ----
    position_changed = Signal(float)      # 当前播放位置（秒）
    duration_changed = Signal(float)       # 总时长（秒）
    pause_changed = Signal(bool)            # 是否暂停
    volume_changed = Signal(int)             # 音量 0-100
    speed_changed = Signal(float)           # 倍速
    eof = Signal()                          # 播放结束
    error = Signal(str)                     # 错误信息
    media_loaded = Signal()                 # 新文件已加载（供刷新轨道/分辨率/进度）

    def __init__(self, wid: int, parent: QObject | None = None):
        super().__init__(parent)
        self._muted = False

        self.player = mpv.MPV(
            wid=str(wid),
            hwdec="auto-safe",          # 自动硬解，失败回退软解
            vo="gpu-next",              # 新一代 GPU 渲染
            volume=100,
            keep_open="yes",            # 播放结束停在结尾
            idle="yes",
            # 本地播放器：限制解复用预读缓存上限，避免高码率素材下预读无界增长
            demuxer_max_bytes="64MiB",
            demuxer_readahead_secs=8,
        )

        # 属性观察：值变化时回调，转发为 Qt 信号
        self.player.observe_property("time-pos", self._on_time_pos)
        self.player.observe_property("duration", self._on_duration)
        self.player.observe_property("pause", self._on_pause)
        self.player.observe_property("volume", self._on_volume)
        self.player.observe_property("speed", self._on_speed)

        # 播放结束事件（仅自然播完 EOF=0 视为结束；切换文件 ABORTED=2、退出 QUIT=3 不处理）
        @self.player.event_callback("end-file")
        def _on_end_file(event):
            data = getattr(event, "data", None)
            reason = getattr(data, "reason", None)
            if reason == 0:  # MPV_END_FILE_REASON_EOF
                self.eof.emit()

        # 文件加载完成：通知 UI 刷新音轨/字幕轨/分辨率，并应用记忆进度
        @self.player.event_callback("file-loaded")
        def _on_file_loaded(_event):
            self.media_loaded.emit()

    # ---------- 属性回调（libmpv 事件线程） ----------
    def _on_time_pos(self, _name, value):
        if isinstance(value, (int, float)):
            self.position_changed.emit(float(value))

    def _on_duration(self, _name, value):
        if isinstance(value, (int, float)):
            self.duration_changed.emit(float(value))

    def _on_pause(self, _name, value):
        self.pause_changed.emit(bool(value))

    def _on_volume(self, _name, value):
        if isinstance(value, (int, float)):
            self.volume_changed.emit(int(round(float(value))))

    def _on_speed(self, _name, value):
        if isinstance(value, (int, float)):
            self.speed_changed.emit(float(value))

    # ---------- 播放控制 ----------
    @property
    def current_filename(self):
        """当前加载文件的文件名/路径，读取失败返回 None。"""
        try:
            return self.player.filename
        except Exception:
            return None

    def load_file(self, path: str):
        """加载并播放本地视频文件。"""
        self.player.loadfile(os.path.abspath(path))

    def toggle_pause(self):
        self.player.command("cycle", "pause")

    def play(self):
        self.player.pause = False

    def pause(self):
        self.player.pause = True

    def seek(self, seconds: float, mode: str = "absolute"):
        """mode: absolute（绝对位置） / relative（相对偏移）"""
        self.player.command("seek", seconds, mode)

    def set_volume(self, vol: int):
        vol = max(0, min(100, int(vol)))
        self.player.volume = vol

    def toggle_mute(self):
        self._muted = not self._muted
        self.player.mute = self._muted

    # ---------- 字幕 ----------
    def add_subtitle(self, path: str):
        """加载外挂字幕文件（srt/ass/ssa 等）并立即显示。"""
        abs_path = os.path.abspath(path)
        self.player.command("sub-add", abs_path)
        self.player.sub_visibility = True

    def toggle_subtitle(self):
        """字幕显示 / 隐藏切换。"""
        try:
            self.player.sub_visibility = not bool(self.player.sub_visibility)
        except Exception:
            pass

    # ---------- 倍速 ----------
    def set_speed(self, rate: float):
        rate = max(0.25, min(4.0, float(rate)))
        self.player.speed = rate

    # ---------- 轨道（音轨 / 字幕轨） ----------
    def list_tracks(self, ttype: str) -> list[dict]:
        """返回指定类型轨道列表，ttype: 'audio' / 'sub'。"""
        try:
            return [t for t in self.player.track_list if t.get("type") == ttype]
        except Exception:
            return []

    def select_track(self, track_id):
        """选中指定轨道（id 为 mpv track id）。"""
        try:
            self.player.command("select-track", track_id)
        except Exception:
            pass

    def disable_track(self, ttype: str):
        """禁用指定类型全部轨道（audio / sub）。"""
        try:
            self.player.command("select-track", "off", ttype)
        except Exception:
            pass

    # ---------- 循环模式 ----------
    def set_loop_mode(self, mode: str):
        """mode: none（不循环）/ list（列表循环）/ single（单曲循环）。"""
        try:
            if mode == "single":
                self.player.loop = "inf"
                self.player.loop_playlist = "no"
            elif mode == "list":
                self.player.loop = "no"
                self.player.loop_playlist = "yes"
            else:
                self.player.loop = "no"
                self.player.loop_playlist = "no"
        except Exception:
            pass

    # ---------- A-B 循环 ----------
    def get_ab_loop(self) -> tuple[float, float]:
        try:
            return float(self.player.ab_loop_a), float(self.player.ab_loop_b)
        except Exception:
            return -1.0, -1.0

    def set_ab_loop_a(self, pos: float):
        try:
            self.player.ab_loop_a = float(pos)
        except Exception:
            pass

    def set_ab_loop_b(self, pos: float):
        try:
            self.player.ab_loop_b = float(pos)
        except Exception:
            pass

    def clear_ab_loop(self):
        try:
            self.player.ab_loop_a = -1
            self.player.ab_loop_b = -1
        except Exception:
            pass

    # ---------- 逐帧 ----------
    def frame_step(self, forward: bool = True):
        try:
            if forward:
                self.player.command("frame-step", 1)
            else:
                # frame-back-step 不接受数量参数
                self.player.command("frame-back-step")
        except Exception:
            pass

    # ---------- 截图 ----------
    def screenshot(self, directory: str):
        """保存当前视频帧到指定目录，返回生成的文件路径；失败返回 None。
        注：该 mpv 版本模板不支持时间占位符，命名用 文件名_帧序号，后续由 UI 重命名加时间戳。"""
        try:
            os.makedirs(directory, exist_ok=True)
            self.player.screenshot_directory = directory
            self.player.screenshot_template = "%F_%n"
            before = set(os.listdir(directory))
            self.player.command("screenshot", "video")
            import time
            for _ in range(20):
                time.sleep(0.1)
                after = set(os.listdir(directory))
                new = after - before
                if new:
                    return os.path.join(directory, sorted(new)[-1])
            return None
        except Exception:
            return None

    # ---------- 画面 ----------
    def set_aspect(self, ratio: str):
        """ratio: 'no'（跟随视频）/ '16:9' / '4:3' 等。"""
        try:
            if ratio == "no":
                self.player.video_aspect_override = -2  # 默认：跟随视频原始比例
            else:
                self.player.video_aspect_override = ratio
        except Exception:
            pass

    def rotate_video(self, deg: int):
        """旋转角度，顺时针，0/90/180/270。"""
        try:
            self.player.video_rotate = int(deg)
        except Exception:
            pass

    # ---------- 字幕样式 ----------
    def set_sub_scale(self, scale: float):
        try:
            self.player.sub_scale = float(scale)
        except Exception:
            pass

    def set_sub_pos(self, pos: int):
        """字幕垂直位置 0（顶）~100（底）。"""
        try:
            self.player.sub_pos = int(max(0, min(100, pos)))
        except Exception:
            pass

    # ---------- 媒体信息 ----------
    def video_size(self) -> tuple[int, int]:
        try:
            return int(self.player.width or 0), int(self.player.height or 0)
        except Exception:
            return 0, 0

    def quit(self):
        """终止 libmpv 内核，释放解码与渲染资源。"""
        try:
            if getattr(self, "player", None) is not None:
                self.player.terminate()
        except Exception:
            pass
        self.player = None

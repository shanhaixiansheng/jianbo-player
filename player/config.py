"""
本地配置持久化：便携存储于程序目录下 data/config.json。
仅在退出 / 切歌 / 改动设置时读写，启动时一次性加载，不联网、不扫描媒体库，不影响启动速度。
"""
import json
import sys
from pathlib import Path

DEFAULTS = {
    "volume": 100,
    "speed": 1.0,
    "theme": "light",            # light / dark
    "loop_mode": "none",         # none / list / single
    "window": {"x": 100, "y": 80, "w": 1180, "h": 680},
    "recent": [],                # 最近打开的视频绝对路径（新的在前）
    "progress": {},              # {绝对路径: {"pos": 秒, "duration": 秒}}
}

MAX_RECENT = 15
MAX_PROGRESS = 200


def app_data_dir() -> Path:
    """配置所在目录（打包后为 exe 同级 data，开发期为项目根 data）。"""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
    else:
        base = Path(__file__).resolve().parent.parent
    d = base / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


class Config:
    def __init__(self):
        self._path = app_data_dir() / "config.json"
        self.data = self._load()

    def _load(self) -> dict:
        data = json.loads(json.dumps(DEFAULTS))  # 深拷贝默认值
        try:
            if self._path.exists():
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k, v in raw.items():
                        data[k] = v
        except Exception:
            # 配置损坏时回退默认，不影响启动
            pass
        return data

    def save(self):
        try:
            self._path.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    # ---------- 窗口 ----------
    def save_window(self, x: int, y: int, w: int, h: int):
        self.data["window"] = {"x": x, "y": y, "w": w, "h": h}
        self.save()

    # ---------- 最近打开 ----------
    def add_recent(self, path: str):
        import os
        ap = os.path.abspath(path)
        recent = [p for p in self.data.get("recent", []) if p != ap]
        recent.insert(0, ap)
        self.data["recent"] = recent[:MAX_RECENT]
        self.save()

    def recent_list(self) -> list[str]:
        return list(self.data.get("recent", []))

    # ---------- 播放进度 ----------
    def get_progress(self, path: str):
        import os
        return self.data.get("progress", {}).get(os.path.abspath(path))

    def save_progress(self, path: str, pos: float, duration: float):
        import os
        ap = os.path.abspath(path)
        # 已接近结尾（>=95%）不记忆，下次从头播
        if duration > 1 and pos >= duration * 0.95:
            self.clear_progress(path)
            return
        progress = self.data.get("progress", {})
        progress[ap] = {"pos": round(float(pos), 2), "duration": round(float(duration), 2)}
        # 限制条数，淘汰最旧
        if len(progress) > MAX_PROGRESS:
            for old in list(progress.keys())[: len(progress) - MAX_PROGRESS]:
                progress.pop(old, None)
        self.data["progress"] = progress
        self.save()

    def clear_progress(self, path: str):
        import os
        ap = os.path.abspath(path)
        if ap in self.data.get("progress", {}):
            self.data["progress"].pop(ap, None)
            self.save()

"""
配置管理 — 使用 JSON 持久化用户偏好。
文件路径放在用户目录下是为了避免安装目录权限问题。
"""

import json
import os
from pathlib import Path


_DEFAULT = {
    "export_path": str(Path.home() / "Documents"),
    "max_fps": 60,
    "trail_length": 80,
    "algorithm": "CSRT",
    "show_log_panel": True,
    "show_info_panel": True,
    "window_geometry": None,
    "window_state": None,
    "recent_files": [],
    "camera_index": 0,
}

_CONFIG_PATH = Path.home() / ".sumeng_tracker" / "config.json"


class Config:
    def __init__(self):
        self._data = dict(_DEFAULT)
        self._load()

    def _load(self):
        if _CONFIG_PATH.exists():
            try:
                with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                # 只合并已知键，防止旧版本字段污染
                for k in _DEFAULT:
                    if k in saved:
                        self._data[k] = saved[k]
            except (json.JSONDecodeError, OSError):
                pass  # 配置文件损坏时使用默认值，下次保存会覆盖

    def save(self):
        _CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value

    def add_recent_file(self, path: str):
        recent = self._data["recent_files"]
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        # 只保留最近 10 条
        self._data["recent_files"] = recent[:10]

    def __getitem__(self, key):
        return self._data[key]

    def __setitem__(self, key, value):
        self._data[key] = value


# 全局单例，各模块直接 import 使用
app_config = Config()

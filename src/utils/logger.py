"""
内部事件日志 — 记录跟踪过程中的关键事件到内存缓冲，供 UI 面板读取。
写文件是可选操作，不阻塞主线程。
"""

import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional


class LogEntry:
    __slots__ = ("timestamp", "level", "message")

    def __init__(self, level: str, message: str):
        self.timestamp = datetime.now()
        self.level = level
        self.message = message

    def formatted(self) -> str:
        t = self.timestamp.strftime("%H:%M:%S.%f")[:-3]
        return f"[{t}] [{self.level}] {self.message}"


class AppLogger:
    def __init__(self, max_entries: int = 2000):
        self._entries: List[LogEntry] = []
        self._max = max_entries
        self._lock = threading.Lock()
        self._listeners: List[Callable[[LogEntry], None]] = []
        self._file_path: Optional[Path] = None
        self._file_handle = None

    def add_listener(self, fn: Callable[[LogEntry], None]):
        self._listeners.append(fn)

    def remove_listener(self, fn: Callable[[LogEntry], None]):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _append(self, entry: LogEntry):
        with self._lock:
            self._entries.append(entry)
            if len(self._entries) > self._max:
                self._entries = self._entries[-self._max:]
            if self._file_handle:
                try:
                    self._file_handle.write(entry.formatted() + "\n")
                    self._file_handle.flush()
                except OSError:
                    pass
        for fn in self._listeners:
            try:
                fn(entry)
            except Exception:
                pass

    def info(self, msg: str):
        self._append(LogEntry("INFO", msg))

    def warn(self, msg: str):
        self._append(LogEntry("WARN", msg))

    def error(self, msg: str):
        self._append(LogEntry("ERROR", msg))

    def track(self, msg: str):
        """跟踪事件专用级别，与普通 info 区分便于过滤"""
        self._append(LogEntry("TRACK", msg))

    def get_all(self) -> List[LogEntry]:
        with self._lock:
            return list(self._entries)

    def clear(self):
        with self._lock:
            self._entries.clear()

    def enable_file_output(self, path: Path):
        self._file_path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._file_handle = open(path, "a", encoding="utf-8")

    def disable_file_output(self):
        if self._file_handle:
            self._file_handle.close()
            self._file_handle = None

    def export_to_file(self, path: Path):
        entries = self.get_all()
        with open(path, "w", encoding="utf-8") as f:
            for e in entries:
                f.write(e.formatted() + "\n")


logger = AppLogger()

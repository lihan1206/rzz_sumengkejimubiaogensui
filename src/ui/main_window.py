"""
主窗口 — 组装所有面板，管理视频播放线程和跟踪循环。
播放和跟踪在后台线程执行，通过信号推送帧数据到主线程渲染，
避免 GUI 线程阻塞导致界面卡顿。
"""

import os
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import numpy as np
from PyQt5.QtCore import (
    QThread, QTimer, Qt, pyqtSignal, QObject, QMutex, QMutexLocker,
)
from PyQt5.QtGui import QCloseEvent, QIcon, QKeySequence
from PyQt5.QtWidgets import (
    QAction, QApplication, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QMainWindow, QMessageBox, QSizePolicy, QSlider,
    QSplitter, QStatusBar, QToolBar, QVBoxLayout, QWidget,
    QProgressBar,
)

from core.frame_processor import draw_tracking_results, frame_to_qimage_data
from core.tracker_engine import TrackerEngine, ALGORITHM_MAP
from core.trajectory import TrackPoint
from core.video_source import (
    CameraSource, FileVideoSource, ImageSequenceSource,
    SingleImageSource, VideoSourceBase, detect_cameras,
)
from ui.canvas_widget import CanvasWidget
from ui.control_panel import ControlPanel
from ui.trajectory_panel import TrajectoryPanel
from ui.log_panel import LogPanel
from ui.dialogs.dialogs import AboutDialog, ExportDialog, SettingsDialog
from utils.config import app_config
from utils.exporter import (
    VideoExporter, export_screenshot, export_trajectory_csv,
    export_trajectory_image,
)
from utils.logger import logger, LogEntry


class FrameWorker(QObject):
    """后台帧读取与跟踪处理工作者，运行在独立线程中"""

    frame_ready = pyqtSignal(object, dict, int, float)  # frame, results, frame_no, fps
    source_ended = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._source: Optional[VideoSourceBase] = None
        self._engine: Optional[TrackerEngine] = None
        self._running = False
        self._paused = False
        self._speed = 1.0
        self._mutex = QMutex()
        self._step_once = False
        self._export_writer: Optional[VideoExporter] = None

    def set_source(self, source: VideoSourceBase):
        self._source = source

    def set_engine(self, engine: TrackerEngine):
        self._engine = engine

    def set_speed(self, speed: float):
        self._speed = speed

    def set_export_writer(self, writer: Optional[VideoExporter]):
        self._export_writer = writer

    def run(self):
        self._running = True
        self._paused = False

        if not self._source:
            self.error_occurred.emit("未设置视频源")
            return

        frame_interval = 1.0 / max(1, self._source.fps)
        last_time = time.perf_counter()
        fps_counter = 0
        fps_timer = time.perf_counter()
        current_fps = 0.0

        while self._running:
            with QMutexLocker(self._mutex):
                if self._paused and not self._step_once:
                    time.sleep(0.02)
                    continue
                step_flag = self._step_once
                self._step_once = False

            ok, frame = self._source.read()
            if not ok:
                if not self._source.is_live:
                    self.source_ended.emit()
                break

            # FPS 计算
            fps_counter += 1
            now = time.perf_counter()
            if now - fps_timer >= 0.5:
                current_fps = fps_counter / (now - fps_timer)
                fps_counter = 0
                fps_timer = now

            results = {}
            if self._engine:
                results = self._engine.update(frame)

            rendered = draw_tracking_results(
                frame, results,
                {tid: self._engine.trajectory_mgr.get(tid).trail_points
                 for tid in results if self._engine.trajectory_mgr.get(tid)},
            )

            if self._export_writer:
                try:
                    self._export_writer.write(rendered)
                except Exception:
                    pass

            self.frame_ready.emit(rendered, results, self._source.current_frame, current_fps)

            # 按速度控制帧率
            elapsed = time.perf_counter() - last_time
            target_interval = frame_interval / self._speed
            sleep_time = target_interval - elapsed
            if sleep_time > 0.001:
                time.sleep(sleep_time)
            last_time = time.perf_counter()

        self._running = False

    def pause(self):
        with QMutexLocker(self._mutex):
            self._paused = True

    def resume(self):
        with QMutexLocker(self._mutex):
            self._paused = False

    def step(self):
        with QMutexLocker(self._mutex):
            self._step_once = True

    def stop(self):
        self._running = False


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("溯盟科技目标跟随算法软件")
        self.setMinimumSize(1200, 700)

        self._source: Optional[VideoSourceBase] = None
        self._engine = TrackerEngine(
            app_config.get("algorithm", "CSRT"),
            app_config.get("trail_length", 80),
        )
        self._worker: Optional[FrameWorker] = None
        self._thread: Optional[QThread] = None
        self._current_frame: Optional[np.ndarray] = None
        self._adding_target = False
        self._reinit_target_id: Optional[int] = None
        self._export_writer: Optional[VideoExporter] = None
        self._is_exporting_video = False

        self._setup_logger_bridge()
        self._build_ui()
        self._build_menu()
        self._restore_geometry()

        logger.info("溯盟科技目标跟随算法软件 已启动")

    def _setup_logger_bridge(self):
        """把日志事件桥接到主线程，因为 QPlainTextEdit 不能在子线程操作"""
        # 用 QTimer 轮询日志队列比信号跨线程安全
        self._pending_logs = []
        logger.add_listener(self._on_log_entry)
        self._log_timer = QTimer()
        self._log_timer.setInterval(100)
        self._log_timer.timeout.connect(self._flush_logs)
        self._log_timer.start()

    def _on_log_entry(self, entry: LogEntry):
        self._pending_logs.append(entry)

    def _flush_logs(self):
        if not self._pending_logs:
            return
        batch = self._pending_logs[:]
        self._pending_logs.clear()
        for entry in batch:
            self._log_panel.append_entry(entry)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(6, 6, 6, 0)
        main_layout.setSpacing(6)

        # 工具栏
        self._build_toolbar()

        # 主内容区域（三栏）
        content = QSplitter(Qt.Horizontal)
        content.setChildrenCollapsible(False)
        content.setHandleWidth(4)

        self._control = ControlPanel()
        content.addWidget(self._control)

        self._canvas = CanvasWidget()
        content.addWidget(self._canvas)

        self._info_panel = TrajectoryPanel()
        content.addWidget(self._info_panel)

        content.setStretchFactor(0, 0)
        content.setStretchFactor(1, 1)
        content.setStretchFactor(2, 0)

        main_layout.addWidget(content, stretch=1)

        # 进度条
        progress_widget = QWidget()
        progress_widget.setFixedHeight(36)
        ph = QHBoxLayout(progress_widget)
        ph.setContentsMargins(8, 4, 8, 4)

        self._lbl_frame = QLabel("帧: 0 / 0")
        self._lbl_frame.setStyleSheet("color: #8B949E; font-size: 12px; min-width: 100px;")
        ph.addWidget(self._lbl_frame)

        self._progress = QSlider(Qt.Horizontal)
        self._progress.setRange(0, 0)
        self._progress.valueChanged.connect(self._on_seek)
        ph.addWidget(self._progress, stretch=1)

        main_layout.addWidget(progress_widget)

        # 日志面板
        self._log_panel = LogPanel()
        main_layout.addWidget(self._log_panel)

        # 状态栏
        self._status_bar = self.statusBar()
        self._status_bar.setStyleSheet(
            "QStatusBar { background: #161B22; border-top: 1px solid #21262D; }"
        )
        self._lbl_status = QLabel("就绪")
        self._lbl_fps_status = QLabel("FPS: —")
        self._lbl_algo_status = QLabel("算法: CSRT")
        self._lbl_frame_status = QLabel("帧: —")
        self._lbl_target_status = QLabel("目标: 0")

        for lbl in [self._lbl_status, self._lbl_fps_status,
                    self._lbl_algo_status, self._lbl_frame_status,
                    self._lbl_target_status]:
            lbl.setStyleSheet("color: #8B949E; padding: 0 12px;")
            self._status_bar.addPermanentWidget(lbl)

        self._connect_signals()

    def _build_toolbar(self):
        tb = QToolBar("主工具栏")
        tb.setMovable(False)
        tb.setStyleSheet(
            "QToolBar { background: #161B22; border-bottom: 1px solid #21262D; spacing: 4px; }"
        )
        self.addToolBar(tb)

        def act(text, tip, fn):
            a = QAction(text, self)
            a.setToolTip(tip)
            a.triggered.connect(fn)
            tb.addAction(a)
            return a

        act("打开视频", "打开本地视频文件", self._open_file)
        act("图像序列", "打开图像序列目录", self._open_image_seq)
        tb.addSeparator()
        act("▶ 播放", "开始播放", self._play)
        act("⏸ 暂停", "暂停播放", self._pause)
        act("■ 停止", "停止并重置", self._stop)
        tb.addSeparator()
        act("+ 框选目标", "在画面上拖拽选择跟踪目标", self._start_add_target)
        act("清除目标", "清除所有跟踪目标", self._clear_targets)
        tb.addSeparator()
        act("导出结果", "导出轨迹与视频", self._export_results)
        tb.addSeparator()
        act("设置", "打开系统设置", self._open_settings)

    def _build_menu(self):
        mb = self.menuBar()

        file_menu = mb.addMenu("文件(&F)")
        file_menu.addAction("打开视频文件(&O)", self._open_file, QKeySequence.Open)
        file_menu.addAction("打开图像序列(&S)", self._open_image_seq)
        file_menu.addAction("打开图像文件(&I)", self._open_image)
        file_menu.addSeparator()
        self._recent_menu = file_menu.addMenu("最近文件")
        self._update_recent_menu()
        file_menu.addSeparator()
        file_menu.addAction("退出(&Q)", self.close, QKeySequence.Quit)

        view_menu = mb.addMenu("视图(&V)")
        view_menu.addAction("日志面板", self._toggle_log_panel)
        view_menu.addAction("信息面板", self._toggle_info_panel)

        algo_menu = mb.addMenu("算法(&A)")
        for name in ALGORITHM_MAP:
            algo_menu.addAction(name, lambda n=name: self._set_algorithm(n))

        export_menu = mb.addMenu("导出(&E)")
        export_menu.addAction("导出结果(&R)", self._export_results)
        export_menu.addAction("录制视频(&V)", self._toggle_video_recording)
        export_menu.addAction("当前帧截图(&C)", self._screenshot, QKeySequence("Ctrl+Shift+S"))

        tools_menu = mb.addMenu("工具(&T)")
        tools_menu.addAction("检测可用摄像头", self._detect_cameras)
        tools_menu.addAction("清空日志", self._log_panel.clear)

        help_menu = mb.addMenu("帮助(&H)")
        help_menu.addAction("关于(&A)", self._show_about)

    def _connect_signals(self):
        self._canvas.roi_selected.connect(self._on_roi_selected)

        self._control.open_file_requested.connect(self._open_file)
        self._control.open_image_seq_requested.connect(self._open_image_seq)
        self._control.open_image_requested.connect(self._open_image)
        self._control.open_camera_requested.connect(self._open_camera)
        self._control.play_requested.connect(self._play)
        self._control.pause_requested.connect(self._pause)
        self._control.stop_requested.connect(self._stop)
        self._control.step_forward_requested.connect(self._step_forward)
        self._control.step_backward_requested.connect(self._step_backward)
        self._control.speed_changed.connect(self._set_speed)
        self._control.algorithm_changed.connect(self._set_algorithm)
        self._control.add_target_requested.connect(self._start_add_target)
        self._control.clear_targets_requested.connect(self._clear_targets)
        self._control.trail_length_changed.connect(self._set_trail_length)

        self._info_panel.remove_target.connect(self._remove_target)
        self._info_panel.reinit_target.connect(self._start_reinit_target)

    # ─── 视频源操作 ─────────────────────────────────────────────────

    def _open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开视频文件", app_config.get("export_path", ""),
            "视频文件 (*.mp4 *.avi *.mkv *.mov *.wmv *.flv);;所有文件 (*)"
        )
        if not path:
            return
        self._load_source(path, "file")
        app_config.add_recent_file(path)
        app_config.save()
        self._update_recent_menu()

    def _open_image_seq(self):
        directory = QFileDialog.getExistingDirectory(self, "选择图像序列目录")
        if not directory:
            return
        self._load_source(directory, "seq")

    def _open_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开图像", "",
            "图像文件 (*.jpg *.jpeg *.png *.bmp *.tiff);;所有文件 (*)"
        )
        if not path:
            return
        self._load_source(path, "image")

    def _open_camera(self, index: int):
        self._load_source(str(index), "camera")

    def _load_source(self, path: str, mode: str):
        self._stop()
        if self._source:
            self._source.release()
            self._source = None

        try:
            if mode == "file":
                self._source = FileVideoSource(path)
                name = Path(path).name
            elif mode == "seq":
                self._source = ImageSequenceSource(path)
                name = Path(path).name + " [图像序列]"
            elif mode == "image":
                self._source = SingleImageSource(path)
                name = Path(path).name + " [静态图像]"
            elif mode == "camera":
                idx = int(path)
                self._source = CameraSource(idx)
                name = f"摄像头 #{idx}"
            else:
                return
        except IOError as e:
            QMessageBox.critical(self, "打开失败", str(e))
            logger.error(f"打开源失败: {e}")
            return

        self._engine.clear_all_targets()
        self._info_panel.clear_targets()

        total = self._source.total_frames
        self._progress.setRange(0, max(0, total - 1))
        self._progress.setValue(0)
        self._lbl_frame.setText(f"帧: 0 / {total if total > 0 else '∞'}")

        self._canvas.enable_drawing(False)
        self.setWindowTitle(f"溯盟科技目标跟随算法软件 — {name}")
        self._lbl_status.setText(f"已加载: {name}")
        logger.info(f"已加载源: {name}，帧率: {self._source.fps:.1f} fps")

        # 显示第一帧
        ok, frame = self._source.read()
        if ok:
            self._current_frame = frame
            rgb, w, h = frame_to_qimage_data(frame)
            self._canvas.set_frame(rgb, w, h)
            self._source.seek(0)

    # ─── 播放控制 ────────────────────────────────────────────────────

    def _play(self):
        if not self._source:
            QMessageBox.information(self, "提示", "请先打开视频或摄像头")
            return

        if self._thread and self._thread.isRunning():
            if self._worker:
                self._worker.resume()
                self._control.set_playing(True)
                self._lbl_status.setText("播放中")
            return

        self._start_worker()
        self._control.set_playing(True)
        self._lbl_status.setText("播放中")

    def _start_worker(self):
        self._worker = FrameWorker()
        self._worker.set_source(self._source)
        self._worker.set_engine(self._engine)
        if self._export_writer:
            self._worker.set_export_writer(self._export_writer)

        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.frame_ready.connect(self._on_frame_ready)
        self._worker.source_ended.connect(self._on_source_ended)
        self._worker.error_occurred.connect(self._on_worker_error)
        self._thread.start()

    def _pause(self):
        if self._worker:
            self._worker.pause()
        self._control.set_playing(False)
        self._lbl_status.setText("已暂停")

    def _stop(self):
        if self._worker:
            self._worker.stop()
        if self._thread:
            self._thread.quit()
            self._thread.wait(3000)
        self._worker = None
        self._thread = None
        self._control.set_playing(False)
        self._lbl_status.setText("已停止")

        if self._source and not self._source.is_live:
            self._source.seek(0)
            ok, frame = self._source.read()
            if ok:
                self._current_frame = frame
                rgb, w, h = frame_to_qimage_data(frame)
                self._canvas.set_frame(rgb, w, h)
                self._source.seek(0)

    def _step_forward(self):
        if not self._source:
            return
        if self._thread and self._thread.isRunning():
            if self._worker:
                self._worker.step()
        else:
            ok, frame = self._source.read()
            if ok:
                self._current_frame = frame
                results = self._engine.update(frame)
                rendered = draw_tracking_results(
                    frame, results,
                    {tid: self._engine.trajectory_mgr.get(tid).trail_points
                     for tid in results if self._engine.trajectory_mgr.get(tid)},
                )
                rgb, w, h = frame_to_qimage_data(rendered)
                self._canvas.set_frame(rgb, w, h)

    def _step_backward(self):
        if not self._source or self._source.is_live:
            return
        cur = self._source.current_frame
        self._source.seek(max(0, cur - 2))
        ok, frame = self._source.read()
        if ok:
            self._current_frame = frame
            rgb, w, h = frame_to_qimage_data(frame)
            self._canvas.set_frame(rgb, w, h)

    def _set_speed(self, speed: float):
        if self._worker:
            self._worker.set_speed(speed)

    def _on_seek(self, value: int):
        if not self._source or self._source.is_live:
            return
        # 只在用户主动拖动时 seek（避免程序设置 value 时触发）
        if not self._progress.isSliderDown():
            return
        was_running = self._thread and self._thread.isRunning()
        if was_running:
            self._stop()
        self._source.seek(value)
        ok, frame = self._source.read()
        if ok:
            self._current_frame = frame
            rgb, w, h = frame_to_qimage_data(frame)
            self._canvas.set_frame(rgb, w, h)
        if was_running:
            self._play()

    # ─── 帧回调 ──────────────────────────────────────────────────────

    def _on_frame_ready(self, frame: np.ndarray, results: dict, frame_no: int, fps: float):
        self._current_frame = frame
        rgb, w, h = frame_to_qimage_data(frame)
        self._canvas.set_frame(rgb, w, h)

        # 更新进度条（非实时源）
        if self._source and not self._source.is_live:
            total = self._source.total_frames
            self._progress.blockSignals(True)
            self._progress.setValue(frame_no)
            self._progress.blockSignals(False)
            self._lbl_frame.setText(f"帧: {frame_no} / {total}")
        else:
            self._lbl_frame.setText(f"帧: {frame_no}")

        # 更新右侧面板
        algo = self._engine.algorithm_name
        count = self._engine.target_count
        self._info_panel.update_perf(fps, algo, frame_no, count)
        self._lbl_fps_status.setText(f"FPS: {fps:.1f}")
        self._lbl_frame_status.setText(f"帧: {frame_no}")
        self._lbl_target_status.setText(f"目标: {count}")

        # 更新目标状态（丢失标记）
        for tid, info in results.items():
            self._info_panel.update_target_status(tid, info.get("lost", False))

        # 更新选中目标的坐标信息（默认显示第一个目标）
        if results:
            first_tid = next(iter(results))
            info = results[first_tid]
            bbox = info.get("bbox")
            if bbox:
                x, y, w_b, h_b = bbox
                traj = self._engine.trajectory_mgr.get(first_tid)
                speed = traj.current_speed() if traj else 0
                dist = traj.total_distance() if traj else 0
                self._info_panel.update_coord_info(first_tid, x, y, w_b, h_b, speed, dist)

    def _on_source_ended(self):
        self._stop()
        self._lbl_status.setText("播放结束")
        logger.info("视频播放完毕")

    def _on_worker_error(self, msg: str):
        QMessageBox.critical(self, "错误", msg)
        self._stop()

    # ─── 目标管理 ────────────────────────────────────────────────────

    def _start_add_target(self):
        if self._source is None or self._current_frame is None:
            QMessageBox.information(self, "提示", "请先打开视频或摄像头")
            return
        if self._engine.target_count >= 8:
            QMessageBox.warning(self, "提示", "已达到最大目标数（8个）")
            return

        was_playing = self._thread and self._thread.isRunning()
        if was_playing:
            self._pause()

        self._adding_target = True
        self._reinit_target_id = None
        self._canvas.enable_drawing(True)
        self._lbl_status.setText("请在画面上拖拽选择目标区域")

    def _start_reinit_target(self, tid: int):
        if self._source is None:
            return
        was_playing = self._thread and self._thread.isRunning()
        if was_playing:
            self._pause()
        self._adding_target = False
        self._reinit_target_id = tid
        self._canvas.enable_drawing(True)
        self._lbl_status.setText(f"请为目标 #{tid} 重新选择区域")

    def _on_roi_selected(self, x: int, y: int, w: int, h: int):
        self._canvas.enable_drawing(False)

        if self._current_frame is None:
            self._lbl_status.setText("没有可用帧")
            return

        bbox = (x, y, w, h)

        if self._reinit_target_id is not None:
            ok = self._engine.reinit_target(self._reinit_target_id, self._current_frame, bbox)
            if not ok:
                QMessageBox.warning(self, "警告", "目标重新初始化失败，请选择更大的区域")
            self._reinit_target_id = None
        elif self._adding_target:
            tid = self._engine.add_target(self._current_frame, bbox)
            if tid:
                color = self._engine.get_target_color(tid)
                label = self._engine.get_target_label(tid)
                self._info_panel.add_target(tid, label, color)
            self._adding_target = False

        self._lbl_status.setText("目标已设置，点击播放开始跟踪")

    def _remove_target(self, tid: int):
        self._engine.remove_target(tid)
        self._info_panel.remove_target_item(tid)
        self._lbl_target_status.setText(f"目标: {self._engine.target_count}")

    def _clear_targets(self):
        self._engine.clear_all_targets()
        self._info_panel.clear_targets()
        self._lbl_target_status.setText("目标: 0")
        logger.info("所有目标已清除")

    # ─── 算法设置 ────────────────────────────────────────────────────

    def _set_algorithm(self, name: str):
        try:
            self._engine.set_algorithm(name)
            self._info_panel.clear_targets()
            self._lbl_algo_status.setText(f"算法: {name}")
            self._control.set_algorithm(name)
            app_config.set("algorithm", name)
            logger.info(f"切换算法: {name}")
        except ValueError as e:
            QMessageBox.warning(self, "算法错误", str(e))

    def _set_trail_length(self, length: int):
        self._engine.set_trail_length(length)
        app_config.set("trail_length", length)

    # ─── 导出功能 ────────────────────────────────────────────────────

    def _export_results(self):
        has_data = bool(self._engine.trajectory_mgr.target_ids)
        dlg = ExportDialog(has_data, self)
        if dlg.exec_() != dlg.Accepted:
            return

        out_dir = dlg.export_path
        if not out_dir:
            QMessageBox.warning(self, "导出", "请指定导出目录")
            return

        os.makedirs(out_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        success_items = []

        if dlg.export_csv and has_data:
            csv_path = os.path.join(out_dir, f"trajectory_{ts}.csv")
            if export_trajectory_csv(self._engine.trajectory_mgr.all_export_data(), csv_path):
                success_items.append("轨迹CSV")

        if dlg.export_screenshot and self._current_frame is not None:
            img_path = os.path.join(out_dir, f"screenshot_{ts}.png")
            if export_screenshot(self._current_frame, img_path):
                success_items.append("截图")

        if dlg.export_trail_image and has_data and self._current_frame is not None:
            trail_path = os.path.join(out_dir, f"trajectory_map_{ts}.png")
            colors = {tid: self._engine.get_target_color(tid)
                      for tid in self._engine.trajectory_mgr.target_ids}
            if export_trajectory_image(
                self._current_frame,
                self._engine.trajectory_mgr.all_export_data(),
                colors, trail_path
            ):
                success_items.append("轨迹图像")

        if dlg.export_log:
            log_path = os.path.join(out_dir, f"event_log_{ts}.txt")
            logger.export_to_file(Path(log_path))
            success_items.append("事件日志")

        if success_items:
            QMessageBox.information(
                self, "导出完成",
                f"已成功导出: {', '.join(success_items)}\n目录: {out_dir}"
            )
        else:
            QMessageBox.warning(self, "导出", "没有内容被导出")

    def _screenshot(self):
        if self._current_frame is None:
            QMessageBox.information(self, "提示", "没有可用帧")
            return
        out_dir = app_config.get("export_path", str(Path.home() / "Documents"))
        os.makedirs(out_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(out_dir, f"screenshot_{ts}.png")
        export_screenshot(self._current_frame, path)
        self._lbl_status.setText(f"截图已保存: {path}")

    def _toggle_video_recording(self):
        if self._is_exporting_video:
            if self._export_writer:
                self._export_writer.close()
                self._export_writer = None
            if self._worker:
                self._worker.set_export_writer(None)
            self._is_exporting_video = False
            self._lbl_status.setText("视频录制已停止")
            logger.info("视频录制结束")
        else:
            if not self._source:
                QMessageBox.information(self, "提示", "请先打开视频或摄像头")
                return
            out_dir = app_config.get("export_path", str(Path.home() / "Documents"))
            os.makedirs(out_dir, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(out_dir, f"tracked_{ts}.mp4")
            w, h = self._source.frame_size
            try:
                self._export_writer = VideoExporter(path, self._source.fps, (w, h))
                if self._worker:
                    self._worker.set_export_writer(self._export_writer)
                self._is_exporting_video = True
                self._lbl_status.setText(f"录制中: {path}")
                logger.info(f"开始录制视频: {path}")
            except IOError as e:
                QMessageBox.critical(self, "错误", str(e))

    # ─── 其他功能 ────────────────────────────────────────────────────

    def _detect_cameras(self):
        self._lbl_status.setText("正在检测摄像头...")
        QApplication.processEvents()
        cameras = detect_cameras()
        if cameras:
            msg = f"检测到 {len(cameras)} 个摄像头，索引: {', '.join(map(str, cameras))}"
        else:
            msg = "未检测到可用摄像头"
        QMessageBox.information(self, "摄像头检测", msg)
        self._lbl_status.setText(msg)

    def _toggle_log_panel(self):
        self._log_panel.setVisible(not self._log_panel.isVisible())

    def _toggle_info_panel(self):
        self._info_panel.setVisible(not self._info_panel.isVisible())

    def _open_settings(self):
        dlg = SettingsDialog(self)
        if dlg.exec_() == dlg.Accepted:
            self._engine.set_trail_length(app_config.get("trail_length", 80))

    def _show_about(self):
        AboutDialog(self).exec_()

    def _update_recent_menu(self):
        self._recent_menu.clear()
        recent = app_config.get("recent_files", [])
        if not recent:
            self._recent_menu.addAction("（无最近文件）").setEnabled(False)
            return
        for path in recent:
            name = Path(path).name
            action = self._recent_menu.addAction(name)
            action.setToolTip(path)
            action.triggered.connect(lambda checked, p=path: self._load_source(p, "file"))

    def _restore_geometry(self):
        geom = app_config.get("window_geometry")
        if geom:
            try:
                from PyQt5.QtCore import QByteArray
                self.restoreGeometry(QByteArray.fromHex(geom.encode()))
            except Exception:
                self.resize(1280, 800)
        else:
            self.resize(1280, 800)

    def closeEvent(self, event: QCloseEvent):
        self._stop()
        if self._export_writer:
            self._export_writer.close()
        if self._source:
            self._source.release()
        self._log_timer.stop()
        logger.remove_listener(self._on_log_entry)

        from PyQt5.QtCore import QByteArray
        app_config.set("window_geometry", bytes(self.saveGeometry().toHex()).decode())
        app_config.save()

        super().closeEvent(event)

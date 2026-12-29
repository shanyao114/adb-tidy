from __future__ import annotations

import datetime
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..core.adb import AdbClient
from ..core.formatting import format_bytes
from ..core.models import AdbDevice, ExecutionSummary, ScanReport, StorageItem
from ..core.process_manager import ProcessActionRequest, ProcessManager, export_report_markdown
from ..core.rules import get_user_rules_path, reload_rules
from ..core.storage_state import AppConfig, DeviceSnapshot
from .tabs.dashboard_tab import DashboardTab
from .tabs.process_tab import ProcessTab
from .tabs.recovery_tab import RecoveryTab
from .tabs.storage_tab import StorageTab
from .theme import DARK_PALETTE, LIGHT_PALETTE, build_stylesheet
from .widgets import ConnectionGuideDialog, SettingsDialog, WirelessConnectDialog
from .workers import (
    AdbDownloadWorker,
    AdbPullWorker,
    DeviceRefreshWorker,
    FullScanWorker,
    ProcessActionWorker,
    RollbackSnapshotWorker,
    StorageCleanupWorker,
    WirelessConnectWorker,
)


def resolve_app_icon() -> QIcon:
    candidates = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS) / "adb_tidy" / "assets"
        candidates.extend([base / "icon.png", base / "icon.svg", base / "icon.ico"])
    src_assets = Path(__file__).resolve().parents[1] / "assets"
    candidates.extend([src_assets / "icon.png", src_assets / "icon.svg", src_assets / "icon.ico"])
    for c in candidates:
        if c.is_file():
            return QIcon(str(c))
    return QIcon()


class MainWindow(QMainWindow):
    def __init__(self, auto_refresh: bool = True) -> None:
        super().__init__()
        self._config = AppConfig.load()
        self.setWindowTitle(f"{__app_name__} v{__version__} — 安卓无 Root 存储与进程清理工具")
        self.setWindowIcon(resolve_app_icon())
        self.resize(self._config.window_width, self._config.window_height)
        self.setMinimumSize(1120, 700)

        self.adb = AdbClient(custom_path=self._config.custom_adb_path or None)
        self._devices: list[AdbDevice] = []
        self._last_device_sig: list[tuple[str, str]] = []
        self._report: Optional[ScanReport] = None
        self._active_worker = None
        self._hotplug_worker = None
        self._is_dark = self._config.theme != "light"
        self._auto_refresh = auto_refresh

        self._build_ui()
        self._apply_theme()
        self._update_adb_status_ui()

        # Silent USB hotplug polling timer (runs ONLY when idle)
        self._hotplug_timer = QTimer(self)
        self._hotplug_timer.setInterval(3000)
        self._hotplug_timer.timeout.connect(self._poll_hotplug)

        if auto_refresh:
            QTimer.singleShot(250, self.refresh_devices)
            if self._config.auto_hotplug:
                self._hotplug_timer.start()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._hotplug_timer.stop()
        self._config.window_width = self.width()
        self._config.window_height = self.height()
        self._config.theme = "dark" if self._is_dark else "light"
        try:
            self._config.save()
        except Exception:
            pass
        super().closeEvent(event)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        root_lay = QHBoxLayout(root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # --- Left Navigation Sidebar ---
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(252)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(14, 18, 14, 16)
        sb_lay.setSpacing(6)

        brand_title = QLabel(f"✦  {__app_name__}")
        brand_title.setObjectName("AppTitle")
        brand_sub = QLabel(f"v{__version__} · 先扫描后操作 · 无 Root")
        brand_sub.setObjectName("AppSubtitle")
        sb_lay.addWidget(brand_title)
        sb_lay.addWidget(brand_sub)
        sb_lay.addSpacing(18)

        self._nav_buttons: list[QPushButton] = []
        nav_specs = [
            ("概览仪表盘", 0),
            ("存储扫描与清理", 1),
            ("后台进程与权限", 2),
            ("冻结恢复与日志", 3),
        ]
        for label, idx in nav_specs:
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self.switch_page(i))
            sb_lay.addWidget(btn)
            self._nav_buttons.append(btn)

        sb_lay.addStretch()

        # Sidebar bottom utility box
        self.adb_status_lbl = QLabel("正在检测 ADB...")
        self.adb_status_lbl.setObjectName("Muted")
        self.adb_status_lbl.setWordWrap(True)
        sb_lay.addWidget(self.adb_status_lbl)

        btn_pick_adb = QPushButton("指定本地 ADB 路径")
        btn_pick_adb.clicked.connect(self._pick_custom_adb)
        sb_lay.addWidget(btn_pick_adb)

        btn_settings = QPushButton("偏好设置与规则")
        btn_settings.clicked.connect(self._open_settings)
        sb_lay.addWidget(btn_settings)

        self.btn_theme = QPushButton("切换浅色主题")
        self.btn_theme.clicked.connect(self._toggle_theme)
        sb_lay.addWidget(self.btn_theme)

        root_lay.addWidget(sidebar)

        # --- Right Main Content Column ---
        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.setSpacing(0)

        # Top Device Action Bar
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(64)
        tb_lay = QHBoxLayout(topbar)
        tb_lay.setContentsMargins(20, 10, 20, 10)
        tb_lay.setSpacing(8)

        dev_lbl = QLabel("目标设备：")
        dev_lbl.setObjectName("Muted")
        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(280)
        self.device_combo.currentIndexChanged.connect(lambda _: self._on_device_selection_changed())
        self.btn_refresh = QPushButton("刷新设备")
        self.btn_refresh.clicked.connect(self.refresh_devices)

        self.btn_wireless = QPushButton("无线连接")
        self.btn_wireless.clicked.connect(self._open_wireless_dialog)

        self.btn_conn_help = QPushButton("连接排查")
        self.btn_conn_help.clicked.connect(lambda: self._show_connection_guide())

        self.btn_scan = QPushButton("开始全面只读扫描")
        self.btn_scan.setObjectName("PrimaryButton")
        self.btn_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_scan.clicked.connect(self.start_full_scan)

        tb_lay.addWidget(dev_lbl)
        tb_lay.addWidget(self.device_combo)
        tb_lay.addWidget(self.btn_refresh)
        tb_lay.addWidget(self.btn_wireless)
        tb_lay.addWidget(self.btn_conn_help)
        tb_lay.addStretch()
        tb_lay.addWidget(self.btn_scan)
        r_lay.addWidget(topbar)

        # Contextual USB Connection Troubleshooter Banner
        self.conn_banner = QFrame()
        self.conn_banner.setObjectName("BannerWarn")
        self.conn_banner.setVisible(False)
        cb_lay = QHBoxLayout(self.conn_banner)
        cb_lay.setContentsMargins(18, 10, 18, 10)
        cb_lay.setSpacing(10)
        self.conn_banner_lbl = QLabel("")
        self.conn_banner_lbl.setWordWrap(True)
        self.btn_conn_restart = QPushButton("重启 ADB 服务")
        self.btn_conn_restart.clicked.connect(self.restart_adb_and_refresh)
        self.btn_conn_guide = QPushButton("查看连接排查指南")
        self.btn_conn_guide.clicked.connect(lambda: self._show_connection_guide())
        cb_lay.addWidget(self.conn_banner_lbl, 1)
        cb_lay.addWidget(self.btn_conn_restart)
        cb_lay.addWidget(self.btn_conn_guide)
        r_lay.addWidget(self.conn_banner)

        # Missing-ADB Inline Helper Banner
        self.adb_banner = QFrame()
        self.adb_banner.setObjectName("BannerDanger")
        self.adb_banner.setVisible(False)
        ab_lay = QHBoxLayout(self.adb_banner)
        ab_lay.setContentsMargins(18, 10, 18, 10)
        ab_lbl = QLabel("未检测到 ADB 环境。点击右侧按钮可从 Google 官方仓库一键下载并内置 Platform-Tools（无需手动配置环境变量）。")
        ab_lbl.setWordWrap(True)
        self.btn_dl_adb = QPushButton("一键下载官方 ADB")
        self.btn_dl_adb.setObjectName("PrimaryButton")
        self.btn_dl_adb.clicked.connect(self._download_adb)
        ab_lay.addWidget(ab_lbl, 1)
        ab_lay.addWidget(self.btn_dl_adb)
        r_lay.addWidget(self.adb_banner)

        # Live Progress Banner with Cancel support
        self.progress_bar_frame = QFrame()
        self.progress_bar_frame.setObjectName("TopBar")
        self.progress_bar_frame.setVisible(False)
        pb_lay = QHBoxLayout(self.progress_bar_frame)
        pb_lay.setContentsMargins(20, 8, 20, 8)
        pb_lay.setSpacing(12)
        self.progress_lbl = QLabel("准备中...")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFixedWidth(240)
        self.btn_cancel_task = QPushButton("取消")
        self.btn_cancel_task.setVisible(False)
        self.btn_cancel_task.clicked.connect(self._cancel_active_task)
        pb_lay.addWidget(self.progress_lbl, 1)
        pb_lay.addWidget(self.progress_bar)
        pb_lay.addWidget(self.btn_cancel_task)
        r_lay.addWidget(self.progress_bar_frame)

        # Feedback Result Banner (dismissible)
        self.result_banner = QFrame()
        self.result_banner.setObjectName("BannerSafe")
        self.result_banner.setVisible(False)
        rb_lay = QHBoxLayout(self.result_banner)
        rb_lay.setContentsMargins(18, 10, 18, 10)
        self.result_lbl = QLabel("")
        self.result_lbl.setWordWrap(True)
        btn_close_res = QPushButton("关闭提示")
        btn_close_res.clicked.connect(lambda: self.result_banner.setVisible(False))
        rb_lay.addWidget(self.result_lbl, 1)
        rb_lay.addWidget(btn_close_res)
        r_lay.addWidget(self.result_banner)

        # Stacked Pages
        self.stack = QStackedWidget()
        self.dashboard_tab = DashboardTab()
        self.storage_tab = StorageTab()
        self.process_tab = ProcessTab()
        self.recovery_tab = RecoveryTab()

        self.dashboard_tab.navigate_requested.connect(self.switch_page)
        self.storage_tab.cleanup_requested.connect(self._run_storage_cleanup)
        self.storage_tab.open_app_info_requested.connect(self._open_app_info_on_device)
        self.storage_tab.backup_file_requested.connect(self._backup_remote_file)
        self.process_tab.actions_requested.connect(self._run_process_actions)
        self.process_tab.open_app_info_requested.connect(self._open_app_info_on_device)
        self.recovery_tab.restore_requested.connect(self._run_process_actions)
        self.recovery_tab.rollback_requested.connect(self._run_rollback_snapshot)
        self.recovery_tab.export_report_requested.connect(self._export_markdown_report)

        self.stack.addWidget(self.dashboard_tab)
        self.stack.addWidget(self.storage_tab)
        self.stack.addWidget(self.process_tab)
        self.stack.addWidget(self.recovery_tab)
        r_lay.addWidget(self.stack, 1)

        root_lay.addWidget(right, 1)
        self.switch_page(0)

    def _apply_theme(self) -> None:
        palette = DARK_PALETTE if self._is_dark else LIGHT_PALETTE
        self.setStyleSheet(build_stylesheet(palette))
        self.btn_theme.setText("切换浅色主题" if self._is_dark else "切换深色主题")

    def _toggle_theme(self) -> None:
        self._is_dark = not self._is_dark
        self._config.theme = "dark" if self._is_dark else "light"
        self._apply_theme()
        try:
            self._config.save()
        except Exception:
            pass

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self, self._config, str(get_user_rules_path()))
        if dlg.exec():
            dlg.apply_to(self._config)
            self._config.save()
            reload_rules()
            if self._auto_refresh:
                if self._config.auto_hotplug:
                    self._hotplug_timer.start()
                else:
                    self._hotplug_timer.stop()
            self._log(
                f"偏好设置已保存：大文件阈值 {self._config.large_file_min_mb} MB | "
                f"热插拔监听 {'开启' if self._config.auto_hotplug else '关闭'} | 已热加载规则库。"
            )

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", i == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _log(self, message: str) -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.recovery_tab.append_log(f"[{ts}] {message}")

    def _set_busy(self, busy: bool, text: str = "", pct: int = 0, cancelable: bool = False) -> None:
        self.btn_scan.setEnabled(not busy and self.adb.is_available)
        self.btn_refresh.setEnabled(not busy and self.adb.is_available)
        self.btn_wireless.setEnabled(not busy and self.adb.is_available)
        self.device_combo.setEnabled(not busy)
        self.progress_bar_frame.setVisible(busy)
        self.btn_cancel_task.setVisible(busy and cancelable)
        self.btn_cancel_task.setEnabled(busy and cancelable)
        if busy:
            self.progress_lbl.setText(text)
            if pct < 0:
                self.progress_bar.setRange(0, 0)
            else:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(pct)
        else:
            self._active_worker = None

    def _cancel_active_task(self) -> None:
        worker = self._active_worker
        if worker is not None and hasattr(worker, "cancel"):
            self.btn_cancel_task.setEnabled(False)
            self.progress_lbl.setText("正在中止当前任务...")
            worker.cancel()

    def _update_adb_status_ui(self) -> None:
        res = self.adb.resolution
        src_map = {"bundled": "内置 ADB", "custom": "自定义 ADB", "path": "系统 PATH ADB", "missing": "未找到 ADB"}
        if res.path:
            ver = res.version.replace("Android Debug Bridge version ", "v") if res.version else ""
            self.adb_status_lbl.setText(f"● {src_map[res.source]} {ver}\n{res.path.name}")
            self.adb_banner.setVisible(False)
            self.btn_scan.setEnabled(True)
            self.btn_refresh.setEnabled(True)
            self.btn_wireless.setEnabled(True)
        else:
            self.adb_status_lbl.setText("○ 未找到 ADB 环境")
            self.adb_banner.setVisible(True)
            self.btn_scan.setEnabled(False)
            self.btn_refresh.setEnabled(False)
            self.btn_wireless.setEnabled(False)

    def _pick_custom_adb(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 adb 可执行文件", "", "ADB Executable (adb.exe adb);;All Files (*)"
        )
        if path:
            self.adb.refresh_adb_path(path)
            self._config.custom_adb_path = path
            self._config.save()
            self._update_adb_status_ui()
            self._log(f"已指定 ADB 路径：{path}")
            self.refresh_devices()

    def _download_adb(self) -> None:
        self.btn_dl_adb.setEnabled(False)
        self._set_busy(True, "正在从 Google 官方源下载 Platform-Tools...", 5)
        worker = AdbDownloadWorker()
        self._active_worker = worker
        worker.progress.connect(lambda pct, msg: self._set_busy(True, msg, pct))
        worker.succeeded.connect(self._on_adb_downloaded)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def _on_adb_downloaded(self, adb_path: str) -> None:
        self.btn_dl_adb.setEnabled(True)
        self._set_busy(False)
        self.adb.refresh_adb_path()
        self._update_adb_status_ui()
        self._log(f"官方 ADB 下载并内置成功：{adb_path}")
        self.refresh_devices()

    def _open_wireless_dialog(self) -> None:
        if not self.adb.is_available:
            return
        dlg = WirelessConnectDialog(self, last_addr=self._config.last_wireless_addr)
        if not dlg.exec():
            return
        connect_addr, pair_addr, pair_code = dlg.values()
        if not connect_addr and not (pair_addr and pair_code):
            QMessageBox.information(self, "参数不足", "请至少填写「连接地址 (IP:端口)」或完整配对信息。")
            return
        if connect_addr:
            self._config.last_wireless_addr = connect_addr
            self._config.save()
        self._set_busy(True, f"正在尝试无线连接 {connect_addr or pair_addr}...", -1)
        self._log(f"发起无线 ADB 连接：{connect_addr or pair_addr}")
        worker = WirelessConnectWorker(self.adb, connect_addr, pair_addr, pair_code)
        self._active_worker = worker
        worker.succeeded.connect(self._on_wireless_connected)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def _on_wireless_connected(self, msg: str) -> None:
        self._set_busy(False)
        self._log(f"✅ 无线调试：{msg}")
        self._show_result_banner(f"✅ 无线连接成功：{msg}", ok=True)
        self.refresh_devices()

    def _poll_hotplug(self) -> None:
        if not (self._config.auto_hotplug and self.adb.is_available):
            return
        if self._active_worker is not None or self._hotplug_worker is not None:
            return
        worker = DeviceRefreshWorker(self.adb, restart_server=False, silent=True)
        self._hotplug_worker = worker
        worker.finished_devices.connect(self._on_hotplug_result)
        worker.finished.connect(self._clear_hotplug_worker)
        worker.start()

    def _clear_hotplug_worker(self) -> None:
        self._hotplug_worker = None

    def _on_hotplug_result(self, devices: list[AdbDevice]) -> None:
        sig = [(d.serial, d.state) for d in devices]
        if sig != self._last_device_sig:
            self._apply_devices_list(devices, from_hotplug=True)

    def refresh_devices(self) -> None:
        if not self.adb.is_available:
            self.device_combo.clear()
            self.device_combo.addItem("请先安装或指定 ADB", None)
            self.conn_banner.setVisible(False)
            return
        self._set_busy(True, "正在枚举已连接的安卓设备...", 30)
        worker = DeviceRefreshWorker(self.adb, restart_server=False)
        self._active_worker = worker
        worker.finished_devices.connect(self._on_devices_loaded)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def restart_adb_and_refresh(self) -> None:
        if not self.adb.is_available:
            return
        self._set_busy(True, "正在重启 ADB 守护进程并重新枚举设备...", 35)
        self._log("正在执行 adb kill-server && adb start-server 重启守护进程...")
        worker = DeviceRefreshWorker(self.adb, restart_server=True)
        self._active_worker = worker
        worker.finished_devices.connect(self._on_devices_loaded)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def _on_devices_loaded(self, devices: list[AdbDevice]) -> None:
        self._set_busy(False)
        self._apply_devices_list(devices, from_hotplug=False)

    def _apply_devices_list(self, devices: list[AdbDevice], from_hotplug: bool) -> None:
        self._devices = devices
        self._last_device_sig = [(d.serial, d.state) for d in devices]
        prev_serial = self.device_combo.currentData()
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        if not devices:
            self.device_combo.addItem("未检测到设备 — 请检查数据线 / USB 模式 / USB 调试", None)
            self.device_combo.blockSignals(False)
            self._on_device_selection_changed()
            prefix = "[热插拔] " if from_hotplug else ""
            self._log(f"{prefix}未发现已连接的 ADB 设备（请检查线材、传输文件模式与 USB 调试）。")
            return
        select_idx = 0
        for idx, d in enumerate(devices):
            self.device_combo.addItem(d.display_label, d.serial)
            if d.serial == prev_serial:
                select_idx = idx
        self.device_combo.setCurrentIndex(select_idx)
        self.device_combo.blockSignals(False)
        self._on_device_selection_changed()
        prefix = "[热插拔] " if from_hotplug else ""
        self._log(f"{prefix}检测到 {len(devices)} 台设备：" + ", ".join(d.display_label for d in devices))

    def _on_device_selection_changed(self) -> None:
        self._update_connection_banner()
        serial = self.device_combo.currentData()
        self.recovery_tab.refresh_snapshots(serial=str(serial) if serial else None)

    def _current_device_status(self) -> tuple[str, str]:
        serial = self.device_combo.currentData()
        if not serial:
            return "no_device", ""
        for d in self._devices:
            if d.serial == serial:
                if d.state == "device":
                    return "ready", d.serial
                if d.state == "unauthorized":
                    return "unauthorized", d.serial
                return "offline", d.serial
        return "no_device", ""

    def _update_connection_banner(self) -> None:
        if not self.adb.is_available:
            self.conn_banner.setVisible(False)
            return
        kind, serial = self._current_device_status()
        if kind == "ready":
            self.conn_banner.setVisible(False)
            return
        if kind == "no_device":
            self.conn_banner.setObjectName("BannerWarn")
            self.conn_banner_lbl.setText(
                "⚠️ 未检测到设备：请排查是否为「仅充电线」、下拉手机通知栏将 USB 模式切换为「传输文件 (MTP)」"
                "（或在「仅充电 ↔ 传输文件」间切换一次触发握手），并确认已开启「开发者选项 → USB 调试」。"
            )
        elif kind == "unauthorized":
            self.conn_banner.setObjectName("BannerWarn")
            self.conn_banner_lbl.setText(
                f"🔐 设备 {serial} 等待授权 (unauthorized)：请解锁手机屏幕并点击「允许 USB 调试」"
                "（勾选「一律允许」）；若未弹窗，尝试切换 USB 模式或撤销调试授权后重插数据线。"
            )
        else:
            self.conn_banner.setObjectName("BannerDanger")
            self.conn_banner_lbl.setText(
                f"🔌 设备 {serial} 当前离线 (offline)：可能因数据线接触不良、USB 接口供电不稳或 ADB 守护进程卡死，"
                "建议点击「重启 ADB 服务」并重新插拔数据线。"
            )
        self.conn_banner.style().unpolish(self.conn_banner)
        self.conn_banner.style().polish(self.conn_banner)
        self.conn_banner.setVisible(True)

    def _show_connection_guide(self, status_kind: Optional[str] = None, serial: str = "") -> None:
        if status_kind is None:
            cur_kind, cur_serial = self._current_device_status()
            status_kind = "general" if cur_kind == "ready" else cur_kind
            serial = cur_serial
        dlg = ConnectionGuideDialog(self, status_kind=status_kind, device_serial=serial)
        dlg.restart_adb_requested.connect(self.restart_adb_and_refresh)
        dlg.refresh_requested.connect(self.refresh_devices)
        dlg.exec()

    def _current_ready_serial(self) -> Optional[str]:
        kind, serial = self._current_device_status()
        if kind == "ready" and serial:
            return serial
        self._show_connection_guide(status_kind=kind, serial=serial)
        return None

    def _show_result_banner(self, text: str, ok: bool = True) -> None:
        self.result_lbl.setText(text)
        self.result_banner.setObjectName("BannerSafe" if ok else "BannerWarn")
        self.result_banner.style().unpolish(self.result_banner)
        self.result_banner.style().polish(self.result_banner)
        self.result_banner.setVisible(True)

    def start_full_scan(self) -> None:
        serial = self._current_ready_serial()
        if not serial:
            return
        self.result_banner.setVisible(False)
        self._set_busy(True, f"正在对 {serial} 进行全面只读扫描...", 5, cancelable=True)
        self._log(f"开始对设备 {serial} 进行只读扫描（大文件阈值 {self._config.large_file_min_mb} MB）...")
        worker = FullScanWorker(self.adb, serial, large_file_min_mb=self._config.large_file_min_mb)
        self._active_worker = worker
        worker.progress.connect(lambda pct, msg: self._set_busy(True, msg, pct, cancelable=True))
        worker.completed.connect(self._on_scan_completed)
        worker.cancelled.connect(self._on_task_cancelled)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def _on_scan_completed(self, report: ScanReport) -> None:
        self._set_busy(False)
        self.apply_scan_report(report)

    def _on_task_cancelled(self, msg: str) -> None:
        self._set_busy(False)
        self._log(f"⏹ {msg}")
        self._show_result_banner(f"⏹ {msg}", ok=False)

    def apply_scan_report(self, report: ScanReport) -> None:
        self._report = report
        self.dashboard_tab.set_report(report)
        self.storage_tab.set_report(report, large_min_mb=self._config.large_file_min_mb)
        self.process_tab.set_report(report)
        self.recovery_tab.set_report(report)

        self._nav_buttons[1].setText(f"存储扫描与清理  ({format_bytes(report.reclaimable_safe_bytes)})")
        flagged = sum(1 for p in report.processes if p.suggested_actions)
        self._nav_buttons[2].setText(f"后台进程与权限  ({flagged})")
        self._nav_buttons[3].setText(f"冻结恢复与日志  ({len(report.disabled_packages)})")

        d = report.device
        self._log(
            f"扫描完成：{d.friendly_name} ({d.rom_name}) | "
            f"可用 {format_bytes(d.storage_free_bytes)} / {format_bytes(d.storage_total_bytes)} | "
            f"可安全释放 {format_bytes(report.reclaimable_safe_bytes)} | "
            f"可优化后台 {flagged} 项"
        )

    def _backup_remote_file(self, remote_path: str, default_name: str) -> None:
        serial = self._current_ready_serial()
        if not serial:
            return
        save_path, _ = QFileDialog.getSaveFileName(self, "备份手机文件到电脑 (adb pull)", default_name)
        if not save_path:
            return
        self._set_busy(True, f"正在从手机拉取备份：{default_name}...", -1, cancelable=True)
        self._log(f"开始备份：{remote_path} -> {save_path}")
        worker = AdbPullWorker(self.adb, serial, remote_path, save_path)
        self._active_worker = worker
        worker.succeeded.connect(self._on_backup_done)
        worker.cancelled.connect(self._on_task_cancelled)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def _on_backup_done(self, local_path: str, detail: str) -> None:
        self._set_busy(False)
        msg = f"✅ 备份完成：{local_path}（{detail}）"
        self._log(msg)
        self._show_result_banner(msg, ok=True)

    def _run_storage_cleanup(self, items: list[StorageItem]) -> None:
        serial = self._current_ready_serial()
        if not serial or not items:
            return
        self._set_busy(True, f"正在安全清理选中的 {len(items)} 项...", 10)
        self._log(f"开始执行 {len(items)} 项存储清理...")
        worker = StorageCleanupWorker(self.adb, serial, items)
        self._active_worker = worker
        worker.progress.connect(lambda pct, msg: self._set_busy(True, msg, pct))
        worker.completed.connect(self._on_storage_cleanup_done)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def _on_storage_cleanup_done(self, summary: ExecutionSummary) -> None:
        self._set_busy(False)
        for r in summary.results:
            icon = "✅" if r.success else "❌"
            self._log(f"  {icon} {r.target}: {r.message}")

        freed_txt = format_bytes(summary.net_freed_bytes)
        before_txt = format_bytes(summary.free_before_bytes or 0)
        after_txt = format_bytes(summary.free_after_bytes or 0)
        banner_msg = (
            f"✅ 存储清理完成（成功 {summary.succeeded_count} 项，失败 {summary.failed_count} 项）："
            f"可用空间 {before_txt} → {after_txt}，实测净释放 {freed_txt}！正在自动复扫刷新..."
        )
        self._log(banner_msg)
        self._show_result_banner(banner_msg, ok=(summary.failed_count == 0))
        QTimer.singleShot(600, self.start_full_scan)

    def _run_process_actions(self, requests: list[ProcessActionRequest]) -> None:
        serial = self._current_ready_serial()
        if not serial or not requests:
            return
        self._set_busy(True, f"正在执行 {len(requests)} 步进程与权限调整...", 10)
        self._log(f"开始执行 {len(requests)} 步进程/权限调整（自动保存变更前快照）...")
        worker = ProcessActionWorker(self.adb, serial, requests)
        self._active_worker = worker
        worker.progress.connect(lambda pct, msg: self._set_busy(True, msg, pct))
        worker.completed.connect(self._on_process_actions_done)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def _run_rollback_snapshot(self, snapshot: DeviceSnapshot) -> None:
        serial = self._current_ready_serial()
        if not serial:
            return
        self._set_busy(True, f"正在回滚快照 ({snapshot.created_at})...", 15)
        self._log(f"开始回滚快照：{snapshot.summary}")
        worker = RollbackSnapshotWorker(self.adb, serial, snapshot)
        self._active_worker = worker
        worker.progress.connect(lambda pct, msg: self._set_busy(True, msg, pct))
        worker.completed.connect(self._on_process_actions_done)
        worker.failed.connect(self._on_worker_error)
        worker.start()

    def _on_process_actions_done(self, summary: ExecutionSummary) -> None:
        self._set_busy(False)
        for r in summary.results:
            icon = "✅" if r.success else "⚠️"
            self._log(f"  {icon} [{r.action}] {r.target} -> {r.message}")

        msg = f"操作执行完成：成功 {summary.succeeded_count} 项，受限/失败 {summary.failed_count} 项（详见「冻结恢复与日志」）。正在刷新状态..."
        self._log(msg)
        self._show_result_banner(msg, ok=(summary.failed_count == 0))
        QTimer.singleShot(600, self.start_full_scan)

    def _open_app_info_on_device(self, package_name: str) -> None:
        serial = self._current_ready_serial()
        if not serial:
            return
        try:
            ProcessManager(self.adb).open_app_info(serial, package_name)
            self._log(f"已在手机屏幕上打开应用详情页：{package_name}")
        except Exception as exc:
            QMessageBox.warning(self, "打开失败", str(exc))

    def _export_markdown_report(self) -> None:
        if not self._report:
            QMessageBox.information(self, "暂无报告", "请先执行一次只读扫描后再导出报告。")
            return
        default_name = f"adb-tidy-report-{self._report.device.model or self._report.device.serial}.md"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "导出 Markdown 扫描报告", default_name, "Markdown (*.md);;All Files (*)"
        )
        if out_path:
            Path(out_path).write_text(export_report_markdown(self._report), encoding="utf-8")
            self._log(f"已导出扫描报告：{out_path}")
            QMessageBox.information(self, "导出成功", f"扫描报告已保存到：\n{out_path}")

    def _on_worker_error(self, err_msg: str) -> None:
        self._set_busy(False)
        self.btn_dl_adb.setEnabled(True)
        self._log(f"❌ 错误：{err_msg}")
        QMessageBox.critical(self, "操作失败", err_msg)

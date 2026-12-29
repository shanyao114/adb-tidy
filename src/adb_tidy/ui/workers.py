from __future__ import annotations

import threading
import traceback
from PySide6.QtCore import QThread, Signal

from ..core.adb import AdbClient, ScanCancelledError, download_official_platform_tools
from ..core.cleaner import StorageCleaner
from ..core.models import StorageItem
from ..core.process_manager import ProcessActionRequest, ProcessManager
from ..core.scanner import DeviceScanner
from ..core.storage_state import DeviceSnapshot


class DeviceRefreshWorker(QThread):
    finished_devices = Signal(list)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, restart_server: bool = False, silent: bool = False) -> None:
        super().__init__()
        self.adb = adb
        self.restart_server = restart_server
        self.silent = silent

    def run(self) -> None:
        try:
            if self.restart_server:
                self.adb.restart_server()
            elif not self.silent:
                self.adb.ensure_server()
            devices = self.adb.list_devices()
            self.finished_devices.emit(devices)
        except Exception as exc:
            if not self.silent:
                self.failed.emit(str(exc))


class AdbDownloadWorker(QThread):
    progress = Signal(int, str)
    succeeded = Signal(str)
    failed = Signal(str)

    def run(self) -> None:
        try:
            path = download_official_platform_tools(
                progress_cb=lambda cur, tot, msg: self.progress.emit(cur, msg)
            )
            self.succeeded.emit(str(path))
        except Exception as exc:
            self.failed.emit(f"下载官方 ADB 失败：{exc}")


class WirelessConnectWorker(QThread):
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        adb: AdbClient,
        connect_addr: str,
        pair_addr: str = "",
        pair_code: str = "",
    ) -> None:
        super().__init__()
        self.adb = adb
        self.connect_addr = connect_addr.strip()
        self.pair_addr = pair_addr.strip()
        self.pair_code = pair_code.strip()

    def run(self) -> None:
        try:
            msgs: list[str] = []
            if self.pair_addr and self.pair_code:
                msgs.append(self.adb.wireless_pair(self.pair_addr, self.pair_code))
            if self.connect_addr:
                msgs.append(self.adb.wireless_connect(self.connect_addr))
            self.succeeded.emit(" | ".join(m for m in msgs if m) or "无线连接成功")
        except Exception as exc:
            self.failed.emit(str(exc))


class FullScanWorker(QThread):
    progress = Signal(int, str)
    completed = Signal(object)
    cancelled = Signal(str)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, serial: str, large_file_min_mb: int = 50) -> None:
        super().__init__()
        self.adb = adb
        self.serial = serial
        self.large_file_min_mb = large_file_min_mb
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            scanner = DeviceScanner(self.adb)
            report = scanner.scan(
                self.serial,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                cancel_event=self.cancel_event,
                large_file_min_mb=self.large_file_min_mb,
            )
            self.completed.emit(report)
        except ScanCancelledError as exc:
            self.cancelled.emit(str(exc))
        except Exception as exc:
            detail = traceback.format_exc(limit=3)
            self.failed.emit(f"扫描失败：{exc}\n{detail}")


class AdbPullWorker(QThread):
    succeeded = Signal(str, str)  # (local_path, detail)
    cancelled = Signal(str)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, serial: str, remote_path: str, local_path: str) -> None:
        super().__init__()
        self.adb = adb
        self.serial = serial
        self.remote_path = remote_path
        self.local_path = local_path
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            out = self.adb.pull_file(
                self.serial,
                self.remote_path,
                self.local_path,
                timeout=900,
                cancel_event=self.cancel_event,
            )
            self.succeeded.emit(self.local_path, out)
        except ScanCancelledError as exc:
            self.cancelled.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"备份拉取失败：{exc}")


class StorageCleanupWorker(QThread):
    progress = Signal(int, str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, serial: str, items: list[StorageItem]) -> None:
        super().__init__()
        self.adb = adb
        self.serial = serial
        self.items = items

    def run(self) -> None:
        try:
            cleaner = StorageCleaner(self.adb)
            summary = cleaner.execute(
                self.serial,
                self.items,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
            )
            self.completed.emit(summary)
        except Exception as exc:
            self.failed.emit(f"清理执行出错：{exc}")


class ProcessActionWorker(QThread):
    progress = Signal(int, str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, serial: str, requests: list[ProcessActionRequest]) -> None:
        super().__init__()
        self.adb = adb
        self.serial = serial
        self.requests = requests

    def run(self) -> None:
        try:
            mgr = ProcessManager(self.adb)
            summary = mgr.execute_batch(
                self.serial,
                self.requests,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
            )
            self.completed.emit(summary)
        except Exception as exc:
            self.failed.emit(f"进程/权限操作出错：{exc}")


class RollbackSnapshotWorker(QThread):
    progress = Signal(int, str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, serial: str, snapshot: DeviceSnapshot) -> None:
        super().__init__()
        self.adb = adb
        self.serial = serial
        self.snapshot = snapshot

    def run(self) -> None:
        try:
            mgr = ProcessManager(self.adb)
            summary = mgr.rollback_snapshot(
                self.serial,
                self.snapshot,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
            )
            self.completed.emit(summary)
        except Exception as exc:
            self.failed.emit(f"快照回滚失败：{exc}")

from __future__ import annotations

import traceback
from PySide6.QtCore import QThread, Signal

from ..core.adb import AdbClient, download_official_platform_tools
from ..core.cleaner import StorageCleaner
from ..core.models import StorageItem
from ..core.process_manager import ProcessActionRequest, ProcessManager
from ..core.scanner import DeviceScanner


class DeviceRefreshWorker(QThread):
    finished_devices = Signal(list)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, restart_server: bool = False) -> None:
        super().__init__()
        self.adb = adb
        self.restart_server = restart_server

    def run(self) -> None:
        try:
            if self.restart_server:
                self.adb.restart_server()
            else:
                self.adb.ensure_server()
            devices = self.adb.list_devices()
            self.finished_devices.emit(devices)
        except Exception as exc:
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


class FullScanWorker(QThread):
    progress = Signal(int, str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, serial: str) -> None:
        super().__init__()
        self.adb = adb
        self.serial = serial

    def run(self) -> None:
        try:
            scanner = DeviceScanner(self.adb)
            report = scanner.scan(
                self.serial,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
            )
            self.completed.emit(report)
        except Exception as exc:
            detail = traceback.format_exc(limit=3)
            self.failed.emit(f"扫描失败：{exc}\n{detail}")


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

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .models import AdbDevice


PLATFORM_TOOLS_URLS = {
    "Windows": "https://dl.google.com/android/repository/platform-tools-latest-windows.zip",
    "Darwin": "https://dl.google.com/android/repository/platform-tools-latest-darwin.zip",
    "Linux": "https://dl.google.com/android/repository/platform-tools-latest-linux.zip",
}

ADB_EXE_NAME = "adb.exe" if platform.system() == "Windows" else "adb"


class AdbError(RuntimeError):
    """Raised when an ADB operation fails."""


class ScanCancelledError(AdbError):
    """Raised when the user cancels an in-progress ADB scan or transfer."""


@dataclass
class AdbResolution:
    path: Optional[Path]
    source: str  # bundled, custom, path, missing
    version: str = ""


def _creation_flags() -> int:
    if platform.system() == "Windows":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


def _hidden_startupinfo():
    if platform.system() == "Windows":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE
        return si
    return None


def get_app_root() -> Path:
    """Return executable bundle root (PyInstaller) or repository root."""
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            return Path(sys._MEIPASS)
        return Path(sys.executable).resolve().parent
    # src/adb_tidy/core/adb.py -> repo root is 3 levels up from src/
    return Path(__file__).resolve().parents[3]


def get_local_adb_dir() -> Path:
    """Writable local directory for bundled/downloaded platform-tools."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = get_app_root()
    return base / "vendor" / "platform-tools"


def resolve_adb(custom_path: Optional[str] = None) -> AdbResolution:
    """Locate ADB binary in order: custom -> bundled -> system PATH."""
    candidates: list[tuple[Path, str]] = []

    if custom_path:
        p = Path(custom_path)
        if p.is_dir():
            p = p / ADB_EXE_NAME
        candidates.append((p, "custom"))

    root = get_app_root()
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else root
    for base in (exe_dir, root):
        candidates.append((base / "vendor" / "platform-tools" / ADB_EXE_NAME, "bundled"))
        candidates.append((base / "platform-tools" / ADB_EXE_NAME, "bundled"))
        candidates.append((base / "adb" / ADB_EXE_NAME, "bundled"))

    which = shutil.which("adb")
    if which:
        candidates.append((Path(which), "path"))

    for cand, src in candidates:
        if cand.is_file():
            ver = _probe_adb_version(cand)
            return AdbResolution(path=cand, source=src, version=ver)

    return AdbResolution(path=None, source="missing", version="")


def _probe_adb_version(adb_path: Path) -> str:
    try:
        res = subprocess.run(
            [str(adb_path), "version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=_creation_flags(),
            startupinfo=_hidden_startupinfo(),
        )
        first = (res.stdout or "").splitlines()
        return first[0].strip() if first else ""
    except Exception:
        return ""


def download_official_platform_tools(
    target_dir: Optional[Path] = None,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> Path:
    """Download and extract official Google Android SDK Platform-Tools."""
    sys_name = platform.system()
    url = PLATFORM_TOOLS_URLS.get(sys_name)
    if not url:
        raise AdbError(f"Unsupported OS for automatic Platform-Tools download: {sys_name}")

    dest = target_dir or get_local_adb_dir()
    dest.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="adb_tidy_pt_") as tmpdir:
        zip_path = Path(tmpdir) / "platform-tools.zip"
        if progress_cb:
            progress_cb(0, 100, f"正在连接 Google 官方仓库下载 Platform-Tools ({sys_name})...")

        req = urllib.request.Request(url, headers={"User-Agent": "ADB-Tidy/0.1"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            with open(zip_path, "wb") as out_f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb:
                        if total > 0:
                            pct = min(90, int(downloaded * 90 / total))
                            progress_cb(pct, 100, f"正在下载官方 ADB ({downloaded / 1048576:.1f} / {total / 1048576:.1f} MB)...")
                        else:
                            progress_cb(50, 100, f"正在下载官方 ADB ({downloaded / 1048576:.1f} MB)...")

        if progress_cb:
            progress_cb(92, 100, "正在解压 adb 与所需依赖库...")

        needed_names = {ADB_EXE_NAME, "AdbWinApi.dll", "AdbWinUsbApi.dll", "NOTICE.txt", "source.properties"}
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.infolist():
                base_name = Path(member.filename).name
                if base_name in needed_names and not member.is_dir():
                    out_file = dest / base_name
                    with zf.open(member, "r") as src_f, open(out_file, "wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)
                    if sys_name != "Windows" and base_name == "adb":
                        os.chmod(out_file, 0o755)

        adb_bin = dest / ADB_EXE_NAME
        if not adb_bin.is_file():
            raise AdbError("解压完成但未找到 adb 可执行文件")

        if progress_cb:
            progress_cb(100, 100, f"官方 ADB 安装完成：{adb_bin}")
        return adb_bin


class AdbClient:
    """Thread-safe ADB wrapper with serialized device calls and safe script execution."""

    def __init__(self, custom_path: Optional[str] = None) -> None:
        self._lock = threading.RLock()
        self._custom_path = custom_path
        self._resolution = resolve_adb(custom_path)

    @property
    def resolution(self) -> AdbResolution:
        return self._resolution

    @property
    def is_available(self) -> bool:
        return self._resolution.path is not None and self._resolution.path.is_file()

    def refresh_adb_path(self, custom_path: Optional[str] = None) -> AdbResolution:
        with self._lock:
            if custom_path is not None:
                self._custom_path = custom_path
            self._resolution = resolve_adb(self._custom_path)
            return self._resolution

    def _adb_bin(self) -> str:
        if not self.is_available:
            self._resolution = resolve_adb(self._custom_path)
        if not self._resolution.path:
            raise AdbError("未找到 ADB，请点击右上角「一键下载官方 ADB」或在设置中指定路径。")
        return str(self._resolution.path)

    def ensure_server(self) -> None:
        with self._lock:
            self.run_raw(["start-server"], timeout=15)

    def restart_server(self) -> None:
        """Restart the local ADB daemon to recover wedged USB sessions or offline devices."""
        with self._lock:
            try:
                self.run_raw(["kill-server"], timeout=10)
            except Exception:
                pass
            self.run_raw(["start-server"], timeout=15)

    def run_raw(
        self,
        args: list[str],
        serial: Optional[str] = None,
        timeout: int = 30,
        check: bool = False,
        cancel_event: Optional[threading.Event] = None,
    ) -> subprocess.CompletedProcess[str]:
        with self._lock:
            if cancel_event and cancel_event.is_set():
                raise ScanCancelledError("操作已由用户取消")
            cmd = [self._adb_bin()]
            if serial:
                cmd.extend(["-s", serial])
            cmd.extend(args)

            if cancel_event is None:
                try:
                    proc = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=timeout,
                        creationflags=_creation_flags(),
                        startupinfo=_hidden_startupinfo(),
                    )
                except subprocess.TimeoutExpired as exc:
                    raise AdbError(f"ADB 命令超时 ({timeout}s): {' '.join(args[:4])}") from exc
                except OSError as exc:
                    raise AdbError(f"无法启动 ADB: {exc}") from exc
            else:
                try:
                    child = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        creationflags=_creation_flags(),
                        startupinfo=_hidden_startupinfo(),
                    )
                except OSError as exc:
                    raise AdbError(f"无法启动 ADB: {exc}") from exc

                deadline = time.monotonic() + timeout
                out_chunks: list[str] = []
                err_chunks: list[str] = []

                def _drain(stream, bucket: list[str]) -> None:
                    try:
                        bucket.append(stream.read() or "")
                    except Exception:
                        pass

                t_out = threading.Thread(target=_drain, args=(child.stdout, out_chunks), daemon=True)
                t_err = threading.Thread(target=_drain, args=(child.stderr, err_chunks), daemon=True)
                t_out.start()
                t_err.start()

                while child.poll() is None:
                    if cancel_event.is_set():
                        try:
                            child.terminate()
                            child.wait(timeout=2)
                        except Exception:
                            try:
                                child.kill()
                            except Exception:
                                pass
                        raise ScanCancelledError("操作已由用户取消")
                    if time.monotonic() > deadline:
                        try:
                            child.kill()
                        except Exception:
                            pass
                        raise AdbError(f"ADB 命令超时 ({timeout}s): {' '.join(args[:4])}")
                    time.sleep(0.12)

                t_out.join(timeout=2)
                t_err.join(timeout=2)
                proc = subprocess.CompletedProcess(
                    cmd,
                    child.returncode,
                    "".join(out_chunks),
                    "".join(err_chunks),
                )

            if check and proc.returncode != 0:
                err = (proc.stderr or proc.stdout or "").strip()
                raise AdbError(f"ADB 命令失败 (code={proc.returncode}): {err}")
            return proc

    def list_devices(self) -> list[AdbDevice]:
        res = self.run_raw(["devices", "-l"], timeout=15)
        if res.returncode != 0:
            raise AdbError((res.stderr or res.stdout or "adb devices 执行失败").strip())
        devices: list[AdbDevice] = []
        for line in res.stdout.splitlines():
            s = line.strip()
            if not s or s.startswith("List of devices") or s.startswith("*"):
                continue
            parts = s.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            meta: dict[str, str] = {}
            for tok in parts[2:]:
                if ":" in tok:
                    k, v = tok.split(":", 1)
                    meta[k] = v
            devices.append(
                AdbDevice(
                    serial=serial,
                    state=state,
                    model=meta.get("model", ""),
                    product=meta.get("product", ""),
                    device=meta.get("device", ""),
                    transport_id=meta.get("transport_id", ""),
                )
            )
        return devices

    def shell(
        self,
        serial: str,
        command: str,
        timeout: int = 30,
        cancel_event: Optional[threading.Event] = None,
    ) -> str:
        res = self.run_raw(["shell", command], serial=serial, timeout=timeout, cancel_event=cancel_event)
        return res.stdout or ""

    def run_shell_script(
        self,
        serial: str,
        script_content: str,
        timeout: int = 120,
        cancel_event: Optional[threading.Event] = None,
    ) -> str:
        """Push a POSIX shell script to /data/local/tmp, run it with LF endings, and always delete it."""
        with self._lock:
            if cancel_event and cancel_event.is_set():
                raise ScanCancelledError("操作已由用户取消")
            lf_content = script_content.replace("\r\n", "\n").replace("\r", "\n")
            remote_path = f"/data/local/tmp/adb_tidy_{os.getpid()}_{threading.get_ident()}.sh"
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".sh", delete=False, newline="\n") as tf:
                tf.write(lf_content)
                local_path = tf.name
            try:
                self.run_raw(
                    ["push", local_path, remote_path],
                    serial=serial,
                    timeout=20,
                    check=True,
                    cancel_event=cancel_event,
                )
                res = self.run_raw(
                    ["shell", f"sh {remote_path}"],
                    serial=serial,
                    timeout=timeout,
                    cancel_event=cancel_event,
                )
                return res.stdout or ""
            finally:
                try:
                    os.unlink(local_path)
                except OSError:
                    pass
                try:
                    self.run_raw(["shell", f"rm -f {remote_path}"], serial=serial, timeout=10)
                except Exception:
                    pass

    def pull_file(
        self,
        serial: str,
        remote_path: str,
        local_path: str,
        timeout: int = 600,
        cancel_event: Optional[threading.Event] = None,
    ) -> str:
        """Pull a file from the device to the local computer (`adb pull`)."""
        res = self.run_raw(
            ["pull", remote_path, local_path],
            serial=serial,
            timeout=timeout,
            check=True,
            cancel_event=cancel_event,
        )
        return (res.stdout or res.stderr or "拉取完成").strip()

    def wireless_pair(self, host_port: str, pairing_code: str) -> str:
        """Pair with an Android 11+ device via Wireless Debugging (`adb pair ip:port code`)."""
        self.ensure_server()
        res = self.run_raw(["pair", host_port.strip(), pairing_code.strip()], timeout=25)
        out = (res.stdout or res.stderr or "").strip()
        if res.returncode != 0 or "failed" in out.lower() or "error" in out.lower():
            raise AdbError(out or "无线配对失败，请确认 IP、配对端口与 6 位配对码是否正确且与电脑在同一局域网。")
        return out

    def wireless_connect(self, host_port: str) -> str:
        """Connect to a device over TCP/IP (`adb connect ip:port`)."""
        self.ensure_server()
        res = self.run_raw(["connect", host_port.strip()], timeout=20)
        out = (res.stdout or res.stderr or "").strip()
        if res.returncode != 0 or any(k in out.lower() for k in ("cannot", "failed", "unable", "refused")):
            raise AdbError(out or "无线连接失败，请确认手机与电脑在同一 Wi-Fi 并检查 IP 与端口。")
        return out

    def wireless_disconnect(self, host_port: str = "") -> str:
        args = ["disconnect", host_port.strip()] if host_port.strip() else ["disconnect"]
        res = self.run_raw(args, timeout=10)
        return (res.stdout or res.stderr or "").strip()

    def get_data_free_bytes(self, serial: str) -> tuple[int, int, int]:
        """Return (total_bytes, used_bytes, free_bytes) from `df -k /data`."""
        out = self.shell(serial, "df -k /data 2>/dev/null || df -k /storage/emulated 2>/dev/null", timeout=15)
        for line in out.splitlines():
            m = re.match(r"^\S+\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+%", line.strip())
            if m:
                return int(m.group(1)) * 1024, int(m.group(2)) * 1024, int(m.group(3)) * 1024
        return 0, 0, 0

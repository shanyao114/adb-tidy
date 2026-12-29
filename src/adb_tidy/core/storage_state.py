from __future__ import annotations

import datetime
import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


def get_state_dir() -> Path:
    """Return a writable state directory (supports ADB_TIDY_HOME, ~/.adb-tidy, portable folder, or temp fallback)."""
    candidates: list[Path] = []
    env_home = os.environ.get("ADB_TIDY_HOME", "").strip()
    if env_home:
        candidates.append(Path(env_home))
    candidates.append(Path.home() / ".adb-tidy")
    candidates.append(Path(__file__).resolve().parents[3] / ".adb-tidy")
    candidates.append(Path(tempfile.gettempdir()) / "adb-tidy")

    for cand in candidates:
        try:
            cand.mkdir(parents=True, exist_ok=True)
            return cand
        except OSError:
            continue
    return Path(tempfile.gettempdir())


def get_snapshots_dir() -> Path:
    d = get_state_dir() / "snapshots"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return d


@dataclass
class AppConfig:
    theme: str = "dark"
    custom_adb_path: str = ""
    window_width: int = 1380
    window_height: int = 860
    large_file_min_mb: int = 50
    auto_hotplug: bool = True
    last_wireless_addr: str = ""

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "AppConfig":
        cfg_path = path or (get_state_dir() / "config.json")
        if not cfg_path.is_file():
            return cls()
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            return cls(
                theme=str(data.get("theme", "dark")),
                custom_adb_path=str(data.get("custom_adb_path", "")),
                window_width=max(1080, int(data.get("window_width", 1380))),
                window_height=max(680, int(data.get("window_height", 860))),
                large_file_min_mb=max(10, int(data.get("large_file_min_mb", 50))),
                auto_hotplug=bool(data.get("auto_hotplug", True)),
                last_wireless_addr=str(data.get("last_wireless_addr", "")),
            )
        except Exception:
            return cls()

    def save(self, path: Optional[Path] = None) -> None:
        cfg_path = path or (get_state_dir() / "config.json")
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


@dataclass
class DeviceSnapshot:
    snapshot_id: str
    serial: str
    created_at: str
    summary: str
    accessibility_services: str = ""
    accessibility_enabled: str = "0"
    notification_listeners: str = ""
    doze_user_whitelist: list[str] = field(default_factory=list)
    disabled_in_batch: list[str] = field(default_factory=list)
    doze_removed_in_batch: list[str] = field(default_factory=list)
    restricted_in_batch: list[str] = field(default_factory=list)
    file_path: str = ""


def save_snapshot(snapshot: DeviceSnapshot, base_dir: Optional[Path] = None) -> Path:
    snap_dir = base_dir or get_snapshots_dir()
    snap_dir.mkdir(parents=True, exist_ok=True)
    safe_serial = "".join(c if c.isalnum() or c in "-_" else "_" for c in snapshot.serial)
    fname = f"{safe_serial}_{snapshot.snapshot_id}.json"
    out_path = snap_dir / fname
    snapshot.file_path = str(out_path)
    out_path.write_text(json.dumps(asdict(snapshot), ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def list_snapshots(serial: Optional[str] = None, base_dir: Optional[Path] = None) -> list[DeviceSnapshot]:
    snap_dir = base_dir or get_snapshots_dir()
    if not snap_dir.is_dir():
        return []
    items: list[DeviceSnapshot] = []
    for f in sorted(snap_dir.glob("*.json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            snap = DeviceSnapshot(
                snapshot_id=str(d.get("snapshot_id", f.stem)),
                serial=str(d.get("serial", "")),
                created_at=str(d.get("created_at", "")),
                summary=str(d.get("summary", "")),
                accessibility_services=str(d.get("accessibility_services", "")),
                accessibility_enabled=str(d.get("accessibility_enabled", "0")),
                notification_listeners=str(d.get("notification_listeners", "")),
                doze_user_whitelist=list(d.get("doze_user_whitelist", [])),
                disabled_in_batch=list(d.get("disabled_in_batch", [])),
                doze_removed_in_batch=list(d.get("doze_removed_in_batch", [])),
                restricted_in_batch=list(d.get("restricted_in_batch", [])),
                file_path=str(f),
            )
            if serial is None or snap.serial == serial:
                items.append(snap)
        except Exception:
            continue
    return items[:25]


def make_snapshot_id() -> str:
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class RiskLevel(str, Enum):
    SAFE = "safe"          # 🟢 Safe caches, logs, thumbnails, verified MD5 duplicates
    MODERATE = "moderate"  # 🟡 App internal data, optional bloat/permissions
    CAUTION = "caution"    # 🟠 Personal media, downloads, large files
    HIGH = "high"          # 🔴 High-CPU / abnormal background drainers or destructive actions


class StorageActionKind(str, Enum):
    TRIM_CACHES = "trim_caches"        # pm trim-caches (internal + external system caches)
    CLEAN_DIR = "clean_dir"            # Empty directory contents safely (keep directory)
    REMOVE_ORPHAN_DIR = "remove_orphan_dir"  # Remove verified uninstalled Android/data or obb residual folder
    KEEP_LATEST_ZIP = "keep_latest"    # Keep newest versioned file, remove older duplicates
    DELETE_FILE = "delete_file"        # Remove a specific file (APK / archive / large file)
    DELETE_DUP_FILE = "delete_dup"     # Re-verify MD5 against keep_path before deleting
    DELETE_EXTRACTED_ZIP = "delete_extracted_zip"  # Verify extracted dir exists before deleting zip
    CLEAR_APP_DATA = "clear_app_data"  # pm clear <pkg> (destructive - never pre-selected)


@dataclass
class AdbDevice:
    serial: str
    state: str  # device, unauthorized, offline, recovery
    model: str = ""
    product: str = ""
    device: str = ""
    transport_id: str = ""

    @property
    def display_label(self) -> str:
        name = self.model.replace("_", " ") if self.model else self.serial
        if self.state != "device":
            return f"{name} ({self.serial}) [{self.state}]"
        return f"{name} ({self.serial})"


@dataclass
class DeviceInfo:
    serial: str
    manufacturer: str = ""
    brand: str = ""
    model: str = ""
    market_name: str = ""
    android_version: str = ""
    sdk_int: int = 0
    rom_name: str = ""
    build_display: str = ""
    uptime_raw: str = ""
    uptime_days: float = 0.0
    battery_level: int = -1
    battery_status: str = ""
    diskstats_mtime: str = ""
    storage_total_bytes: int = 0
    storage_used_bytes: int = 0
    storage_free_bytes: int = 0
    ram_total_kb: int = 0
    ram_used_kb: int = 0
    ram_free_kb: int = 0
    zram_used_kb: int = 0
    zram_total_kb: int = 0
    installed_package_count: int = 0
    stale_diskstats_count: int = 0

    @property
    def friendly_name(self) -> str:
        if self.market_name:
            return self.market_name
        brand = self.brand.capitalize() if self.brand else self.manufacturer.capitalize()
        if brand and self.model and not self.model.lower().startswith(brand.lower()):
            return f"{brand} {self.model}"
        return self.model or self.serial

    @property
    def storage_used_pct(self) -> float:
        if self.storage_total_bytes <= 0:
            return 0.0
        return min(100.0, max(0.0, self.storage_used_bytes * 100.0 / self.storage_total_bytes))


@dataclass
class StorageItem:
    id: str
    title: str
    category: str
    path: str
    size_bytes: int
    risk: RiskLevel
    action: StorageActionKind
    description: str = ""
    recommended: bool = False
    keep_path: str = ""          # Primary copy preserved for MD5 duplicate or extracted dir
    expected_md5: str = ""       # Verified MD5 hash for duplicate removal
    package_name: str = ""       # Related package (if any)
    detail_paths: list[str] = field(default_factory=list)


@dataclass
class AppDiskUsage:
    package_name: str
    label: str
    apk_bytes: int
    data_bytes: int
    cache_bytes: int
    is_installed: bool = True
    is_third_party: bool = False
    hint: str = ""

    @property
    def total_bytes(self) -> int:
        return self.apk_bytes + self.data_bytes + self.cache_bytes


@dataclass
class ProcessAuditItem:
    package_name: str
    process_name: str
    label: str
    rss_kb: int = 0
    cpu_seconds: int = 0
    cpu_time_str: str = "00:00:00"
    live_cpu_pct: float = 0.0
    is_foreground_service: bool = False
    fgs_components: list[str] = field(default_factory=list)
    lru_state: str = ""
    in_doze_whitelist: bool = False
    has_accessibility: bool = False
    accessibility_component: str = ""
    has_notif_listener: bool = False
    notif_listener_component: str = ""
    standby_bucket: int = -1
    risk: RiskLevel = RiskLevel.MODERATE
    recommendation: str = ""
    suggested_actions: list[str] = field(default_factory=list)  # disable, doze_remove, revoke_acc, revoke_nl, restrict, force_stop, clear_data
    is_system_core: bool = False


@dataclass
class DisabledPackageItem:
    package_name: str
    label: str
    hint: str = ""


@dataclass
class ScanReport:
    device: DeviceInfo
    safe_items: list[StorageItem] = field(default_factory=list)
    large_items: list[StorageItem] = field(default_factory=list)
    top_dirs: list[tuple[str, int]] = field(default_factory=list)
    app_usages: list[AppDiskUsage] = field(default_factory=list)
    stale_apps: list[AppDiskUsage] = field(default_factory=list)
    processes: list[ProcessAuditItem] = field(default_factory=list)
    doze_whitelist: list[str] = field(default_factory=list)
    accessibility_services: list[str] = field(default_factory=list)
    notification_listeners: list[str] = field(default_factory=list)
    disabled_packages: list[DisabledPackageItem] = field(default_factory=list)
    wakelock_summary: list[str] = field(default_factory=list)
    scan_timestamp: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def reclaimable_safe_bytes(self) -> int:
        # Avoid double-counting external Android/data/*/cache inside system trim_caches estimate
        trim_bytes = sum(i.size_bytes for i in self.safe_items if i.action == StorageActionKind.TRIM_CACHES)
        ext_cache_bytes = sum(
            i.size_bytes
            for i in self.safe_items
            if i.category == "应用外部缓存" and i.action == StorageActionKind.CLEAN_DIR
        )
        other_bytes = sum(
            i.size_bytes
            for i in self.safe_items
            if i.action != StorageActionKind.TRIM_CACHES and i.category != "应用外部缓存"
        )
        return max(trim_bytes, ext_cache_bytes) + other_bytes


@dataclass
class ExecutionItemResult:
    target: str
    action: str
    success: bool
    message: str
    reclaimed_bytes: int = 0


@dataclass
class ExecutionSummary:
    results: list[ExecutionItemResult] = field(default_factory=list)
    free_before_bytes: Optional[int] = None
    free_after_bytes: Optional[int] = None

    @property
    def net_freed_bytes(self) -> int:
        if self.free_before_bytes is None or self.free_after_bytes is None:
            return 0
        return max(0, self.free_after_bytes - self.free_before_bytes)

    @property
    def succeeded_count(self) -> int:
        return sum(1 for r in self.results if r.success)

    @property
    def failed_count(self) -> int:
        return sum(1 for r in self.results if not r.success)

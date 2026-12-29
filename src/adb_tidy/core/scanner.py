from __future__ import annotations

import datetime
import json
import os
import posixpath
import re
import shlex
import threading
from typing import Callable, Optional

from .adb import AdbClient, ScanCancelledError
from .models import (
    AppDiskUsage,
    DeviceInfo,
    DisabledPackageItem,
    ProcessAuditItem,
    RiskLevel,
    ScanReport,
    StorageActionKind,
    StorageItem,
)
from .rules import PACKAGE_KB, SAFE_APP_SUBDIR_RULES, is_core_protected, lookup_package


STAGE1_SCRIPT = r"""#!/system/bin/sh
echo "===DEVICE_INFO==="
echo "manufacturer=$(getprop ro.product.manufacturer)"
echo "brand=$(getprop ro.product.brand)"
echo "model=$(getprop ro.product.model)"
echo "marketname=$(getprop ro.product.marketname)"
echo "oplus_market=$(getprop ro.vendor.oplus.market.name)"
echo "android=$(getprop ro.build.version.release)"
echo "sdk=$(getprop ro.build.version.sdk)"
echo "display=$(getprop ro.build.display.id)"
echo "oneui=$(getprop ro.build.version.oneui)"
echo "oplusrom=$(getprop ro.build.version.oplusrom)"
echo "miui=$(getprop ro.miui.ui.version.name)"
echo "hyperos=$(getprop ro.mi.os.version.name)"
echo "serial=$(getprop ro.serialno)"
echo "uptime=$(uptime 2>/dev/null)"

echo "===BATTERY==="
dumpsys battery 2>/dev/null | grep -E "level:|status:"

echo "===DF==="
df -k /data 2>/dev/null || df -k /storage/emulated 2>/dev/null

echo "===DISKSTATS_CACHE_STAT==="
stat /data/system/diskstats_cache.json 2>&1 || ls -la /data/system/diskstats_cache.json 2>&1

echo "===SDCARD_TOP==="
du -sk /storage/emulated/0/* /storage/emulated/0/.[!.]* 2>/dev/null | sort -nr

echo "===ANDROID_DATA_CACHES==="
du -sk /storage/emulated/0/Android/data/*/cache 2>/dev/null | sort -nr | head -n 60

echo "===ANDROID_DATA_ALL==="
du -sk /storage/emulated/0/Android/data/* 2>/dev/null | sort -nr | head -n 120

echo "===ANDROID_OBB_ALL==="
du -sk /storage/emulated/0/Android/obb/* 2>/dev/null | sort -nr | head -n 60

echo "===CURATED_APP_SUBDIRS==="
for rel in \
  com.tencent.qqmusic/files/DataTransport \
  com.tencent.qqmusic/files/qqmusic/xlog \
  com.tencent.qqmusic/files/tbslog \
  com.tencent.mobileqq/files/tencent/msflogs \
  com.tencent.mobileqq/Tencent/MobileQQ/diskcache \
  com.tencent.mobileqq/Tencent/MobileQQ/thumb \
  com.tencent.mobileqq/Tencent/MobileQQ/head \
  com.tencent.mobileqq/files/luggage/CodeCache \
  com.tencent.mobileqq/files/luggage/videocache \
  com.tencent.mobileqq/files/vas_ad \
  com.tencent.mobileqq/files/check_unused_code \
  com.tencent.mm/MicroMsg/mapsdk \
  com.tencent.mm/MicroMsg/hbstoryvideo; do
  p="/storage/emulated/0/Android/data/$rel"
  if [ -d "$p" ]; then
    du -sk "$p" 2>/dev/null
  fi
done

echo "===QQ_WXA_ZIPS==="
if [ -d "/storage/emulated/0/Android/data/com.tencent.mobileqq/Tencent/wxminiapp/df" ]; then
  du -k /storage/emulated/0/Android/data/com.tencent.mobileqq/Tencent/wxminiapp/df/wxa_dynamic_pkg_release_*.zip 2>/dev/null
fi

echo "===TRASH_THUMB==="
find /storage/emulated/0 -maxdepth 4 \( -iname '.Trash*' -o -iname '.recycle*' -o -iname '.thumbnails' -o -iname '.trashed-*' \) -exec du -sk {} + 2>/dev/null | sort -nr | head -n 60

echo "===ROOT_LOGS==="
for f in /storage/emulated/0/log.txt /storage/emulated/0/*.log; do
  if [ -f "$f" ]; then
    du -k "$f" 2>/dev/null
  fi
done

echo "===CANDIDATE_FILES==="
find /storage/emulated/0/Download /storage/emulated/0/Documents /storage/emulated/0/MT2 /storage/emulated/0/Pictures -maxdepth 3 -type f -size +1M -exec du -k {} + 2>/dev/null | sort -nr | head -n 160

echo "===DOWNLOAD_DIRS==="
find /storage/emulated/0/Download -maxdepth 2 -mindepth 1 -type d 2>/dev/null

echo "===INSTALLERS_ARCHIVES==="
find /storage/emulated/0 -maxdepth 5 -type f -size +5M \( -iname '*.apk' -o -iname '*.apks' -o -iname '*.apkm' -o -iname '*.xapk' -o -iname '*.zip' -o -iname '*.rar' -o -iname '*.7z' -o -iname '*.exe' \) -exec du -k {} + 2>/dev/null | sort -nr | head -n 80

echo "===LARGE_FILES==="
find /storage/emulated/0 -type f -size +__LARGE_MIN_MB__M -exec du -k {} + 2>/dev/null | sort -nr | head -n 80

echo "===PKGS_ALL==="
pm list packages 2>/dev/null

echo "===PKGS_KNOWN_ALL==="
pm list packages -u 2>/dev/null

echo "===PKGS_3RD==="
pm list packages -3 2>/dev/null

echo "===PKGS_DISABLED==="
pm list packages -d 2>/dev/null
"""


STAGE2_PROCS_SCRIPT = r"""#!/system/bin/sh
echo "===MEMINFO_FULL==="
dumpsys meminfo 2>/dev/null

echo "===LRU_PROCS==="
dumpsys activity lru 2>/dev/null

echo "===FGS_SERVICES==="
dumpsys activity services 2>/dev/null | grep -E "ServiceRecord\{|isForeground=|app=ProcessRecord"

echo "===WHITELIST_ACCESS==="
echo "ACCESSIBILITY=$(settings get secure enabled_accessibility_services 2>/dev/null)"
echo "NOTIF_LISTENERS=$(settings get secure enabled_notification_listeners 2>/dev/null)"
echo "---DOZE_USER_WHITELIST---"
dumpsys deviceidle whitelist 2>/dev/null | grep "^user,"

echo "===WAKELOCKS==="
dumpsys power 2>/dev/null | grep -A 25 "Wake Locks:"

echo "===TOP==="
top -n 1 -b 2>/dev/null | head -n 30

echo "===PS_ALL==="
ps -A -o PID,USER,RSS,TIME,ARGS 2>/dev/null
"""


def parse_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    cur = "HEADER"
    sections[cur] = []
    for raw in text.splitlines():
        line = raw.rstrip("\r\n")
        m = re.match(r"^(===[A-Z0-9_]+===)$", line.strip())
        if m:
            cur = m.group(1)
            sections.setdefault(cur, [])
        else:
            sections.setdefault(cur, []).append(line)
    return sections


def parse_oneui_version(raw: str) -> str:
    raw = raw.strip()
    if not raw.isdigit():
        return ""
    val = int(raw)
    major = val // 10000
    minor = (val % 10000) // 100
    patch = val % 100
    if patch:
        return f"One UI {major}.{minor}.{patch}"
    return f"One UI {major}.{minor}"


def parse_uptime_days(raw: str) -> float:
    days = 0.0
    m_d = re.search(r"up\s+(\d+)\s+day", raw)
    if m_d:
        days += float(m_d.group(1))
    m_hm = re.search(r"(\d+):(\d+),", raw)
    if m_hm:
        days += (int(m_hm.group(1)) + int(m_hm.group(2)) / 60.0) / 24.0
    else:
        m_min = re.search(r"up\s+(\d+)\s+min", raw)
        if m_min:
            days += int(m_min.group(1)) / 1440.0
    return round(days, 2)


def parse_cpu_time_seconds(tm: str) -> int:
    m = re.match(r"^(?:(\d+)-)?(\d+):(\d+):(\d+)$", tm.strip())
    if not m:
        return 0
    return (
        int(m.group(1) or 0) * 86400
        + int(m.group(2)) * 3600
        + int(m.group(3)) * 60
        + int(m.group(4))
    )


def parse_du_lines(lines: list[str], min_kb: int = 0) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for line in lines:
        m = re.match(r"^\s*(\d+)\s+(.+)$", line.strip())
        if m:
            kb = int(m.group(1))
            if kb >= min_kb:
                out.append((m.group(2).strip(), kb * 1024))
    return out


def parse_diskstats_text(
    text: str,
    installed_pkgs: set[str],
    third_party_pkgs: set[str],
) -> tuple[list[AppDiskUsage], list[AppDiskUsage], int]:
    """Parse `dumpsys diskstats` and cross-check against `pm list packages` to eliminate stale uninstalled apps."""
    m_pkg = re.search(r"Package Names:\s*(\[.*?\])", text, re.S)
    m_app = re.search(r"App Sizes:\s*(\[.*?\])", text, re.S)
    m_data = re.search(r"App Data Sizes:\s*(\[.*?\])", text, re.S)
    m_cache = re.search(r"Cache Sizes:\s*(\[.*?\])", text, re.S)
    if not (m_pkg and m_app and m_data and m_cache):
        return [], [], 0

    pkgs = json.loads(m_pkg.group(1))
    apps = json.loads(m_app.group(1))
    datas = json.loads(m_data.group(1))
    caches = json.loads(m_cache.group(1))

    active: list[AppDiskUsage] = []
    stale: list[AppDiskUsage] = []
    total_active_cache = 0

    for pkg, apk_b, data_b, cache_b in zip(pkgs, apps, datas, caches):
        rule = lookup_package(pkg)
        is_inst = (pkg in installed_pkgs) if installed_pkgs else True
        item = AppDiskUsage(
            package_name=pkg,
            label=rule.label,
            apk_bytes=int(apk_b),
            data_bytes=int(data_b),
            cache_bytes=int(cache_b),
            is_installed=is_inst,
            is_third_party=(pkg in third_party_pkgs),
            hint=rule.hint,
        )
        if is_inst:
            active.append(item)
            total_active_cache += int(cache_b)
        elif item.total_bytes >= 10 * 1024 * 1024:
            stale.append(item)

    active.sort(key=lambda x: x.total_bytes, reverse=True)
    stale.sort(key=lambda x: x.total_bytes, reverse=True)
    return active, stale, total_active_cache


def find_duplicate_candidates(files: list[tuple[str, int]]) -> list[tuple[str, str, int]]:
    """Return candidate (keep_path, dup_path, size_bytes) pairs to verify via real MD5 on device."""
    # Group by identical KB size (>= 1 MB), then prefer clean names as primary copy
    by_size: dict[int, list[str]] = {}
    for path, size_b in files:
        if size_b < 1024 * 1024:
            continue
        # Ignore internal app cache / Android/data paths here
        if "/Android/data/" in path:
            continue
        by_size.setdefault(size_b, []).append(path)

    pairs: list[tuple[str, str, int]] = []
    seen_dups: set[str] = set()

    for size_b, paths in by_size.items():
        if len(paths) < 2 or len(paths) > 8:
            continue

        def _primary_score(p: str) -> tuple[int, int, str]:
            name = posixpath.basename(p)
            has_copy_suffix = 1 if re.search(r"\s*\(\d+\)\.[^.]+$", name) else 0
            in_mt2 = 1 if "/MT2/" in p else 0
            return (has_copy_suffix, in_mt2, len(name), p)

        ordered = sorted(paths, key=_primary_score)
        primary = ordered[0]
        for other in ordered[1:]:
            if other not in seen_dups:
                seen_dups.add(other)
                pairs.append((primary, other, size_b))

    return pairs[:25]


def find_extracted_zip_candidates(
    installers_archives: list[tuple[str, int]],
    download_dirs: list[str],
) -> list[tuple[str, str, int]]:
    """Return (zip_path, extracted_dir_path, size_bytes) when a matching extracted sibling folder exists."""
    dir_set = {d.rstrip("/") for d in download_dirs if d.strip()}
    # Build normalized map per parent dir
    by_parent: dict[str, list[str]] = {}
    for d in dir_set:
        by_parent.setdefault(posixpath.dirname(d), []).append(d)

    matches: list[tuple[str, str, int]] = []
    for path, size_b in installers_archives:
        lower = path.lower()
        if not (lower.endswith(".zip") or lower.endswith(".7z") or lower.endswith(".rar")):
            continue
        if "/Android/data/" in path:
            continue
        parent = posixpath.dirname(path)
        stem = posixpath.splitext(posixpath.basename(path))[0]
        norm_stem = re.sub(r"[\s_()（）]+", "", stem).lower()
        if len(norm_stem) < 2:
            continue
        for cand_dir in by_parent.get(parent, []):
            dir_name = posixpath.basename(cand_dir)
            norm_dir = re.sub(r"[\s_()（）]+", "", dir_name).lower()
            if norm_dir == norm_stem or norm_dir == re.sub(r"\d+$", "", norm_stem):
                matches.append((path, cand_dir, size_b))
                break
    return matches


def select_older_versioned_zips(zip_entries: list[tuple[str, int]]) -> tuple[Optional[str], list[tuple[str, int]]]:
    """Given QQ wxa_dynamic_pkg_release_*-<build>-release.zip entries, preserve highest build & flag older ones."""
    if len(zip_entries) <= 1:
        return None, []
    parsed: list[tuple[tuple[int, ...], str, int]] = []
    for path, size_b in zip_entries:
        name = posixpath.basename(path)
        nums = tuple(int(x) for x in re.findall(r"\d+", name))
        parsed.append((nums, path, size_b))
    parsed.sort(key=lambda x: x[0], reverse=True)
    newest_path = parsed[0][1]
    older = [(p, sz) for _, p, sz in parsed[1:]]
    return newest_path, older


def find_orphaned_app_dirs(
    data_dirs: list[tuple[str, int]],
    obb_dirs: list[tuple[str, int]],
    installed_pkgs: set[str],
    known_pkgs: set[str],
    min_bytes: int = 2 * 1024 * 1024,
) -> list[tuple[str, str, int, str]]:
    """Detect residual Android/data or Android/obb folders belonging to already-uninstalled apps."""
    if not installed_pkgs:
        return []
    known = installed_pkgs | known_pkgs
    pkg_re = re.compile(r"^[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)+$")
    orphans: list[tuple[str, str, int, str]] = []
    for entries, kind in ((data_dirs, "Android/data"), (obb_dirs, "Android/obb")):
        for path, size_b in entries:
            if size_b < min_bytes:
                continue
            base = posixpath.basename(path.rstrip("/"))
            if not pkg_re.match(base):
                continue
            if base not in known:
                orphans.append((path, base, size_b, kind))
    orphans.sort(key=lambda x: -x[2])
    return orphans


class DeviceScanner:
    """100% read-only comprehensive Android storage & background process scanner."""

    def __init__(self, adb: AdbClient) -> None:
        self.adb = adb

    def scan(
        self,
        serial: str,
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        large_file_min_mb: int = 50,
    ) -> ScanReport:
        def emit(pct: int, msg: str) -> None:
            if cancel_event and cancel_event.is_set():
                raise ScanCancelledError("扫描已由用户取消")
            if progress_cb:
                progress_cb(pct, msg)

        min_mb = max(10, int(large_file_min_mb))
        stage1_script = STAGE1_SCRIPT.replace("__LARGE_MIN_MB__", str(min_mb))

        emit(5, "正在连接设备并采集基础信息与外部存储目录...")
        stage1_out = self.adb.run_shell_script(serial, stage1_script, timeout=120, cancel_event=cancel_event)
        s1 = parse_sections(stage1_out)

        emit(35, "正在读取应用空间统计 (dumpsys diskstats)...")
        diskstats_raw = self.adb.shell(serial, "dumpsys diskstats 2>/dev/null", timeout=35, cancel_event=cancel_event)

        emit(50, "正在扫描运行内存、后台进程、CPU 累计耗时与权限配置...")
        stage2_out = self.adb.run_shell_script(serial, STAGE2_PROCS_SCRIPT, timeout=60, cancel_event=cancel_event)
        s2 = parse_sections(stage2_out)

        device = self._parse_device_info(serial, s1, s2)
        installed_pkgs = {
            l.strip()[len("package:") :].strip()
            for l in s1.get("===PKGS_ALL===", [])
            if l.strip().startswith("package:")
        }
        known_pkgs = {
            l.strip()[len("package:") :].strip()
            for l in s1.get("===PKGS_KNOWN_ALL===", [])
            if l.strip().startswith("package:")
        }
        third_party_pkgs = {
            l.strip()[len("package:") :].strip()
            for l in s1.get("===PKGS_3RD===", [])
            if l.strip().startswith("package:")
        }
        disabled_pkgs_raw = sorted(
            {
                l.strip()[len("package:") :].strip()
                for l in s1.get("===PKGS_DISABLED===", [])
                if l.strip().startswith("package:")
            }
        )
        device.installed_package_count = len(installed_pkgs)

        app_usages, stale_apps, total_diskstats_cache = parse_diskstats_text(
            diskstats_raw, installed_pkgs, third_party_pkgs
        )
        device.stale_diskstats_count = len(stale_apps)

        # Build storage items + verify MD5 duplicates & extracted zips on device
        emit(72, "正在执行 MD5 重复文件校验、孤儿残留比对与已解压包核对...")
        safe_items, large_items, top_dirs = self._build_storage_items(
            serial, s1, installed_pkgs, known_pkgs, total_diskstats_cache, cancel_event, min_mb
        )

        # Parse process & permission audit + query standby buckets for key flagged apps
        emit(88, "正在查询关键后台进程待机分组与耗电特征...")
        (
            processes,
            doze_wl,
            acc_svcs,
            notif_listeners,
            wakelocks,
        ) = self._build_process_audit(serial, s2, device.uptime_days, cancel_event)

        disabled_items = [
            DisabledPackageItem(
                package_name=p,
                label=lookup_package(p).label,
                hint=lookup_package(p).hint,
            )
            for p in disabled_pkgs_raw
        ]

        warnings: list[str] = []
        if device.uptime_days >= 30:
            warnings.append(
                f"设备已连续开机 {device.uptime_days:.1f} 天未重启，建议完成调整后顺手重启以释放内核与 ZRAM 碎片。"
            )
        if device.stale_diskstats_count > 0:
            warnings.append(
                f"检测到 {device.stale_diskstats_count} 个已卸载应用残留在系统 diskstats 缓存中，已自动过滤避免误报。"
            )
        if device.zram_total_kb > 0 and (device.zram_used_kb / device.zram_total_kb) >= 0.9:
            warnings.append("ZRAM 交换区已使用超过 90%，清理常驻后台进程将明显改善流畅度。")

        emit(100, "只读扫描完成！")
        return ScanReport(
            device=device,
            safe_items=safe_items,
            large_items=large_items,
            top_dirs=top_dirs,
            app_usages=app_usages,
            stale_apps=stale_apps,
            processes=processes,
            doze_whitelist=doze_wl,
            accessibility_services=acc_svcs,
            notification_listeners=notif_listeners,
            disabled_packages=disabled_items,
            wakelock_summary=wakelocks,
            scan_timestamp=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            warnings=warnings,
        )

    def _parse_device_info(
        self,
        serial: str,
        s1: dict[str, list[str]],
        s2: dict[str, list[str]],
    ) -> DeviceInfo:
        kv: dict[str, str] = {}
        for l in s1.get("===DEVICE_INFO===", []):
            if "=" in l:
                k, v = l.split("=", 1)
                kv[k.strip()] = v.strip()

        rom_parts: list[str] = []
        if kv.get("oneui"):
            ou = parse_oneui_version(kv["oneui"])
            if ou:
                rom_parts.append(ou)
        if kv.get("oplusrom"):
            rom_parts.append(f"ColorOS {kv['oplusrom']}")
        if kv.get("hyperos"):
            rom_parts.append(f"HyperOS {kv['hyperos']}")
        elif kv.get("miui"):
            rom_parts.append(f"MIUI {kv['miui']}")

        dev = DeviceInfo(
            serial=serial,
            manufacturer=kv.get("manufacturer", ""),
            brand=kv.get("brand", ""),
            model=kv.get("model", ""),
            market_name=kv.get("oplus_market") or kv.get("marketname") or "",
            android_version=kv.get("android", ""),
            sdk_int=int(kv["sdk"]) if kv.get("sdk", "").isdigit() else 0,
            rom_name=" / ".join(rom_parts) if rom_parts else "Android",
            build_display=kv.get("display", ""),
            uptime_raw=kv.get("uptime", ""),
            uptime_days=parse_uptime_days(kv.get("uptime", "")),
        )

        # Battery
        status_map = {"2": "充电中", "3": "未充电", "4": "未充电", "5": "已充满"}
        for l in s1.get("===BATTERY===", []):
            s = l.strip()
            if s.startswith("level:"):
                val = s.split(":", 1)[1].strip()
                if val.isdigit():
                    dev.battery_level = int(val)
            elif s.startswith("status:"):
                val = s.split(":", 1)[1].strip()
                dev.battery_status = status_map.get(val, "")

        # Storage df -k
        for l in s1.get("===DF===", []):
            m = re.match(r"^\S+\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+%", l.strip())
            if m:
                dev.storage_total_bytes = int(m.group(1)) * 1024
                dev.storage_used_bytes = int(m.group(2)) * 1024
                dev.storage_free_bytes = int(m.group(3)) * 1024
                break

        # diskstats_cache.json timestamp
        for l in s1.get("===DISKSTATS_CACHE_STAT===", []):
            if l.strip().startswith("Modify:"):
                dev.diskstats_mtime = l.split("Modify:", 1)[1].strip()[:19]
                break

        # RAM & ZRAM from meminfo
        for l in s2.get("===MEMINFO_FULL===", []):
            s = l.strip()
            m_tot = re.match(r"^Total RAM:\s*([\d,]+)K", s)
            if m_tot:
                dev.ram_total_kb = int(m_tot.group(1).replace(",", ""))
            m_used = re.match(r"^Used RAM:\s*([\d,]+)K", s)
            if m_used:
                dev.ram_used_kb = int(m_used.group(1).replace(",", ""))
            m_free = re.match(r"^Free RAM:\s*([\d,]+)K", s)
            if m_free:
                dev.ram_free_kb = int(m_free.group(1).replace(",", ""))
            m_zram = re.match(r"^ZRAM:\s*([\d,]+)K physical used for\s*([\d,]+)K in swap \(([\d,]+)K total swap\)", s)
            if m_zram:
                dev.zram_used_kb = int(m_zram.group(2).replace(",", ""))
                dev.zram_total_kb = int(m_zram.group(3).replace(",", ""))

        return dev

    def _build_storage_items(
        self,
        serial: str,
        s1: dict[str, list[str]],
        installed_pkgs: set[str],
        known_pkgs: set[str],
        total_diskstats_cache: int,
        cancel_event: Optional[threading.Event] = None,
        large_file_min_mb: int = 50,
    ) -> tuple[list[StorageItem], list[StorageItem], list[tuple[str, int]]]:
        safe_items: list[StorageItem] = []
        large_items: list[StorageItem] = []
        top_dirs = parse_du_lines(s1.get("===SDCARD_TOP===", []), min_kb=1024)

        # 1. System pm trim-caches item (covers internal /data/data/*/cache + external caches)
        if total_diskstats_cache >= 50 * 1024 * 1024:
            safe_items.append(
                StorageItem(
                    id="sys_trim_caches",
                    title="全机应用内部与系统缓存 (pm trim-caches)",
                    category="系统与应用缓存",
                    path="Android PackageManager Cache",
                    size_bytes=total_diskstats_cache,
                    risk=RiskLevel.SAFE,
                    action=StorageActionKind.TRIM_CACHES,
                    description="调用系统原生 pm trim-caches 接口安全回收所有应用私有缓存，不丢失任何登录状态或聊天记录。",
                    recommended=True,
                )
            )

        # 2. External Android/data/*/cache directories (>= 2 MB)
        for path, size_b in parse_du_lines(s1.get("===ANDROID_DATA_CACHES===", []), min_kb=2048):
            m_pkg = re.search(r"/Android/data/([^/]+)/cache$", path)
            pkg = m_pkg.group(1) if m_pkg else ""
            label = lookup_package(pkg).label if pkg else path
            safe_items.append(
                StorageItem(
                    id=f"ext_cache:{pkg or path}",
                    title=f"{label} 外部缓存 ({pkg})",
                    category="应用外部缓存",
                    path=path,
                    size_bytes=size_b,
                    risk=RiskLevel.SAFE,
                    action=StorageActionKind.CLEAN_DIR,
                    description="清空应用外部 cache 目录内容（保留空目录），可完全安全重建。",
                    recommended=True,
                    package_name=pkg,
                )
            )

        # 3. Curated safe app subdirs (QQ logs/caches, QQ Music DataTransport, etc.)
        rule_map = {
            f"/storage/emulated/0/Android/data/{r.package}/{r.rel_path}": r
            for r in SAFE_APP_SUBDIR_RULES
        }
        for path, size_b in parse_du_lines(s1.get("===CURATED_APP_SUBDIRS===", []), min_kb=2048):
            r = rule_map.get(path)
            if r:
                safe_items.append(
                    StorageItem(
                        id=f"curated:{r.package}:{r.rel_path}",
                        title=r.title,
                        category=r.category,
                        path=path,
                        size_bytes=size_b,
                        risk=RiskLevel.SAFE,
                        action=StorageActionKind.CLEAN_DIR,
                        description=r.description,
                        recommended=True,
                        package_name=r.package,
                    )
                )

        # 4. QQ wxminiapp older duplicate runtime zips (preserve newest!)
        wxa_entries = parse_du_lines(s1.get("===QQ_WXA_ZIPS===", []), min_kb=1024)
        newest_wxa, older_wxa = select_older_versioned_zips(wxa_entries)
        if newest_wxa and older_wxa:
            older_total = sum(sz for _, sz in older_wxa)
            safe_items.append(
                StorageItem(
                    id="qq_wxa_old_zips",
                    title=f"QQ 小程序历史旧版运行时包 ({len(older_wxa)} 份旧版)",
                    category="App 日志与播放缓存",
                    path=posixpath.dirname(newest_wxa),
                    size_bytes=older_total,
                    risk=RiskLevel.SAFE,
                    action=StorageActionKind.KEEP_LATEST_ZIP,
                    description=f"自动保留最新版 {posixpath.basename(newest_wxa)}，仅删除其余 {len(older_wxa)} 份过期版本压缩包。",
                    recommended=True,
                    keep_path=newest_wxa,
                    package_name="com.tencent.mobileqq",
                    detail_paths=[p for p, _ in older_wxa],
                )
            )

        # 5. Thumbnails, Trash & Root Logs
        for path, size_b in parse_du_lines(s1.get("===TRASH_THUMB===", []), min_kb=1024):
            base = posixpath.basename(path)
            safe_items.append(
                StorageItem(
                    id=f"thumb_trash:{path}",
                    title=f"缩略图 / 回收站残留 ({posixpath.basename(posixpath.dirname(path))}/{base})",
                    category="缩略图与回收站",
                    path=path,
                    size_bytes=size_b,
                    risk=RiskLevel.SAFE,
                    action=StorageActionKind.CLEAN_DIR,
                    description="系统自动生成的缩略图或回收站残留，清理后相册会按需重建。",
                    recommended=True,
                )
            )

        for path, size_b in parse_du_lines(s1.get("===ROOT_LOGS===", []), min_kb=512):
            safe_items.append(
                StorageItem(
                    id=f"root_log:{path}",
                    title=f"根目录日志文件 ({posixpath.basename(path)})",
                    category="缩略图与回收站",
                    path=path,
                    size_bytes=size_b,
                    risk=RiskLevel.SAFE,
                    action=StorageActionKind.DELETE_FILE,
                    description="存储根目录遗留的文本日志。",
                    recommended=True,
                )
            )

        # 6. Verified MD5 duplicates & verified extracted zips
        cand_files = parse_du_lines(s1.get("===CANDIDATE_FILES===", []), min_kb=1024)
        dup_candidates = find_duplicate_candidates(cand_files)
        installers_archives = parse_du_lines(s1.get("===INSTALLERS_ARCHIVES===", []), min_kb=5120)
        dl_dirs = [d.strip() for d in s1.get("===DOWNLOAD_DIRS===", []) if d.strip()]
        ext_candidates = find_extracted_zip_candidates(installers_archives, dl_dirs)

        if dup_candidates or ext_candidates:
            verify_lines = ["#!/system/bin/sh", 'echo "===MD5_RESULTS==="']
            unique_paths: list[str] = []
            for kp, dp, _ in dup_candidates:
                for x in (kp, dp):
                    if x not in unique_paths:
                        unique_paths.append(x)
            for p in unique_paths:
                verify_lines.append(f"md5sum {shlex.quote(p)} 2>/dev/null")
            verify_lines.append('echo "===EXT_DIR_COUNTS==="')
            for zp, ed, _ in ext_candidates:
                verify_lines.append(
                    f'cnt=$(ls -A {shlex.quote(ed)} 2>/dev/null | wc -l); echo "$cnt|{ed}"'
                )

            v_out = self.adb.run_shell_script(
                serial, "\n".join(verify_lines) + "\n", timeout=60, cancel_event=cancel_event
            )
            vs = parse_sections(v_out)

            md5_map: dict[str, str] = {}
            for l in vs.get("===MD5_RESULTS===", []):
                m = re.match(r"^([0-9a-fA-F]{32})\s+(.+)$", l.strip())
                if m:
                    md5_map[m.group(2).strip()] = m.group(1).lower()

            for kp, dp, size_b in dup_candidates:
                m1 = md5_map.get(kp)
                m2 = md5_map.get(dp)
                if m1 and m2 and m1 == m2:
                    safe_items.append(
                        StorageItem(
                            id=f"dup:{dp}",
                            title=f"重复文件 ({posixpath.basename(dp)})",
                            category="已验 MD5 重复与旧包",
                            path=dp,
                            size_bytes=size_b,
                            risk=RiskLevel.SAFE,
                            action=StorageActionKind.DELETE_DUP_FILE,
                            description=f"已校验 MD5 完全一致 ({m1[:8]}...)，删除此副本并完整保留主文件：{kp}",
                            recommended=True,
                            keep_path=kp,
                            expected_md5=m1,
                        )
                    )

            non_empty_dirs: set[str] = set()
            for l in vs.get("===EXT_DIR_COUNTS===", []):
                if "|" in l:
                    cnt_s, dpath = l.split("|", 1)
                    if cnt_s.strip().isdigit() and int(cnt_s.strip()) > 0:
                        non_empty_dirs.add(dpath.strip())

            for zp, ed, size_b in ext_candidates:
                if ed in non_empty_dirs:
                    safe_items.append(
                        StorageItem(
                            id=f"extzip:{zp}",
                            title=f"已解压的压缩包 ({posixpath.basename(zp)})",
                            category="已验 MD5 重复与旧包",
                            path=zp,
                            size_bytes=size_b,
                            risk=RiskLevel.SAFE,
                            action=StorageActionKind.DELETE_EXTRACTED_ZIP,
                            description=f"同目录已存在非空解压文件夹：{ed}",
                            recommended=True,
                            keep_path=ed,
                        )
                    )

        # 7. Old APK/APKS/XAPK installers (> 5 MB, outside Android/data)
        already_listed = {i.path for i in safe_items}
        for path, size_b in installers_archives:
            if path in already_listed or "/Android/data/" in path:
                continue
            low = path.lower()
            if low.endswith((".apk", ".apks", ".apkm", ".xapk")):
                safe_items.append(
                    StorageItem(
                        id=f"old_apk:{path}",
                        title=f"残留安装包 ({posixpath.basename(path)})",
                        category="已验 MD5 重复与旧包",
                        path=path,
                        size_bytes=size_b,
                        risk=RiskLevel.MODERATE,
                        action=StorageActionKind.DELETE_FILE,
                        description="安装完成后遗留的安装包文件；如不再需要重新安装可勾选删除。",
                        recommended=False,
                    )
                )

        # 7b. Orphaned residual directories of already-uninstalled apps (Android/data & Android/obb)
        data_all = parse_du_lines(s1.get("===ANDROID_DATA_ALL===", []), min_kb=2048)
        obb_all = parse_du_lines(s1.get("===ANDROID_OBB_ALL===", []), min_kb=2048)
        for o_path, o_pkg, o_size, o_kind in find_orphaned_app_dirs(data_all, obb_all, installed_pkgs, known_pkgs):
            safe_items.append(
                StorageItem(
                    id=f"orphan:{o_path}",
                    title=f"已卸载应用残留 ({o_pkg})",
                    category="已卸载残留目录",
                    path=o_path,
                    size_bytes=o_size,
                    risk=RiskLevel.MODERATE,
                    action=StorageActionKind.REMOVE_ORPHAN_DIR,
                    description=f"该包名当前未安装在设备中，{o_kind} 下遗留了孤儿数据目录（删除前将再次校验 pm path 确认未安装）。",
                    recommended=False,
                    package_name=o_pkg,
                )
            )

        # 8. Large personal files (> threshold MB, outside Android/data — NEVER pre-checked!)
        for path, size_b in parse_du_lines(s1.get("===LARGE_FILES===", []), min_kb=large_file_min_mb * 1024):
            if "/Android/data/" in path or path in already_listed:
                continue
            parent = posixpath.basename(posixpath.dirname(path))
            large_items.append(
                StorageItem(
                    id=f"large:{path}",
                    title=posixpath.basename(path),
                    category=parent or "大文件",
                    path=path,
                    size_bytes=size_b,
                    risk=RiskLevel.CAUTION,
                    action=StorageActionKind.DELETE_FILE,
                    description="个人大体积文件（视频/压缩包/PDF等），默认不勾选，请确认已备份后再决定是否删除。",
                    recommended=False,
                )
            )

        safe_items.sort(key=lambda x: (0 if x.recommended else 1, -x.size_bytes))
        large_items.sort(key=lambda x: -x.size_bytes)
        return safe_items, large_items, top_dirs

    def _build_process_audit(
        self,
        serial: str,
        s2: dict[str, list[str]],
        uptime_days: float,
        cancel_event: Optional[threading.Event] = None,
    ) -> tuple[list[ProcessAuditItem], list[str], list[str], list[str], list[str]]:
        # Parse Doze user whitelist
        doze_wl: list[str] = []
        acc_svcs: list[str] = []
        notif_listeners: list[str] = []

        for l in s2.get("===WHITELIST_ACCESS===", []):
            s = l.strip()
            if s.startswith("ACCESSIBILITY="):
                val = s[len("ACCESSIBILITY=") :].strip()
                if val and val != "null":
                    acc_svcs = [x.strip() for x in val.split(":") if x.strip()]
            elif s.startswith("NOTIF_LISTENERS="):
                val = s[len("NOTIF_LISTENERS=") :].strip()
                if val and val != "null":
                    notif_listeners = [x.strip() for x in val.split(":") if x.strip()]
            elif s.startswith("user,"):
                parts = s.split(",")
                if len(parts) >= 2 and parts[1].strip():
                    doze_wl.append(parts[1].strip())

        acc_by_pkg = {c.split("/", 1)[0]: c for c in acc_svcs if "/" in c}
        nl_by_pkg = {c.split("/", 1)[0]: c for c in notif_listeners if "/" in c}
        doze_set = set(doze_wl)

        # Parse FGS
        fgs_by_pkg: dict[str, list[str]] = {}
        cur_svc = ""
        for l in s2.get("===FGS_SERVICES===", []):
            s = l.strip()
            if "ServiceRecord{" in s:
                cur_svc = s
            elif "isForeground=true" in s and cur_svc:
                m = re.search(r"\su0\s+([^\s\}]+)", cur_svc)
                if m:
                    comp = m.group(1)
                    pkg = comp.split("/", 1)[0]
                    fgs_by_pkg.setdefault(pkg, []).append(comp)

        # Parse RSS from meminfo (aggregate by base package)
        rss_by_pkg: dict[str, int] = {}
        in_rss = False
        for l in s2.get("===MEMINFO_FULL===", []):
            if "Total RSS by process:" in l or "Total PSS by process:" in l:
                in_rss = True
                continue
            if in_rss:
                if not l.strip():
                    if rss_by_pkg:
                        break
                    continue
                m = re.match(r"^\s*([\d,]+)K:\s*(\S+)\s+\(pid", l)
                if m:
                    kb = int(m.group(1).replace(",", ""))
                    proc = m.group(2)
                    pkg = proc.split(":")[0]
                    rss_by_pkg[pkg] = rss_by_pkg.get(pkg, 0) + kb

        # Parse cumulative CPU time from PS_ALL
        cpu_by_pkg: dict[str, tuple[int, str, str]] = {}  # pkg -> (secs, time_str, proc_name)
        for l in s2.get("===PS_ALL===", [])[1:]:
            parts = l.split(None, 4)
            if len(parts) < 5:
                continue
            pid, user, rss_s, tm, args = parts
            if args.startswith("["):
                continue
            secs = parse_cpu_time_seconds(tm)
            proc = args.split()[0]
            pkg = proc.split(":")[0]
            if "." not in pkg:
                continue
            prev_secs = cpu_by_pkg.get(pkg, (0, "00:00:00", proc))[0]
            if secs >= prev_secs:
                cpu_by_pkg[pkg] = (secs + prev_secs if pkg in cpu_by_pkg else secs, tm, proc)

        # Parse live top CPU %
        live_cpu_by_pkg: dict[str, float] = {}
        for l in s2.get("===TOP===", []):
            parts = l.split()
            if len(parts) >= 12 and parts[0].isdigit():
                try:
                    cpu_pct = float(parts[8])
                    proc = parts[11]
                    pkg = proc.split(":")[0]
                    if "." in pkg:
                        live_cpu_by_pkg[pkg] = max(live_cpu_by_pkg.get(pkg, 0.0), cpu_pct)
                except ValueError:
                    pass

        # Parse active non-cached LRU states
        lru_by_pkg: dict[str, str] = {}
        for l in s2.get("===LRU_PROCS===", []):
            if re.search(r"\bcch\b|\bCCH\b|cch-empty|cch-act|cch-client", l, re.I):
                continue
            m = re.search(r"^\s*#\s*\d+:\s+(\S+)\s+(\S+)\s+\S+\s+\d+:([^/\s]+)", l)
            if m:
                state = f"{m.group(1)}/{m.group(2)}"
                pkg = m.group(3).split(":")[0]
                if pkg not in lru_by_pkg:
                    lru_by_pkg[pkg] = state

        # Union of all interesting packages
        candidate_pkgs: set[str] = set()
        candidate_pkgs.update(doze_set)
        candidate_pkgs.update(acc_by_pkg.keys())
        candidate_pkgs.update(nl_by_pkg.keys())
        candidate_pkgs.update(fgs_by_pkg.keys())
        for pkg, kb in rss_by_pkg.items():
            if kb >= 60 * 1024 and "." in pkg:
                candidate_pkgs.add(pkg)
        for pkg, (secs, _, _) in cpu_by_pkg.items():
            if secs >= 60:
                candidate_pkgs.add(pkg)
        for pkg in lru_by_pkg:
            if "." in pkg:
                candidate_pkgs.add(pkg)

        # Filter out pure core Android OS plumbing unless it's in user whitelist / high interest
        filtered_pkgs = [
            p for p in candidate_pkgs
            if not is_core_protected(p) or p in doze_set or p in acc_by_pkg or p in nl_by_pkg
        ]

        # Batch-query standby buckets for top 25 non-core packages
        query_pkgs = [p for p in filtered_pkgs if not is_core_protected(p)][:30]
        bucket_map: dict[str, int] = {}
        if query_pkgs:
            b_lines = ["#!/system/bin/sh"]
            for p in query_pkgs:
                b_lines.append(f'echo "{p}=$(am get-standby-bucket {shlex.quote(p)} 2>/dev/null)"')
            b_out = self.adb.run_shell_script(
                serial, "\n".join(b_lines) + "\n", timeout=25, cancel_event=cancel_event
            )
            for l in b_out.splitlines():
                if "=" in l:
                    k, v = l.split("=", 1)
                    if v.strip().isdigit():
                        bucket_map[k.strip()] = int(v.strip())

        items: list[ProcessAuditItem] = []
        uptime_hrs = max(1.0, uptime_days * 24.0)

        for pkg in filtered_pkgs:
            rule = lookup_package(pkg)
            core = is_core_protected(pkg)
            rss_kb = rss_by_pkg.get(pkg, 0)
            cpu_secs, cpu_tm, proc_name = cpu_by_pkg.get(pkg, (0, "00:00:00", pkg))
            live_pct = live_cpu_by_pkg.get(pkg, 0.0)
            in_doze = pkg in doze_set
            has_acc = pkg in acc_by_pkg
            has_nl = pkg in nl_by_pkg
            is_fgs = pkg in fgs_by_pkg
            bucket = bucket_map.get(pkg, -1)

            # Determine dynamic risk & recommendation
            risk = rule.risk
            actions = list(rule.suggested_actions)
            rec_parts: list[str] = []
            if rule.hint:
                rec_parts.append(rule.hint)

            cpu_min_per_day = (cpu_secs / 60.0) / max(0.5, uptime_days) if uptime_days > 0 else cpu_secs / 60.0
            if not core and not rule.keep_recommended:
                if live_pct >= 25.0 or (cpu_secs >= 1800 and cpu_min_per_day >= 5.0):
                    risk = RiskLevel.HIGH
                    rec_parts.insert(0, f"累计 CPU 偏高 ({cpu_tm})！")
                elif has_acc and "revoke_acc" not in actions:
                    rec_parts.append("挂载无障碍服务，不用时可关闭。")
                elif in_doze and "doze_remove" not in actions and rss_kb >= 80 * 1024:
                    rec_parts.append("位于 Doze 电池白名单中。")
            elif core:
                risk = RiskLevel.SAFE
                actions = []
                if not rec_parts:
                    rec_parts.append("系统核心组件，建议保持默认。")

            # Only show actionable or noteworthy items (avoid noisy low-impact system services)
            if core and not (in_doze or has_acc or has_nl):
                continue
            in_kb = pkg in PACKAGE_KB
            if not (in_doze or has_acc or has_nl or is_fgs or actions or in_kb or rss_kb >= 120 * 1024 or cpu_secs >= 300):
                continue

            items.append(
                ProcessAuditItem(
                    package_name=pkg,
                    process_name=proc_name,
                    label=rule.label,
                    rss_kb=rss_kb,
                    cpu_seconds=cpu_secs,
                    cpu_time_str=cpu_tm,
                    live_cpu_pct=live_pct,
                    is_foreground_service=is_fgs,
                    fgs_components=fgs_by_pkg.get(pkg, []),
                    lru_state=lru_by_pkg.get(pkg, ""),
                    in_doze_whitelist=in_doze,
                    has_accessibility=has_acc,
                    accessibility_component=acc_by_pkg.get(pkg, ""),
                    has_notif_listener=has_nl,
                    notif_listener_component=nl_by_pkg.get(pkg, ""),
                    standby_bucket=bucket,
                    risk=risk,
                    recommendation=" ".join(rec_parts) if rec_parts else "正常后台进程，按需保留。",
                    suggested_actions=actions,
                    is_system_core=core,
                )
            )

        risk_order = {RiskLevel.HIGH: 0, RiskLevel.MODERATE: 1, RiskLevel.CAUTION: 2, RiskLevel.SAFE: 3}
        items.sort(key=lambda x: (risk_order[x.risk], -x.cpu_seconds, -x.rss_kb))

        wakelocks = [
            l.strip()
            for l in s2.get("===WAKELOCKS===", [])[:12]
            if l.strip() and ("Wake Locks:" in l or "WAKE_LOCK" in l or "Suspend Blockers" in l)
        ]

        return items, doze_wl, acc_svcs, notif_listeners, wakelocks

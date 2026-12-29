<div align="center">

<img src="src/adb_tidy/assets/icon.png" width="92" alt="ADB Tidy Icon" />

# ✦ ADB Tidy

**No-Root Android Storage Auditor, Safe Cache/Duplicate Cleaner & Reversible Background Process Manager (ADB + PySide6)**

[![License: MIT-NC](https://img.shields.io/badge/License-MIT--NC-2DD4BF?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-38BDF8?style=flat-square)](pyproject.toml)
[![GUI: PySide6](https://img.shields.io/badge/GUI-PySide6%20Qt6-10B981?style=flat-square)](requirements.txt)
[![No Root Required](https://img.shields.io/badge/Android-No%20Root%20Required-F59E0B?style=flat-square)](#key-features)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-6366F1?style=flat-square)](#quick-start-from-source)

[简体中文](README.md) · **English** · [Contributing Rules](CONTRIBUTING.md)

</div>

![ADB Tidy Animated Promo](docs/promo.svg)

<details>
<summary>Click to view desktop dashboard screenshot</summary>

![Dashboard Dark](docs/screenshots/01_dashboard_dark.png)

</details>

---

## Key Features

### 1. Read-Only First, Safety Lock Always
- **100% Read-Only Scanning**: Inspects storage, app usage, duplicate files, running processes, CPU time, and special permissions without touching a single file. Supports canceling scans mid-flight.
- **4-Tier Risk Labels & True Numeric Sorting**: Clear `Safe` / `Moderate` / `Caution` / `High` badges; every table column sorts by real byte/KB/CPU numeric values.
- **Double Confirmation Safety Lock**: Selecting personal/large files, `pm clear`, OEM/system package freezes, protected daily apps (WeChat/QQ/Watch plugins/Shizuku), or Accessibility/Notification listener revocations automatically triggers a high-friction **second confirmation dialog** (checkbox + typing `YES` / `确认`).

### 2. Smart Storage Auditing & Backup-Before-Delete
- **System & App-Specific Safe Rules**: Native `pm trim-caches`, external `Android/data/*/cache`, `.thumbnails` / `.Trash`, curated log & streaming cache rules (preserving newest versioned runtimes and never touching local music or chat databases).
- **Orphaned Uninstalled App Folders**: Cross-checks `/sdcard/Android/data/*` and `Android/obb/*` against `pm list packages -u` to surface leftover folders from uninstalled apps, re-verifying `pm path` immediately before removal.
- **MD5-Verified Deduplication & Extracted Archive Checks**: Verifies identical MD5 on-device right before deleting redundant copies while preserving the primary copy.
- **Stale `diskstats` Filtering**: Cross-checks `dumpsys diskstats` against installed packages to eliminate ghost uninstalled apps from stale cache entries.
- **Right-Click `adb pull` Backup**: Pull any large file directly to your PC before deleting it.

### 3. Background Process Audit, Permission Surgery & One-Click Rollback
- **Cumulative CPU Time Tracking**: Surfaces silent battery drainers by cumulative CPU time since boot, RSS memory, foreground services, standby buckets, Doze whitelist, Accessibility services, and Notification listeners.
- **Surgical Permission Revocation**: Removes only the selected Accessibility service or Notification listener while leaving all other enabled services intact.
- **Automatic Pre-Change Snapshots & Rollback**: Saves a local snapshot (`~/.adb-tidy/snapshots/`) before mutating permissions/Doze/disabled states so you can roll back in one click.
- **Honest OEM Verification**: Re-checks `pm list packages -d` after freezing and honestly reports if strict ROMs (such as ColorOS) protect a system package.

### 4. Zero-Setup Bundled ADB, USB Hotplug & Wireless Debugging
- **Portable Windows Release**: GitHub Releases bundle unaltered official Google `platform-tools` (`adb.exe` + DLLs + `NOTICE.txt`) with `SHA256SUMS.txt` and windowless startup (no console popup).
- **In-App Official ADB Downloader**: One-click download straight from `dl.google.com` when running from source.
- **USB Hotplug Auto-Detection + Wireless ADB**: Automatically detects device connect/disconnect/authorization changes when idle, plus built-in Android 11+ wireless `adb pair` / `adb connect` dialog and interactive 5-step USB troubleshooting guide (charging-only cables, MTP file transfer mode, OEM toggles, 5037 port conflicts, one-click ADB server restart).

---

## Quick Start (From Source)

```bash
git clone https://github.com/shanyao114/adb-tidy.git
cd adb-tidy
pip install -r requirements.txt

# Optional: download official Google ADB into vendor/platform-tools/
python scripts/fetch_adb.py

# Launch (Windows silent launch without CMD window)
start.bat
# Or cross-platform:
python run.py
```

## Contributing Rules

All OEM & app rules live in [`src/adb_tidy/data/rules.json`](src/adb_tidy/data/rules.json), and local overrides can be placed in `~/.adb-tidy/user_rules.json`. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for details.

## License

Released under the **[MIT Non-Commercial License (MIT-NC)](LICENSE)** — free for personal, educational, and non-commercial use with attribution; commercial use or paid redistribution requires prior written permission. See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for upstream Android Platform-Tools (Apache 2.0) and PySide6 (LGPL-3.0) notices.

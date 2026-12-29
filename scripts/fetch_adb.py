"""Fetch official Google Android SDK Platform-Tools into vendor/platform-tools/."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from adb_tidy.core.adb import download_official_platform_tools, get_local_adb_dir


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    target = get_local_adb_dir()
    print(f"Target directory: {target}")
    adb_bin = download_official_platform_tools(
        target_dir=target,
        progress_cb=lambda cur, tot, msg: print(f"[{cur:3d}%] {msg}"),
    )
    print(f"Done! Bundled ADB ready at: {adb_bin}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

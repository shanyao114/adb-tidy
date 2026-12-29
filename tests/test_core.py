from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from adb_tidy.core.adb import AdbClient, ScanCancelledError, resolve_adb
from adb_tidy.core.cleaner import build_cleanup_script, classify_important_storage_items
from adb_tidy.core.formatting import format_bytes, format_standby_bucket
from adb_tidy.core.models import (
    DeviceInfo,
    RiskLevel,
    ScanReport,
    StorageActionKind,
    StorageItem,
)
from adb_tidy.core.process_manager import (
    ProcessActionRequest,
    ProcessManager,
    classify_important_process_requests,
    export_report_markdown,
    remove_from_colon_list,
)
from adb_tidy.core.rules import PACKAGE_KB, SAFE_APP_SUBDIR_RULES, is_core_protected, lookup_package
from adb_tidy.core.scanner import (
    find_duplicate_candidates,
    find_extracted_zip_candidates,
    find_orphaned_app_dirs,
    parse_cpu_time_seconds,
    parse_diskstats_text,
    parse_oneui_version,
    parse_uptime_days,
    select_older_versioned_zips,
)
from adb_tidy.core.storage_state import AppConfig, DeviceSnapshot, list_snapshots, save_snapshot


class TestCoreParsersAndSafety(unittest.TestCase):
    def test_parse_oneui_version(self) -> None:
        self.assertEqual(parse_oneui_version("50100"), "One UI 5.1")
        self.assertEqual(parse_oneui_version("80500"), "One UI 8.5")
        self.assertEqual(parse_oneui_version("60101"), "One UI 6.1.1")
        self.assertEqual(parse_oneui_version(""), "")

    def test_parse_uptime_and_cpu_time(self) -> None:
        self.assertAlmostEqual(parse_uptime_days("06:44:28 up 78 days,  7:47,  0 users"), 78.32, places=1)
        self.assertAlmostEqual(parse_uptime_days("06:31:24 up 7 days,  9:12,  0 users"), 7.38, places=1)
        self.assertEqual(parse_cpu_time_seconds("02:01:15"), 7275)
        self.assertEqual(parse_cpu_time_seconds("2-12:33:14"), 2 * 86400 + 12 * 3600 + 33 * 60 + 14)

    def test_diskstats_filters_stale_uninstalled_packages(self) -> None:
        sample = """
        Data-Free: 100000K / 200000K total = 50% free
        Package Names: ["com.tencent.mm", "com.hypergryph.endfield", "com.small.stale"]
        App Sizes: [1000000000, 15000000000, 1000000]
        App Data Sizes: [2000000000, 5000000000, 1000000]
        Cache Sizes: [500000000, 100000000, 500000]
        """
        active, stale, total_cache = parse_diskstats_text(
            sample,
            installed_pkgs={"com.tencent.mm"},
            third_party_pkgs={"com.tencent.mm"},
        )
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].package_name, "com.tencent.mm")
        self.assertEqual(total_cache, 500000000)
        self.assertEqual(len(stale), 1)
        self.assertEqual(stale[0].package_name, "com.hypergryph.endfield")

    def test_colon_list_surgery_preserves_other_services(self) -> None:
        raw = (
            "com.omarea.vtools/.AccessibilitySceneMode:"
            "li.songe.gkd/com.google.android.accessibility.selecttospeak.SelectToSpeakService:"
            "com.netease.uuremote/com.remote.provider.service.UURemoteAccessibilityService"
        )
        after = remove_from_colon_list(
            raw,
            "com.netease.uuremote/com.remote.provider.service.UURemoteAccessibilityService",
        )
        self.assertEqual(
            after,
            "com.omarea.vtools/.AccessibilitySceneMode:"
            "li.songe.gkd/com.google.android.accessibility.selecttospeak.SelectToSpeakService",
        )
        # Removing the only item returns empty string cleanly
        only = "com.samsung.android.carlink/com.samsung.android.carlink.common.service.AccessibilityService"
        self.assertEqual(remove_from_colon_list(only, "com.samsung.android.carlink"), "")

    def test_duplicate_candidate_primary_selection(self) -> None:
        files = [
            ("/storage/emulated/0/Download/photo (1).png", 3 * 1024 * 1024),
            ("/storage/emulated/0/Download/photo.png", 3 * 1024 * 1024),
            ("/storage/emulated/0/MT2/app.zip", 26 * 1024 * 1024),
            ("/storage/emulated/0/Download/app.zip", 26 * 1024 * 1024),
        ]
        pairs = find_duplicate_candidates(files)
        self.assertEqual(len(pairs), 2)
        pair_map = {dup: keep for keep, dup, _ in pairs}
        self.assertEqual(pair_map["/storage/emulated/0/Download/photo (1).png"], "/storage/emulated/0/Download/photo.png")
        self.assertEqual(pair_map["/storage/emulated/0/MT2/app.zip"], "/storage/emulated/0/Download/app.zip")

    def test_extracted_zip_detection(self) -> None:
        archives = [("/storage/emulated/0/Download/切图打包 (1).zip", 18 * 1024 * 1024)]
        dirs = ["/storage/emulated/0/Download/切图打包1"]
        matches = find_extracted_zip_candidates(archives, dirs)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0][1], "/storage/emulated/0/Download/切图打包1")

    def test_versioned_wxa_keeps_newest(self) -> None:
        entries = [
            ("/storage/emulated/0/.../wxa_dynamic_pkg_release_arm64-v8a-4.2.7-771-release.zip", 48_000_000),
            ("/storage/emulated/0/.../wxa_dynamic_pkg_release_arm64-v8a-4.2.7-1049-release.zip", 48_000_000),
            ("/storage/emulated/0/.../wxa_dynamic_pkg_release_arm64-v8a-4.2.7-1035-release.zip", 48_000_000),
        ]
        newest, older = select_older_versioned_zips(entries)
        self.assertTrue(newest and newest.endswith("1049-release.zip"))
        self.assertEqual(len(older), 2)

    def test_cleanup_script_guards_and_quoting(self) -> None:
        dup_item = StorageItem(
            id="dup:1",
            title="重复文件",
            category="重复",
            path="/storage/emulated/0/Download/file (1).png",
            size_bytes=3_000_000,
            risk=RiskLevel.SAFE,
            action=StorageActionKind.DELETE_DUP_FILE,
            keep_path="/storage/emulated/0/Download/file.png",
            expected_md5="deadbeef",
        )
        script = build_cleanup_script([dup_item])
        self.assertIn("md5sum", script)
        self.assertIn("find \"$d\" -mindepth 1 -delete", script)
        self.assertIn("'/storage/emulated/0/Download/file (1).png'", script)

    def test_core_protected_refuses_disable(self) -> None:
        self.assertTrue(is_core_protected("com.android.systemui"))
        self.assertTrue(is_core_protected("com.sec.android.app.launcher"))
        self.assertFalse(is_core_protected("com.samsung.android.app.sreminder"))

        class _DummyAdb:
            def shell(self, *args, **kwargs):
                raise AssertionError("Should never invoke shell for protected package!")

        mgr = ProcessManager(_DummyAdb())  # type: ignore[arg-type]
        res = mgr.execute_batch("TEST", [ProcessActionRequest("com.android.systemui", "disable")])
        self.assertEqual(res.failed_count, 1)
        self.assertIn("核心保护", res.results[0].message)

    def test_formatting_and_markdown_export(self) -> None:
        self.assertEqual(format_bytes(1024 * 1024 * 1024), "1.00 GB")
        self.assertEqual(format_standby_bucket(45), "45 (受限)")
        self.assertEqual(lookup_package("com.samsung.android.app.sreminder").label, "三星生活助手")
        rep = ScanReport(device=DeviceInfo(serial="DEMO123", brand="samsung", model="SM-S9080", android_version="13"))
        md = export_report_markdown(rep)
        self.assertIn("# ADB Tidy 设备扫描报告", md)
        self.assertIn("SM-S9080", md)

    def test_bundled_adb_resolution(self) -> None:
        res = resolve_adb()
        # Passes on machines with bundled or PATH adb, or cleanly returns missing
        self.assertIn(res.source, ("bundled", "path", "custom", "missing"))

    def test_adb_restart_server_sequence(self) -> None:
        from adb_tidy.core.adb import AdbClient

        calls: list[list[str]] = []
        client = AdbClient()
        client.run_raw = lambda args, **kwargs: calls.append(list(args))  # type: ignore[method-assign]
        client.restart_server()
        self.assertEqual(calls, [["kill-server"], ["start-server"]])

    def test_rules_json_loaded_cleanly(self) -> None:
        self.assertGreaterEqual(len(PACKAGE_KB), 40)
        self.assertGreaterEqual(len(SAFE_APP_SUBDIR_RULES), 10)
        self.assertTrue(PACKAGE_KB["com.tencent.mm"].keep_recommended)

    def test_orphan_dir_detection_and_cleanup_guard(self) -> None:
        data_dirs = [
            ("/storage/emulated/0/Android/data/com.tencent.mm", 500_000_000),
            ("/storage/emulated/0/Android/data/com.old.uninstalled.game", 850_000_000),
            ("/storage/emulated/0/Android/data/com.kept.otheruser", 100_000_000),
            ("/storage/emulated/0/Android/data/.Trash", 5_000_000),
        ]
        obb_dirs = [
            ("/storage/emulated/0/Android/obb/com.old.obbgame", 1_200_000_000),
        ]
        orphans = find_orphaned_app_dirs(
            data_dirs,
            obb_dirs,
            installed_pkgs={"com.tencent.mm"},
            known_pkgs={"com.tencent.mm", "com.kept.otheruser"},
        )
        orphan_pkgs = {pkg for _, pkg, _, _ in orphans}
        self.assertEqual(orphan_pkgs, {"com.old.uninstalled.game", "com.old.obbgame"})

        item = StorageItem(
            "o1", "已卸载残留", "已卸载残留目录",
            "/storage/emulated/0/Android/data/com.old.uninstalled.game",
            850_000_000, RiskLevel.MODERATE, StorageActionKind.REMOVE_ORPHAN_DIR,
            package_name="com.old.uninstalled.game",
        )
        script = build_cleanup_script([item])
        self.assertIn("if pm path com.old.uninstalled.game", script)
        self.assertIn("rm -rf /storage/emulated/0/Android/data/com.old.uninstalled.game", script)

    def test_config_and_snapshot_persistence_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_file = tmp_path / "config.json"
            cfg = AppConfig(theme="light", large_file_min_mb=100, auto_hotplug=False, last_wireless_addr="192.168.1.9:5555")
            cfg.save(cfg_file)
            loaded = AppConfig.load(cfg_file)
            self.assertEqual(loaded.theme, "light")
            self.assertEqual(loaded.large_file_min_mb, 100)
            self.assertFalse(loaded.auto_hotplug)
            self.assertEqual(loaded.last_wireless_addr, "192.168.1.9:5555")

            snap = DeviceSnapshot(
                snapshot_id="20261230_073000",
                serial="DEV01",
                created_at="2026-12-30 07:30:00",
                summary="test snapshot",
                accessibility_services="com.a/.AccSvc",
                accessibility_enabled="1",
                notification_listeners="com.sec.android.app.launcher/.NL",
                disabled_in_batch=["com.samsung.android.app.sreminder"],
                doze_removed_in_batch=["com.sec.android.daemonapp"],
            )
            save_snapshot(snap, base_dir=tmp_path)
            snaps = list_snapshots(serial="DEV01", base_dir=tmp_path)
            self.assertEqual(len(snaps), 1)
            self.assertEqual(snaps[0].disabled_in_batch, ["com.samsung.android.app.sreminder"])

            # Verify rollback invokes pm enable, doze +, accessibility & notification restore
            cmds: list[str] = []

            class _MockAdb:
                def shell(self, serial: str, command: str, timeout: int = 30) -> str:
                    cmds.append(command)
                    if command.startswith("pm list packages -d"):
                        return ""
                    if command.startswith("dumpsys deviceidle whitelist +"):
                        return "Added: com.sec.android.daemonapp"
                    return "Success"

            mgr = ProcessManager(_MockAdb())  # type: ignore[arg-type]
            summary = mgr.rollback_snapshot("DEV01", snaps[0])
            self.assertEqual(summary.failed_count, 0)
            joined = "\n".join(cmds)
            self.assertIn("pm enable com.samsung.android.app.sreminder", joined)
            self.assertIn("dumpsys deviceidle whitelist +com.sec.android.daemonapp", joined)
            self.assertIn("enabled_accessibility_services com.a/.AccSvc", joined)
            self.assertIn("cmd notification allow_listener com.sec.android.app.launcher/.NL", joined)

    def test_cancel_event_aborts_adb_immediately(self) -> None:
        client = AdbClient()
        ev = threading.Event()
        ev.set()
        with self.assertRaises(ScanCancelledError):
            client.run_raw(["devices"], cancel_event=ev)

    def test_important_storage_double_confirm_classification(self) -> None:
        safe_cache = StorageItem(
            "c1", "QQ 日志", "缓存", "/storage/emulated/0/Android/data/com.tencent.mobileqq/files/tencent/msflogs",
            300 * 1024 * 1024, RiskLevel.SAFE, StorageActionKind.CLEAN_DIR,
        )
        verified_dup = StorageItem(
            "d1", "重复副本", "重复", "/storage/emulated/0/Download/a (1).png",
            5 * 1024 * 1024, RiskLevel.SAFE, StorageActionKind.DELETE_DUP_FILE,
            keep_path="/storage/emulated/0/Download/a.png",
        )
        large_video = StorageItem(
            "v1", "ItTakesTwo.mp4", "123", "/storage/emulated/0/123/ItTakesTwo.mp4",
            15 * 1024**3, RiskLevel.CAUTION, StorageActionKind.DELETE_FILE,
        )
        personal_apk = StorageItem(
            "a1", "base.apk", "旧包", "/storage/emulated/0/Download/S Share/base.apk",
            20 * 1024 * 1024, RiskLevel.MODERATE, StorageActionKind.DELETE_FILE,
        )
        flagged = classify_important_storage_items([safe_cache, verified_dup, large_video, personal_apk])
        flagged_ids = {it.id for it, _ in flagged}
        self.assertNotIn("c1", flagged_ids)
        self.assertNotIn("d1", flagged_ids)
        self.assertIn("v1", flagged_ids)
        self.assertIn("a1", flagged_ids)

    def test_important_process_double_confirm_classification(self) -> None:
        reqs = [
            ProcessActionRequest("com.tencent.mm", "doze_remove"),              # keep_recommended -> MUST double confirm
            ProcessActionRequest("com.samsung.android.app.sreminder", "disable"),  # OEM system disable -> MUST double confirm
            ProcessActionRequest("com.sec.android.easyMover", "clear_data"),    # clear_data -> MUST double confirm
            ProcessActionRequest("com.netease.uuremote", "revoke_acc"),         # accessibility -> MUST double confirm
            ProcessActionRequest("com.eg.android.AlipayGphone", "force_stop"),  # simple force_stop -> NO double confirm
            ProcessActionRequest("com.samsung.android.bixby.agent", "enable"),  # reversible recovery -> NO double confirm
        ]
        flagged = classify_important_process_requests(reqs)
        flagged_pairs = {(r.package_name, r.action) for r, _ in flagged}
        self.assertIn(("com.tencent.mm", "doze_remove"), flagged_pairs)
        self.assertIn(("com.samsung.android.app.sreminder", "disable"), flagged_pairs)
        self.assertIn(("com.sec.android.easyMover", "clear_data"), flagged_pairs)
        self.assertIn(("com.netease.uuremote", "revoke_acc"), flagged_pairs)
        self.assertNotIn(("com.eg.android.AlipayGphone", "force_stop"), flagged_pairs)
        self.assertNotIn(("com.samsung.android.bixby.agent", "enable"), flagged_pairs)


if __name__ == "__main__":
    unittest.main()

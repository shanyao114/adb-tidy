from __future__ import annotations

from dataclasses import dataclass
import datetime
import shlex
import time
from typing import Callable, Optional

from .adb import AdbClient
from .models import ExecutionItemResult, ExecutionSummary, ScanReport
from .rules import is_core_protected, lookup_package
from .storage_state import DeviceSnapshot, make_snapshot_id, save_snapshot


def remove_from_colon_list(raw_value: str, match_token: str) -> str:
    """Safely remove entries matching a package or component from an Android colon-separated setting."""
    if not raw_value or raw_value.strip() == "null":
        return ""
    kept: list[str] = []
    for item in raw_value.split(":"):
        s = item.strip()
        if not s:
            continue
        if s == match_token or s.startswith(match_token + "/"):
            continue
        kept.append(s)
    return ":".join(kept)


@dataclass
class ProcessActionRequest:
    package_name: str
    action: str  # doze_remove, doze_add, revoke_acc, revoke_nl, restrict, force_stop, disable, enable, clear_data
    component: str = ""
    label: str = ""

    @property
    def display_target(self) -> str:
        name = self.label or lookup_package(self.package_name).label
        return f"{name} ({self.package_name})"


ACTION_LABELS = {
    "doze_remove": "移出 Doze 白名单",
    "doze_add": "恢复 Doze 白名单",
    "revoke_acc": "关闭无障碍权限",
    "revoke_nl": "关闭通知监听权限",
    "restrict": "设为受限后台 (restricted)",
    "force_stop": "强行停止进程",
    "disable": "冻结停用 (可逆)",
    "enable": "恢复启用",
    "clear_data": "清除应用数据 (pm clear)",
}

SYSTEM_OEM_PREFIXES = (
    "com.samsung.",
    "com.sec.",
    "com.android.",
    "com.google.android.",
    "com.oplus.",
    "com.heytap.",
    "com.oppo.",
    "com.nearme.",
    "com.miui.",
    "com.xiaomi.",
)


def classify_important_process_requests(
    requests: list[ProcessActionRequest],
) -> list[tuple[ProcessActionRequest, str]]:
    """Return (request, reason) for process/permission actions that require explicit double confirmation."""
    flagged: list[tuple[ProcessActionRequest, str]] = []
    for req in requests:
        if req.action in ("enable", "doze_add", "force_stop"):
            continue
        rule = lookup_package(req.package_name)
        if req.action == "clear_data":
            flagged.append((req, "永久清除该应用全部本地数据与登录状态（不可撤销）"))
        elif rule.keep_recommended:
            flagged.append((req, f"属于建议保留的重要常用/通讯/穿戴/工具应用（{rule.label}），操作可能影响推送或核心功能"))
        elif req.action == "disable" and req.package_name.startswith(SYSTEM_OEM_PREFIXES):
            flagged.append((req, "冻结系统/厂商组件（虽可随时在「冻结恢复」页恢复，请再次确认不再使用对应功能）"))
        elif req.action in ("revoke_acc", "revoke_nl"):
            flagged.append((req, "撤销系统级无障碍或通知监听权限，请确认不依赖该服务的自动化或跨端同步"))
    return flagged


class ProcessManager:
    """Executes verified, reversible background process & permission adjustments via ADB."""

    def __init__(self, adb: AdbClient) -> None:
        self.adb = adb

    def open_app_info(self, serial: str, package_name: str) -> None:
        cmd = (
            "am start -a android.settings.APPLICATION_DETAILS_SETTINGS "
            f"-d package:{shlex.quote(package_name)}"
        )
        self.adb.shell(serial, cmd, timeout=15)

    def capture_snapshot(self, serial: str, requests: list[ProcessActionRequest]) -> DeviceSnapshot:
        """Capture current permissions, Doze whitelist, and targeted actions before mutating the device."""
        acc = self.adb.shell(serial, "settings get secure enabled_accessibility_services 2>/dev/null", timeout=15).strip()
        acc_en = self.adb.shell(serial, "settings get secure accessibility_enabled 2>/dev/null", timeout=15).strip()
        nl = self.adb.shell(serial, "settings get secure enabled_notification_listeners 2>/dev/null", timeout=15).strip()
        wl_raw = self.adb.shell(serial, "dumpsys deviceidle whitelist 2>/dev/null", timeout=15)
        wl = [
            l.strip().split(",")[1].strip()
            for l in wl_raw.splitlines()
            if l.strip().startswith("user,") and len(l.strip().split(",")) >= 2
        ]
        names = list(dict.fromkeys(r.label or lookup_package(r.package_name).label for r in requests))
        head = "、".join(names[:3]) + (f" 等 {len(names)} 项" if len(names) > 3 else "")
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return DeviceSnapshot(
            snapshot_id=make_snapshot_id(),
            serial=serial,
            created_at=now,
            summary=f"{now} · 调整 {len(requests)} 步 ({head})",
            accessibility_services="" if acc == "null" else acc,
            accessibility_enabled="1" if acc_en == "1" else "0",
            notification_listeners="" if nl == "null" else nl,
            doze_user_whitelist=wl,
            disabled_in_batch=[r.package_name for r in requests if r.action == "disable"],
            doze_removed_in_batch=[r.package_name for r in requests if r.action == "doze_remove"],
            restricted_in_batch=[r.package_name for r in requests if r.action == "restrict"],
        )

    def rollback_snapshot(
        self,
        serial: str,
        snapshot: DeviceSnapshot,
        progress_cb: Optional[Callable[[int, str], None]] = None,
    ) -> ExecutionSummary:
        """Restore packages, Doze whitelist, standby buckets, accessibility, and notification listeners from a snapshot."""
        summary = ExecutionSummary()

        def emit(pct: int, msg: str) -> None:
            if progress_cb:
                progress_cb(pct, msg)

        emit(15, "正在恢复该批次冻结的应用...")
        for pkg in dict.fromkeys(snapshot.disabled_in_batch):
            res = self._execute_one(serial, ProcessActionRequest(pkg, "enable"))
            summary.results.append(res)

        emit(40, "正在恢复该批次移出的 Doze 白名单...")
        for pkg in dict.fromkeys(snapshot.doze_removed_in_batch):
            res = self._execute_one(serial, ProcessActionRequest(pkg, "doze_add"))
            summary.results.append(res)

        emit(55, "正在恢复该批次受限后台分组...")
        for pkg in dict.fromkeys(snapshot.restricted_in_batch):
            self.adb.shell(serial, f"am set-standby-bucket {shlex.quote(pkg)} active 2>/dev/null", timeout=15)
            summary.results.append(
                ExecutionItemResult(
                    f"{lookup_package(pkg).label} ({pkg})",
                    "恢复待机分组",
                    True,
                    "已尝试恢复为 active",
                )
            )

        emit(75, "正在恢复无障碍服务配置...")
        if snapshot.accessibility_services:
            self.adb.shell(
                serial,
                f"settings put secure enabled_accessibility_services {shlex.quote(snapshot.accessibility_services)} 2>/dev/null",
                timeout=15,
            )
            self.adb.shell(
                serial,
                f"settings put secure accessibility_enabled {shlex.quote(snapshot.accessibility_enabled or '1')} 2>/dev/null",
                timeout=15,
            )
            summary.results.append(ExecutionItemResult("无障碍服务配置", "快照回滚", True, "已还原无障碍服务列表"))

        emit(90, "正在恢复通知监听权限...")
        if snapshot.notification_listeners:
            for comp in snapshot.notification_listeners.split(":"):
                c = comp.strip()
                if c:
                    self.adb.shell(serial, f"cmd notification allow_listener {shlex.quote(c)} 2>/dev/null", timeout=15)
            self.adb.shell(
                serial,
                f"settings put secure enabled_notification_listeners {shlex.quote(snapshot.notification_listeners)} 2>/dev/null",
                timeout=15,
            )
            summary.results.append(ExecutionItemResult("通知监听权限", "快照回滚", True, "已还原通知监听列表"))

        emit(100, "快照回滚完成！")
        return summary

    def execute_batch(
        self,
        serial: str,
        requests: list[ProcessActionRequest],
        progress_cb: Optional[Callable[[int, str], None]] = None,
        save_pre_snapshot: bool = True,
    ) -> ExecutionSummary:
        summary = ExecutionSummary()
        mutating = [r for r in requests if r.action in ("disable", "doze_remove", "revoke_acc", "revoke_nl", "restrict")]
        if save_pre_snapshot and mutating:
            try:
                if progress_cb:
                    progress_cb(3, "正在保存变更前快照（支持一键回滚）...")
                snap = self.capture_snapshot(serial, mutating)
                save_snapshot(snap)
            except Exception:
                pass

        total = max(1, len(requests))

        for idx, req in enumerate(requests):
            if progress_cb:
                pct = 5 + int((idx / total) * 90)
                act_name = ACTION_LABELS.get(req.action, req.action)
                progress_cb(pct, f"正在执行 ({idx + 1}/{len(requests)}): {req.display_target} · {act_name}")

            res = self._execute_one(serial, req)
            summary.results.append(res)

        if progress_cb:
            progress_cb(100, "进程与权限调整全部完成！")
        return summary

    def _execute_one(self, serial: str, req: ProcessActionRequest) -> ExecutionItemResult:
        pkg = req.package_name.strip()
        act = req.action
        act_label = ACTION_LABELS.get(act, act)

        if act == "disable" and is_core_protected(pkg):
            return ExecutionItemResult(
                target=req.display_target,
                action=act_label,
                success=False,
                message="系统核心保护包，禁止冻结以防系统异常",
            )

        if act == "doze_remove":
            out = self.adb.shell(serial, f"dumpsys deviceidle whitelist -{shlex.quote(pkg)} 2>&1", timeout=15).strip()
            wl = self.adb.shell(serial, "dumpsys deviceidle whitelist 2>/dev/null", timeout=15)
            still_in = any(l.strip().startswith(f"user,{pkg},") for l in wl.splitlines())
            if not still_in:
                return ExecutionItemResult(req.display_target, act_label, True, "已从 Doze 用户白名单移除")
            return ExecutionItemResult(req.display_target, act_label, False, out or "移出失败（可能受系统保护）")

        if act == "doze_add":
            out = self.adb.shell(serial, f"dumpsys deviceidle whitelist +{shlex.quote(pkg)} 2>&1", timeout=15).strip()
            return ExecutionItemResult(req.display_target, act_label, "Added" in out or not out, out or "已加入 Doze 白名单")

        if act == "revoke_acc":
            cur = self.adb.shell(serial, "settings get secure enabled_accessibility_services 2>/dev/null", timeout=15).strip()
            token = req.component or pkg
            updated = remove_from_colon_list(cur, token)
            if updated == cur and cur not in ("", "null"):
                # Also try matching by package prefix
                updated = remove_from_colon_list(cur, pkg)
            if not updated:
                self.adb.shell(serial, "settings delete secure enabled_accessibility_services 2>/dev/null", timeout=15)
                self.adb.shell(serial, "settings put secure accessibility_enabled 0 2>/dev/null", timeout=15)
            else:
                self.adb.shell(
                    serial,
                    f"settings put secure enabled_accessibility_services {shlex.quote(updated)} 2>/dev/null",
                    timeout=15,
                )
            self.adb.shell(serial, f"am force-stop {shlex.quote(pkg)} 2>/dev/null", timeout=15)
            verify = self.adb.shell(serial, "settings get secure enabled_accessibility_services 2>/dev/null", timeout=15).strip()
            if pkg not in verify:
                msg = "已关闭无障碍服务（其余无障碍服务已完整保留）" if updated else "已关闭无障碍服务"
                return ExecutionItemResult(req.display_target, act_label, True, msg)
            return ExecutionItemResult(req.display_target, act_label, False, f"无障碍权限未能移除，当前值: {verify}")

        if act == "revoke_nl":
            comp = req.component
            if comp:
                self.adb.shell(serial, f"cmd notification disallow_listener {shlex.quote(comp)} 2>&1", timeout=15)
                time.sleep(0.5)
            cur = self.adb.shell(serial, "settings get secure enabled_notification_listeners 2>/dev/null", timeout=15).strip()
            if pkg in cur:
                updated = remove_from_colon_list(cur, comp or pkg)
                if not updated:
                    self.adb.shell(serial, "settings delete secure enabled_notification_listeners 2>/dev/null", timeout=15)
                else:
                    self.adb.shell(
                        serial,
                        f"settings put secure enabled_notification_listeners {shlex.quote(updated)} 2>/dev/null",
                        timeout=15,
                    )
            self.adb.shell(serial, f"am force-stop {shlex.quote(pkg)} 2>/dev/null", timeout=15)
            verify = self.adb.shell(serial, "settings get secure enabled_notification_listeners 2>/dev/null", timeout=15).strip()
            if pkg not in verify:
                return ExecutionItemResult(req.display_target, act_label, True, "已撤销通知监听权限（其余监听服务已保留）")
            return ExecutionItemResult(req.display_target, act_label, False, "系统未允许撤销该通知监听权限")

        if act == "restrict":
            self.adb.shell(serial, f"am set-standby-bucket {shlex.quote(pkg)} restricted 2>&1", timeout=15)
            self.adb.shell(serial, f"am force-stop {shlex.quote(pkg)} 2>/dev/null", timeout=15)
            bucket = self.adb.shell(serial, f"am get-standby-bucket {shlex.quote(pkg)} 2>/dev/null", timeout=15).strip()
            return ExecutionItemResult(
                req.display_target,
                act_label,
                True,
                f"已强停并尝试设为受限分组（当前 standby bucket={bucket or '未知'}）",
            )

        if act == "force_stop":
            self.adb.shell(serial, f"am force-stop {shlex.quote(pkg)} 2>/dev/null", timeout=15)
            return ExecutionItemResult(req.display_target, act_label, True, "已发送强行停止指令")

        if act == "clear_data":
            out = self.adb.shell(serial, f"pm clear {shlex.quote(pkg)} 2>&1", timeout=20).strip()
            ok = "success" in out.lower()
            return ExecutionItemResult(req.display_target, act_label, ok, "已清空应用临时与内部数据" if ok else out)

        if act == "disable":
            self.adb.shell(serial, f"am force-stop {shlex.quote(pkg)} 2>/dev/null", timeout=15)
            out = self.adb.shell(serial, f"pm disable-user --user 0 {shlex.quote(pkg)} 2>&1", timeout=20).strip()
            # Re-verify after 1.5s to detect ROMs (e.g. ColorOS 17) that silently revert protected system packages
            time.sleep(1.5)
            disabled_list = self.adb.shell(serial, "pm list packages -d 2>/dev/null", timeout=15)
            is_disabled = any(l.strip() == f"package:{pkg}" for l in disabled_list.splitlines())
            if is_disabled:
                running = self.adb.shell(serial, f"pidof {shlex.quote(pkg)} 2>/dev/null", timeout=10).strip()
                note = "已冻结停用（可随时在「冻结管理」恢复）"
                if running:
                    note += "；当前为系统 persistent 进程，重启后将不再自启"
                return ExecutionItemResult(req.display_target, act_label, True, note)
            return ExecutionItemResult(
                req.display_target,
                act_label,
                False,
                f"受 OEM 系统保护限制，无法冻结或已被系统自动还原（返回：{out or '无'}）",
            )

        if act == "enable":
            out = self.adb.shell(serial, f"pm enable {shlex.quote(pkg)} 2>&1", timeout=20).strip()
            disabled_list = self.adb.shell(serial, "pm list packages -d 2>/dev/null", timeout=15)
            still_disabled = any(l.strip() == f"package:{pkg}" for l in disabled_list.splitlines())
            if not still_disabled:
                return ExecutionItemResult(req.display_target, act_label, True, "已恢复启用")
            return ExecutionItemResult(req.display_target, act_label, False, out or "恢复启用失败")

        return ExecutionItemResult(req.display_target, act_label, False, f"未知操作类型: {act}")


def export_report_markdown(report: ScanReport) -> str:
    """Export a clean human-readable Markdown audit report."""
    from .formatting import format_bytes, format_kb

    d = report.device
    lines = [
        f"# ADB Tidy 设备扫描报告 — {d.friendly_name}",
        "",
        f"- **扫描时间**：{report.scan_timestamp}",
        f"- **设备型号**：{d.friendly_name} (`{d.model}`, 序列号 `{d.serial}`)",
        f"- **系统版本**：Android {d.android_version} (SDK {d.sdk_int}) · {d.rom_name}",
        f"- **连续开机**：{d.uptime_days:.1f} 天",
        f"- **存储概况**：已用 {format_bytes(d.storage_used_bytes)} / 总计 {format_bytes(d.storage_total_bytes)}（剩余 {format_bytes(d.storage_free_bytes)}）",
        f"- **运行内存**：已用 {format_kb(d.ram_used_kb)} / 总计 {format_kb(d.ram_total_kb)}（ZRAM {format_kb(d.zram_used_kb)} / {format_kb(d.zram_total_kb)}）",
        f"- **预估可安全释放**：**{format_bytes(report.reclaimable_safe_bytes)}**",
        "",
    ]

    if report.warnings:
        lines.append("## 提醒事项")
        for w in report.warnings:
            lines.append(f"- ⚠️ {w}")
        lines.append("")

    lines.append("## 一、安全可清理项")
    if report.safe_items:
        lines.append("| 风险 | 分类 | 项目 | 大小 | 路径 |")
        lines.append("|---|---|---|---|---|")
        for it in report.safe_items:
            lines.append(f"| {it.risk.value} | {it.category} | {it.title} | {format_bytes(it.size_bytes)} | `{it.path}` |")
    else:
        lines.append("_暂无明显安全可清理缓存。_")
    lines.append("")

    lines.append("## 二、应用存储排行 Top 15（已过滤已卸载残留）")
    lines.append("| 应用 | 包名 | 总占用 | APK | 数据 | 缓存 |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for app in report.app_usages[:15]:
        lines.append(
            f"| {app.label} | `{app.package_name}` | {format_bytes(app.total_bytes)} | "
            f"{format_bytes(app.apk_bytes)} | {format_bytes(app.data_bytes)} | {format_bytes(app.cache_bytes)} |"
        )
    lines.append("")

    lines.append("## 三、后台进程与权限审计")
    lines.append("| 风险 | 应用 | 包名 | 内存 RSS | 累计 CPU | 权限标记 | 建议 |")
    lines.append("|---|---|---|---:|---:|---|---|")
    for p in report.processes[:25]:
        flags = []
        if p.in_doze_whitelist:
            flags.append("Doze白名单")
        if p.has_accessibility:
            flags.append("无障碍")
        if p.has_notif_listener:
            flags.append("通知监听")
        if p.is_foreground_service:
            flags.append("前台服务")
        lines.append(
            f"| {p.risk.value} | {p.label} | `{p.package_name}` | {format_kb(p.rss_kb)} | "
            f"{p.cpu_time_str} | {', '.join(flags) or '-'} | {p.recommendation} |"
        )
    lines.append("")
    return "\n".join(lines)

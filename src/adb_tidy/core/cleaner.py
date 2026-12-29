from __future__ import annotations

import posixpath
import re
import shlex
from typing import Callable, Optional

from .adb import AdbClient
from .models import (
    ExecutionItemResult,
    ExecutionSummary,
    RiskLevel,
    StorageActionKind,
    StorageItem,
)

PERSONAL_DIR_MARKERS = (
    "/DCIM/",
    "/Pictures/",
    "/Documents/",
    "/Movies/",
    "/Music/",
    "/Download/",
)


def classify_important_storage_items(items: list[StorageItem]) -> list[tuple[StorageItem, str]]:
    """Return (item, reason) for any storage item that requires explicit double confirmation."""
    flagged: list[tuple[StorageItem, str]] = []
    for it in items:
        if it.action == StorageActionKind.CLEAR_APP_DATA:
            flagged.append((it, "清空应用全部内部数据（将丢失本地聊天记录、登录状态与设置）"))
            continue
        if it.risk in (RiskLevel.CAUTION, RiskLevel.HIGH):
            flagged.append((it, "个人大体积/高谨慎文件，删除后无法从手机回收站恢复"))
            continue
        if it.action == StorageActionKind.DELETE_FILE:
            is_personal = any(m in it.path for m in PERSONAL_DIR_MARKERS)
            if is_personal:
                flagged.append((it, "位于个人媒体/下载/文档目录的独立文件，删除后不可恢复"))
                continue
        if (
            it.size_bytes >= 500 * 1024 * 1024
            and it.action not in (StorageActionKind.TRIM_CACHES, StorageActionKind.CLEAN_DIR)
        ):
            flagged.append((it, "单文件超过 500 MB，请再次确认已做好备份"))
    return flagged


def build_cleanup_script(items: list[StorageItem]) -> str:
    """Build a safe, Toybox-compatible POSIX shell script that verifies MD5/dirs before deleting."""
    lines: list[str] = [
        "#!/system/bin/sh",
        'echo "===BEFORE_DF==="',
        "df -k /data 2>/dev/null || df -k /storage/emulated 2>/dev/null",
        "",
        "clean_dir_contents() {",
        '  d="$1"',
        '  if [ ! -d "$d" ]; then',
        '    echo "RESULT|SKIP|目录不存在: $d"',
        "    return",
        "  fi",
        '  before=$(du -sk "$d" 2>/dev/null | cut -f1)',
        '  find "$d" -mindepth 1 -delete 2>/dev/null',
        '  if [ "$(ls -A "$d" 2>/dev/null)" != "" ]; then',
        '    rm -rf "$d" 2>/dev/null && mkdir -p "$d" 2>/dev/null',
        "  fi",
        '  after=$(du -sk "$d" 2>/dev/null | cut -f1)',
        '  echo "RESULT|OK|${before:-0}|${after:-0}|$d"',
        "}",
        "",
    ]

    for idx, item in enumerate(items):
        tag = f"ITEM_{idx}"
        lines.append(f'echo "===EXEC:{tag}==="')

        if item.action == StorageActionKind.TRIM_CACHES:
            lines.append("out=$(pm trim-caches 999999999999 2>&1); rc=$?")
            lines.append('if [ "$rc" -eq 0 ]; then echo "RESULT|OK|0|0|系统私有缓存已触发回收"; else echo "RESULT|ERR|0|0|$out"; fi')

        elif item.action == StorageActionKind.CLEAN_DIR:
            lines.append(f"clean_dir_contents {shlex.quote(item.path)}")

        elif item.action == StorageActionKind.REMOVE_ORPHAN_DIR and item.package_name:
            op = shlex.quote(item.path)
            pkg = shlex.quote(item.package_name)
            lines.extend(
                [
                    f"if pm path {pkg} >/dev/null 2>&1; then",
                    f'  echo "RESULT|ERR|0|0|包 {item.package_name} 当前仍处于已安装状态，出于安全中止删除"',
                    f"elif [ -d {op} ]; then",
                    f'  sz=$(du -sk {op} 2>/dev/null | cut -f1)',
                    f'  rm -rf {op} 2>/dev/null && echo "RESULT|OK|${{sz:-0}}|0|已确认应用未安装，残留目录已彻底移除" || echo "RESULT|ERR|0|0|残留目录删除失败"',
                    "else",
                    '  echo "RESULT|SKIP|0|0|残留目录已不存在"',
                    "fi",
                ]
            )

        elif item.action == StorageActionKind.KEEP_LATEST_ZIP:
            keep_name = posixpath.basename(item.keep_path)
            lines.append(f"d={shlex.quote(item.path)}")
            lines.append('before=$(du -sk "$d" 2>/dev/null | cut -f1)')
            for p in item.detail_paths:
                if posixpath.basename(p) != keep_name:
                    lines.append(f"rm -f {shlex.quote(p)} 2>/dev/null")
            lines.append('after=$(du -sk "$d" 2>/dev/null | cut -f1)')
            lines.append(f'echo "RESULT|OK|${{before:-0}}|${{after:-0}}|保留最新版 {keep_name}，其余旧包已清理"')

        elif item.action == StorageActionKind.DELETE_DUP_FILE:
            # Strict pre-delete guard: keep_path MUST exist AND MD5 MUST match!
            kp = shlex.quote(item.keep_path)
            dp = shlex.quote(item.path)
            lines.extend(
                [
                    f"if [ ! -f {kp} ]; then",
                    f'  echo "RESULT|ERR|0|0|主副本不存在，已中止删除以防误删: {item.keep_path}"',
                    f"elif [ ! -f {dp} ]; then",
                    f'  echo "RESULT|SKIP|0|0|副本文件已不存在"',
                    "else",
                    f"  m1=$(md5sum {kp} 2>/dev/null | cut -d' ' -f1)",
                    f"  m2=$(md5sum {dp} 2>/dev/null | cut -d' ' -f1)",
                    '  if [ -n "$m1" ] && [ "$m1" = "$m2" ]; then',
                    f'    sz=$(du -sk {dp} 2>/dev/null | cut -f1)',
                    f"    rm -f {dp} 2>/dev/null && echo \"RESULT|OK|${{sz:-0}}|0|已验 MD5 ($m1) 删除副本，保留主文件\" || echo \"RESULT|ERR|0|0|删除失败\"",
                    "  else",
                    '    echo "RESULT|ERR|0|0|MD5 校验不一致，出于安全未删除"',
                    "  fi",
                    "fi",
                ]
            )

        elif item.action == StorageActionKind.DELETE_EXTRACTED_ZIP:
            ed = shlex.quote(item.keep_path)
            zp = shlex.quote(item.path)
            lines.extend(
                [
                    f"if [ -d {ed} ] && [ \"$(ls -A {ed} 2>/dev/null)\" != \"\" ]; then",
                    f"  if [ -f {zp} ]; then",
                    f'    sz=$(du -sk {zp} 2>/dev/null | cut -f1)',
                    f'    rm -f {zp} 2>/dev/null && echo "RESULT|OK|${{sz:-0}}|0|已确认解压目录完整，删除原压缩包" || echo "RESULT|ERR|0|0|删除失败"',
                    "  else",
                    '    echo "RESULT|SKIP|0|0|压缩包已不存在"',
                    "  fi",
                    "else",
                    '  echo "RESULT|ERR|0|0|解压目录缺失或为空，出于安全未删除压缩包"',
                    "fi",
                ]
            )

        elif item.action == StorageActionKind.DELETE_FILE:
            fp = shlex.quote(item.path)
            lines.extend(
                [
                    f"if [ -f {fp} ]; then",
                    f'  sz=$(du -sk {fp} 2>/dev/null | cut -f1)',
                    f'  rm -f {fp} 2>/dev/null && echo "RESULT|OK|${{sz:-0}}|0|文件已删除" || echo "RESULT|ERR|0|0|删除失败"',
                    "else",
                    '  echo "RESULT|SKIP|0|0|文件已不存在"',
                    "fi",
                ]
            )

        elif item.action == StorageActionKind.CLEAR_APP_DATA and item.package_name:
            pkg = shlex.quote(item.package_name)
            lines.append(f"out=$(pm clear {pkg} 2>&1)")
            lines.append('if echo "$out" | grep -qi "Success"; then echo "RESULT|OK|0|0|已清空应用数据"; else echo "RESULT|ERR|0|0|$out"; fi')

    lines.extend(
        [
            "",
            "sleep 1",
            'echo "===AFTER_DF==="',
            "df -k /data 2>/dev/null || df -k /storage/emulated 2>/dev/null",
        ]
    )
    return "\n".join(lines) + "\n"


def _parse_free_from_block(lines: list[str]) -> Optional[int]:
    for l in lines:
        m = re.match(r"^\S+\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+%", l.strip())
        if m:
            return int(m.group(3)) * 1024
    return None


class StorageCleaner:
    """Executes user-approved storage cleanup items safely and verifies net freed bytes."""

    def __init__(self, adb: AdbClient) -> None:
        self.adb = adb

    def execute(
        self,
        serial: str,
        items: list[StorageItem],
        progress_cb: Optional[Callable[[int, str], None]] = None,
    ) -> ExecutionSummary:
        if not items:
            return ExecutionSummary()

        if progress_cb:
            progress_cb(10, f"正在安全执行 {len(items)} 项存储清理任务...")

        script = build_cleanup_script(items)
        raw_out = self.adb.run_shell_script(serial, script, timeout=180)

        if progress_cb:
            progress_cb(90, "正在核验实际释放空间...")

        summary = ExecutionSummary()
        current_idx: Optional[int] = None
        section = ""
        before_lines: list[str] = []
        after_lines: list[str] = []
        results_by_idx: dict[int, ExecutionItemResult] = {}

        for raw in raw_out.splitlines():
            s = raw.strip()
            if s == "===BEFORE_DF===":
                section = "BEFORE"
                continue
            if s == "===AFTER_DF===":
                section = "AFTER"
                continue
            m_exec = re.match(r"^===EXEC:ITEM_(\d+)===$", s)
            if m_exec:
                section = "EXEC"
                current_idx = int(m_exec.group(1))
                continue

            if section == "BEFORE":
                before_lines.append(s)
            elif section == "AFTER":
                after_lines.append(s)
            elif section == "EXEC" and current_idx is not None and s.startswith("RESULT|"):
                parts = s.split("|", 4)
                status = parts[1] if len(parts) > 1 else "ERR"
                before_k = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
                after_k = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
                msg = parts[4] if len(parts) > 4 else ""
                item = items[current_idx]
                reclaimed = max(0, (before_k - after_k) * 1024)
                results_by_idx[current_idx] = ExecutionItemResult(
                    target=item.title,
                    action=item.action.value,
                    success=(status in ("OK", "SKIP")),
                    message=msg or status,
                    reclaimed_bytes=reclaimed,
                )

        for idx, item in enumerate(items):
            summary.results.append(
                results_by_idx.get(
                    idx,
                    ExecutionItemResult(
                        target=item.title,
                        action=item.action.value,
                        success=False,
                        message="未收到设备执行回执",
                    ),
                )
            )

        summary.free_before_bytes = _parse_free_from_block(before_lines)
        summary.free_after_bytes = _parse_free_from_block(after_lines)

        if progress_cb:
            progress_cb(100, "清理完成！")

        return summary

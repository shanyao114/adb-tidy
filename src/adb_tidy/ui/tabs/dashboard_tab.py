from __future__ import annotations

import posixpath
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...core.formatting import format_bytes, format_kb
from ...core.models import RiskLevel, ScanReport
from ..widgets import MetricCard


class DashboardTab(QWidget):
    navigate_requested = Signal(int)  # 1=Storage, 2=Process, 3=Recovery

    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        self._container = QWidget()
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(24, 20, 24, 24)
        self._layout.setSpacing(16)
        scroll.setWidget(self._container)

        # Welcome / Empty state card
        self.empty_card = self._build_welcome_card()
        self._layout.addWidget(self.empty_card)

        # Scanned dashboard body (hidden until scan completes)
        self.body = QWidget()
        self.body.setVisible(False)
        body_lay = QVBoxLayout(self.body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(16)

        # 1. Device Hero Card
        self.hero_card = QFrame()
        self.hero_card.setObjectName("Card")
        hero_lay = QHBoxLayout(self.hero_card)
        hero_lay.setContentsMargins(20, 16, 20, 16)
        hero_left = QVBoxLayout()
        self.hero_name = QLabel("未连接设备")
        self.hero_name.setObjectName("PageTitle")
        self.hero_meta = QLabel("")
        self.hero_meta.setObjectName("Muted")
        hero_left.addWidget(self.hero_name)
        hero_left.addWidget(self.hero_meta)
        hero_lay.addLayout(hero_left, 1)

        self.hero_badges = QLabel("")
        self.hero_badges.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.hero_badges.setObjectName("Muted")
        hero_lay.addWidget(self.hero_badges)
        body_lay.addWidget(self.hero_card)

        # 2. Warnings banner (hidden when empty)
        self.warn_frame = QFrame()
        self.warn_frame.setObjectName("BannerWarn")
        self.warn_frame.setVisible(False)
        warn_lay = QVBoxLayout(self.warn_frame)
        warn_lay.setContentsMargins(16, 12, 16, 12)
        self.warn_lbl = QLabel("")
        self.warn_lbl.setWordWrap(True)
        warn_lay.addWidget(self.warn_lbl)
        body_lay.addWidget(self.warn_frame)

        # 3. Four KPI Metric Cards (clean 2x2 grid for zero horizontal overflow)
        kpi_grid_wrap = QVBoxLayout()
        kpi_grid_wrap.setSpacing(12)
        kpi_row1 = QHBoxLayout()
        kpi_row1.setSpacing(12)
        kpi_row2 = QHBoxLayout()
        kpi_row2.setSpacing(12)
        self.card_storage = MetricCard("存储空间", "--", "", show_bar=True)
        self.card_ram = MetricCard("运行内存 / ZRAM", "--", "", show_bar=True)
        self.card_reclaim = MetricCard("🟢 可安全释放空间", "--", "只读预估 · 含缓存/日志/MD5去重")
        self.card_procs = MetricCard("🔴 需关注后台与权限", "--", "Doze 白名单 / 无障碍 / 高耗电")
        kpi_row1.addWidget(self.card_storage, 1)
        kpi_row1.addWidget(self.card_ram, 1)
        kpi_row2.addWidget(self.card_reclaim, 1)
        kpi_row2.addWidget(self.card_procs, 1)
        kpi_grid_wrap.addLayout(kpi_row1)
        kpi_grid_wrap.addLayout(kpi_row2)
        body_lay.addLayout(kpi_grid_wrap)

        # Quick jump action bar
        jump_row = QHBoxLayout()
        jump_row.setSpacing(12)
        btn_go_storage = QPushButton("前往勾选清理项 →")
        btn_go_storage.setObjectName("PrimaryButton")
        btn_go_storage.clicked.connect(lambda: self.navigate_requested.emit(1))
        btn_go_proc = QPushButton("前往审计后台与权限 →")
        btn_go_proc.clicked.connect(lambda: self.navigate_requested.emit(2))
        btn_go_rec = QPushButton("查看已冻结应用与日志 →")
        btn_go_rec.clicked.connect(lambda: self.navigate_requested.emit(3))
        jump_row.addWidget(btn_go_storage)
        jump_row.addWidget(btn_go_proc)
        jump_row.addWidget(btn_go_rec)
        jump_row.addStretch()
        body_lay.addLayout(jump_row)

        # 4. Split Breakdown Cards: Top Storage Folders + Top CPU/Background Snapshot
        split = QHBoxLayout()
        split.setSpacing(16)

        self.dirs_card = QFrame()
        self.dirs_card.setObjectName("Card")
        self.dirs_lay = QVBoxLayout(self.dirs_card)
        self.dirs_lay.setContentsMargins(18, 16, 18, 16)
        self.dirs_lay.setSpacing(10)
        dirs_hdr = QLabel("外部存储目录占用 Top 8 (/storage/emulated/0)")
        dirs_hdr.setObjectName("SectionTitle")
        self.dirs_lay.addWidget(dirs_hdr)
        self.dirs_body = QVBoxLayout()
        self.dirs_body.setSpacing(8)
        self.dirs_lay.addLayout(self.dirs_body)
        self.dirs_lay.addStretch()

        self.proc_card = QFrame()
        self.proc_card.setObjectName("Card")
        self.proc_lay = QVBoxLayout(self.proc_card)
        self.proc_lay.setContentsMargins(18, 16, 18, 16)
        self.proc_lay.setSpacing(10)
        proc_hdr = QLabel("重点关注后台进程 / 权限快照")
        proc_hdr.setObjectName("SectionTitle")
        self.proc_lay.addWidget(proc_hdr)
        self.proc_body = QVBoxLayout()
        self.proc_body.setSpacing(8)
        self.proc_lay.addLayout(self.proc_body)
        self.proc_lay.addStretch()

        split.addWidget(self.dirs_card, 1)
        split.addWidget(self.proc_card, 1)
        body_lay.addLayout(split)
        body_lay.addStretch()

        self._layout.addWidget(self.body)
        self._layout.addStretch()

    def _build_welcome_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(28, 28, 28, 28)
        lay.setSpacing(14)

        title = QLabel("欢迎使用 ADB Tidy — 安卓无 Root 存储与后台进程清理工作台")
        title.setObjectName("PageTitle")
        lay.addWidget(title)

        desc = QLabel(
            "本工具坚持「先全面只读扫描，再由你逐项勾选执行」的安全原则：\n"
            "• 扫描阶段绝不修改或删除设备上的任何文件、设置或应用。\n"
            "• 自动校验 MD5 重复文件与已解压压缩包，自动过滤 diskstats 中已卸载的过期缓存条目。\n"
            "• 后台冻结、Doze 白名单与权限调整全部提供可逆恢复与实时验证。"
        )
        desc.setWordWrap(True)
        desc.setObjectName("Muted")
        lay.addWidget(desc)

        steps_row = QHBoxLayout()
        steps_row.setSpacing(14)
        for num, heading, detail in [
            ("01", "连接设备", "使用支持数据传输的线材连电脑，下拉通知栏将 USB 模式切换为「传输文件」，开启「USB 调试」并在手机上点击允许调试。"),
            ("02", "只读扫描", "点击顶部「开始全面只读扫描」，自动分析存储目录、重复文件、应用缓存及高耗电后台。"),
            ("03", "按需勾选", "按 🟢安全 / 🟡按需 / 🟠谨慎 / 🔴重点 分级展示，重要文件/进程触发二次安全锁确认后再执行。"),
        ]:
            box = QFrame()
            box.setObjectName("Card")
            b_lay = QVBoxLayout(box)
            b_lay.setContentsMargins(16, 14, 16, 14)
            b_lay.setSpacing(6)
            lbl_n = QLabel(f"STEP {num} · {heading}")
            lbl_n.setObjectName("SectionTitle")
            lbl_d = QLabel(detail)
            lbl_d.setWordWrap(True)
            lbl_d.setObjectName("Muted")
            b_lay.addWidget(lbl_n)
            b_lay.addWidget(lbl_d)
            steps_row.addWidget(box, 1)
        lay.addLayout(steps_row)
        return card

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def set_report(self, report: ScanReport) -> None:
        self.empty_card.setVisible(False)
        self.body.setVisible(True)
        d = report.device

        self.hero_name.setText(f"{d.friendly_name}  ({d.model or d.serial})")
        self.hero_meta.setText(
            f"Android {d.android_version} (SDK {d.sdk_int})  ·  {d.rom_name}  ·  序列号 {d.serial}  ·  已安装 {d.installed_package_count} 个包"
        )
        bat = f"电量 {d.battery_level}% ({d.battery_status})" if d.battery_level >= 0 else ""
        up = f"连续开机 {d.uptime_days:.1f} 天" if d.uptime_days > 0 else ""
        self.hero_badges.setText("  |  ".join(x for x in (bat, up, f"扫描时间 {report.scan_timestamp}") if x))

        if report.warnings:
            self.warn_frame.setVisible(True)
            self.warn_lbl.setText("\n".join(f"⚠️  {w}" for w in report.warnings))
        else:
            self.warn_frame.setVisible(False)

        # KPI 1: Storage
        used_pct = int(round(d.storage_used_pct))
        self.card_storage.update_metric(
            f"剩余 {format_bytes(d.storage_free_bytes)}",
            f"已用 {format_bytes(d.storage_used_bytes)} / 总计 {format_bytes(d.storage_total_bytes)} ({used_pct}%)",
            pct=used_pct,
        )

        # KPI 2: RAM
        ram_pct = int(round(d.ram_used_kb * 100 / d.ram_total_kb)) if d.ram_total_kb > 0 else 0
        zram_txt = (
            f"ZRAM {format_kb(d.zram_used_kb)} / {format_kb(d.zram_total_kb)}"
            if d.zram_total_kb > 0
            else f"可用 {format_kb(d.ram_free_kb)}"
        )
        self.card_ram.update_metric(
            f"{format_kb(d.ram_used_kb)} / {format_kb(d.ram_total_kb)}",
            zram_txt,
            pct=ram_pct,
        )

        # KPI 3: Safe reclaimable
        safe_rec_cnt = sum(1 for i in report.safe_items if i.recommended)
        self.card_reclaim.update_metric(
            format_bytes(report.reclaimable_safe_bytes),
            f"{safe_rec_cnt} 项安全推荐清理 · {len(report.large_items)} 个 >50MB 个人大文件",
            accent_color="#10B981",
        )

        # KPI 4: Flagged background processes
        high_cnt = sum(1 for p in report.processes if p.risk == RiskLevel.HIGH)
        actionable_cnt = sum(1 for p in report.processes if p.suggested_actions)
        self.card_procs.update_metric(
            f"{high_cnt} 项高关注 · {actionable_cnt} 项可优化",
            f"Doze 白名单 {len(report.doze_whitelist)} · 无障碍 {len(report.accessibility_services)} · 通知监听 {len(report.notification_listeners)}",
            accent_color="#EF4444" if high_cnt > 0 else "#F59E0B",
        )

        # Top External Dirs visual bars
        self._clear_layout(self.dirs_body)
        top8 = report.top_dirs[:8]
        max_sz = max((sz for _, sz in top8), default=1)
        for path, sz in top8:
            row = QWidget()
            r_lay = QVBoxLayout(row)
            r_lay.setContentsMargins(0, 0, 0, 0)
            r_lay.setSpacing(3)
            top_line = QHBoxLayout()
            name_lbl = QLabel(posixpath.basename(path) or path)
            size_lbl = QLabel(format_bytes(sz))
            size_lbl.setObjectName("Muted")
            top_line.addWidget(name_lbl)
            top_line.addStretch()
            top_line.addWidget(size_lbl)
            r_lay.addLayout(top_line)

            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(max(2, int(sz * 100 / max_sz)))
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            r_lay.addWidget(bar)
            self.dirs_body.addWidget(row)

        if not top8:
            self.dirs_body.addWidget(QLabel("未检测到大于 1 MB 的外部目录"))

        # Top Flagged Processes snapshot
        self._clear_layout(self.proc_body)
        shown = report.processes[:8]
        for p in shown:
            row = QFrame()
            row.setStyleSheet("QFrame { border-bottom: 1px solid rgba(139,152,169,0.16); padding: 4px 0; }")
            r_lay = QHBoxLayout(row)
            r_lay.setContentsMargins(0, 2, 0, 6)
            icon = "🔴" if p.risk == RiskLevel.HIGH else ("🟡" if p.risk == RiskLevel.MODERATE else "🟢")
            left_lbl = QLabel(f"{icon}  <b>{p.label}</b><br><span style='color:#8B98A9;font-size:11px;'>{p.package_name}</span>")
            left_lbl.setTextFormat(Qt.TextFormat.RichText)
            left_lbl.setWordWrap(True)
            flags = []
            if p.in_doze_whitelist:
                flags.append("Doze")
            if p.has_accessibility:
                flags.append("无障碍")
            if p.has_notif_listener:
                flags.append("通知监听")
            if p.is_foreground_service:
                flags.append("前台服务")
            right_txt = f"CPU {p.cpu_time_str}\n{format_kb(p.rss_kb)}"
            if flags:
                right_txt = f"[{'/'.join(flags)}] " + right_txt
            right_lbl = QLabel(right_txt)
            right_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            right_lbl.setObjectName("Muted")
            r_lay.addWidget(left_lbl, 1)
            r_lay.addWidget(right_lbl)
            self.proc_body.addWidget(row)

        if not shown:
            self.proc_body.addWidget(QLabel("未检测到显著活跃的第三方/可优化后台进程"))

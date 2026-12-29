from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.models import RiskLevel
from ..core.storage_state import AppConfig


SORT_ROLE = Qt.ItemDataRole.UserRole + 10


class NumericTableWidgetItem(QTableWidgetItem):
    """Table item that sorts by true numeric key (bytes, KB, CPU seconds) instead of text."""

    def __init__(self, display_text: str, sort_value: float | int) -> None:
        super().__init__(display_text)
        self.setData(SORT_ROLE, float(sort_value))

    def __lt__(self, other: QTableWidgetItem) -> bool:
        a = self.data(SORT_ROLE)
        b = other.data(SORT_ROLE) if isinstance(other, QTableWidgetItem) else None
        if a is not None and b is not None:
            return float(a) < float(b)
        return super().__lt__(other)


RISK_DISPLAY = {
    RiskLevel.SAFE: ("🟢 安全", "#10B981", "#0F2D24"),
    RiskLevel.MODERATE: ("🟡 按需", "#F59E0B", "#2F2411"),
    RiskLevel.CAUTION: ("🟠 谨慎", "#F97316", "#331E12"),
    RiskLevel.HIGH: ("🔴 重点", "#EF4444", "#33161A"),
}


class MetricCard(QFrame):
    """Elevated dashboard KPI card with optional progress bar and action link."""

    def __init__(self, title: str, value: str = "--", subtitle: str = "", show_bar: bool = False) -> None:
        super().__init__()
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("MetricTitle")
        layout.addWidget(self.title_lbl)

        self.value_lbl = QLabel(value)
        self.value_lbl.setObjectName("MetricValue")
        layout.addWidget(self.value_lbl)

        self.bar: QProgressBar | None = None
        if show_bar:
            self.bar = QProgressBar()
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
            self.bar.setTextVisible(False)
            self.bar.setFixedHeight(8)
            layout.addWidget(self.bar)

        self.sub_lbl = QLabel(subtitle)
        self.sub_lbl.setObjectName("Muted")
        self.sub_lbl.setWordWrap(True)
        layout.addWidget(self.sub_lbl)

    def update_metric(
        self,
        value: str,
        subtitle: str = "",
        pct: int | None = None,
        accent_color: str | None = None,
    ) -> None:
        self.value_lbl.setText(value)
        self.sub_lbl.setText(subtitle)
        if accent_color:
            self.value_lbl.setStyleSheet(f"color: {accent_color}; font-size: 22px; font-weight: 700;")
        else:
            self.value_lbl.setStyleSheet("")
        if self.bar is not None and pct is not None:
            self.bar.setValue(max(0, min(100, pct)))


class RiskBadge(QLabel):
    def __init__(self, risk: RiskLevel, text_override: str | None = None) -> None:
        label, fg, bg = RISK_DISPLAY[risk]
        super().__init__(text_override or label)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {fg}; "
            "border-radius: 6px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
        )


class ConfirmExecutionDialog(QDialog):
    """Explicit pre-flight confirmation dialog listing every action before touching the device."""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        summary_text: str,
        detail_lines: list[str],
        danger: bool = False,
        confirm_label: str = "确认执行",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(560)
        self.setMinimumHeight(360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        header = QLabel(title)
        header.setObjectName("PageTitle")
        layout.addWidget(header)

        summary = QLabel(summary_text)
        summary.setWordWrap(True)
        layout.addWidget(summary)

        preview = QPlainTextEdit()
        preview.setReadOnly(True)
        preview.setPlainText("\n".join(detail_lines))
        layout.addWidget(preview, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        ok_btn = QPushButton(confirm_label)
        ok_btn.setObjectName("DangerButton" if danger else "PrimaryButton")
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)


class DoubleConfirmDialog(QDialog):
    """High-friction second confirmation lock for important files and important processes."""

    VALID_TOKENS = {"确认", "YES"}

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        warning_text: str,
        flagged_lines: list[str],
        confirm_label: str = "最终确认执行",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"二次确认 · {title}")
        self.setMinimumWidth(600)
        self.setMinimumHeight(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        banner = QFrame()
        banner.setObjectName("BannerDanger")
        b_lay = QVBoxLayout(banner)
        b_lay.setContentsMargins(14, 10, 14, 10)
        hdr = QLabel(f"🔴 安全锁 · {title}")
        hdr.setObjectName("PageTitle")
        warn_lbl = QLabel(warning_text)
        warn_lbl.setWordWrap(True)
        b_lay.addWidget(hdr)
        b_lay.addWidget(warn_lbl)
        layout.addWidget(banner)

        preview = QPlainTextEdit()
        preview.setReadOnly(True)
        preview.setPlainText("\n".join(flagged_lines))
        layout.addWidget(preview, 1)

        self.ack_checkbox = QCheckBox("我已逐项核对以上重要文件/重要进程清单，确认知晓风险并继续执行")
        self.ack_checkbox.stateChanged.connect(self._refresh_unlock_state)
        layout.addWidget(self.ack_checkbox)

        input_row = QHBoxLayout()
        lbl_tok = QLabel("请输入「确认」或「YES」解锁执行：")
        self.token_input = QLineEdit()
        self.token_input.setPlaceholderText("输入 确认 或 YES")
        self.token_input.textChanged.connect(self._refresh_unlock_state)
        input_row.addWidget(lbl_tok)
        input_row.addWidget(self.token_input, 1)
        layout.addLayout(input_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("返回取消")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        self.ok_btn = QPushButton(confirm_label)
        self.ok_btn.setObjectName("DangerButton")
        self.ok_btn.setEnabled(False)
        self.ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.ok_btn)
        layout.addLayout(btn_row)

    def _refresh_unlock_state(self) -> None:
        token = self.token_input.text().strip().upper()
        unlocked = self.ack_checkbox.isChecked() and token in self.VALID_TOKENS
        self.ok_btn.setEnabled(unlocked)


class ConnectionGuideDialog(QDialog):
    """Structured USB / ADB connection troubleshooting dialog with one-click ADB server restart."""

    restart_adb_requested = Signal()
    refresh_requested = Signal()

    def __init__(
        self,
        parent: QWidget | None = None,
        status_kind: str = "no_device",  # no_device, unauthorized, offline, general
        device_serial: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("设备连接排查指南 — ADB Tidy")
        self.setMinimumWidth(680)
        self.setMinimumHeight(560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        # Contextual top status banner
        banner = QFrame()
        banner.setObjectName("BannerWarn" if status_kind != "offline" else "BannerDanger")
        b_lay = QVBoxLayout(banner)
        b_lay.setContentsMargins(14, 10, 14, 10)
        b_lay.setSpacing(4)

        status_titles = {
            "no_device": "⚠️ 未检测到安卓设备 — 请按以下 5 步快速排查",
            "unauthorized": f"🔐 设备 {device_serial} 等待授权 (unauthorized)",
            "offline": f"🔌 设备 {device_serial} 连接离线 (offline)",
            "general": "📡 安卓 USB / ADB 连接指南与常见问题",
        }
        status_descs = {
            "no_device": "绝大多数识别失败都源于「仅充电线材」、USB 模式未切换为传输文件、或未开启 USB 调试。",
            "unauthorized": "请立即解锁手机屏幕，在「允许 USB 调试吗？」弹窗中勾选「一律允许」并点确定；若没弹窗请切换 USB 模式或撤销授权重插。",
            "offline": "通常是线材松动、扩展坞供电不足、或本机 ADB 守护进程异常，可点击下方「重启 ADB 服务」并重新插拔数据线。",
            "general": "请确认已开启 USB 调试并使用支持数据传输的线材连接电脑。",
        }
        t_lbl = QLabel(status_titles.get(status_kind, status_titles["general"]))
        t_lbl.setObjectName("PageTitle")
        d_lbl = QLabel(status_descs.get(status_kind, status_descs["general"]))
        d_lbl.setWordWrap(True)
        b_lay.addWidget(t_lbl)
        b_lay.addWidget(d_lbl)
        layout.addWidget(banner)

        # Scrollable checklist cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        i_lay = QVBoxLayout(inner)
        i_lay.setContentsMargins(2, 2, 6, 2)
        i_lay.setSpacing(10)

        checklist = [
            (
                "1. 检查数据线与电脑 USB 接口（排除「仅充电线」）",
                "• 许多第三方或附赠充电线只有供电芯、没有数据芯，手机虽显示充电但电脑永远扫不到。\n"
                "• 建议更换【原装数据线】或明确支持数据传输的 Type-C 线，并优先插在电脑【主板后置 USB 口】（避开老化前置口或无源分线器）。",
            ),
            (
                "2. 切换 USB 连接模式（仅充电 ↔ 传输文件 / MTP）",
                "• 连上电脑后下拉手机通知栏，点击「正在通过 USB 充电 / USB 选项」。\n"
                "• 将模式切换为【传输文件 (MTP) / Android Auto】；如果本来就是传输文件却扫不到，可先切回【仅充电】再切回【传输文件】以重新握手触发授权弹窗。",
            ),
            (
                "3. 确认已开启「开发者选项」与「USB 调试」",
                "• 进入手机「设置 → 关于手机 → 软件信息」，连续点击【版本号】7 次开启开发者模式。\n"
                "• 进入「开发者选项」，确认【USB 调试】已打开；若曾拒绝过授权，请点一次【撤销 USB 调试授权】后重插数据线，并在手机弹窗中勾选「一律允许」。",
            ),
            (
                "4. 各主流品牌额外开关（防止扫描/权限调整受限）",
                "• OPPO / 一加 / 真我 (ColorOS)：开发者选项底部开启【禁止权限监控】。\n"
                "• 小米 / 红米 (MIUI / HyperOS)：开启【USB 调试（安全设置）】。\n"
                "• 华为 / 荣耀 (HarmonyOS)：开启【仅充电模式下允许 ADB 调试】。\n"
                "• 三星 (One UI)：若 Windows 设备管理器出现黄色感叹号，请安装官方 Samsung USB Driver。",
            ),
            (
                "5. 排查 Windows 驱动与 5037 端口冲突",
                "• 如果同时开着安卓模拟器（雷电 / MuMu / BlueStacks）或第三方手机助手，可能抢占 ADB 的 5037 端口导致设备离线或失联。\n"
                "• 关闭冲突软件后，点击下方「重启 ADB 服务并重连」即可恢复。",
            ),
        ]

        for title_txt, body_txt in checklist:
            card = QFrame()
            card.setObjectName("Card")
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(14, 11, 14, 11)
            c_lay.setSpacing(5)
            h = QLabel(title_txt)
            h.setObjectName("SectionTitle")
            b = QLabel(body_txt)
            b.setWordWrap(True)
            b.setObjectName("Muted")
            c_lay.addWidget(h)
            c_lay.addWidget(b)
            i_lay.addWidget(card)

        i_lay.addStretch()
        scroll.setWidget(inner)
        layout.addWidget(scroll, 1)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        btn_restart = QPushButton("重启 ADB 服务并重连")
        btn_restart.clicked.connect(self._on_restart)
        btn_retry = QPushButton("重新检测设备")
        btn_retry.setObjectName("PrimaryButton")
        btn_retry.clicked.connect(self._on_refresh)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)

        btn_row.addWidget(btn_restart)
        btn_row.addStretch()
        btn_row.addWidget(btn_retry)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _on_restart(self) -> None:
        self.restart_adb_requested.emit()
        self.accept()

    def _on_refresh(self) -> None:
        self.refresh_requested.emit()
        self.accept()


class WirelessConnectDialog(QDialog):
    """Wireless ADB pairing (Android 11+) and TCP/IP connection dialog."""

    def __init__(self, parent: QWidget | None = None, last_addr: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("无线调试连接 (Wireless ADB) — ADB Tidy")
        self.setMinimumWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)

        hdr = QLabel("📶 无线调试连接（无需数据线 · Android 11+）")
        hdr.setObjectName("PageTitle")
        lay.addWidget(hdr)

        guide = QLabel(
            "使用步骤（确保手机与电脑连在同一 Wi-Fi）：\n"
            "1. 打开手机「开发者选项 → 无线调试」。\n"
            "2. 首次连接请点手机上的「使用配对码配对设备」，填写下方配对地址与 6 位配对码。\n"
            "3. 已配对过的设备只需填写「连接地址 (IP:端口)」即可直连。"
        )
        guide.setWordWrap(True)
        guide.setObjectName("Muted")
        lay.addWidget(guide)

        form = QFormLayout()
        form.setSpacing(10)

        self.connect_input = QLineEdit(last_addr)
        self.connect_input.setPlaceholderText("必填：例如 192.168.1.88:37421（无线调试主界面的 IP 与端口）")
        form.addRow("连接地址 (IP:端口)：", self.connect_input)

        self.pair_addr_input = QLineEdit()
        self.pair_addr_input.setPlaceholderText("首次配对可选：例如 192.168.1.88:41295")
        form.addRow("配对地址 (可选)：", self.pair_addr_input)

        self.pair_code_input = QLineEdit()
        self.pair_code_input.setPlaceholderText("首次配对可选：6 位 WLAN 配对码")
        form.addRow("6 位配对码 (可选)：", self.pair_code_input)
        lay.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("开始无线连接")
        btn_ok.setObjectName("PrimaryButton")
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        lay.addLayout(btn_row)

    def values(self) -> tuple[str, str, str]:
        return (
            self.connect_input.text().strip(),
            self.pair_addr_input.text().strip(),
            self.pair_code_input.text().strip(),
        )


class SettingsDialog(QDialog):
    """Persistent user preferences & custom rules management."""

    def __init__(self, parent: QWidget | None, config: AppConfig, user_rules_path: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("偏好设置与规则管理 — ADB Tidy")
        self.setMinimumWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(14)

        hdr = QLabel("⚙️ 偏好设置")
        hdr.setObjectName("PageTitle")
        lay.addWidget(hdr)

        form = QFormLayout()
        form.setSpacing(12)

        self.min_mb_spin = QSpinBox()
        self.min_mb_spin.setRange(10, 2048)
        self.min_mb_spin.setSingleStep(10)
        self.min_mb_spin.setSuffix(" MB")
        self.min_mb_spin.setValue(config.large_file_min_mb)
        form.addRow("大文件扫描阈值：", self.min_mb_spin)

        self.hotplug_chk = QCheckBox("开启 USB 设备热插拔自动检测（空闲时每 3 秒静默检测）")
        self.hotplug_chk.setChecked(config.auto_hotplug)
        form.addRow("热插拔监听：", self.hotplug_chk)

        rules_lbl = QLabel(user_rules_path)
        rules_lbl.setObjectName("Muted")
        rules_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rules_lbl.setWordWrap(True)
        form.addRow("自定义规则路径：", rules_lbl)
        lay.addLayout(form)

        tip = QLabel("提示：你可在上方路径创建 user_rules.json 覆盖或新增包名规则，详见仓库内 CONTRIBUTING.md。")
        tip.setObjectName("Muted")
        tip.setWordWrap(True)
        lay.addWidget(tip)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("保存设置")
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self.accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_save)
        lay.addLayout(btn_row)

    def apply_to(self, config: AppConfig) -> None:
        config.large_file_min_mb = self.min_mb_spin.value()
        config.auto_hotplug = self.hotplug_chk.isChecked()

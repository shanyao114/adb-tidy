from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.models import RiskLevel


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

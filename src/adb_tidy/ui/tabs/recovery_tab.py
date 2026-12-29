from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core.models import DisabledPackageItem, ScanReport
from ...core.process_manager import ProcessActionRequest
from ...core.storage_state import DeviceSnapshot, get_snapshots_dir, list_snapshots
from ..widgets import ConfirmExecutionDialog


class RecoveryTab(QWidget):
    restore_requested = Signal(list)       # list[ProcessActionRequest]
    rollback_requested = Signal(object)    # DeviceSnapshot
    export_report_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._disabled: list[DisabledPackageItem] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(12)

        splitter = QSplitter(Qt.Orientation.Vertical)
        lay.addWidget(splitter, 1)

        # Top panel: Disabled packages one-click recovery
        top = QWidget()
        t_lay = QVBoxLayout(top)
        t_lay.setContentsMargins(0, 0, 0, 8)
        t_lay.setSpacing(10)

        t_hdr = QHBoxLayout()
        t_title = QLabel("已冻结应用一键恢复 (pm list packages -d)")
        t_title.setObjectName("PageTitle")
        t_hdr.addWidget(t_title)
        t_hdr.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("筛选已冻结应用包名...")
        self.search_input.setFixedWidth(240)
        self.search_input.textChanged.connect(self._filter_disabled)
        t_hdr.addWidget(self.search_input)
        t_lay.addLayout(t_hdr)

        self.disabled_table = QTableWidget(0, 4)
        self.disabled_table.setHorizontalHeaderLabels(["应用名称", "包名", "备注", "操作"])
        self.disabled_table.setAlternatingRowColors(True)
        self.disabled_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.disabled_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.disabled_table.verticalHeader().setVisible(False)
        self.disabled_table.verticalHeader().setDefaultSectionSize(38)
        self.disabled_table.horizontalHeader().setStretchLastSection(False)
        self.disabled_table.horizontalHeader().setSectionResizeMode(2, self.disabled_table.horizontalHeader().ResizeMode.Stretch)
        t_lay.addWidget(self.disabled_table, 1)

        # Quick Doze restore row
        doze_row = QHBoxLayout()
        doze_lbl = QLabel("手动恢复 Doze 白名单：")
        doze_lbl.setObjectName("Muted")
        self.doze_pkg_input = QLineEdit()
        self.doze_pkg_input.setPlaceholderText("输入包名，例如 com.sec.android.daemonapp")
        btn_add_doze = QPushButton("加入 Doze 白名单")
        btn_add_doze.clicked.connect(self._restore_doze)
        doze_row.addWidget(doze_lbl)
        doze_row.addWidget(self.doze_pkg_input, 1)
        doze_row.addWidget(btn_add_doze)
        t_lay.addLayout(doze_row)

        # Snapshot one-click rollback bar
        snap_row = QHBoxLayout()
        snap_lbl = QLabel("变更快照一键回滚：")
        snap_lbl.setObjectName("Muted")
        self.snapshot_combo = QComboBox()
        self.snapshot_combo.setMinimumWidth(340)
        self.btn_rollback = QPushButton("一键回滚该快照")
        self.btn_rollback.setEnabled(False)
        self.btn_rollback.clicked.connect(self._confirm_rollback)
        btn_open_snap = QPushButton("打开快照目录")
        btn_open_snap.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(get_snapshots_dir())))
        )
        snap_row.addWidget(snap_lbl)
        snap_row.addWidget(self.snapshot_combo, 1)
        snap_row.addWidget(self.btn_rollback)
        snap_row.addWidget(btn_open_snap)
        t_lay.addLayout(snap_row)

        splitter.addWidget(top)

        # Bottom panel: Audit & execution log console
        bot = QWidget()
        b_lay = QVBoxLayout(bot)
        b_lay.setContentsMargins(0, 8, 0, 0)
        b_lay.setSpacing(8)

        b_hdr = QHBoxLayout()
        b_title = QLabel("执行与审计日志")
        b_title.setObjectName("SectionTitle")
        b_hdr.addWidget(b_title)
        b_hdr.addStretch()

        btn_copy = QPushButton("复制日志")
        btn_copy.clicked.connect(self._copy_logs)
        btn_clear = QPushButton("清空显示")
        btn_clear.clicked.connect(lambda: self.log_view.clear())
        btn_export = QPushButton("导出 Markdown 扫描报告")
        btn_export.setObjectName("PrimaryButton")
        btn_export.clicked.connect(self.export_report_requested.emit)
        b_hdr.addWidget(btn_copy)
        b_hdr.addWidget(btn_clear)
        b_hdr.addWidget(btn_export)
        b_lay.addLayout(b_hdr)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        b_lay.addWidget(self.log_view, 1)

        splitter.addWidget(bot)
        splitter.setSizes([340, 260])

    def set_report(self, report: ScanReport) -> None:
        self._disabled = list(report.disabled_packages)
        self.disabled_table.setRowCount(len(self._disabled))
        for row, item in enumerate(self._disabled):
            self.disabled_table.setItem(row, 0, QTableWidgetItem(item.label))
            self.disabled_table.setItem(row, 1, QTableWidgetItem(item.package_name))
            self.disabled_table.setItem(row, 2, QTableWidgetItem(item.hint))

            btn = QPushButton("恢复启用")
            btn.setFixedHeight(28)
            btn.setStyleSheet("padding: 2px 12px; font-size: 12px;")
            btn.clicked.connect(
                lambda _=False, pkg=item.package_name, lbl=item.label: self.restore_requested.emit(
                    [ProcessActionRequest(package_name=pkg, action="enable", label=lbl)]
                )
            )
            wrap = QWidget()
            wl = QHBoxLayout(wrap)
            wl.setContentsMargins(6, 4, 6, 4)
            wl.addWidget(btn)
            self.disabled_table.setCellWidget(row, 3, wrap)

        self.disabled_table.resizeColumnsToContents()
        self.disabled_table.setColumnWidth(0, 170)
        self.disabled_table.setColumnWidth(1, 270)
        self.disabled_table.setColumnWidth(3, 112)
        self.refresh_snapshots(report.device.serial)

    def refresh_snapshots(self, serial: str | None = None) -> None:
        snaps = list_snapshots(serial=serial)
        self.snapshot_combo.clear()
        if not snaps:
            self.snapshot_combo.addItem("暂无已保存的变更快照（执行进程/权限修改前会自动备份）", None)
            self.btn_rollback.setEnabled(False)
            return
        for s in snaps:
            self.snapshot_combo.addItem(s.summary, s)
        self.btn_rollback.setEnabled(True)

    def _confirm_rollback(self) -> None:
        snap = self.snapshot_combo.currentData()
        if not isinstance(snap, DeviceSnapshot):
            return
        lines = [
            f"快照时间：{snap.created_at}",
            f"目标设备：{snap.serial}",
            f"将恢复冻结应用：{', '.join(snap.disabled_in_batch) or '无'}",
            f"将恢复 Doze 白名单：{', '.join(snap.doze_removed_in_batch) or '无'}",
            f"将恢复待机分组：{', '.join(snap.restricted_in_batch) or '无'}",
            f"无障碍配置：{snap.accessibility_services or '空'}",
            f"通知监听配置：{snap.notification_listeners or '空'}",
        ]
        dlg = ConfirmExecutionDialog(
            self,
            "确认一键回滚变更快照",
            "即将按下方快照还原设备权限、白名单与冻结状态：",
            lines,
            danger=False,
            confirm_label="立即回滚",
        )
        if dlg.exec():
            self.rollback_requested.emit(snap)

    def _filter_disabled(self, query: str) -> None:
        q = query.strip().lower()
        for r, it in enumerate(self._disabled):
            show = (not q) or (q in it.package_name.lower()) or (q in it.label.lower())
            self.disabled_table.setRowHidden(r, not show)

    def _restore_doze(self) -> None:
        pkg = self.doze_pkg_input.text().strip()
        if pkg:
            self.restore_requested.emit([ProcessActionRequest(package_name=pkg, action="doze_add")])
            self.doze_pkg_input.clear()

    def append_log(self, text: str) -> None:
        self.log_view.appendPlainText(text)

    def _copy_logs(self) -> None:
        QApplication.clipboard().setText(self.log_view.toPlainText())

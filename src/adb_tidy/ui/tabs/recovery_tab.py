from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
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


class RecoveryTab(QWidget):
    restore_requested = Signal(list)   # list[ProcessActionRequest]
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

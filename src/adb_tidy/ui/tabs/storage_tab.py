from __future__ import annotations

import posixpath
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.cleaner import classify_important_storage_items
from ...core.formatting import format_bytes
from ...core.models import RiskLevel, ScanReport, StorageActionKind, StorageItem
from ..widgets import ConfirmExecutionDialog, DoubleConfirmDialog, NumericTableWidgetItem, RiskBadge


class StorageTab(QWidget):
    cleanup_requested = Signal(list)         # list[StorageItem]
    open_app_info_requested = Signal(str)    # package_name
    backup_file_requested = Signal(str, str) # (remote_path, default_filename)

    def __init__(self) -> None:
        super().__init__()
        self._safe_items: list[StorageItem] = []
        self._large_items: list[StorageItem] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(12)

        # Header row
        hdr = QHBoxLayout()
        title = QLabel("存储扫描与分级清理")
        title.setObjectName("PageTitle")
        hdr.addWidget(title)
        hdr.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("按文件名 / 包名 / 分类筛选...")
        self.search_input.setFixedWidth(260)
        self.search_input.textChanged.connect(self._apply_filter)
        hdr.addWidget(self.search_input)
        lay.addLayout(hdr)

        # Sub-tabs
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)

        # --- Sub-tab 1: Safe Cleanup ---
        safe_page = QWidget()
        s_lay = QVBoxLayout(safe_page)
        s_lay.setContentsMargins(12, 12, 12, 12)
        s_lay.setSpacing(10)

        s_bar = QHBoxLayout()
        self.btn_sel_rec = QPushButton("勾选全部 🟢 推荐安全项")
        self.btn_sel_rec.clicked.connect(self._select_recommended)
        self.btn_unsel_all = QPushButton("取消全选")
        self.btn_unsel_all.clicked.connect(self._deselect_safe)
        self.safe_summary_lbl = QLabel("尚未扫描")
        self.safe_summary_lbl.setObjectName("Muted")
        self.btn_run_safe = QPushButton("执行选中安全清理")
        self.btn_run_safe.setObjectName("PrimaryButton")
        self.btn_run_safe.setEnabled(False)
        self.btn_run_safe.clicked.connect(self._confirm_and_run_safe)

        s_bar.addWidget(self.btn_sel_rec)
        s_bar.addWidget(self.btn_unsel_all)
        s_bar.addSpacing(12)
        s_bar.addWidget(self.safe_summary_lbl, 1)
        s_bar.addWidget(self.btn_run_safe)
        s_lay.addLayout(s_bar)

        self.safe_table = self._make_table(["勾选", "分级", "分类", "清理项目", "大小", "说明 / 目标路径"])
        self.safe_table.itemChanged.connect(self._update_safe_summary)
        self.safe_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.safe_table.customContextMenuRequested.connect(
            lambda pos: self._show_item_menu(self.safe_table, pos, is_large=False)
        )
        s_lay.addWidget(self.safe_table, 1)
        self.tabs.addTab(safe_page, "🟢 安全清理与缓存 (0)")

        # --- Sub-tab 2: App Storage Breakdown (diskstats cross-checked) ---
        app_page = QWidget()
        a_lay = QVBoxLayout(app_page)
        a_lay.setContentsMargins(12, 12, 12, 12)
        a_lay.setSpacing(10)

        self.diskstats_note = QLabel("提示：以下数据已与当前已安装包交叉校验，自动过滤卸载残留。点击右侧按钮可直接在手机上打开应用详情页。")
        self.diskstats_note.setObjectName("Muted")
        self.diskstats_note.setWordWrap(True)
        a_lay.addWidget(self.diskstats_note)

        self.app_table = self._make_table(["应用名称", "包名", "总占用", "APK", "内部数据", "缓存", "备注 / 操作"])
        self.app_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.app_table.customContextMenuRequested.connect(self._show_app_menu)
        a_lay.addWidget(self.app_table, 1)
        self.tabs.addTab(app_page, "🟡 应用占用排行 (0)")

        # --- Sub-tab 3: Large Files (>50 MB) ---
        large_page = QWidget()
        l_lay = QVBoxLayout(large_page)
        l_lay.setContentsMargins(12, 12, 12, 12)
        l_lay.setSpacing(10)

        warn = QFrame()
        warn.setObjectName("BannerWarn")
        w_lay = QHBoxLayout(warn)
        w_lay.setContentsMargins(12, 8, 12, 8)
        w_lbl = QLabel("🟠 本页列出大于 50 MB 的个人视频/压缩包/文档，默认全部不勾选。请务必确认已备份或不再需要后再删除！")
        w_lbl.setWordWrap(True)
        w_lay.addWidget(w_lbl)
        l_lay.addWidget(warn)

        l_bar = QHBoxLayout()
        self.large_summary_lbl = QLabel("已选 0 个大文件 (0 B)")
        self.large_summary_lbl.setObjectName("Muted")
        self.btn_run_large = QPushButton("删除选中的大文件")
        self.btn_run_large.setObjectName("DangerButton")
        self.btn_run_large.setEnabled(False)
        self.btn_run_large.clicked.connect(self._confirm_and_run_large)
        l_bar.addWidget(self.large_summary_lbl, 1)
        l_bar.addWidget(self.btn_run_large)
        l_lay.addLayout(l_bar)

        self.large_table = self._make_table(["勾选", "所在目录", "文件名", "大小", "完整路径"])
        self.large_table.itemChanged.connect(self._update_large_summary)
        self.large_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.large_table.customContextMenuRequested.connect(
            lambda pos: self._show_item_menu(self.large_table, pos, is_large=True)
        )
        l_lay.addWidget(self.large_table, 1)
        self.tabs.addTab(large_page, "🟠 大文件浏览 (0)")

    def _make_table(self, headers: list[str]) -> QTableWidget:
        tbl = QTableWidget(0, len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.setAlternatingRowColors(True)
        tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tbl.verticalHeader().setVisible(False)
        tbl.verticalHeader().setDefaultSectionSize(38)
        hdr = tbl.horizontalHeader()
        hdr.setStretchLastSection(True)
        return tbl

    def set_report(self, report: ScanReport, large_min_mb: int = 50) -> None:
        self._safe_items = list(report.safe_items)
        self._large_items = list(report.large_items)

        # Populate safe table (disable sorting while filling so cell widgets stay bound)
        self.safe_table.setSortingEnabled(False)
        self.safe_table.blockSignals(True)
        self.safe_table.setRowCount(len(self._safe_items))
        for row, it in enumerate(self._safe_items):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            chk.setCheckState(Qt.CheckState.Checked if it.recommended else Qt.CheckState.Unchecked)
            chk.setData(Qt.ItemDataRole.UserRole, it)
            self.safe_table.setItem(row, 0, chk)

            badge_wrap = QWidget()
            bw_lay = QHBoxLayout(badge_wrap)
            bw_lay.setContentsMargins(6, 4, 6, 4)
            bw_lay.addWidget(RiskBadge(it.risk))
            self.safe_table.setCellWidget(row, 1, badge_wrap)

            self.safe_table.setItem(row, 2, QTableWidgetItem(it.category))
            self.safe_table.setItem(row, 3, QTableWidgetItem(it.title))

            sz_item = NumericTableWidgetItem(format_bytes(it.size_bytes), it.size_bytes)
            sz_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.safe_table.setItem(row, 4, sz_item)

            detail = f"{it.description}  [{it.path}]"
            d_item = QTableWidgetItem(detail)
            d_item.setToolTip(detail)
            self.safe_table.setItem(row, 5, d_item)

        self.safe_table.resizeColumnsToContents()
        self.safe_table.setColumnWidth(0, 52)
        self.safe_table.setColumnWidth(1, 86)
        self.safe_table.setColumnWidth(2, 130)
        self.safe_table.setColumnWidth(3, 250)
        self.safe_table.setColumnWidth(4, 96)
        self.safe_table.blockSignals(False)
        self.safe_table.setSortingEnabled(True)
        self.tabs.setTabText(0, f"🟢 安全清理与缓存 ({len(self._safe_items)})")
        self._update_safe_summary()

        # Populate app disk usage table (sortable by true bytes!)
        top_apps = [a for a in report.app_usages if a.total_bytes >= 20 * 1024 * 1024][:80]
        mtime_note = f"diskstats 统计时间：{report.device.diskstats_mtime}" if report.device.diskstats_mtime else ""
        stale_note = f" · 已过滤 {len(report.stale_apps)} 个已卸载残留包" if report.stale_apps else ""
        self.diskstats_note.setText(
            f"已安装应用空间排行（>=20 MB，{mtime_note}{stale_note}）。点击表头可按真实大小排序，右键或点按钮可打开手机应用详情。"
        )
        self.app_table.setSortingEnabled(False)
        self.app_table.setRowCount(len(top_apps))
        for row, app in enumerate(top_apps):
            self.app_table.setItem(row, 0, QTableWidgetItem(app.label))
            self.app_table.setItem(row, 1, QTableWidgetItem(app.package_name))
            for col, val in enumerate((app.total_bytes, app.apk_bytes, app.data_bytes, app.cache_bytes), start=2):
                cell = NumericTableWidgetItem(format_bytes(val), val)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.app_table.setItem(row, col, cell)

            act_wrap = QWidget()
            al = QHBoxLayout(act_wrap)
            al.setContentsMargins(4, 2, 4, 2)
            hint_lbl = QLabel(app.hint[:34] + ("…" if len(app.hint) > 34 else ""))
            hint_lbl.setObjectName("Muted")
            hint_lbl.setToolTip(app.hint)
            btn_open = QPushButton("手机上打开")
            btn_open.setFixedHeight(28)
            btn_open.setStyleSheet("padding: 2px 10px; font-size: 12px;")
            btn_open.clicked.connect(lambda _=False, pkg=app.package_name: self.open_app_info_requested.emit(pkg))
            al.addWidget(hint_lbl, 1)
            al.addWidget(btn_open)
            self.app_table.setCellWidget(row, 6, act_wrap)

        self.app_table.resizeColumnsToContents()
        self.app_table.setColumnWidth(0, 150)
        self.app_table.setColumnWidth(1, 220)
        for col in (2, 3, 4, 5):
            self.app_table.setColumnWidth(col, 92)
        self.app_table.setSortingEnabled(True)
        self.tabs.setTabText(1, f"🟡 应用占用排行 ({len(top_apps)})")

        # Populate large files table (NEVER pre-checked! Right-click supports adb pull backup!)
        self.large_table.setSortingEnabled(False)
        self.large_table.blockSignals(True)
        self.large_table.setRowCount(len(self._large_items))
        for row, it in enumerate(self._large_items):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            chk.setCheckState(Qt.CheckState.Unchecked)
            chk.setData(Qt.ItemDataRole.UserRole, it)
            self.large_table.setItem(row, 0, chk)
            self.large_table.setItem(row, 1, QTableWidgetItem(it.category))
            self.large_table.setItem(row, 2, QTableWidgetItem(it.title))
            sz_item = NumericTableWidgetItem(format_bytes(it.size_bytes), it.size_bytes)
            sz_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.large_table.setItem(row, 3, sz_item)
            p_item = QTableWidgetItem(it.path)
            p_item.setToolTip(it.path)
            self.large_table.setItem(row, 4, p_item)

        self.large_table.resizeColumnsToContents()
        self.large_table.setColumnWidth(0, 52)
        self.large_table.setColumnWidth(1, 130)
        self.large_table.setColumnWidth(2, 260)
        self.large_table.setColumnWidth(3, 96)
        self.large_table.blockSignals(False)
        self.large_table.setSortingEnabled(True)
        self.tabs.setTabText(2, f"🟠 大文件浏览 >{large_min_mb}MB ({len(self._large_items)})")
        self._update_large_summary()

    def _apply_filter(self, query: str) -> None:
        q = query.strip().lower()
        for tbl in (self.safe_table, self.app_table, self.large_table):
            for r in range(tbl.rowCount()):
                if not q:
                    tbl.setRowHidden(r, False)
                    continue
                matched = False
                for c in range(tbl.columnCount()):
                    it = tbl.item(r, c)
                    if it and q in it.text().lower():
                        matched = True
                        break
                tbl.setRowHidden(r, not matched)

    def _select_recommended(self) -> None:
        self.safe_table.blockSignals(True)
        for r in range(self.safe_table.rowCount()):
            cell = self.safe_table.item(r, 0)
            if cell:
                it: StorageItem | None = cell.data(Qt.ItemDataRole.UserRole)
                if it is not None:
                    cell.setCheckState(Qt.CheckState.Checked if it.recommended else Qt.CheckState.Unchecked)
        self.safe_table.blockSignals(False)
        self._update_safe_summary()

    def _deselect_safe(self) -> None:
        self.safe_table.blockSignals(True)
        for r in range(self.safe_table.rowCount()):
            cell = self.safe_table.item(r, 0)
            if cell:
                cell.setCheckState(Qt.CheckState.Unchecked)
        self.safe_table.blockSignals(False)
        self._update_safe_summary()

    def _selected_safe_items(self) -> list[StorageItem]:
        selected: list[StorageItem] = []
        for r in range(self.safe_table.rowCount()):
            cell = self.safe_table.item(r, 0)
            if cell and cell.checkState() == Qt.CheckState.Checked:
                it = cell.data(Qt.ItemDataRole.UserRole)
                if isinstance(it, StorageItem):
                    selected.append(it)
        return selected

    def _selected_large_items(self) -> list[StorageItem]:
        selected: list[StorageItem] = []
        for r in range(self.large_table.rowCount()):
            cell = self.large_table.item(r, 0)
            if cell and cell.checkState() == Qt.CheckState.Checked:
                it = cell.data(Qt.ItemDataRole.UserRole)
                if isinstance(it, StorageItem):
                    selected.append(it)
        return selected

    def _show_item_menu(self, tbl: QTableWidget, pos, is_large: bool) -> None:
        row = tbl.rowAt(pos.y())
        if row < 0:
            return
        cell = tbl.item(row, 0)
        it = cell.data(Qt.ItemDataRole.UserRole) if cell else None
        if not isinstance(it, StorageItem):
            return
        menu = QMenu(self)
        is_single_file = is_large or it.action in (
            StorageActionKind.DELETE_FILE,
            StorageActionKind.DELETE_DUP_FILE,
            StorageActionKind.DELETE_EXTRACTED_ZIP,
        )
        if is_single_file and it.path.startswith("/"):
            act_pull = menu.addAction("💾 先备份到电脑 (adb pull)")
            act_pull.triggered.connect(
                lambda: self.backup_file_requested.emit(it.path, posixpath.basename(it.path))
            )
        if it.path:
            act_copy = menu.addAction("📋 复制设备路径")
            act_copy.triggered.connect(lambda: QApplication.clipboard().setText(it.path))
        if it.package_name:
            act_pkg = menu.addAction("📱 在手机上打开应用详情")
            act_pkg.triggered.connect(lambda: self.open_app_info_requested.emit(it.package_name))
        if menu.actions():
            menu.exec(tbl.viewport().mapToGlobal(pos))

    def _show_app_menu(self, pos) -> None:
        row = self.app_table.rowAt(pos.y())
        if row < 0:
            return
        pkg_item = self.app_table.item(row, 1)
        if not pkg_item:
            return
        pkg = pkg_item.text().strip()
        menu = QMenu(self)
        act_open = menu.addAction("📱 在手机上打开应用详情")
        act_open.triggered.connect(lambda: self.open_app_info_requested.emit(pkg))
        act_copy = menu.addAction("📋 复制包名")
        act_copy.triggered.connect(lambda: QApplication.clipboard().setText(pkg))
        menu.exec(self.app_table.viewport().mapToGlobal(pos))

    def _update_safe_summary(self) -> None:
        sel = self._selected_safe_items()
        tot = sum(i.size_bytes for i in sel)
        self.safe_summary_lbl.setText(f"已选 {len(sel)} 项，预计释放约 {format_bytes(tot)}")
        self.btn_run_safe.setEnabled(len(sel) > 0)

    def _update_large_summary(self) -> None:
        sel = self._selected_large_items()
        tot = sum(i.size_bytes for i in sel)
        self.large_summary_lbl.setText(f"已选 {len(sel)} 个大文件，合计 {format_bytes(tot)}")
        self.btn_run_large.setEnabled(len(sel) > 0)

    def _confirm_and_run_safe(self) -> None:
        sel = self._selected_safe_items()
        if not sel:
            return
        lines = [f"• [{it.category}] {it.title} ({format_bytes(it.size_bytes)})\n    路径: {it.path}" for it in sel]
        dlg = ConfirmExecutionDialog(
            self,
            "确认执行存储清理",
            f"即将安全清理以下 {len(sel)} 项（重复文件将在删除前再次校验 MD5 并保留主文件）：",
            lines,
            danger=False,
            confirm_label="下一步",
        )
        if not dlg.exec():
            return
        if not self._run_double_confirm_if_needed(sel):
            return
        self.cleanup_requested.emit(sel)

    def _confirm_and_run_large(self) -> None:
        sel = self._selected_large_items()
        if not sel:
            return
        tot = sum(i.size_bytes for i in sel)
        lines = [f"• {it.title} ({format_bytes(it.size_bytes)})\n    路径: {it.path}" for it in sel]
        dlg = ConfirmExecutionDialog(
            self,
            "⚠️ 第一步确认：删除个人大文件",
            f"即将删除以下 {len(sel)} 个大文件（合计 {format_bytes(tot)}），下一步将触发二次安全确认锁：",
            lines,
            danger=True,
            confirm_label="进入二次确认",
        )
        if not dlg.exec():
            return
        if not self._run_double_confirm_if_needed(sel):
            return
        self.cleanup_requested.emit(sel)

    def _run_double_confirm_if_needed(self, items: list[StorageItem]) -> bool:
        important = classify_important_storage_items(items)
        if not important:
            return True
        flagged_lines = [
            f"• {it.title} ({format_bytes(it.size_bytes)})\n    原因：{reason}\n    路径：{it.path}"
            for it, reason in important
        ]
        dlg2 = DoubleConfirmDialog(
            self,
            "重要文件删除二次确认",
            f"检测到选中列表中包含 {len(important)} 项重要/不可逆文件，删除后无法从手机回收站恢复，请完成下方二次确认：",
            flagged_lines,
            confirm_label="最终确认删除",
        )
        return bool(dlg2.exec())

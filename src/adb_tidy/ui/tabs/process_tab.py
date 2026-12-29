from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core.formatting import format_kb, format_standby_bucket
from ...core.models import ProcessAuditItem, RiskLevel, ScanReport
from ...core.process_manager import (
    ACTION_LABELS,
    ProcessActionRequest,
    classify_important_process_requests,
)
from ..widgets import ConfirmExecutionDialog, DoubleConfirmDialog, NumericTableWidgetItem, RiskBadge


class ProcessTab(QWidget):
    actions_requested = Signal(list)       # list[ProcessActionRequest]
    open_app_info_requested = Signal(str)  # package_name

    def __init__(self) -> None:
        super().__init__()
        self._items: list[ProcessAuditItem] = []
        self._combos: list[QComboBox] = []
        self._filter_mode = "all"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(12)

        # Top header + search
        hdr = QHBoxLayout()
        title = QLabel("后台进程、Doze 白名单与高权限审计")
        title.setObjectName("PageTitle")
        hdr.addWidget(title)
        hdr.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索应用名 / 包名 / 权限...")
        self.search_input.setFixedWidth(250)
        self.search_input.textChanged.connect(self._apply_filter)
        hdr.addWidget(self.search_input)
        lay.addLayout(hdr)

        # Filter chips & action bar
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.chip_all = QPushButton("全部")
        self.chip_rec = QPushButton("仅看建议优化")
        self.chip_doze = QPushButton("Doze 白名单")
        self.chip_perm = QPushButton("无障碍 / 通知监听")
        for btn, mode in [
            (self.chip_all, "all"),
            (self.chip_rec, "recommended"),
            (self.chip_doze, "doze"),
            (self.chip_perm, "perms"),
        ]:
            btn.clicked.connect(lambda _=False, m=mode: self._set_filter_mode(m))
            bar.addWidget(btn)

        bar.addStretch()
        self.btn_sel_high = QPushButton("勾选全部 🔴 重点项")
        self.btn_sel_high.clicked.connect(self._select_high_risk)
        self.btn_clear_sel = QPushButton("取消全选")
        self.btn_clear_sel.clicked.connect(self._deselect_all)
        self.summary_lbl = QLabel("已选 0 项")
        self.summary_lbl.setObjectName("Muted")
        self.btn_apply = QPushButton("执行选中优化")
        self.btn_apply.setObjectName("PrimaryButton")
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self._confirm_and_apply)

        bar.addWidget(self.btn_sel_high)
        bar.addWidget(self.btn_clear_sel)
        bar.addSpacing(8)
        bar.addWidget(self.summary_lbl)
        bar.addWidget(self.btn_apply)
        lay.addLayout(bar)

        # Table
        headers = ["勾选", "关注度", "应用 / 包名", "内存 RSS", "累计 CPU", "权限与状态", "执行动作 (可选)", "分析与建议"]
        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemChanged.connect(self._update_summary)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        lay.addWidget(self.table, 1)

    def _build_action_options(self, item: ProcessAuditItem) -> list[tuple[str, list[str]]]:
        short_labels = {
            "doze_remove": "移出白名单",
            "revoke_acc": "关无障碍",
            "revoke_nl": "关通知监听",
            "restrict": "受限后台",
            "force_stop": "强停",
            "disable": "冻结(可逆)",
            "clear_data": "清数据",
        }
        options: list[tuple[str, list[str]]] = []
        if item.suggested_actions:
            names = "+".join(short_labels.get(a, a) for a in item.suggested_actions)
            options.append((f"推荐: {names}", list(item.suggested_actions)))

        if item.in_doze_whitelist:
            options.append(("仅移出 Doze 白名单", ["doze_remove"]))
        if item.has_accessibility:
            options.append(("仅关闭无障碍权限", ["revoke_acc"]))
        if item.has_notif_listener:
            options.append(("仅撤销通知监听权限", ["revoke_nl"]))
        if not item.is_system_core:
            options.append(("设为受限后台并强停", ["restrict"]))
            options.append(("冻结停用 (可逆)", ["disable"]))
            options.append(("仅强行停止", ["force_stop"]))
            options.append(("清空数据 + 冻结停用", ["clear_data", "disable"]))
        else:
            options.append(("仅强行停止", ["force_stop"]))
        return options

    def set_report(self, report: ScanReport) -> None:
        self._items = list(report.processes)
        self._combos = []

        self.table.setSortingEnabled(False)
        self.table.blockSignals(True)
        self.table.setRowCount(len(self._items))
        for row, p in enumerate(self._items):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            chk.setCheckState(Qt.CheckState.Unchecked)
            chk.setData(Qt.ItemDataRole.UserRole, p)
            self.table.setItem(row, 0, chk)

            badge_wrap = QWidget()
            bl = QHBoxLayout(badge_wrap)
            bl.setContentsMargins(6, 4, 6, 4)
            bl.addWidget(RiskBadge(p.risk))
            self.table.setCellWidget(row, 1, badge_wrap)

            name_item = QTableWidgetItem(f"{p.label}\n{p.package_name}")
            name_item.setToolTip(p.package_name)
            self.table.setItem(row, 2, name_item)

            rss_item = NumericTableWidgetItem(format_kb(p.rss_kb) if p.rss_kb else "-", p.rss_kb)
            rss_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 3, rss_item)

            cpu_txt = p.cpu_time_str
            if p.live_cpu_pct >= 5.0:
                cpu_txt += f" ({p.live_cpu_pct:.0f}%)"
            cpu_item = NumericTableWidgetItem(cpu_txt, p.cpu_seconds)
            cpu_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 4, cpu_item)

            tags = []
            if p.in_doze_whitelist:
                tags.append("Doze白名单")
            if p.has_accessibility:
                tags.append("无障碍")
            if p.has_notif_listener:
                tags.append("通知监听")
            if p.is_foreground_service:
                tags.append("前台服务")
            if p.standby_bucket >= 0:
                tags.append(f"B={p.standby_bucket}")
            tag_item = QTableWidgetItem(" · ".join(tags) if tags else (p.lru_state or "-"))
            tag_item.setToolTip(
                f"待机分组: {format_standby_bucket(p.standby_bucket)}\n"
                f"LRU: {p.lru_state or '-'}\n"
                f"无障碍: {p.accessibility_component or '-'}\n"
                f"通知监听: {p.notif_listener_component or '-'}"
            )
            self.table.setItem(row, 5, tag_item)

            combo = QComboBox()
            for label, act_list in self._build_action_options(p):
                combo.addItem(label, act_list)
            self._combos.append(combo)
            combo_wrap = QWidget()
            cl = QHBoxLayout(combo_wrap)
            cl.setContentsMargins(4, 3, 4, 3)
            cl.addWidget(combo)
            self.table.setCellWidget(row, 6, combo_wrap)

            rec_item = QTableWidgetItem(p.recommendation)
            rec_item.setToolTip(p.recommendation)
            self.table.setItem(row, 7, rec_item)

        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(0, 52)
        self.table.setColumnWidth(1, 86)
        self.table.setColumnWidth(2, 230)
        self.table.setColumnWidth(3, 86)
        self.table.setColumnWidth(4, 100)
        self.table.setColumnWidth(5, 155)
        self.table.setColumnWidth(6, 235)
        self.table.blockSignals(False)
        self.table.setSortingEnabled(True)

        self.chip_all.setText(f"全部 ({len(self._items)})")
        self.chip_rec.setText(f"仅看建议优化 ({sum(1 for p in self._items if p.suggested_actions)})")
        self.chip_doze.setText(f"Doze 白名单 ({sum(1 for p in self._items if p.in_doze_whitelist)})")
        self.chip_perm.setText(
            f"无障碍 / 通知监听 ({sum(1 for p in self._items if p.has_accessibility or p.has_notif_listener)})"
        )
        self._apply_filter()
        self._update_summary()

    def _row_item(self, row: int) -> ProcessAuditItem | None:
        cell = self.table.item(row, 0)
        val = cell.data(Qt.ItemDataRole.UserRole) if cell else None
        return val if isinstance(val, ProcessAuditItem) else None

    def _show_context_menu(self, pos) -> None:
        row = self.table.rowAt(pos.y())
        p = self._row_item(row) if row >= 0 else None
        if not p:
            return
        menu = QMenu(self)
        act_copy = menu.addAction("📋 复制包名")
        act_copy.triggered.connect(lambda: QApplication.clipboard().setText(p.package_name))
        act_open = menu.addAction("📱 在手机上打开应用详情")
        act_open.triggered.connect(lambda: self.open_app_info_requested.emit(p.package_name))
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _set_filter_mode(self, mode: str) -> None:
        self._filter_mode = mode
        self._apply_filter()

    def _apply_filter(self) -> None:
        q = self.search_input.text().strip().lower()
        for r in range(self.table.rowCount()):
            p = self._row_item(r)
            if p is None:
                continue
            show = True
            if self._filter_mode == "recommended":
                show = bool(p.suggested_actions)
            elif self._filter_mode == "doze":
                show = p.in_doze_whitelist
            elif self._filter_mode == "perms":
                show = p.has_accessibility or p.has_notif_listener
            if show and q:
                hay = f"{p.label} {p.package_name} {p.recommendation}".lower()
                show = q in hay
            self.table.setRowHidden(r, not show)

    def _select_high_risk(self) -> None:
        self.table.blockSignals(True)
        for r in range(self.table.rowCount()):
            p = self._row_item(r)
            cell = self.table.item(r, 0)
            if cell and p and not self.table.isRowHidden(r) and p.risk == RiskLevel.HIGH and not p.is_system_core:
                cell.setCheckState(Qt.CheckState.Checked)
        self.table.blockSignals(False)
        self._update_summary()

    def _deselect_all(self) -> None:
        self.table.blockSignals(True)
        for r in range(self.table.rowCount()):
            cell = self.table.item(r, 0)
            if cell:
                cell.setCheckState(Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._update_summary()

    def _collect_requests(self) -> list[ProcessActionRequest]:
        reqs: list[ProcessActionRequest] = []
        for r in range(self.table.rowCount()):
            cell = self.table.item(r, 0)
            p = self._row_item(r)
            if not (cell and p and cell.checkState() == Qt.CheckState.Checked):
                continue
            wrap = self.table.cellWidget(r, 6)
            combo = wrap.findChild(QComboBox) if wrap else None
            actions: list[str] = (combo.currentData() if combo else None) or []
            for act in actions:
                comp = ""
                if act == "revoke_acc":
                    comp = p.accessibility_component
                elif act == "revoke_nl":
                    comp = p.notif_listener_component
                reqs.append(
                    ProcessActionRequest(
                        package_name=p.package_name,
                        action=act,
                        component=comp,
                        label=p.label,
                    )
                )
        return reqs

    def _update_summary(self) -> None:
        checked_rows = sum(
            1
            for r in range(self.table.rowCount())
            if self.table.item(r, 0) and self.table.item(r, 0).checkState() == Qt.CheckState.Checked
        )
        self.summary_lbl.setText(f"已选 {checked_rows} 项")
        self.btn_apply.setEnabled(checked_rows > 0)

    def _confirm_and_apply(self) -> None:
        reqs = self._collect_requests()
        if not reqs:
            return
        has_clear = any(r.action == "clear_data" for r in reqs)
        important = classify_important_process_requests(reqs)
        lines = [
            f"• {r.display_target}  →  {ACTION_LABELS.get(r.action, r.action)}"
            + (f" [{r.component}]" if r.component else "")
            for r in reqs
        ]
        dlg = ConfirmExecutionDialog(
            self,
            "确认执行后台进程与权限调整",
            f"即将执行以下 {len(reqs)} 步操作（冻结项随时可在「冻结恢复与日志」页一键还原）：",
            lines,
            danger=has_clear,
            confirm_label="进入二次确认" if important else "确认执行",
        )
        if not dlg.exec():
            return

        if important:
            flagged_lines = [
                f"• {req.display_target}  →  {ACTION_LABELS.get(req.action, req.action)}\n    原因：{reason}"
                for req, reason in important
            ]
            dlg2 = DoubleConfirmDialog(
                self,
                "重要进程/权限变更二次确认",
                f"以下 {len(important)} 项涉及重要常用应用、系统/厂商组件冻结、数据清除或高敏系统权限，请完成二次确认后再执行：",
                flagged_lines,
                confirm_label="最终确认执行",
            )
            if not dlg2.exec():
                return

        self.actions_requested.emit(reqs)

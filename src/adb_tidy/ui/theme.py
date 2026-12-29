from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemePalette:
    name: str
    bg: str
    sidebar: str
    surface: str
    surface_alt: str
    border: str
    text: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_text: str
    safe: str
    safe_bg: str
    moderate: str
    moderate_bg: str
    caution: str
    caution_bg: str
    high: str
    high_bg: str
    row_hover: str
    selection: str


DARK_PALETTE = ThemePalette(
    name="dark",
    bg="#0D1117",
    sidebar="#11161F",
    surface="#161C26",
    surface_alt="#1C2432",
    border="#263042",
    text="#E6EDF3",
    text_muted="#8B98A9",
    accent="#2DD4BF",
    accent_hover="#14B8A6",
    accent_text="#071B18",
    safe="#10B981",
    safe_bg="#0F2D24",
    moderate="#F59E0B",
    moderate_bg="#2F2411",
    caution="#F97316",
    caution_bg="#331E12",
    high="#EF4444",
    high_bg="#33161A",
    row_hover="#1F2937",
    selection="#183A44",
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    bg="#F4F6FA",
    sidebar="#FFFFFF",
    surface="#FFFFFF",
    surface_alt="#F8FAFC",
    border="#E2E8F0",
    text="#0F172A",
    text_muted="#64748B",
    accent="#0D9488",
    accent_hover="#0F766E",
    accent_text="#FFFFFF",
    safe="#059669",
    safe_bg="#ECFDF5",
    moderate="#D97706",
    moderate_bg="#FFFBEB",
    caution="#EA580C",
    caution_bg="#FFF7ED",
    high="#DC2626",
    high_bg="#FEF2F2",
    row_hover="#F1F5F9",
    selection="#CCFBF1",
)


def build_stylesheet(p: ThemePalette) -> str:
    return f"""
    QMainWindow, QDialog {{
        background-color: {p.bg};
        color: {p.text};
        font-family: "Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif;
        font-size: 13px;
    }}
    QWidget {{
        color: {p.text};
        font-family: "Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif;
    }}
    QFrame#Sidebar {{
        background-color: {p.sidebar};
        border-right: 1px solid {p.border};
    }}
    QFrame#TopBar {{
        background-color: {p.sidebar};
        border-bottom: 1px solid {p.border};
    }}
    QFrame#Card {{
        background-color: {p.surface};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}
    QFrame#BannerWarn {{
        background-color: {p.moderate_bg};
        border: 1px solid {p.moderate};
        border-radius: 10px;
    }}
    QFrame#BannerSafe {{
        background-color: {p.safe_bg};
        border: 1px solid {p.safe};
        border-radius: 10px;
    }}
    QFrame#BannerDanger {{
        background-color: {p.high_bg};
        border: 1px solid {p.high};
        border-radius: 10px;
    }}
    QLabel#AppTitle {{
        font-size: 19px;
        font-weight: 700;
        color: {p.text};
    }}
    QLabel#AppSubtitle {{
        font-size: 11px;
        color: {p.text_muted};
    }}
    QLabel#PageTitle {{
        font-size: 18px;
        font-weight: 700;
        color: {p.text};
    }}
    QLabel#SectionTitle {{
        font-size: 14px;
        font-weight: 700;
        color: {p.text};
    }}
    QLabel#Muted {{
        color: {p.text_muted};
        font-size: 12px;
    }}
    QLabel#MetricValue {{
        font-size: 22px;
        font-weight: 700;
        color: {p.text};
    }}
    QLabel#MetricTitle {{
        font-size: 12px;
        color: {p.text_muted};
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {p.surface_alt};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 7px 14px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {p.row_hover};
        border-color: {p.accent};
    }}
    QPushButton:disabled {{
        color: {p.text_muted};
        background-color: {p.surface};
        border-color: {p.border};
    }}
    QPushButton#PrimaryButton {{
        background-color: {p.accent};
        color: {p.accent_text};
        border: none;
        padding: 8px 18px;
        font-weight: 700;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {p.accent_hover};
    }}
    QPushButton#PrimaryButton:disabled {{
        background-color: {p.border};
        color: {p.text_muted};
    }}
    QPushButton#DangerButton {{
        background-color: {p.high};
        color: #FFFFFF;
        border: none;
        padding: 8px 16px;
        font-weight: 700;
    }}
    QPushButton#DangerButton:hover {{
        background-color: #DC2626;
    }}
    QPushButton#NavButton {{
        background-color: transparent;
        border: none;
        border-radius: 8px;
        text-align: left;
        padding: 10px 14px;
        font-size: 13px;
        font-weight: 600;
        color: {p.text_muted};
    }}
    QPushButton#NavButton:hover {{
        background-color: {p.surface_alt};
        color: {p.text};
    }}
    QPushButton#NavButton[active="true"] {{
        background-color: {p.selection};
        color: {p.accent};
        border-left: 3px solid {p.accent};
    }}
    QComboBox, QLineEdit {{
        background-color: {p.surface_alt};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 6px 10px;
        min-height: 20px;
    }}
    QComboBox:hover, QLineEdit:hover, QLineEdit:focus {{
        border-color: {p.accent};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.surface};
        color: {p.text};
        border: 1px solid {p.border};
        selection-background-color: {p.selection};
    }}
    QTabWidget::pane {{
        border: 1px solid {p.border};
        border-radius: 10px;
        background-color: {p.surface};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: {p.surface_alt};
        color: {p.text_muted};
        border: 1px solid {p.border};
        border-bottom: none;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        padding: 8px 16px;
        margin-right: 4px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background-color: {p.surface};
        color: {p.accent};
        border-color: {p.border};
    }}
    QTableWidget {{
        background-color: {p.surface};
        alternate-background-color: {p.surface_alt};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 8px;
        gridline-color: {p.border};
        selection-background-color: {p.selection};
        selection-color: {p.text};
    }}
    QTableWidget::item {{
        padding: 6px 8px;
    }}
    QHeaderView::section {{
        background-color: {p.surface_alt};
        color: {p.text_muted};
        border: none;
        border-bottom: 1px solid {p.border};
        border-right: 1px solid {p.border};
        padding: 8px 10px;
        font-weight: 700;
        font-size: 12px;
    }}
    QProgressBar {{
        background-color: {p.surface_alt};
        border: 1px solid {p.border};
        border-radius: 6px;
        text-align: center;
        color: {p.text};
        font-size: 11px;
        min-height: 12px;
    }}
    QProgressBar::chunk {{
        background-color: {p.accent};
        border-radius: 5px;
    }}
    QPlainTextEdit {{
        background-color: {p.bg};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 8px;
        font-family: "Cascadia Code", "Consolas", monospace;
        font-size: 12px;
        padding: 8px;
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.border};
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.text_muted};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    """

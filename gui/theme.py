"""theme.py —— 深色 / 浅色双主题：调色板常量、Windows 标题栏同步与 QSS 样式表。"""
from __future__ import annotations

import ctypes
import sys

# B 站粉 + 默认深色常量（保留模块级常量以兼容既有引用）
PINK = "#FB7299"
PINK_DIM = "#D45C7E"
BG = "#0F1115"
BG_ALT = "#141820"
CARD = "#171A21"
CARD_HI = "#1D212B"
BORDER = "#262B36"
TEXT = "#E8EAF0"
TEXT_DIM = "#9AA3B2"
TEXT_FAINT = "#6B7686"
BLUE = "#4C9AFF"
GREEN = "#3DDC97"
YELLOW = "#FFC757"
RED = "#FF6B6B"

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "pink": "#FB7299",
        "pink_dim": "#D45C7E",
        "primary_hover": "#FF87A9",
        "primary_text": "#1A1A1A",
        "bg": "#0F1115",
        "bg_alt": "#141820",
        "card": "#171A21",
        "card_hi": "#1D212B",
        "border": "#262B36",
        "scroll_hover": "#39404E",
        "text": "#E8EAF0",
        "text_dim": "#9AA3B2",
        "text_faint": "#6B7686",
        "blue": "#4C9AFF",
        "running": "#79BAFF",
        "green": "#3DDC97",
        "yellow": "#FFC757",
        "red": "#FF6B6B",
        "placeholder_bg": "#1B1F29",
        "placeholder_border": "#39404E",
        "placeholder_text": "#8A94A6",
        "indicator_bg": "#292F3B",
        "indicator_border": "#7A8598",
        "indicator_checked": "#F35D93",
        "progress_bg": "#292F3B",
        "progress_text": "#FFFFFF",
        "progress_chunk": "#A73568",
    },
    "light": {
        "pink": "#FB7299",
        "pink_dim": "#E0527C",
        "primary_hover": "#FA85A7",
        "primary_text": "#FFFFFF",
        "bg": "#F5F7FA",
        "bg_alt": "#FFFFFF",
        "card": "#FFFFFF",
        "card_hi": "#EDF1F7",
        "border": "#DCE2EC",
        "scroll_hover": "#BAC4D4",
        "text": "#1E2430",
        "text_dim": "#5A6577",
        "text_faint": "#7A8699",
        "blue": "#1D6FE8",
        "running": "#1D6FE8",
        "green": "#159957",
        "yellow": "#B7791F",
        "red": "#D9383A",
        "placeholder_bg": "#EEF2F7",
        "placeholder_border": "#CFD7E3",
        "placeholder_text": "#657184",
        "indicator_bg": "#FFFFFF",
        "indicator_border": "#8F9BB0",
        "indicator_checked": "#FB7299",
        "progress_bg": "#E4E9F2",
        "progress_text": "#1E2430",
        "progress_chunk": "#FB7299",
    },
}

_current_theme = "dark"


def normalize_theme(name: str | None) -> str:
    return "light" if name == "light" else "dark"


def current_theme() -> str:
    return _current_theme


def set_current_theme(name: str | None) -> str:
    global _current_theme
    _current_theme = normalize_theme(name)
    return _current_theme


def palette(name: str | None = None) -> dict[str, str]:
    return THEMES[normalize_theme(name or _current_theme)]


def apply_window_titlebar_theme(widget, theme: str | None = None) -> None:
    """Windows 10/11 下同步原生标题栏深浅色；离屏或非 Windows 环境安全忽略。"""
    if sys.platform != "win32" or widget is None:
        return
    try:
        hwnd = int(widget.winId())
        if not hwnd:
            return
        use_dark = ctypes.c_int(1 if normalize_theme(theme or _current_theme) == "dark" else 0)
        dwmapi = ctypes.windll.dwmapi
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / Win10 1809+)
            rc = dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), ctypes.c_uint(attr), ctypes.byref(use_dark), ctypes.sizeof(use_dark)
            )
            if rc == 0:
                break
    except Exception:
        pass


def qss(theme: str | None = None) -> str:
    """生成整个应用的样式表。"""
    c = palette(theme)
    return f"""
* {{
    font-family: "Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif;
    font-size: 13px;
    color: {c['text']};
}}
QMainWindow, QDialog, #ContentArea {{
    background: {c['bg']};
}}
QWidget#Sidebar {{
    background: {c['bg_alt']};
    border-right: 1px solid {c['border']};
}}
QLabel#Logo {{
    color: {c['pink']};
    font-size: 17px;
    font-weight: 700;
    padding: 18px 18px 4px 18px;
}}
QLabel#LogoSub {{
    color: {c['text_faint']};
    font-size: 11px;
    padding: 0 18px 14px 18px;
}}
QPushButton#NavButton {{
    background: transparent;
    border: none;
    border-radius: 9px;
    padding: 10px 14px;
    margin: 2px 10px;
    text-align: left;
    color: {c['text_dim']};
}}
QPushButton#NavButton:hover {{
    background: {c['card_hi']};
    color: {c['text']};
}}
QPushButton#NavButton:checked {{
    background: {c['card_hi']};
    color: {c['pink']};
    font-weight: 600;
}}
QPushButton {{
    background: {c['card_hi']};
    border: 1px solid {c['border']};
    border-radius: 9px;
    padding: 7px 15px;
    color: {c['text']};
}}
QPushButton:hover {{
    border-color: {c['pink_dim']};
}}
QPushButton:disabled {{
    color: {c['text_faint']};
    background: {c['card']};
    border-color: {c['border']};
}}
QPushButton#Primary {{
    background: {c['pink']};
    border: 1px solid {c['pink']};
    color: {c['primary_text']};
    font-weight: 600;
}}
QPushButton#Primary:hover {{
    background: {c['primary_hover']};
}}
QPushButton#Primary:disabled {{
    background: {c['card']};
    border-color: {c['border']};
    color: {c['text_faint']};
}}
QPushButton#Ghost {{
    background: transparent;
}}
QLabel#PageTitle {{
    font-size: 21px;
    font-weight: 700;
}}
QLabel#PageDesc {{
    color: {c['text_dim']};
}}
QLabel#SectionTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {c['text']};
}}
QLabel#Faint {{
    color: {c['text_faint']};
    font-size: 12px;
}}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-radius: 9px;
    padding: 7px 10px;
    color: {c['text']};
    selection-background-color: {c['pink_dim']};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border-color: {c['pink_dim']};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {c['card']};
    color: {c['text']};
    border: 1px solid {c['border']};
    selection-background-color: {c['card_hi']};
    selection-color: {c['pink']};
}}
QProgressBar {{
    background: {c['card']};
    border: none;
    border-radius: 6px;
    height: 12px;
    text-align: center;
    color: {c['text_dim']};
    font-size: 11px;
}}
QProgressBar::chunk {{
    border-radius: 6px;
    background: {c['pink']};
}}
QProgressBar#TaskProgress {{
    color: {c['progress_text']};
    background: {c['progress_bg']};
    border-radius: 6px;
}}
QProgressBar#TaskProgress::chunk {{
    border-radius: 6px;
    background: {c['progress_chunk']};
}}
QListWidget#AssetGrid {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget#AssetGrid::item {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-radius: 12px;
    margin: 6px;
    padding: 8px;
    color: {c['text_dim']};
}}
QListWidget#AssetGrid::item:hover {{
    border-color: {c['pink_dim']};
    background: {c['card_hi']};
}}
QListWidget#AssetGrid::item:selected {{
    border-color: {c['pink']};
    background: {c['card_hi']};
    color: {c['text']};
}}
QListWidget#AssetGrid::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {c['indicator_border']};
    border-radius: 3px;
    background: {c['indicator_bg']};
}}
QListWidget#AssetGrid::indicator:checked {{
    background: {c['indicator_checked']};
    border-color: {c['indicator_checked']};
}}
QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['border']};
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['scroll_hover']};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0;
}}
QTabWidget::pane {{
    border: none;
}}
QTabBar::tab {{
    background: transparent;
    color: {c['text_dim']};
    padding: 8px 16px;
    margin-right: 4px;
    border-radius: 8px;
}}
QTabBar::tab:selected {{
    background: {c['card_hi']};
    color: {c['pink']};
}}
QTableWidget {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    gridline-color: {c['border']};
    selection-background-color: {c['card_hi']};
    selection-color: {c['text']};
}}
QHeaderView::section {{
    background: {c['card_hi']};
    border: none;
    padding: 7px;
    color: {c['text_dim']};
}}
QCheckBox, QRadioButton {{
    spacing: 7px;
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid {c['border']};
    background: {c['card']};
}}
QCheckBox::indicator:checked {{
    background: {c['pink']};
    border-color: {c['pink']};
}}
QToolTip {{
    background: {c['card_hi']};
    color: {c['text']};
    border: 1px solid {c['border']};
    padding: 5px;
}}
QFrame#Card {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}
QFrame#HLine {{
    background: {c['border']};
    max-height: 1px;
    border: none;
}}
QMenu {{
    background: {c['card_hi']};
    border: 1px solid {c['border']};
    padding: 5px;
}}
QMenu::item {{
    padding: 6px 22px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {c['card']};
    color: {c['pink']};
}}
"""

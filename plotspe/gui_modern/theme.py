"""Polished Qt stylesheets for the modern GUI: a dark (default) and a light
theme (feature 4). Pure strings — no Qt imports — so they can be applied with
``QApplication.setStyleSheet(theme_qss(dark=...))`` and unit-tested trivially."""

from __future__ import annotations

import os

# Bundled SVG icons for the checked indicators. Qt stylesheets cannot embed
# data URIs in url(), so the paths are resolved to absolute files at runtime.
_ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _asset_url(filename: str) -> str:
    """Absolute forward-slash path to a bundled asset, for QSS ``url(...)``."""
    return os.path.join(_ASSET_DIR, filename).replace("\\", "/")


# Shared palette per mode. Kept deliberately small and readable.
_DARK = {
    "bg": "#1e2127",
    "panel": "#282c34",
    "panel2": "#2f343d",
    "border": "#3a3f4b",
    "text": "#e6e6e6",
    "subtext": "#9aa0ac",
    "accent": "#4f9cf0",
    "accent_press": "#3d84d1",
    "field": "#22262e",
    "field_border": "#3a3f4b",
    "selection": "#365880",
    "danger": "#e05561",
    "ok": "#5fb96b",
    "marker": "#ffb454",
    "user_roi": "#b07cff",
    "dim_spectrum": "#565c66",
}

_LIGHT = {
    "bg": "#f2f3f5",
    "panel": "#ffffff",
    "panel2": "#f7f8fa",
    "border": "#d7dae0",
    "text": "#1d2129",
    "subtext": "#6b7280",
    "accent": "#2b7de9",
    "accent_press": "#1f66c4",
    "field": "#ffffff",
    "field_border": "#c7ccd6",
    "selection": "#bcd7fb",
    "danger": "#d13b4a",
    "ok": "#2e9c46",
    "marker": "#c25e10",
    "user_roi": "#7c3aed",
    "dim_spectrum": "#b4b8c0",
}


def palette(dark: bool = True) -> dict:
    return dict(_DARK if dark else _LIGHT)


# --------------------------------------------------------------------------- #
# The colour scheme of View (A042): dark (the default), light, or the one of
# the operating system. Stored as before under the UI preference "dark":
# True / False as ever, the new value "system" — an older config keeps
# meaning what it meant.
# --------------------------------------------------------------------------- #
#: the colour schemes the View menu offers, in its order
THEMES = ("dark", "light", "system")

#: the scheme of a config without the preference (chosen default, 2026-12-01)
DEFAULT_THEME = "dark"


def theme_of_pref(value) -> str:
    """The colour scheme of the stored preference *value* (``ui.dark``):
    ``"system"`` (also "dark"/"light" written as words, any letter case)
    is that scheme; anything else is read as before, ``bool(value)``:
    true = dark, false = light. Missing (None) = the default, dark."""
    if value is None:
        return DEFAULT_THEME
    if isinstance(value, str):
        word = value.strip().lower()
        if word in THEMES:
            return word
    return "dark" if bool(value) else "light"


def pref_of_theme(theme: str):
    """The value stored for *theme*: True / False for dark / light (as an
    older plotSPE wrote and reads them), ``"system"`` for the system's."""
    if theme == "system":
        return "system"
    return theme != "light"


def is_dark(theme: str, system_scheme=None) -> bool:
    """Whether *theme* shows dark. "system" follows *system_scheme*
    ("dark", "light", or None when the system does not say — then the
    default, dark)."""
    if theme == "system":
        theme = system_scheme if system_scheme in ("dark", "light") \
            else DEFAULT_THEME
    return theme != "light"


def _rgba(hex_color: str, alpha: float) -> str:
    """QSS ``rgba(...)`` literal for a ``#rrggbb`` palette colour."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {int(alpha * 255)})"


def theme_qss(dark: bool = True) -> str:
    """Return the full application stylesheet for the requested mode."""
    c = palette(dark)
    check_url = _asset_url("check.svg")
    dot_url = _asset_url("radio_dot.svg")
    return f"""
    QWidget {{
        background: {c['bg']};
        color: {c['text']};
        font-size: 13px;
    }}
    QGroupBox {{
        background: {c['panel']};
        border: 1px solid {c['border']};
        border-radius: 8px;
        margin-top: 14px;
        padding: 10px 10px 8px 10px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        top: 2px;
        padding: 0 4px;
        color: {c['subtext']};
    }}
    QLabel {{ background: transparent; }}
    QLabel[role="hint"] {{ color: {c['subtext']}; font-size: 11px; }}
    QLabel#emptyTableHint {{ color: {c['subtext']}; }}
    QLabel#previewLabel {{
        border: 1px solid {c['border']};
        border-radius: 8px;
    }}
    QLabel#previewLabel:focus {{ border: 1px solid {c['accent']}; }}
    QLabel#markerInfo {{
        color: {c['subtext']};
        font-size: 12px;
        padding: 0 2px;
        background: transparent;
    }}
    QWidget#fullscreenPreview {{ background: {c['bg']}; }}
    QLabel#fullscreenHint {{
        color: {_rgba(c['subtext'], 0.8)};
        font-size: 11px;
        background: {_rgba(c['panel'], 0.6)};
        border: 1px solid {_rgba(c['border'], 0.6)};
        border-radius: 8px;
        padding: 5px 12px;
    }}
    QWidget#spectrumSelector {{
        background: {c['panel']};
        border: 1px solid {c['border']};
        border-radius: 8px;
    }}
    QLabel#selectorTitle {{
        color: {c['subtext']};
        font-size: 11px;
        font-weight: 600;
        padding: 2px 8px 4px 8px;
        background: transparent;
    }}
    QWidget#selectorRow {{ background: transparent; border-radius: 5px; }}
    QWidget#selectorRow:hover {{ background: {_rgba(c['accent'], 0.18)}; }}
    QLabel#selectorName {{ background: transparent; color: {c['text']}; }}
    QLabel#selectorName[dim="true"] {{ color: {c['subtext']}; }}
    QPushButton#fullscreenBtn {{
        background: {_rgba(c['panel'], 0.55)};
        border: 1px solid {_rgba(c['border'], 0.7)};
        border-radius: 6px;
        padding: 0;
        color: {c['subtext']};
        font-size: 14px;
    }}
    QPushButton#fullscreenBtn:hover {{
        background: {_rgba(c['panel'], 0.9)};
        border: 1px solid {c['accent']};
        color: {c['text']};
    }}
    QLabel#automationHint {{
        background: {_rgba(c['panel2'], 0.96)};
        color: {c['text']};
        border: 1px solid {_rgba(c['accent'], 0.7)};
        border-radius: 8px;
        font-size: 12px;
    }}
    QLabel#roiModeBadge {{
        background: {_rgba(c['panel'], 0.75)};
        color: {c['user_roi']};
        border: 1px solid {_rgba(c['user_roi'], 0.6)};
        border-radius: 6px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLineEdit, QComboBox, QSpinBox, QTextEdit, QPlainTextEdit {{
        background: {c['field']};
        border: 1px solid {c['field_border']};
        border-radius: 6px;
        padding: 4px 6px;
        selection-background-color: {c['selection']};
    }}
    QLineEdit:focus, QComboBox:focus, QTextEdit:focus, QSpinBox:focus {{
        border: 1px solid {c['accent']};
    }}
    QLineEdit[invalid="true"] {{ border: 1px solid {c['danger']}; color: {c['danger']}; }}
    QPushButton[invalid="true"] {{ border: 1px solid {c['danger']}; color: {c['danger']}; }}
    QComboBox::drop-down {{ border: none; width: 18px; }}
    QComboBox QAbstractItemView {{
        background: {c['panel']};
        border: 1px solid {c['border']};
        selection-background-color: {c['selection']};
    }}
    QPushButton {{
        background: {c['panel2']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        padding: 6px 12px;
    }}
    QPushButton:hover {{ border: 1px solid {c['accent']}; }}
    QPushButton:pressed {{ background: {c['border']}; }}
    QPushButton[accent="true"] {{
        background: {c['accent']};
        border: 1px solid {c['accent']};
        color: white;
        font-weight: 600;
    }}
    QPushButton[accent="true"]:hover {{ background: {c['accent_press']}; }}
    QPushButton[accent="true"]:pressed {{ background: {c['accent_press']}; }}
    QCheckBox {{ spacing: 6px; padding-right: 8px; background: transparent; }}
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 18px; height: 18px;
        border: 1px solid {c['field_border']};
        border-radius: 5px;
        background: {c['field']};
    }}
    QRadioButton::indicator {{ border-radius: 10px; }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{
        border: 1px solid {c['accent']};
    }}
    QCheckBox::indicator:checked {{
        background: {c['accent']};
        border: 1px solid {c['accent']};
        image: url("{check_url}");
    }}
    QRadioButton::indicator:checked {{
        background: {c['accent']};
        border: 1px solid {c['accent']};
        image: url("{dot_url}");
    }}
    QRadioButton {{ spacing: 6px; padding-right: 8px; background: transparent; }}
    QListWidget, QTableWidget, QScrollArea {{
        background: {c['field']};
        border: 1px solid {c['border']};
        border-radius: 8px;
    }}
    QTableWidget {{ gridline-color: {c['border']}; }}
    QHeaderView::section {{
        background: {c['panel2']};
        color: {c['subtext']};
        border: none;
        border-bottom: 1px solid {c['border']};
        padding: 4px 6px;
    }}
    QTableWidget::item:selected {{ background: {c['selection']}; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; min-height: 24px; }}
    QScrollBar::handle:vertical:hover {{ background: {c['accent']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
    QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 5px; min-width: 24px; }}
    QMenuBar {{
        background: {c['panel']};
        border-bottom: 1px solid {c['border']};
        padding: 2px 6px;
    }}
    QMenuBar::item {{
        background: transparent;
        padding: 4px 10px;
        border-radius: 6px;
    }}
    QMenuBar::item:selected {{ background: {c['selection']}; }}
    QMenuBar::item:pressed {{ background: {c['selection']}; }}
    QMenuBar::item:disabled {{ color: {c['subtext']}; }}
    QMenu {{
        background: {c['panel']};
        border: 1px solid {c['border']};
        border-radius: 8px;
        padding: 6px;
    }}
    QMenu::item {{
        background: transparent;
        padding: 5px 28px 5px 14px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{ background: {c['selection']}; }}
    QMenu::item:disabled {{ color: {c['subtext']}; background: transparent; }}
    QMenu::separator {{
        height: 1px;
        background: {c['border']};
        margin: 5px 10px;
    }}
    QMenu::indicator {{ width: 16px; height: 16px; margin-left: 4px; }}
    QStatusBar {{ background: {c['panel']}; color: {c['subtext']}; }}
    QSplitter::handle {{ background: {c['border']}; }}
    QToolTip {{
        background: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 4px;
        padding: 4px 8px;
    }}
    QWidget#roiPopup {{
        background: transparent;
        border: none;
    }}
    QWidget#roiPopup QLabel {{
        background: transparent;
        color: {c['text']};
    }}
    QLabel#roiPopupTitle {{ font-weight: 600; }}
    QFrame#roiPopupRule {{ background: {c['accent']}; border: none; }}
    QWidget#roiPopup QLabel[roiPopupRole="label"] {{ color: {c['subtext']}; }}
    QWidget#roiPopup QLabel[roiPopupRole="value"] {{ font-weight: 500; }}
    QWidget#roiPopup QLabel[roiPopupRole="primary"] {{
        color: {c['text']};
        font-weight: 600;
        font-size: 14px;
    }}
    """

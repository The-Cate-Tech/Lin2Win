# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Colours copied from Phosphor's theme tokens (via Phosphor Burn) so the apps look like siblings."""

from __future__ import annotations

TOKENS = {
    "modern": dict(
        PANEL_BG="#0d0f13", PANEL_FACE="#171a21", PANEL_EDGE="#262b35", LABEL="#c4c9d4",
        ACCENT="#8ab4ff", DIM="#737b8a", GREEN="#4ade80", AMBER="#f2b25c", RED="#f26b6b",
        INPUT_BG="#14171d", INPUT_FG="#e3e6ec", SELECT_BG="#24314a", BTN_TOP="#1b1f27",
        BTN_BOT="#1b1f27", BTN_EDGE="#2a303b", UI_FONT="Inter",
    ),
    "crt": dict(
        PANEL_BG="#15130f", PANEL_FACE="#1d1a14", PANEL_EDGE="#3a3426", LABEL="#d8c9a3",
        ACCENT="#33ff8a", DIM="#8a7f66", GREEN="#33ff8a", AMBER="#ffb84a", RED="#ff6b4a",
        INPUT_BG="#100e0a", INPUT_FG="#e8dcc0", SELECT_BG="#2c3a2a", BTN_TOP="#26221a",
        BTN_BOT="#26221a", BTN_EDGE="#4a4232", UI_FONT="Monospace",
    ),
}
LOOKS = tuple(TOKENS)


def tokens(look: str) -> dict:
    return TOKENS.get(look, TOKENS["modern"])


def stylesheet(look: str = "modern") -> str:
    t = tokens(look)
    return f"""
* {{ font-family: "{t['UI_FONT']}", "Inter", "Noto Sans", sans-serif; font-size: 13px; }}
QMainWindow, QWidget {{ background: {t['PANEL_BG']}; color: {t['LABEL']}; }}
QLabel {{ background: transparent; }}
QLabel#dim {{ color: {t['DIM']}; }}
QLabel#h {{ color: {t['ACCENT']}; font-weight: 600; }}
QFrame#card {{ background: {t['PANEL_FACE']}; border: 1px solid {t['PANEL_EDGE']}; border-radius: 8px; }}
QFrame#hint {{ background: {t['INPUT_BG']}; border: 1px solid {t['PANEL_EDGE']}; border-left: 4px solid {t['ACCENT']}; border-radius: 6px; }}
QFrame#hint[kind="warn"] {{ border-left-color: {t['AMBER']}; }}
QFrame#hint[kind="ok"] {{ border-left-color: {t['GREEN']}; }}
QLabel#hinttext {{ color: {t['INPUT_FG']}; font-size: 14px; }}
QPushButton {{ background: {t['BTN_TOP']}; border: 1px solid {t['BTN_EDGE']}; border-radius: 6px;
    padding: 6px 14px; color: {t['LABEL']}; }}
QPushButton:hover {{ border-color: {t['ACCENT']}; }}
QPushButton:disabled {{ color: {t['DIM']}; border-color: {t['PANEL_EDGE']}; }}
QPushButton#primary {{ background: {t['ACCENT']}; color: {t['PANEL_BG']}; font-weight: 700; border: none; }}
QPushButton#primary:disabled {{ background: {t['PANEL_EDGE']}; color: {t['DIM']}; }}
QLineEdit, QComboBox {{ background: {t['INPUT_BG']}; color: {t['INPUT_FG']};
    border: 1px solid {t['PANEL_EDGE']}; border-radius: 6px; padding: 5px 8px; }}
QComboBox QAbstractItemView {{ background: {t['INPUT_BG']}; color: {t['INPUT_FG']};
    selection-background-color: {t['SELECT_BG']}; }}
QTreeView, QTreeWidget {{ background: {t['INPUT_BG']}; color: {t['INPUT_FG']};
    border: 1px solid {t['PANEL_EDGE']}; border-radius: 8px; alternate-background-color: {t['PANEL_FACE']}; }}
QTreeView::item:selected, QTreeWidget::item:selected {{ background: {t['SELECT_BG']}; color: {t['INPUT_FG']}; }}
QTreeWidget[dropping="true"] {{ border: 2px dashed {t['ACCENT']}; background: {t['SELECT_BG']}; }}
QMenu {{ background: {t['PANEL_FACE']}; color: {t['LABEL']}; border: 1px solid {t['PANEL_EDGE']}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t['SELECT_BG']}; }}
QHeaderView::section {{ background: {t['PANEL_FACE']}; color: {t['DIM']}; border: none;
    border-bottom: 1px solid {t['PANEL_EDGE']}; padding: 4px 8px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {t['BTN_EDGE']}; border-radius: 3px; background: {t['INPUT_BG']}; }}
QCheckBox::indicator:checked {{ background: {t['ACCENT']}; }}
QListWidget {{ background: {t['INPUT_BG']}; color: {t['INPUT_FG']}; border: 1px solid {t['PANEL_EDGE']};
    border-radius: 8px; padding: 4px; }}
QListWidget::item {{ padding: 5px 6px; border-radius: 5px; }}
QListWidget::item:selected {{ background: {t['SELECT_BG']}; color: {t['INPUT_FG']}; }}
QSplitter::handle {{ background: {t['PANEL_EDGE']}; width: 2px; }}
QProgressBar {{ background: {t['INPUT_BG']}; border: 1px solid {t['PANEL_EDGE']}; border-radius: 6px;
    text-align: center; color: {t['INPUT_FG']}; height: 18px; }}
QProgressBar::chunk {{ background: {t['ACCENT']}; border-radius: 5px; }}
QMessageBox, QDialog {{ background: {t['PANEL_BG']}; }}
QLabel#title {{ color: {t['ACCENT']}; font-size: 22px; font-weight: 700; letter-spacing: 1px; }}
QLabel#step {{ color: {t['ACCENT']}; font-weight: 700; font-size: 14px; }}
QLabel#badge {{ color: {t['PANEL_BG']}; background: {t['AMBER']}; border-radius: 4px; padding: 2px 8px; font-weight: 700; }}
QLabel#kind {{ color: {t['INPUT_FG']}; font-size: 14px; font-weight: 600; }}
QLabel#ok {{ color: {t['GREEN']}; }}
QLabel#bad {{ color: {t['RED']}; }}
QFrame#erase {{ background: {t['INPUT_BG']}; border: 1px solid {t['RED']}; border-radius: 6px; }}
"""

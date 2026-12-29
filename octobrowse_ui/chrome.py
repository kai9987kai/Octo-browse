"""Shared colors for native browser chrome, dialogs and generated pages."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from PyQt6.QtGui import QColor


@dataclass(frozen=True)
class Colors:
    base: str
    panel: str
    field: str
    text: str
    subtle: str
    line: str
    hover: str
    accent: str
    tint: str
    primary: str
    danger: str
    success: str


def colors(dark: bool, theme: str = "", custom: str | None = None) -> Colors:
    if dark:
        base = "#101521"
        palette = Colors(
            base, "#181f30", "#20293d", "#eff3fc", "#adb9d2", "#334158", "#26324a",
            "#b1baff", "#2b3359", "#555bce", "#ffacb6", "#60dbba",
        )
    else:
        base = "#eff5fc" if theme == "blue" else "#f4f6fa"
        palette = Colors(
            base, "#ffffff", "#ffffff", "#172239", "#576681", "#dce1eb", "#e7ecf5",
            "#464ac4", "#ebedff", "#4346b6", "#ad233e", "#12775e",
        )
    if theme == "custom" and custom:
        color = QColor(custom)
        if color.isValid():
            palette = replace(palette, base=color.name())
    return palette


def stylesheet(p: Colors, close_icon: str) -> str:
    down_icon = PurePosixPath(close_icon).with_name("chevron-down.svg")
    return f"""
    QMainWindow, QDialog, QMessageBox {{
        background: {p.base}; color: {p.text};
    }}
    QDialog, QMessageBox {{ background: {p.panel}; }}
    QMainWindow, QDialog, QToolBar, QStatusBar, QMenuBar, QMenu, QTabBar {{ font-size: 13px; }}
    QLabel, QCheckBox, QGroupBox, QDialog QRadioButton {{ color: {p.text}; }}
    QMenuBar, QMenu {{ background: {p.panel}; color: {p.text}; }}
    QMenuBar {{ padding: 1px 6px; border-bottom: 1px solid {p.line}; }}
    QMenuBar::item {{ padding: 5px 9px; background: transparent; }}
    QMenu {{ padding: 5px; border: 1px solid {p.line}; }}
    QMenu::item {{ padding: 6px 24px; border-radius: 4px; }}
    QMenu::separator {{ height: 1px; background: {p.line}; margin: 4px; }}
    QMenuBar::item:selected, QMenu::item:selected {{ background: {p.tint}; color: {p.accent}; }}
    QMenu::item:disabled {{ color: {p.subtle}; }}
    QToolBar#BrowserToolbar, QToolBar#PageFind, QToolBar#ReaderBar {{
        spacing: 3px; padding: 6px 10px; border: none;
        border-bottom: 1px solid {p.line}; background: {p.panel};
    }}
    QToolBar#BrowserToolbar::separator, QToolBar#ReaderBar::separator {{
        background: {p.line}; width: 1px; margin: 6px 5px;
    }}
    QToolBar#BrowserToolbar QToolButton, QToolBar#PageFind QToolButton, QToolBar#ReaderBar QToolButton,
    QToolButton#SwitchTabs {{
        min-width: 22px; min-height: 23px; padding: 4px 5px; border: 1px solid transparent;
        border-radius: 7px; color: {p.text}; background: transparent;
    }}
    QToolBar#WorkspaceRail {{
        spacing: 2px; padding: 7px 6px; background: {p.panel};
        border: none; border-right: 1px solid {p.line};
    }}
    QToolBar#WorkspaceRail::separator {{ height: 1px; background: {p.line}; margin: 4px 6px; }}
    QToolBar#WorkspaceRail QToolButton {{
        min-width: 114px; min-height: 24px; padding: 4px 8px; border: 1px solid transparent;
        border-radius: 7px; color: {p.text}; text-align: left; font-size: 13px;
    }}
    QToolBar#WorkspaceRail[compact="true"] QToolButton {{
        min-width: 22px; max-width: 26px; padding: 4px 6px; text-align: center;
    }}
    QToolBar#BrowserToolbar QToolButton:hover, QToolBar#WorkspaceRail QToolButton:hover,
    QToolBar#PageFind QToolButton:hover, QToolBar#ReaderBar QToolButton:hover, QToolButton#SwitchTabs:hover {{
        background: {p.hover}; color: {p.text};
    }}
    QToolBar#WorkspaceRail QToolButton:checked, QToolBar#BrowserToolbar QToolButton:checked,
    QToolBar#WorkspaceRail QToolButton:pressed, QToolBar#ReaderBar QToolButton:checked {{
        background: {p.tint}; color: {p.accent}; font-weight: 600;
    }}
    QToolBar QToolButton:focus, QToolButton#SwitchTabs:focus {{ border-color: {p.accent}; }}
    QLineEdit, QDialog QComboBox, QDialog QSpinBox, QWidget#ResearchBoard QComboBox,
    QDockWidget#CortexLab QComboBox, QDockWidget#CortexLab QSpinBox {{
        padding: 6px 9px; border: 1px solid {p.line}; border-radius: 6px;
        background: {p.field}; color: {p.text}; selection-background-color: {p.primary};
        selection-color: white;
    }}
    QDialog QComboBox QAbstractItemView, QWidget#ResearchBoard QComboBox QAbstractItemView,
    QDockWidget#CortexLab QComboBox QAbstractItemView {{
        color: {p.text}; background: {p.panel}; selection-color: white; selection-background-color: {p.primary};
    }}
    QDialog QComboBox, QWidget#ResearchBoard QComboBox, QDockWidget#CortexLab QComboBox {{ padding-right: 22px; }}
    QDialog QComboBox::drop-down, QWidget#ResearchBoard QComboBox::drop-down,
    QDockWidget#CortexLab QComboBox::drop-down {{
        subcontrol-origin: padding; border: none; width: 24px;
    }}
    QDialog QComboBox::down-arrow, QWidget#ResearchBoard QComboBox::down-arrow,
    QDockWidget#CortexLab QComboBox::down-arrow {{
        image: url("{down_icon}"); width: 14px; height: 14px;
    }}
    QLineEdit#AddressBar {{
        padding: 7px 11px; border-radius: 9px; background: {p.base}; font-size: 14px;
    }}
    QLineEdit#SearchField {{ padding: 9px 11px; font-size: 14px; }}
    QLineEdit#SourceUrl {{ color: {p.subtle}; background: {p.base}; }}
    QLineEdit#FindBar {{ min-width: 140px; max-width: 340px; }}
    QLineEdit:focus, QLineEdit#AddressBar:focus, QLineEdit#FindBar:focus,
    QLineEdit#SearchField:focus, QDialog QComboBox:focus {{ border-color: {p.accent}; background: {p.field}; }}
    QPushButton {{
        color: {p.text}; background: {p.field}; border: 1px solid {p.line};
        border-radius: 6px; padding: 7px 11px;
    }}
    QPushButton:hover {{ border-color: {p.accent}; color: {p.accent}; background: {p.tint}; }}
    QPushButton:pressed {{ background: {p.hover}; }}
    QPushButton:checked {{ background: {p.tint}; border-color: {p.accent}; color: {p.accent}; }}
    QPushButton:focus {{ border-color: {p.accent}; }}
    QPushButton#Primary {{ background: {p.primary}; color: #ffffff; border-color: {p.primary}; font-weight: 600; }}
    QPushButton#Primary:hover {{ background: #3438a0; }}
    QPushButton#Danger {{ color: {p.danger}; }}
    QPushButton:disabled, QPushButton#Primary:disabled, QPushButton#Danger:disabled {{
        background: {p.base}; color: {p.subtle}; border-color: {p.line};
    }}
    QPushButton#SecurityBadge {{
        padding: 6px 9px; font-size: 12px; font-weight: 600;
        background: {p.tint}; color: {p.accent}; border-radius: 7px; border: 1px solid transparent;
    }}
    QPushButton#SecurityBadge:hover {{ border-color: {p.accent}; }}
    QLabel#FindCount {{ min-width: 52px; color: {p.subtle}; }}
    QLabel#ReaderTitle {{
        padding: 5px 9px; font-weight: 600; color: {p.accent}; background: {p.tint}; border-radius: 6px;
    }}
    QLabel#ReaderSize {{ min-width: 40px; color: {p.subtle}; }}
    QToolBar#ReaderBar QToolButton:disabled {{ color: {p.subtle}; }}
    QListView#Passages {{ border: 1px solid {p.line}; color: {p.text}; background: {p.field}; border-radius: 8px; }}
    QListView#Passages::item {{ padding: 9px; border-bottom: 1px solid {p.line}; }}
    QListView#Passages::item:selected {{ color: {p.accent}; background: {p.tint}; }}
    QTabWidget::pane {{ border: none; border-top: 1px solid {p.line}; background: {p.panel}; }}
    QTabBar::tab {{
        min-width: 94px; max-width: 218px; padding: 8px 12px; margin: 3px 1px 0 1px;
        border: 1px solid transparent; border-bottom: none; border-top-left-radius: 7px;
        border-top-right-radius: 7px; background: {p.base}; color: {p.subtle};
    }}
    QTabBar::tab:hover {{ background: {p.hover}; color: {p.text}; }}
    QTabBar::tab:selected {{
        background: {p.panel}; color: {p.text}; border-color: {p.line}; border-top: 2px solid {p.accent};
    }}
    QTabBar::close-button {{ image: url("{close_icon}"); width: 16px; height: 16px; }}
    QTabBar::close-button:hover {{ background: {p.hover}; border-radius: 5px; }}
    QSplitter::handle {{ background: {p.line}; width: 2px; }}
    QSplitter#SplitPair::handle {{ background: {p.line}; width: 6px; height: 6px; }}
    QSplitter#SplitPair::handle:hover {{ background: {p.accent}; }}
    QWidget#PaneHeader {{ background: {p.panel}; border-bottom: 1px solid {p.line}; }}
    QWidget#PaneHeader QToolButton, QPushButton#PaneAddress {{
        background: transparent; color: {p.subtle}; border-radius: 5px;
        border: 1px solid transparent; padding: 4px; min-height: 17px;
    }}
    QPushButton#PaneAddress {{ text-align: left; padding-left: 9px; font-size: 12px; }}
    QWidget#PaneHeader QToolButton:hover, QPushButton#PaneAddress:hover {{ background: {p.hover}; }}
    QWidget#PaneHeader QToolButton:checked {{ background: {p.tint}; border-color: {p.accent}; }}
    QWidget#PaneHeader QToolButton:focus, QPushButton#PaneAddress:focus {{ border-color: {p.accent}; }}
    QPushButton#PaneAddress:checked {{
        background: {p.tint}; border-left: 3px solid {p.accent}; color: {p.accent}; font-weight: 600;
    }}
    QListWidget, QTextEdit, QPlainTextEdit {{
        border: 1px solid {p.line}; border-radius: 6px; background: {p.field};
        color: {p.text}; selection-background-color: {p.primary}; selection-color: white;
    }}
    QListWidget::item {{ padding: 6px; }}
    QListWidget::item:hover {{ background: {p.hover}; }}
    QListWidget::item:selected {{ background: {p.tint}; color: {p.accent}; }}
    QListWidget#SearchResults {{ outline: none; padding: 3px; }}
    QListWidget#SearchResults::item {{ padding: 9px 10px; margin: 1px; border-radius: 5px; }}
    QTableView#Review {{
        border: 1px solid {p.line}; border-radius: 6px; background: {p.field}; color: {p.text};
        selection-color: {p.accent}; selection-background-color: {p.tint}; outline: none;
    }}
    QTableView#Review::item {{ padding: 6px; border-bottom: 1px solid {p.line}; }}
    QTableView#Review::item:hover {{ background: {p.hover}; }}
    QTableView#Review::item:selected {{ background: {p.tint}; color: {p.accent}; }}
    QTableView#Review QHeaderView::section {{
        padding: 9px 5px; color: {p.subtle}; background: {p.base}; font-weight: 600;
        border: none; border-bottom: 1px solid {p.line};
    }}
    QLabel#ReviewTotals {{ padding: 10px 12px; background: {p.tint}; color: {p.accent}; border-radius: 7px; }}
    QWidget#ResearchBoard {{ background: {p.base}; }}
    QWidget#ResearchBoard QPushButton {{ padding: 6px 9px; }}
    QWidget#ResearchBoard QPushButton#BoardTool {{ padding: 5px; min-width: 18px; min-height: 18px; }}
    QWidget#ResearchBoard QComboBox#BoardPicker {{ font-size: 14px; font-weight: 600; }}
    QWidget#ResearchBoard QListWidget#BoardCards {{ background: transparent; border: none; padding: 0; outline: none; }}
    QWidget#ResearchBoard QLabel#BoardHint {{ color: {p.subtle}; font-size: 12px; }}
    QWidget#ResearchBoard QLabel#BoardEmpty {{ background: {p.panel}; border: 1px solid {p.line};
        border-radius: 10px; color: {p.subtle}; font-size: 14px; padding: 16px; }}
    QPlainTextEdit#ReadingText, QTextEdit#ReadingText {{ font-size: 15px; }}
    QDialog#BrowserTool {{ font-size: 13px; }}
    QLabel#PaletteTitle {{ font-size: 21px; font-weight: 600; color: {p.text}; }}
    QLabel#ReadingTitle {{ font-size: 17px; font-weight: 600; color: {p.text}; }}
    QLabel#Hint, QLabel#LibraryIndexStatus, QLabel#EmptyState {{
        color: {p.subtle}; font-size: 12px;
    }}
    QLabel#EmptyState {{ font-size: 15px; padding: 18px; background: {p.base}; border-radius: 10px; }}
    QStatusBar {{ background: {p.panel}; color: {p.subtle}; border-top: 1px solid {p.line}; }}
    QStatusBar::item {{ border: none; }}
    QStatusBar QLabel {{ color: {p.subtle}; padding: 3px 7px; font-size: 12px; }}
    QStatusBar QLabel#PrivateBadge {{ color: {p.accent}; background: {p.tint}; font-weight: 600; }}
    QProgressBar#LoadProgress {{
        min-width: 70px; max-width: 110px; max-height: 5px;
        border: none; border-radius: 2px; background: {p.hover};
    }}
    QProgressBar#LoadProgress::chunk {{ border-radius: 2px; background: {p.primary}; }}
    """

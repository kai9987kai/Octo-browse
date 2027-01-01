"""An explicit, ephemeral workspace for up to two public tables."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6 import sip
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QLayout, QMenu, QScrollArea, QSizePolicy, QTabWidget, QVBoxLayout, QWidget,
)

from octobrowse.post_lesson import EXAMPLES
from octobrowse.table_match import Join, align
from octobrowse.tables import Table
from .reflow import fit_row, fit_scroll
from .table_audit import FieldChanges
from .table_compare import Compare, Match, key_fields, summary
from .table_exchange import FILES, ExportTable, ImportTable
from .table_explore import Columns, Explore
from .table_groups import Groups
from .table_mix import Mix
from .table_script import Item
from .table_session import CHANGED, TableSession
from .table_start import Welcome
from .table_totals import Totals
from .table_widgets import fill, line, picker, sections
from .trail_tools import single, standard, tooltip, wrap
from .widgets import ToolDialog, button, label

if TYPE_CHECKING:
    from main import OctoBrowse

START = "On demand only. No tab has been read."
SAMPLE = "Harbor Post   ·   Fictional example. No tab access."
EXAMPLE_NAMES = ("Delivery rates", "Pier totals", "Storm crossover")


@dataclass(frozen=True, slots=True)
class Source:
    table: Table
    pane: int = -1
    item: Item | None = None

    def title(self) -> str:
        t = self.table
        kind = f"Page {self.pane + 1} / {self.item.index + 1}" if self.item else "Local"
        name = t.caption or "Untitled"
        return f"{kind}   ·   {name}   ·   {len(t.rows)} × {t.width}"


class TableLens(ToolDialog):
    def __init__(self, browser: OctoBrowse):
        super().__init__(browser, "Table Lens", 1060, 848)
        self.browser = browser
        self.session = TableSession(browser, self)
        self.options: list[tuple[Source, ...]] = [(), ()]
        self.side = 0
        self.child: QDialog | None = None
        self.join: Join | None = None
        self.leaving = False
        p = browser.colors
        self.setStyleSheet(f"""
            QWidget#LensBody {{background:{p.panel}}}
            QLabel#LensAccent {{color:{p.accent};font-weight:600;letter-spacing:1px;}}
            QLabel#FieldName {{color:{p.text};font-weight:600;}}
            QTabWidget#LensTabs QTabBar::tab {{min-width:58px;max-width:142px;padding:8px 14px;}}
            QTabWidget#LensTabs QTabBar::tab:disabled {{color:{p.subtle};background:{p.panel}}}
            QTableView#Review:focus {{border:1px solid {p.accent}}}
            QTableView#Review QHeaderView::section {{padding:6px 4px}}
        """)
        box = QVBoxLayout(self)
        box.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.setMinimumSize(460, 400)
        box.setContentsMargins(17, 14, 17, 13)
        box.setSpacing(9)
        self.single = button("Read this tab", lambda: self.read(False), "Primary")
        self.both = button("Read both panes", lambda: self.read(True))
        self.both.setToolTip("Split two standard web tabs first with Ctrl+Shift+E.")
        self.open_file = button("Open file", lambda: None)
        self.examples = button("Examples", lambda: None)
        self.clear = button("Clear", self.reset)
        source_menu = QMenu(self.open_file)
        for i, title in enumerate(("Open in A…", "Open in B…")):
            source_menu.addAction(title, lambda _=False, n=i: self.from_file(n))
        self.open_file.setMenu(source_menu)
        samples = QMenu(self.examples)
        for i, title in enumerate(EXAMPLE_NAMES):
            samples.addAction(title, lambda _=False, n=i: self.example(n))
        self.examples.setMenu(samples)
        self.top = sections(line(label("Table Lens", "PaletteTitle"), None), line(self.single, self.both),
                            line(self.open_file, self.examples, self.clear))
        box.addLayout(self.top)

        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.body.setObjectName("LensBody")
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(2, 0, 2, 2)
        layout.setSpacing(8)
        self.scroll.setWidget(self.body)
        box.addWidget(self.scroll, 1)
        self.welcome = Welcome(p)
        self.welcome.example.connect(self.example)
        layout.addWidget(self.welcome, 1)
        self.source_bar = QWidget()
        self.pickers = (picker("Table A"), picker("Table B"))
        self.choose = (button("A", lambda: self.activate(0)), button("B", lambda: self.activate(1)))
        for side, (toggle, combo) in enumerate(zip(self.choose, self.pickers, strict=True)):
            toggle.setCheckable(True)
            toggle.setAccessibleName("Explore table " + "AB"[side])
            toggle.setToolTip("Show this table in Explore or Columns.")
            combo.currentIndexChanged.connect(lambda _i, n=side: self.pick(n))
        self.keys = button("Match rows…", self.edit_keys, "Primary")
        slots = line(self.choose[0], self.pickers[0], self.choose[1], self.pickers[1])
        slots.setStretch(1, 1)
        slots.setStretch(3, 1)
        self.pair = pair = sections(slots, line(self.keys))
        pair.setContentsMargins(0, 1, 0, 1)
        pair.setStretch(0, 1)
        self.source_bar.setLayout(pair)
        layout.addWidget(self.source_bar)
        self.guide = wrap("")
        layout.addWidget(self.guide)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("LensTabs")
        self.tabs.setAccessibleName("Table tools")
        self.tabs.setUsesScrollButtons(True)
        self.explore = Explore(p)
        self.columns = Columns()
        self.columns.picked.connect(lambda row, col: self.reveal(self.side, row, col))
        self.groups = Groups()
        self.groups.picked.connect(self._member)
        self.compare = Compare()
        self.changes = FieldChanges()
        self.changes.picked.connect(self._comparison)
        self.totals = Totals(p)
        self.mix = Mix(p)
        self.linked = self.compare, self.totals, self.mix
        for panel in self.linked:
            panel.inspect.connect(self.reveal)
        for panel, name in ((self.explore, "Explore"), (self.columns, "Columns"), (self.groups, "Groups"),
                            (self.compare, "Compare"), (self.changes, "Changes"),
                            (self.totals, "Totals"), (self.mix, "Mix Check")):
            self.tabs.addTab(panel, name)
        self.tabs.currentChanged.connect(self._tab_changed)
        layout.addWidget(self.tabs, 1)
        self.status = wrap(START)
        self.status.setAccessibleName("Table Lens status")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.cancel = button("Cancel", lambda: self.session.clear("Read cancelled."))
        self.close_button = button("Close", self.reject)
        self.jump = button("Show on page", self.show_cell)
        self.copy = button("Copy cell note", self.copy_note)
        self.copy.setToolTip("Copy the selected cell, original position, field and table fingerprint.")
        self.save = button("Save table…", lambda: self.export(True))
        self.report = button("Report…", lambda: self.export(False))
        box.addWidget(self.status)
        self.footer = sections(line(self.cancel, self.jump, self.copy),
                               line(self.save, None, self.report, self.close_button))
        box.addLayout(self.footer)
        self.explore.selected.connect(self._actions)
        self.session.cleared.connect(self._cleared)
        self.session.located.connect(self._located)
        self.session.ready.connect(self._ready)
        self.finished.connect(self._release)
        browser.tabs.currentChanged.connect(self._guard)
        browser.tabs.companionChanged.connect(self._guard)
        self._present(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "mix"):
            self._fit(resized=True)

    def _fit(self, *, resized: bool = False) -> None:
        outer, inner = self.width() - 36, self.width() - 70
        fit_row(self.top, outer)
        fit_row(self.footer, outer)
        fit_row(self.pair, inner, minimum=550)
        fit_row(self.welcome.panels, inner - 24)
        fit_row(self.welcome.actions, inner - 24)
        fit_row(self.explore.controls, inner, minimum=620)
        fit_row(self.columns.actions, inner, minimum=560)
        fit_row(self.groups.inputs, inner, minimum=560)
        fit_row(self.compare.options, inner, minimum=510)
        fit_row(self.totals.options, inner)
        fit_row(self.mix.inputs, inner, minimum=735)
        if resized:
            # QTabWidget includes the minimum hints of hidden tabs, whose layouts
            # otherwise keep an old horizontal minimum until the user visits them.
            for i in range(self.tabs.count()):
                panel = self.tabs.widget(i)
                panel.layout().invalidate()
                panel.layout().activate()
            self.tabs.updateGeometry()
            self.body.layout().invalidate()
            self.body.layout().activate()
        if self.isVisible():
            fit_scroll(self.scroll, self.tabs.currentWidget(), self.welcome, self.source_bar)

    def source(self, side: int) -> Source | None:
        index = self.pickers[side].currentIndex() - 1
        if 0 <= index < len(self.options[side]):
            return self.options[side][index]
        return None

    def _assign(self, side: int, choices: tuple[Source, ...], index: int = 0) -> None:
        self.options[side] = choices
        fill(self.pickers[side], ["Choose a table" if choices else "Empty", *(s.title() for s in choices)],
             index + 1 if choices else 0)

    def _release(self, *_args) -> None:
        self.leaving = True
        if self.child:
            self.child.reject()
        self.session.clear()
        self._assign(0, ())
        self._assign(1, ())
        self._present(0)

    def _guard(self, *_args) -> None:
        if self.leaving:
            return
        if not standard(self.browser) or self.browser.tabs.page_fullscreen:
            self.reject()
            return
        self._actions()

    def eligible(self) -> bool:
        if self.leaving or not self.isVisible() or not standard(self.browser) or self.browser.tabs.page_fullscreen:
            return False
        return not self.session.docs or self.session.valid()

    def _actions(self) -> None:
        busy = self.session.busy
        current = self.source(self.side)
        active = self.tabs.currentWidget()
        table_only = active in (self.explore, self.columns, self.groups)
        self.single.setEnabled(not busy)
        self.both.setEnabled(not busy and self.browser.tabs.active_pair is not None)
        self.open_file.setEnabled(not busy)
        self.examples.setEnabled(not busy)
        self.clear.setEnabled(not busy and any(self.options))
        self.cancel.setVisible(busy)
        self.welcome.setEnabled(not busy)
        self.source_bar.setEnabled(not busy)
        self.tabs.setEnabled(not busy)
        self.report.setVisible(current is not None)
        self.report.setEnabled(not busy)
        self.keys.setEnabled(all(self.source(i) for i in range(2)))
        self.save.setVisible(bool(current and table_only))
        self.save.setEnabled(not busy)
        self.save.setText(f"Save {'AB'[self.side]}…")
        self.copy.setVisible(bool(current and active is self.explore))
        self.copy.setEnabled(not busy and bool(self.explore.indices))
        self.jump.setVisible(bool(current and current.item and active is self.explore))
        self.jump.setEnabled(not busy and bool(self.explore.indices))
        for i in range(2):
            self.pickers[i].setEnabled(bool(self.options[i]))
            self.choose[i].setEnabled(bool(self.source(i)))
            self.choose[i].setChecked(bool(current and i == self.side and table_only))
        self._fit()

    def _present(self, side: int, join: Join | None = None) -> None:
        if not self.source(side):
            side = 1 - side if self.source(1 - side) else 0
        self.side = side
        source = self.source(side)
        have = bool(source)
        self.welcome.setVisible(not have)
        self.source_bar.setVisible(any(self.options))
        self.guide.setVisible(have)
        self.tabs.setVisible(have)
        self.tabs.setCurrentIndex(0)
        self._set_join(join)
        self._explore(source)
        self._actions()

    def _explore(self, source: Source | None) -> None:
        table = source.table if source else None
        self.explore.setup(table)
        self.columns.setup(table)
        self.groups.setup(table)

    def _tab_changed(self) -> None:
        if self.tabs.currentWidget() is self.groups:
            self.groups.update_rows(self.explore.indices)
        if self.tabs.currentWidget() is self.changes:
            self.changes.refresh()
        self._actions()

    def _comparison(self, a: int, b: int, row: int) -> None:
        if self.join:
            self.compare.value.setup(self.join, (a, b))
            self.compare.show_only.setCurrentIndex(0)
            self.compare.refresh()
            self.tabs.setCurrentWidget(self.compare)
            self.compare.grid.focus_cell(row, 1)
            self.compare.grid.setFocus()

    def _member(self, row: int, c: int) -> None:
        if row in self.explore.indices:
            self.tabs.setCurrentIndex(0)
            self.explore.grid.focus_cell(self.explore.indices.index(row), c + 1)
            self.explore.grid.setFocus()

    def _set_join(self, join: Join | None) -> None:
        self.join = join
        for panel in (*self.linked, self.changes):
            panel.setup(join)
            self.tabs.setTabEnabled(self.tabs.indexOf(panel), join is not None)
        self.keys.setText("Edit keys…" if join else "Match rows…")
        if join:
            text = f"Keys   {key_fields(join)}     ·     {summary(join)}"
        elif all(self.source(i) for i in range(2)):
            text = "Choose Match rows to compare by one or more keys. Select A or B to explore a single table."
        else:
            text = "Choose a table for each side to compare. Rows include headers in their numbering."
        self.guide.setText(single(text, 150))
        self.guide.setToolTip(tooltip(text))

    def activate(self, side: int) -> None:
        if self.source(side):
            if self.side != side:
                self.side = side
                self._explore(self.source(side))
            if self.tabs.currentWidget() is self.groups:
                self.groups.update_rows(self.explore.indices)
            elif self.tabs.currentWidget() is not self.columns:
                self.tabs.setCurrentIndex(0)
        self._actions()

    def pick(self, side: int) -> None:
        combo = self.pickers[side]
        combo.setToolTip(combo.currentData(Qt.ItemDataRole.ToolTipRole) or "")
        self._present(side)

    def reveal(self, side: int, row: int, column: int) -> None:
        self.activate(side)
        self.tabs.setCurrentIndex(0)
        self.explore.reveal(row, column)

    def reset(self) -> None:
        self.session.clear()
        self._assign(0, ())
        self._assign(1, ())
        self._present(0)
        self.status.setText("Table workspace cleared.")

    def _cleared(self, reason: str) -> None:
        if self.leaving:
            return
        if self.child:
            self.child.reject()
        for side in range(2):
            if any(s.item for s in self.options[side]):
                self._assign(side, ())
        self._present(self.side)
        if reason:
            self.status.setText(reason)

    def read(self, both: bool) -> None:
        if self.session.busy or not self.eligible():
            return
        self.status.setText("Reading visible tables…")
        self.session.read(both)
        self._actions()

    def _ready(self) -> None:
        messages = []
        for pane, scan in enumerate(self.session.scans):
            choices = tuple(Source(entry.table, pane, entry) for entry in scan.items)
            self._assign(pane, choices)
            if len(self.session.scans) == 1 and len(choices) > 1 and not self.options[1]:
                self._assign(1, choices, -1)
            text = f"Page {pane + 1}   {len(choices)} read  ·  {scan.skipped} skipped"
            footers = sum(s.item.footers for s in choices)
            if footers:
                text += f"  ·  {footers} footer rows excluded"
            if scan.limited:
                text += "  ·  scan limit reached"
            messages.append(text)
        if not any(s.items for s in self.session.scans):
            self.session.clear()
            messages.append("No eligible tables. Try a visible, rectangular HTML table without controls.")
        else:
            self._present(0)
        self.status.setText("     /     ".join(messages))

    def show_cell(self) -> None:
        if not self.eligible():
            self.session.clear(CHANGED)
            return
        current = self.source(self.side)
        if current and current.item:
            try:
                r, c = self.explore.position()
            except ValueError as exc:
                self.status.setText(str(exc))
                return
            self.status.setText("Checking the source before scrolling…")
            self.session.show_cell(current.pane, current.item, r, c)
            self._actions()

    def _located(self, pane: int) -> None:
        if self.eligible():
            target = self.session.docs[pane].view
            statement = self.source(self.side).table.address(*self.explore.position())
            self.accept()
            tabs = self.browser.tabs
            if not sip.isdeleted(target) and tabs.indexOf(target) >= 0:
                if tabs.active_pair and tabs.partner(target):
                    tabs.active_pair.focus(target)
                else:
                    tabs.setCurrentWidget(target)
                    target.setFocus(Qt.FocusReason.ShortcutFocusReason)
                self.browser.set_status("Table Lens   ·   " + statement)

    def copy_note(self) -> None:
        if self.eligible() and self.explore.indices:
            table = self.source(self.side).table
            note = f"Table Lens   ·   {self.explore.note()}\nTable SHA-256 {table.fingerprint}"
            QApplication.clipboard().setText(note)
            self.status.setText("Copied the visible cell note and table fingerprint as plain text.")

    def example(self, index: int) -> None:
        if not self.eligible() or self.session.busy:
            return
        self.session.clear()
        a, b = EXAMPLES[index]()
        self._assign(0, (Source(a),))
        self._assign(1, (Source(b),))
        keys = ((0, 0), (1, 1)) if index == 1 else ((0, 0),)
        self._present(0, align(a, b, keys))
        self.tabs.setCurrentWidget(self.totals if index == 1 else self.mix)
        self.status.setText(SAMPLE)

    def _review(self, dialog: QDialog) -> bool:
        self.child = dialog
        try:
            return bool(dialog.exec()) and self.eligible()
        finally:
            self.child = None
            dialog.deleteLater()

    def edit_keys(self) -> None:
        a, b = self.source(0), self.source(1)
        if a and b and self.eligible():
            dialog = Match(self, a.table, b.table, self.join.keys if self.join else ())
            if self._review(dialog) and dialog.match:
                self._set_join(dialog.match)
                self.tabs.setCurrentWidget(self.compare)

    def from_file(self, side: int) -> None:
        if not self.eligible():
            return
        name, _ = QFileDialog.getOpenFileName(self, f"Open in {'AB'[side]}", "", FILES)
        if not name or not self.eligible():
            return
        dialog = ImportTable(self, side, Path(name))
        if self._review(dialog) and dialog.table:
            self._assign(side, (Source(dialog.table),))
            if self.session.docs and not any(s.item for group in self.options for s in group):
                self.session.clear()
            self._present(side)
            self.status.setText(f"Opened a local table in {'AB'[side]}. Values are literal.")

    def export(self, snapshot: bool) -> None:
        if not self.eligible() or not self.source(self.side):
            return
        try:
            content = self.source(self.side).table if snapshot else self.tabs.currentWidget().report()
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self._review(ExportTable(self, content, self.eligible))


def show_tables(browser: OctoBrowse, *, both: bool = False) -> None:
    if not standard(browser) or browser.tabs.page_fullscreen:
        browser.set_status("Table Lens is available in a standard tab outside fullscreen.")
        return
    if both and not browser.tabs.active_pair:
        browser.set_status("Split two standard web tabs first (Ctrl+Shift+E).")
        return
    current = vars(browser).get("_table_lens")
    if current and not sip.isdeleted(current) and current.isVisible():
        current.raise_()
        current.activateWindow()
        return
    window = TableLens(browser)
    browser._table_lens = window

    def close(*_args):
        if vars(browser).get("_table_lens") is window:
            del browser._table_lens
        window.deleteLater()

    window.finished.connect(close)
    window.open()
    if both:
        QTimer.singleShot(0, lambda: not sip.isdeleted(window) and window.read(True))

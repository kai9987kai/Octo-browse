"""Choose the layout from the window's available width, including inherited font metrics."""

from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QBoxLayout, QScrollArea, QWidget


def row_width(box: QBoxLayout) -> int:
    gap = box.spacing()
    if gap < 0:
        gap = 10
    return (sum(box.itemAt(i).minimumSize().width() for i in range(box.count()))
            + max(0, box.count() - 1) * gap + box.contentsMargins().left() + box.contentsMargins().right())


def fit_row(box: QBoxLayout, available: int, *, minimum: int = 0) -> bool:
    stack = available < max(minimum, row_width(box))
    direction = QBoxLayout.Direction.TopToBottom if stack else QBoxLayout.Direction.LeftToRight
    if direction != box.direction():
        box.setDirection(direction)
    return stack


def fit_scroll(scroll: QScrollArea, *panels: QWidget) -> None:
    """Resolve stale minimum widths after stacking rows, from the leaves up."""
    if not scroll.horizontalScrollBar().maximum():
        return
    for panel in panels:
        panel.layout().activate()
    scroll.widget().layout().activate()
    # A nested layout can take several event turns to invalidate the scroll
    # area's cached width. Refresh only this viewport, without pumping events.
    QCoreApplication.sendEvent(scroll, QEvent(QEvent.Type.LayoutRequest))
